#!/usr/bin/env python
"""Independently audit QUBO component-ablation pairing, sign tests, and Holm adjustment."""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUNS = REPO_ROOT / "results" / "raw" / "qubo_component_ablation_matrix" / "runs.csv"
DEFAULT_CONTRASTS = (
    REPO_ROOT / "results" / "processed" / "qubo_component_ablation" / "primary_contrasts.csv"
)
DEFAULT_OUTPUT = (
    REPO_ROOT / "results" / "processed" / "qubo_component_ablation" / "independent_audit.json"
)
FULL = "qubo_batch_exact_sequencing"
ABLATIONS = {
    "qubo_batch_exact_v1_arrival",
    "qubo_batch_exact_v1_no_sequencing",
    "qubo_batch_exact_v1_no_critical_pair",
}
METRIC = "objective_average_cost_per_event"
TOLERANCE = 1.0e-8


def main() -> int:
    args = parse_args()
    runs = load_runs(args.runs)
    contrasts = load_contrasts(args.contrasts)
    audit(runs, contrasts)

    report = {
        "schema_version": "qubo-component-ablation-independent-audit-v1",
        "passed": True,
        "raw_run_count": len(runs),
        "primary_contrast_count": len(contrasts),
        "checks": [
            "paired seed membership",
            "wins losses and ties",
            "mean paired difference",
            "exact two-sided sign-test p-values",
            "Holm-adjusted p-values",
            "Holm rejection decisions",
        ],
    }
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Independent audit passed: {args.output}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=DEFAULT_RUNS)
    parser.add_argument("--contrasts", type=Path, default=DEFAULT_CONTRASTS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def load_runs(path: Path) -> dict[tuple[str, str, int, str], float]:
    with path.open(newline="", encoding="utf-8") as handle:
        indexed = {}

        for row in csv.DictReader(handle):
            key = (row["profile"], row["load_level"], int(row["seed"]), row["strategy"])

            if key in indexed:
                raise ValueError(f"Duplicate raw key: {key}")

            indexed[key] = float(row[METRIC])

    return indexed


def load_contrasts(path: Path) -> list[dict[str, Any]]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = []

        for raw in csv.DictReader(handle):
            rows.append(
                {
                    **raw,
                    "pairs": int(raw["pairs"]),
                    "full_wins": int(raw["full_wins"]),
                    "full_losses": int(raw["full_losses"]),
                    "ties": int(raw["ties"]),
                    "mean_full_minus_ablation": float(raw["mean_full_minus_ablation"]),
                    "sign_test_p": float(raw["sign_test_p"]),
                    "holm_adjusted_p": float(raw["holm_adjusted_p"]),
                    "holm_reject_0_05": raw["holm_reject_0_05"].lower() == "true",
                }
            )

    return rows


def audit(
    runs: dict[tuple[str, str, int, str], float],
    contrasts: list[dict[str, Any]],
) -> None:
    if len(runs) != 2400:
        raise ValueError(f"Expected 2400 raw runs, found {len(runs)}")
    if len(contrasts) != 24:
        raise ValueError(f"Expected 24 primary contrasts, found {len(contrasts)}")

    seen = set()
    raw_p_values = []

    for index, row in enumerate(contrasts):
        key = (row["profile"], row["load_level"], row["ablation"])

        if key in seen or row["ablation"] not in ABLATIONS:
            raise ValueError(f"Invalid or duplicate contrast: {key}")

        seen.add(key)
        seeds = sorted(
            seed
            for profile, load, seed, strategy in runs
            if profile == row["profile"] and load == row["load_level"] and strategy == FULL
        )

        if seeds != list(range(31, 61)):
            raise ValueError(f"Unexpected seed membership for {key}: {seeds}")

        differences = []
        wins = losses = ties = 0

        for seed in seeds:
            full = runs[(row["profile"], row["load_level"], seed, FULL)]
            comparator = runs[(row["profile"], row["load_level"], seed, row["ablation"])]
            difference = full - comparator
            differences.append(difference)

            if abs(difference) <= 1.0e-9:
                ties += 1
            elif difference < 0:
                wins += 1
            else:
                losses += 1

        expected_p = exact_sign_test(wins, losses)
        expected_mean = sum(differences) / len(differences)

        assert_equal("pairs", row["pairs"], len(seeds), key)
        assert_equal("wins", row["full_wins"], wins, key)
        assert_equal("losses", row["full_losses"], losses, key)
        assert_equal("ties", row["ties"], ties, key)
        assert_close("mean difference", row["mean_full_minus_ablation"], expected_mean, key)
        assert_close("sign-test p", row["sign_test_p"], expected_p, key)
        raw_p_values.append((index, expected_p))

    expected_adjusted = holm_adjust(raw_p_values, len(contrasts))

    for index, row in enumerate(contrasts):
        key = (row["profile"], row["load_level"], row["ablation"])
        adjusted = expected_adjusted[index]
        assert_close("Holm-adjusted p", row["holm_adjusted_p"], adjusted, key)
        assert_equal("Holm rejection", row["holm_reject_0_05"], adjusted <= 0.05, key)


def exact_sign_test(wins: int, losses: int) -> float:
    trials = wins + losses

    if trials == 0:
        return 1.0

    tail = min(wins, losses)
    probability = sum(math.comb(trials, value) for value in range(tail + 1)) / (2**trials)
    return min(1.0, 2.0 * probability)


def holm_adjust(indexed_p_values: list[tuple[int, float]], family_size: int) -> list[float]:
    adjusted = [1.0] * family_size
    running_max = 0.0

    for rank, (original_index, p_value) in enumerate(
        sorted(indexed_p_values, key=lambda item: item[1])
    ):
        scaled = min(1.0, p_value * (family_size - rank))
        running_max = max(running_max, scaled)
        adjusted[original_index] = running_max

    return adjusted


def assert_equal(label: str, actual: Any, expected: Any, key: tuple[str, str, str]) -> None:
    if actual != expected:
        raise ValueError(f"{label} mismatch for {key}: {actual} != {expected}")


def assert_close(label: str, actual: float, expected: float, key: tuple[str, str, str]) -> None:
    if not math.isclose(actual, expected, rel_tol=0.0, abs_tol=TOLERANCE):
        raise ValueError(f"{label} mismatch for {key}: {actual} != {expected}")


if __name__ == "__main__":
    raise SystemExit(main())
