# SPDX-License-Identifier: Apache-2.0
"""Contract checks for causal serial eviction-clock replay."""

# Standard
import random

# Third Party
import pytest

# Local
from clock_replay import ClockReplay
from policy_replay import Replay, Request, make_key


def request(ids: tuple[int, ...], timestamp: int) -> Request:
    return Request(tuple(map(make_key, ids)), len(ids) * 16, timestamp)


@pytest.mark.parametrize("policy", ["lru", "arc"])
def test_tick_at_boundary_precedes_retrieval(policy: str) -> None:
    replay = ClockReplay(policy, 5)
    keys = (1, 2, 3, 4, 5)
    first = replay.consume(request(keys, 100))
    assert first["scheduled_ticks"] == 0
    before = replay.consume(request(keys, 999_999 + 100))
    assert before["hit_chunks"] == 5
    assert before["effective_ticks"] == 0
    boundary = replay.consume(request(keys, 1_000_000 + 100))
    assert boundary["scheduled_ticks"] == 1
    assert boundary["effective_ticks"] == 1
    assert boundary["evicted_chunks"] == 1
    assert boundary["hit_chunks"] < 5


@pytest.mark.parametrize("policy", ["lru", "arc"])
def test_long_idle_counts_skipped_ticks_without_extra_evictions(policy: str) -> None:
    replay = ClockReplay(policy, 5)
    replay.consume(request((1, 2, 3, 4, 5), 0))
    result = replay.consume(request((), 1_000_000_000_000))
    assert result["scheduled_ticks"] == 1_000_000
    assert result["effective_ticks"] == 2
    assert result["evicted_chunks"] == 2
    assert len(replay.resident) == 3


def test_reversed_timestamp_fails_before_cache_mutation() -> None:
    replay = ClockReplay("lru", 4)
    replay.consume(request((1, 2), 1_000_000))
    with pytest.raises(ValueError, match="completion"):
        replay.consume(request((3, 4), 999_999))
    assert replay.resident == set(map(make_key, (1, 2)))


@pytest.mark.parametrize("policy", ["lru", "arc"])
def test_clock_matches_independent_literal_tick_reference(policy: str) -> None:
    for seed in range(5):
        rng = random.Random(seed)
        clock = ClockReplay(policy, 7)
        literal = Replay(policy, 7, "demand", "reserve_create")
        timestamp = 100
        next_tick = timestamp + 1_000_000
        for index in range(100):
            timestamp += rng.randrange(0, 5_000_001) if index else 0
            ids = tuple(rng.sample(range(20), rng.randrange(0, 10)))
            event = request(ids, timestamp)
            ticks = effective = evicted = 0
            while next_tick <= timestamp:
                ticks += 1
                if len(literal.resident) / 7 >= 0.8:
                    effective += 1
                    actions = literal.policy.get_eviction_actions(0.2)
                    victims = [key for action in actions for key in action.keys]
                    literal.remove(victims)
                    evicted += len(victims)
                next_tick += 1_000_000
            expected = literal.consume(event)
            actual = clock.consume(event)
            assert actual["scheduled_ticks"] == ticks
            assert actual["effective_ticks"] == effective
            assert actual["evicted_chunks"] == expected["evicted_chunks"] + evicted
            for metric in (
                "hit_chunks",
                "hit_tokens",
                "stranded_chunks",
                "admitted_chunks",
                "skipped_chunks",
                "peak_chunks",
            ):
                assert actual[metric] == expected[metric]
            assert clock.resident == literal.resident


@pytest.mark.parametrize("policy", ["lru", "arc"])
@pytest.mark.parametrize("schedule", ["demand", "request_tick"])
def test_nonclock_controls_are_timestamp_scale_invariant(
    policy: str, schedule: str
) -> None:
    def run(multiplier: int) -> list[int]:
        replay = Replay(policy, 3, schedule, "reserve_create")
        return [
            replay.consume(request(ids, index * multiplier))["hit_chunks"]
            for index, ids in enumerate([(1, 2, 3), (1, 4, 5), (1, 2, 3)] * 4)
        ]

    assert run(1) == run(1_000_000_000)
