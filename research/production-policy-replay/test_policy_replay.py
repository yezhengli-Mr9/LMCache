# SPDX-License-Identifier: Apache-2.0
"""Contract checks for the standalone research harness, not product tests."""

# Standard
import io
import struct

# Third Party
import pytest

# Local
from policy_replay import Replay, Request, make_key, read_lcp


@pytest.mark.parametrize("policy", ["lru", "arc"])
@pytest.mark.parametrize("lifecycle", ["reserve_create", "create_only"])
def test_cold_hot_and_partial_tail(policy: str, lifecycle: str) -> None:
    replay = Replay(policy, 4, "demand", lifecycle)
    request = Request(tuple(map(make_key, (1, 2))), 39, 0)
    assert replay.consume(request)["hit_chunks"] == 0
    result = replay.consume(request)
    assert result["hit_chunks"] == 2
    assert result["hit_tokens"] == 32
    assert len(replay.resident) == 2


@pytest.mark.parametrize("policy", ["lru", "arc"])
def test_gap_is_not_a_usable_hit_or_touch(policy: str) -> None:
    replay = Replay(policy, 3, "demand", "reserve_create")
    keys = tuple(map(make_key, (1, 2, 3)))
    replay.consume(Request(keys, 48, 0))
    replay.remove([keys[1]])
    result = replay.consume(Request(keys, 48, 1))
    assert result["hit_chunks"] == 1
    assert result["stranded_chunks"] == 1
    assert result["admitted_chunks"] == 1


@pytest.mark.parametrize("policy", ["lru", "arc"])
def test_pins_and_oversized_admission_preserve_residents(policy: str) -> None:
    replay = Replay(policy, 3, "demand", "reserve_create")
    replay.consume(Request(tuple(map(make_key, (1, 2, 3))), 48, 0))
    result = replay.consume(Request(tuple(map(make_key, (1, 4, 5))), 48, 1))
    assert result["hit_chunks"] == 1
    assert replay.resident == set(map(make_key, (1, 4, 5)))
    result = replay.consume(Request(tuple(map(make_key, (1, 6, 7, 8))), 64, 2))
    assert result["skipped_chunks"] == 3
    assert result["evicted_chunks"] == 0
    assert replay.resident == set(map(make_key, (1, 4, 5)))


@pytest.mark.parametrize("policy", ["lru", "arc"])
def test_zero_capacity_and_no_complete_input_chunk(policy: str) -> None:
    replay = Replay(policy, 0, "request_tick", "reserve_create")
    assert replay.consume(Request((), 7, 0))["input_tokens"] == 7
    result = replay.consume(Request((make_key(1),), 16, 1))
    assert result["hit_chunks"] == 0
    assert result["skipped_chunks"] == 1
    assert not replay.resident


@pytest.mark.parametrize("policy", ["lru", "arc"])
def test_pressure_tick_occurs_after_request(policy: str) -> None:
    replay = Replay(policy, 5, "request_tick", "reserve_create")
    result = replay.consume(Request(tuple(map(make_key, (1, 2, 3, 4, 5))), 80, 0))
    assert result["peak_chunks"] == 5
    assert result["evicted_chunks"] == 1
    assert len(replay.resident) == 4


def lcp_fixture(*, n_blocks: int = 2, truncate: bool = False) -> bytes:
    header = bytearray(8192)
    magic = 0x6C63700000000001
    struct.pack_into("<QQ", header, 0, magic, 1)
    struct.pack_into("<11q", header, 16, 1, 1, 2, 2, 1, 1, 2, 0, 0, 16, 1)
    struct.pack_into("<Q", header, 8184, magic)
    request = struct.pack("<5q3I4i", 0, 0, 0, -1, -1, 0, 0, n_blocks, 21, 99, 0, 0)
    blocks = struct.pack("<QqQq", 101, -1, 102, -1)
    return bytes(header) + request + (blocks[:-1] if truncate else blocks)


def test_lcp_excludes_partial_input_and_output_blocks() -> None:
    records = list(read_lcp(io.BytesIO(lcp_fixture()), limit=1))
    assert len(records) == 1
    assert records[0].block_ids == (101,)
    assert records[0].input_tokens == 21


@pytest.mark.parametrize(
    "data",
    [lcp_fixture(n_blocks=1), lcp_fixture(truncate=True), b"bad"],
)
def test_lcp_rejects_malformed_or_truncated_records(data: bytes) -> None:
    with pytest.raises(ValueError):
        list(read_lcp(io.BytesIO(data), limit=1))
