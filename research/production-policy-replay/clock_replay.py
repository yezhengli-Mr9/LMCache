# SPDX-License-Identifier: Apache-2.0
"""Held-out causal clock-sensitivity replay using existing production policies."""

# Standard
import argparse
from collections.abc import Iterator, Sequence
import itertools
from pathlib import Path
import platform
import random
import subprocess
import time

# Third Party
import torch
import zstandard

# First Party
from lmcache.v1.distributed.api import ObjectKey

# Local
from policy_replay import (
    DATASET_REVISION,
    SOURCE_REVISION,
    TRACE_HASHES,
    Replay,
    Request,
    file_hash,
    make_key,
    read_lcp,
    write_results,
)


class ClockReplay(Replay):
    """Replay a one-second idle eviction clock between atomic request events."""

    def __init__(self, policy: str, capacity: int) -> None:
        super().__init__(policy, capacity, "demand", "reserve_create")
        self.next_tick: int | None = None
        self.previous_complete: int | None = None

    def consume(self, request: Request) -> dict[str, int]:
        """Execute due ticks before matching; equal-time ticks precede requests."""
        timestamp = request.complete_time_us
        if self.previous_complete is not None and timestamp < self.previous_complete:
            raise ValueError("Requests must be in nondecreasing completion order")
        if self.next_tick is None:
            self.next_tick = timestamp + 1_000_000
        begin_ns, begin_calls, begin_evictions = (
            self.callback_ns,
            self.callback_calls,
            self.evictions,
        )
        due = max(0, (timestamp - self.next_tick) // 1_000_000 + 1)
        effective = 0
        while (
            effective < due
            and self.capacity > 0
            and len(self.resident) / self.capacity >= 0.8
        ):
            actions = self.call(self.policy.get_eviction_actions, 0.2)
            if self.apply_actions(actions, set()) == 0:
                raise RuntimeError("An unpinned clock eviction made no progress")
            effective += 1
        self.next_tick += due * 1_000_000
        result = super().consume(request)
        result.update(
            scheduled_ticks=due,
            effective_ticks=effective,
            evicted_chunks=self.evictions - begin_evictions,
            callback_ns=self.callback_ns - begin_ns,
            callback_calls=self.callback_calls - begin_calls,
        )
        self.previous_complete = timestamp
        return result


def heldout_windows(path: Path) -> Iterator[tuple[int, list[Request]]]:
    """Parse 8,192 requests; use only windows four through seven for comparison."""
    with (
        path.open("rb") as compressed,
        zstandard.ZstdDecompressor().stream_reader(compressed) as stream,
    ):
        records = iter(read_lcp(stream, limit=8192))
        for _ in itertools.islice(records, 4096):
            pass
        for window in range(4, 8):
            interned: dict[int, ObjectKey] = {}
            requests: list[Request] = []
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
                raise ValueError("Held-out window ended prematurely")
            yield window, requests


def evaluate(
    requests: Sequence[Request], policy: str, capacity: int, schedule: str
) -> dict[str, object]:
    """Aggregate the same measured suffix in every arm; no final idle tail."""
    replay = (
        ClockReplay(policy, capacity)
        if schedule == "clock"
        else Replay(policy, capacity, schedule, "reserve_create")
    )
    totals: dict[str, int] = {"scheduled_ticks": 0, "effective_ticks": 0}
    for index, request in enumerate(requests):
        observation = replay.consume(request)
        if index < 256:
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
        "lifecycle": "reserve_create",
        **totals,
        "final_chunks": len(replay.resident),
        "input_token_hit_rate": totals["hit_tokens"] / totals["input_tokens"],
        "full_chunk_hit_rate": totals["hit_chunks"] / totals["full_chunks"],
    }


def main() -> None:
    """Run every fixed held-out arm and persist explicit completion/provenance."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--traces", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).parent
    actual_hashes = {
        name: file_hash(args.traces / f"{name}.lcp.zst") for name in TRACE_HASHES
    }
    if actual_hashes != TRACE_HASHES:
        raise ValueError("Public trace SHA256 mismatch")
    rows: list[dict[str, object]] = []
    document: dict[str, object] = {
        "complete": False,
        "source_revision": SOURCE_REVISION,
        "dataset_revision": DATASET_REVISION,
        "base_evidence_revision": "0b0c217697a22df043e61453809bdf2cad9ca5e9",
        "trace_sha256": actual_hashes,
        "evidence_sha256": {
            name: file_hash(root / name)
            for name in (
                "clock_protocol.txt",
                "clock_replay.py",
                "test_clock_replay.py",
                "policy_replay.py",
                "protocol.txt",
            )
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
        for window, requests in heldout_windows(args.traces / f"{name}.lcp.zst"):
            arms = list(
                itertools.product(
                    ("lru", "arc"),
                    (4096, 16384, 65536),
                    ("demand", "request_tick", "clock"),
                )
            )
            random.Random(window).shuffle(arms)
            for policy, capacity, schedule in arms:
                begin = time.perf_counter()
                row = evaluate(requests, policy, capacity, schedule)
                row.update(
                    dataset=name,
                    replicate=window,
                    first_request=window * 1024,
                    warmup_requests=256,
                    first_complete_us=requests[0].complete_time_us,
                    first_measured_complete_us=requests[256].complete_time_us,
                    last_complete_us=requests[-1].complete_time_us,
                )
                rows.append(row)
                write_results(args.output, document)
                print(
                    f"{name} window={window} {policy}/{capacity}/{schedule} "
                    f"seconds={time.perf_counter() - begin:.2f}",
                    flush=True,
                )
    document["complete"] = True
    write_results(args.output, document)
    print(f"Completed {len(rows)} held-out arms", flush=True)


if __name__ == "__main__":
    main()
