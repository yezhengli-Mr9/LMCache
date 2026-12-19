# SPDX-License-Identifier: Apache-2.0
"""Validate every held-out arm and report descriptive timing sensitivity."""

# Standard
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import statistics


def main() -> None:
    """Require a complete, provenance-consistent experiment before reporting."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    root = args.results.parent
    document = json.loads(args.results.read_text(encoding="utf-8"))
    if not document["complete"] or len(document["rows"]) != 144:
        raise ValueError("The 144-arm held-out matrix is incomplete")
    for name, expected in document["evidence_sha256"].items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Executed evidence bytes have changed: {name}")
    original = json.loads((root / "results.json").read_text(encoding="utf-8"))
    if (
        document["source_revision"] != original["source_revision"]
        or document["trace_sha256"] != original["trace_sha256"]
        or document["dataset_revision"] != original["dataset_revision"]
        or document["evidence_sha256"]["policy_replay.py"] != original["harness_sha256"]
    ):
        raise ValueError("Source/data/base-harness provenance differs from prior cycle")
    arms = {}
    inputs = {}
    for row in document["rows"]:
        identity = tuple(
            row[name]
            for name in (
                "dataset",
                "replicate",
                "capacity_chunks",
                "policy",
                "schedule",
            )
        )
        if identity in arms:
            raise ValueError("Duplicate held-out arm")
        arms[identity] = row
        window = (row["dataset"], row["replicate"])
        counts = (row["requests"], row["input_tokens"], row["full_chunks"])
        if window in inputs and inputs[window] != counts:
            raise ValueError("Policies/configurations consumed different input")
        inputs[window] = counts
        if not (
            row["replicate"] in range(4, 8)
            and row["first_request"] == row["replicate"] * 1024
            and row["requests"] == 768
            and row["warmup_requests"] == 256
            and 0 <= row["final_chunks"] <= row["peak_chunks"] <= row["capacity_chunks"]
            and row["hit_tokens"] == 16 * row["hit_chunks"]
            and 0 <= row["hit_chunks"] + row["stranded_chunks"] <= row["full_chunks"]
            and 0 <= row["effective_ticks"] <= row["scheduled_ticks"]
            and row["first_complete_us"]
            <= row["first_measured_complete_us"]
            <= row["last_complete_us"]
        ):
            raise ValueError("Held-out selection or metric invariant failed")
        if row["schedule"] != "clock" and (
            row["scheduled_ticks"] or row["effective_ticks"]
        ):
            raise ValueError("Non-clock arm has clock ticks")
    expected = {
        (dataset, window, capacity, policy, schedule)
        for dataset in ("freeinference", "chutes")
        for window in range(4, 8)
        for capacity in (4096, 16384, 65536)
        for policy in ("lru", "arc")
        for schedule in ("demand", "request_tick", "clock")
    }
    if set(arms) != expected:
        raise ValueError("The arm set is not the fixed protocol matrix")
    grouped = defaultdict(list)
    for (dataset, window, capacity, policy, schedule), row in arms.items():
        grouped[dataset, capacity, policy, schedule].append(
            (window, row["input_token_hit_rate"] * 100)
        )
    means = {}
    for identity, values in grouped.items():
        means[identity] = statistics.mean(value for _, value in sorted(values))
    print("# Held-out clock-sensitivity results\n")
    print(
        "All 144 arms verified. Mean per-window input-token hit rates; adjacent "
        "windows are descriptive, not IID replicates. No inference occurs.\n"
    )
    print(
        "| Trace | Capacity (chunks) | Schedule | LRU hit % | ARC hit % | "
        "ARC-LRU (pp) |"
    )
    print("|---|---:|---|---:|---:|---:|")
    for dataset in ("freeinference", "chutes"):
        for capacity in (4096, 16384, 65536):
            for schedule in ("demand", "request_tick", "clock"):
                lru = means[dataset, capacity, "lru", schedule]
                arc = means[dataset, capacity, "arc", schedule]
                print(
                    f"| {dataset} | {capacity:,} | {schedule} | "
                    f"{lru:.3f} | {arc:.3f} | {arc - lru:+.3f} |"
                )
    print("\n## Paired schedule differences\n")
    print("| Trace | Capacity | Policy | Clock-demand (pp) | Clock-request tick (pp) |")
    print("|---|---:|---|---:|---:|")
    for dataset in ("freeinference", "chutes"):
        for capacity in (4096, 16384, 65536):
            for policy in ("lru", "arc"):
                clock = means[dataset, capacity, policy, "clock"]
                demand = means[dataset, capacity, policy, "demand"]
                request_tick = means[dataset, capacity, policy, "request_tick"]
                print(
                    f"| {dataset} | {capacity:,} | {policy} | "
                    f"{clock - demand:+.3f} | {clock - request_tick:+.3f} |"
                )
    print("\n## Clock activity and sample coverage\n")
    print(
        "| Trace | Capacity | Policy | Scheduled ticks | Effective ticks | "
        "Confirmed evictions |"
    )
    print("|---|---:|---|---:|---:|---:|")
    for dataset in ("freeinference", "chutes"):
        for capacity in (4096, 16384, 65536):
            for policy in ("lru", "arc"):
                rows = [
                    arms[dataset, window, capacity, policy, "clock"]
                    for window in range(4, 8)
                ]
                ticks = sum(row["scheduled_ticks"] for row in rows)
                effective = sum(row["effective_ticks"] for row in rows)
                evictions = sum(row["evicted_chunks"] for row in rows)
                print(
                    f"| {dataset} | {capacity:,} | {policy} | "
                    f"{ticks:,} | {effective:,} | {evictions:,} |"
                )
    print(
        f"\nDistinct measured requests: {sum(item[0] for item in inputs.values()):,}."
    )
    print(
        "Distinct complete input-chunk accesses before configuration replays: "
        f"{sum(item[2] for item in inputs.values()):,}."
    )
    print(
        "\nCompletion-order serial events do not reconstruct real concurrent "
        "pinning, asynchronous thread phase, I/O or inference. The clock is a "
        "causal frequency ablation, not a production-equivalence claim."
    )


if __name__ == "__main__":
    main()
