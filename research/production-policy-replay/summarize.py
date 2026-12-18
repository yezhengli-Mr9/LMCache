# SPDX-License-Identifier: Apache-2.0
"""Generate transparent tables from every prespecified replay arm."""

# Standard
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
import statistics


def main() -> None:
    """Print descriptive public-window and paired synthetic-seed comparisons."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    document = json.loads(args.results.read_text(encoding="utf-8"))
    if not document["complete"] or len(document["rows"]) != 552:
        raise ValueError("The prespecified 552-arm experiment is incomplete")
    paired = defaultdict(dict)
    for row in document["rows"]:
        identity = (
            row["dataset"],
            row["capacity_chunks"],
            row["schedule"],
            row["lifecycle"],
            row["replicate"],
        )
        if row["policy"] in paired[identity]:
            raise ValueError("Duplicate policy arm")
        paired[identity][row["policy"]] = row
        if row["peak_chunks"] > row["capacity_chunks"]:
            raise ValueError("Over-capacity result")
        if row["hit_tokens"] != row["hit_chunks"] * 16:
            raise ValueError("Inconsistent hit counts")
    grouped = defaultdict(list)
    for (dataset, capacity, schedule, lifecycle, replicate), policies in paired.items():
        if set(policies) != {"lru", "arc"}:
            raise ValueError("Missing paired policy arm")
        grouped[dataset, capacity, schedule, lifecycle].append(
            (replicate, policies["lru"], policies["arc"])
        )
    print(
        "| Dataset | Capacity (chunks) | Schedule | LRU token hit % | "
        "ARC token hit % | ARC-LRU (pp) | Seed-bootstrap 95% interval (pp) |"
    )
    print("|---|---:|---|---:|---:|---:|---|")
    for (dataset, capacity, schedule, lifecycle), pairs in sorted(grouped.items()):
        if lifecycle != "reserve_create":
            continue
        pairs.sort()
        expected_replicates = 4 if dataset in ("freeinference", "chutes") else 5
        if [item[0] for item in pairs] != list(range(expected_replicates)):
            raise ValueError("Replicate set is not the prespecified set")
        lru = [pair[1]["input_token_hit_rate"] * 100 for pair in pairs]
        arc = [pair[2]["input_token_hit_rate"] * 100 for pair in pairs]
        delta = [a - b for a, b in zip(arc, lru, strict=True)]
        interval = "not IID; descriptive windows"
        if dataset not in ("freeinference", "chutes"):
            rng = random.Random(20261217)
            samples = sorted(
                statistics.mean(rng.choices(delta, k=len(delta))) for _ in range(10000)
            )
            interval = f"[{samples[249]:.3f}, {samples[9749]:.3f}]"
        print(
            f"| {dataset} | {capacity:,} | {schedule} | "
            f"{statistics.mean(lru):.3f} | {statistics.mean(arc):.3f} | "
            f"{statistics.mean(delta):+.3f} | {interval} |"
        )
    differences = []
    for (dataset, capacity, schedule, lifecycle, replicate), policies in paired.items():
        if lifecycle != "reserve_create":
            continue
        other = paired[dataset, capacity, schedule, "create_only", replicate]
        for policy, row in policies.items():
            differences.append(abs(row["hit_chunks"] - other[policy]["hit_chunks"]))
    print(
        "\nLargest absolute reserve/create-vs-create-only hit-chunk difference: "
        f"{max(differences)}."
    )
    print("\nPolicy callback nanoseconds per measured request (descriptive medians):")
    print("| Dataset | LRU ns/request | ARC ns/request |")
    print("|---|---:|---:|")
    for dataset in sorted({row["dataset"] for row in document["rows"]}):
        medians = {}
        for policy in ("lru", "arc"):
            values = [
                row["callback_ns"] / row["requests"]
                for row in document["rows"]
                if row["dataset"] == dataset
                and row["policy"] == policy
                and row["lifecycle"] == "reserve_create"
            ]
            medians[policy] = statistics.median(values)
        print(f"| {dataset} | {medians['lru']:.0f} | {medians['arc']:.0f} |")


if __name__ == "__main__":
    main()
