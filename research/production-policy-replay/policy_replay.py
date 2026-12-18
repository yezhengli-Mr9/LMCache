# SPDX-License-Identifier: Apache-2.0
"""Standalone, fixed-protocol replay of genuine LMCache production policies."""

# Standard
import argparse
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
import hashlib
import itertools
import json
from pathlib import Path
import platform
import random
import struct
import subprocess
import time
from typing import BinaryIO, ParamSpec, TypeVar

# Third Party
import torch
import zstandard

# First Party
from lmcache.v1.distributed.api import ObjectKey
from lmcache.v1.distributed.eviction_policy.arc import ARCEvictionPolicy
from lmcache.v1.distributed.eviction_policy.lru import LRUEvictionPolicy
from lmcache.v1.distributed.internal_api import EvictionAction, EvictionDestination

SOURCE_REVISION = "8e45061af8401ad7b66aa2594e968732c3d8425c"
DATASET_REVISION = "ba89a343a048073dda72617bb6087910da6214d0"
TRACE_HASHES = {
    "freeinference": "39f75bbba1ce912546517802719ef7742d0db7fa53dcbc66681bba090aa5d1f7",
    "chutes": "da57f89c74db817c121d24d3d6e4bc415eb7dd54aa72548c6971a991bd99970b",
}
CHUNK_TOKENS = 16
P = ParamSpec("P")
T = TypeVar("T")


@dataclass(frozen=True)
class Request:
    """One request containing only complete input chunks."""

    keys: tuple[ObjectKey, ...]
    input_tokens: int
    complete_time_us: int


@dataclass(frozen=True)
class LCPRecord:
    """Parsed full-input IDs; partial tail and output chunks are excluded."""

    block_ids: tuple[int, ...]
    input_tokens: int
    complete_time_us: int


def make_key(block_id: int) -> ObjectKey:
    """Preserve the complete positional uint64 ID in a real ObjectKey."""
    return ObjectKey(
        chunk_hash=block_id.to_bytes(8, "little"),
        model_name="single-model-replay",
        kv_rank=0,
        object_group_id=0,
    )


def read_exact(stream: BinaryIO, size: int) -> bytes:
    """Read exactly size bytes or reject a truncated bounded trace."""
    chunks = bytearray()
    while len(chunks) < size:
        part = stream.read(size - len(chunks))
        if not part:
            raise ValueError(f"Truncated LCP record: {len(chunks)}/{size} bytes")
        chunks.extend(part)
    return bytes(chunks)


def read_lcp(stream: BinaryIO, limit: int) -> Iterator[LCPRecord]:
    """Validate and stream a bounded, completion-ordered LCP prefix."""
    if limit <= 0:
        raise ValueError("Request limit must be positive")
    header = read_exact(stream, 8192)
    magic = 0x6C63700000000001
    if struct.unpack_from("<QQ", header) != (magic, 1):
        raise ValueError("Unsupported LCP magic/version")
    if struct.unpack_from("<Q", header, 8184)[0] != magic:
        raise ValueError("Invalid LCP trailing header magic")
    stats = struct.unpack_from("<11q", header, 16)
    if stats[0] != 1 or stats[9] != CHUNK_TOKENS or stats[1] < limit:
        raise ValueError("Unsupported statistics version/chunk size/request count")
    record_format = struct.Struct("<5q3I4i")
    previous_complete: int | None = None
    for _ in range(limit):
        record = record_format.unpack(read_exact(stream, record_format.size))
        complete, n_blocks, input_tokens = record[1], record[7], record[8]
        if (
            input_tokens < 0
            or n_blocks != (input_tokens + CHUNK_TOKENS - 1) // CHUNK_TOKENS
        ):
            raise ValueError("Input token length does not match positional block count")
        if n_blocks > stats[6]:
            raise ValueError("Request exceeds declared maximum block count")
        if previous_complete is not None and complete < previous_complete:
            raise ValueError("Trace is not in completion order")
        previous_complete = complete
        payload = read_exact(stream, n_blocks * 16)
        ids = tuple(block_id for block_id, _ in struct.iter_unpack("<Qq", payload))
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate positional block ID within one request")
        yield LCPRecord(ids[: input_tokens // CHUNK_TOKENS], input_tokens, complete)


class Replay:
    """Synchronous serial replay; neither KV allocation nor inference occurs."""

    def __init__(
        self, policy: str, capacity: int, schedule: str, lifecycle: str
    ) -> None:
        if capacity < 0:
            raise ValueError("Capacity cannot be negative")
        if schedule not in ("demand", "request_tick"):
            raise ValueError(f"Unknown pressure schedule: {schedule}")
        if lifecycle not in ("reserve_create", "create_only"):
            raise ValueError(f"Unknown lifecycle: {lifecycle}")
        constructors = {"lru": LRUEvictionPolicy, "arc": ARCEvictionPolicy}
        self.policy = constructors[policy]()
        self.capacity = capacity
        self.schedule = schedule
        self.lifecycle = lifecycle
        self.resident: set[ObjectKey] = set()
        self.callback_ns = 0
        self.callback_calls = 0
        self.evictions = 0

    def call(self, function: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
        """Time policy callbacks only, excluding parser/resident bookkeeping."""
        begin = time.perf_counter_ns()
        result = function(*args, **kwargs)
        self.callback_ns += time.perf_counter_ns() - begin
        self.callback_calls += 1
        return result

    def remove(self, keys: list[ObjectKey]) -> None:
        """Confirm actual deletions using the public production lifecycle."""
        if len(set(keys)) != len(keys) or not set(keys).issubset(self.resident):
            raise RuntimeError("Policy selected duplicate or nonresident victims")
        self.call(self.policy.on_keys_removed, keys)
        self.resident.difference_update(keys)
        self.evictions += len(keys)

    def apply_actions(
        self, actions: list[EvictionAction], pinned: set[ObjectKey]
    ) -> int:
        """Validate victim eligibility before confirming the complete batch."""
        victims: list[ObjectKey] = []
        for action in actions:
            if action.destination != EvictionDestination.DISCARD:
                raise RuntimeError("Unexpected non-DISCARD eviction destination")
            victims.extend(action.keys)
        if set(victims) & pinned:
            raise RuntimeError("Policy selected a pinned request chunk")
        if victims:
            self.remove(victims)
        return len(victims)

    def free_slots(self, count: int, pinned: set[ObjectKey]) -> None:
        """Retry approximate ratio decisions until enough slots are available."""
        if count == 0:
            return
        if count > len(self.resident) - len(pinned):
            raise RuntimeError("Admission would require evicting pinned keys")
        remaining = count
        while remaining > 0:
            actions = self.call(
                self.policy.get_eviction_actions,
                remaining / len(self.resident),
                key_eligible_filter=lambda key: key not in pinned,
            )
            removed = self.apply_actions(actions, pinned)
            if removed == 0:
                raise RuntimeError("Eviction made no progress despite eligible keys")
            remaining -= removed

    def consume(self, request: Request) -> dict[str, int]:
        """Match contiguous input prefixes, admit missing chunks, then tick."""
        if (
            request.input_tokens < 0
            or len(request.keys) != request.input_tokens // CHUNK_TOKENS
            or len(set(request.keys)) != len(request.keys)
        ):
            raise ValueError("Request must contain unique complete input chunks")
        begin_ns, begin_calls, begin_evictions = (
            self.callback_ns,
            self.callback_calls,
            self.evictions,
        )
        hit_chunks = 0
        for key in request.keys:
            if key not in self.resident:
                break
            hit_chunks += 1
        stranded = sum(key in self.resident for key in request.keys[hit_chunks:])
        if hit_chunks:
            self.call(self.policy.on_keys_touched, list(request.keys[:hit_chunks]))
        missing = [key for key in request.keys if key not in self.resident]
        admitted = skipped = 0
        if len(request.keys) > self.capacity:
            skipped = len(missing)
        elif missing:
            pinned = self.resident.intersection(request.keys)
            self.free_slots(
                max(0, len(self.resident) + len(missing) - self.capacity), pinned
            )
            if self.lifecycle == "reserve_create":
                self.call(self.policy.on_keys_reserved, missing)
            self.call(self.policy.on_keys_created, missing)
            self.resident.update(missing)
            admitted = len(missing)
        peak_chunks = len(self.resident)
        if (
            self.schedule == "request_tick"
            and self.capacity > 0
            and len(self.resident) / self.capacity >= 0.8
        ):
            self.apply_actions(self.call(self.policy.get_eviction_actions, 0.2), set())
        if len(self.resident) > self.capacity:
            raise RuntimeError("Cache exceeded configured capacity")
        if self.policy.get_num_tracked_keys() != len(self.resident):
            raise RuntimeError("Production policy/resident bookkeeping diverged")
        return {
            "requests": 1,
            "input_tokens": request.input_tokens,
            "full_chunks": len(request.keys),
            "hit_chunks": hit_chunks,
            "hit_tokens": hit_chunks * CHUNK_TOKENS,
            "stranded_chunks": stranded,
            "admitted_chunks": admitted,
            "skipped_chunks": skipped,
            "evicted_chunks": self.evictions - begin_evictions,
            "callback_ns": self.callback_ns - begin_ns,
            "callback_calls": self.callback_calls - begin_calls,
            "peak_chunks": peak_chunks,
        }


def evaluate(
    requests: Sequence[Request],
    warmup: int,
    policy: str,
    capacity: int,
    schedule: str,
    lifecycle: str,
) -> dict[str, object]:
    """Warm a fresh policy then aggregate only the prespecified measured suffix."""
    if not 0 <= warmup < len(requests):
        raise ValueError("Warmup must leave at least one measured request")
    replay = Replay(policy, capacity, schedule, lifecycle)
    totals: dict[str, int] = {}
    for index, request in enumerate(requests):
        observation = replay.consume(request)
        if index < warmup:
            continue
        for name, value in observation.items():
            if name == "peak_chunks":
                totals[name] = max(totals.get(name, 0), value)
            else:
                totals[name] = totals.get(name, 0) + value
    return {
        "policy": policy,
        "capacity_chunks": capacity,
        "schedule": schedule,
        "lifecycle": lifecycle,
        **totals,
        "final_chunks": len(replay.resident),
        "full_chunk_hit_rate": (
            totals["hit_chunks"] / totals["full_chunks"]
            if totals["full_chunks"]
            else None
        ),
        "input_token_hit_rate": (
            totals["hit_tokens"] / totals["input_tokens"]
            if totals["input_tokens"]
            else None
        ),
    }


def trace_windows(path: Path) -> Iterator[tuple[int, list[Request]]]:
    """Stream four disjoint windows; intern real ObjectKeys within each window."""
    with (
        path.open("rb") as compressed,
        zstandard.ZstdDecompressor().stream_reader(compressed) as stream,
    ):
        records = iter(read_lcp(stream, limit=4096))
        for window in range(4):
            interned: dict[int, ObjectKey] = {}
            requests = []
            for record in itertools.islice(records, 1024):
                keys = []
                for block_id in record.block_ids:
                    if block_id not in interned:
                        interned[block_id] = make_key(block_id)
                    keys.append(interned[block_id])
                requests.append(
                    Request(tuple(keys), record.input_tokens, record.complete_time_us)
                )
            if len(requests) != 1024:
                raise ValueError("Trace window ended prematurely")
            yield window, requests


def synthetic(workload: str, seed: int) -> list[Request]:
    """Generate positional-prefix IDs for prespecified independent seed runs."""
    rng = random.Random(seed)
    prefix_ids: dict[tuple[int, ...], ObjectKey] = {}
    requests = []
    for index in range(512):
        if workload == "shared-prefix-scan":
            branch = rng.randrange(16) if rng.random() < 0.8 else 1000 + index
            labels = list(range(8)) + [100 + branch] + list(range(12))
        elif workload == "phase-shift":
            branch = rng.randrange(16) + (0 if index < 256 else 100)
            labels = [1, 2, 1000 + branch] + list(range(8))
        elif workload == "growing-session":
            branch = rng.randrange(8)
            length = min(96, 4 + index // 8)
            labels = [1, 2, 100 + branch] + list(range(length))
        else:
            raise ValueError(f"Unknown synthetic workload: {workload}")
        keys = []
        for end in range(1, len(labels) + 1):
            prefix = tuple(labels[:end])
            if prefix not in prefix_ids:
                prefix_ids[prefix] = make_key(len(prefix_ids) + 1)
            keys.append(prefix_ids[prefix])
        requests.append(Request(tuple(keys), len(keys) * CHUNK_TOKENS, index))
    return requests


def matrix(
    requests: Sequence[Request],
    capacities: Sequence[int],
    warmup: int,
    order_seed: int,
) -> list[dict[str, object]]:
    """Run every predeclared arm in reproducibly randomized order."""
    arms = list(
        itertools.product(
            ("lru", "arc"),
            capacities,
            ("demand", "request_tick"),
            ("reserve_create", "create_only"),
        )
    )
    random.Random(order_seed).shuffle(arms)
    results = []
    for policy, capacity, schedule, lifecycle in arms:
        begin = time.perf_counter()
        results.append(
            evaluate(requests, warmup, policy, capacity, schedule, lifecycle)
        )
        print(
            f"arm={policy}/{capacity}/{schedule}/{lifecycle} "
            f"seconds={time.perf_counter() - begin:.2f}",
            flush=True,
        )
    return results


def file_hash(path: Path) -> str:
    """Return a streaming SHA256 without loading trace files into memory."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_results(path: Path, document: dict[str, object]) -> None:
    """Persist each completed window so interruption cannot mimic completion."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def main() -> None:
    """Run the frozen research matrix, recording raw counts and provenance."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--traces", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    actual_hashes = {
        name: file_hash(args.traces / f"{name}.lcp.zst") for name in TRACE_HASHES
    }
    if actual_hashes != TRACE_HASHES:
        raise ValueError("Trace SHA256 does not match the pinned public dataset")
    root = Path(__file__).parent
    source_files = (
        "lmcache/v1/distributed/eviction_policy/lru.py",
        "lmcache/v1/distributed/eviction_policy/arc.py",
        "lmcache/v1/distributed/eviction.py",
        "lmcache/v1/distributed/api.py",
    )
    rows: list[dict[str, object]] = []
    document: dict[str, object] = {
        "complete": False,
        "source_revision": SOURCE_REVISION,
        "dataset_revision": DATASET_REVISION,
        "trace_sha256": actual_hashes,
        "protocol_sha256": file_hash(root / "protocol.txt"),
        "harness_sha256": file_hash(Path(__file__)),
        "source_sha256": {
            name: file_hash(Path("/opt/lmcache") / name) for name in source_files
        },
        "runtime": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "torch": torch.__version__,
            "torch_cuda_available": torch.cuda.is_available(),
            "packages": subprocess.check_output(
                ["python", "-m", "pip", "freeze"], text=True
            ).splitlines(),
        },
        "rows": rows,
    }
    write_results(args.output, document)
    for name in TRACE_HASHES:
        for window, requests in trace_windows(args.traces / f"{name}.lcp.zst"):
            begin = time.perf_counter()
            results = matrix(requests, (4096, 16384, 65536), 256, window)
            for result in results:
                result.update(
                    dataset=name,
                    replicate=window,
                    first_request=window * 1024,
                    warmup_requests=256,
                    first_complete_us=requests[0].complete_time_us,
                    last_complete_us=requests[-1].complete_time_us,
                )
            rows.extend(results)
            write_results(args.output, document)
            print(
                f"{name} window={window} arms={len(results)} "
                f"seconds={time.perf_counter() - begin:.2f}",
                flush=True,
            )
    for name in ("shared-prefix-scan", "phase-shift", "growing-session"):
        for seed in range(5):
            requests = synthetic(name, seed)
            results = matrix(requests, (64, 256, 1024), 128, seed)
            for result in results:
                result.update(
                    dataset=name,
                    replicate=seed,
                    warmup_requests=128,
                )
            rows.extend(results)
            write_results(args.output, document)
            print(f"{name} seed={seed} arms={len(results)}", flush=True)
    document["complete"] = True
    write_results(args.output, document)
    print(f"Completed {len(rows)} arms", flush=True)


if __name__ == "__main__":
    main()
