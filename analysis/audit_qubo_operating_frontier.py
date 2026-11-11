#!/usr/bin/env python
"""Independently audit the QUBO operating-frontier analysis outputs."""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUNS = REPO_ROOT / "results" / "raw" / "qubo_operating_frontier_matrix" / "runs.csv"
DEFAULT_SUMMARY = REPO_ROOT / "results" / "processed" / "qubo_operating_frontier" / "design_summary.csv"
DEFAULT_SELECTIONS = REPO_ROOT / "results" / "processed" / "qubo_operating_frontier" / "classical_strategy_selection.csv"
DEFAULT_OUTPUT = REPO_ROOT / "results" / "processed" / "qubo_operating_frontier" / "independent_audit.json"
QUBO = "qubo_batch_exact_sequencing"
CLASSICAL = {
    "priority_aware",
    "deadline_aware_dispatch",
    "duration_aware_dispatch",
    "shortest_queue",
    "min_cost_greedy",
}
METRIC = "objective_average_cost_per_event"
TOLERANCE = 1.0e-7


def main() -> int:
    args = parse_args()
    runs = load_runs(args.runs)
    summaries = load_csv(args.summary)
    selections = load_csv(args.selections)
    audit(runs, summaries, selections)
    report = {
        "schema_version": "qubo-operating-frontier-independent-audit-v1",
        "passed": True,
        "raw_run_count": len(runs),
        "design_summary_count": len(summaries),
        "selection_row_count": len(selections),
        "checks": [
            "raw matrix cardinality and uniqueness",
            "retrospective best-classical selection",
            "wins losses ties and five-percent counts",
            "mean objective gap",
            "mean critical deadline delta",
            "mean p99 improvement",
            "classical strategy selection counts",
        ],
    }
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Independent audit passed: {args.output}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=DEFAULT_RUNS)
    parser.add_argument("--summary", type=Path, default=DEFAULT_SUMMARY)
    parser.add_argument("--selections", type=Path, default=DEFAULT_SELECTIONS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def load_runs(path: Path) -> dict[tuple[str, int, str], dict[str, Any]]:
    indexed = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for raw in csv.DictReader(handle):
            key = (raw["design_id"], int(raw["seed"]), raw["strategy"])
            if key in indexed:
                raise ValueError(f"Duplicate raw key: {key}")
            indexed[key] = {
                "objective": float(raw[METRIC]),
                "critical": float(raw["critical_deadline_hit_rate"]),
                "p99": float(raw["p99_latency_ms"]),
            }
    return indexed


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def audit(
    runs: dict[tuple[str, int, str], dict[str, Any]],
    summaries: list[dict[str, str]],
    selections: list[dict[str, str]],
) -> None:
    if len(runs) != 2160:
        raise ValueError(f"Expected 2160 raw runs, found {len(runs)}")
    if len(summaries) != 12:
        raise ValueError(f"Expected 12 summaries, found {len(summaries)}")
    if len(selections) != 60:
        raise ValueError(f"Expected 60 selection rows, found {len(selections)}")

    summary_by_design = {row["design_id"]: row for row in summaries}
    if len(summary_by_design) != 12:
        raise ValueError("Duplicate design summaries")
    selection_counts: Counter[tuple[str, str]] = Counter()

    for design_id, row in summary_by_design.items():
        wins = losses = ties = within_five = 0
        gaps = []
        critical_deltas = []
        p99_improvements = []
        for seed in range(31, 61):
            qubo = runs[(design_id, seed, QUBO)]
            candidates = [(strategy, runs[(design_id, seed, strategy)]) for strategy in CLASSICAL]
            strategy, best = min(candidates, key=lambda item: (item[1]["objective"], item[0]))
            selection_counts[(design_id, strategy)] += 1
            difference = qubo["objective"] - best["objective"]
            gap = difference / max(abs(best["objective"]), 1.0e-12) * 100.0
            gaps.append(gap)
            critical_deltas.append(qubo["critical"] - best["critical"])
            p99_improvements.append(
                (best["p99"] - qubo["p99"]) / max(abs(best["p99"]), 1.0e-12) * 100.0
            )
            if abs(difference) <= 1.0e-9:
                ties += 1
            elif difference < 0:
                wins += 1
            else:
                losses += 1
            within_five += gap <= 5.0 + 1.0e-9

        assert_equal("pairs", int(row["pairs"]), 30, design_id)
        assert_equal("wins", int(row["qubo_wins"]), wins, design_id)
        assert_equal("losses", int(row["qubo_losses"]), losses, design_id)
        assert_equal("ties", int(row["ties"]), ties, design_id)
        assert_equal("within five percent", int(row["within_5pct"]), within_five, design_id)
        assert_close("mean gap", float(row["mean_gap_vs_best_classical_pct"]), mean(gaps), design_id)
        assert_close(
            "mean critical delta", float(row["mean_critical_deadline_delta"]), mean(critical_deltas), design_id
        )
        assert_close(
            "mean p99 improvement", float(row["mean_p99_improvement_pct"]), mean(p99_improvements), design_id
        )

    for row in selections:
        key = (row["design_id"], row["classical_strategy"])
        assert_equal("classical selection count", int(row["selection_count"]), selection_counts[key], key)


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def assert_equal(label: str, actual: Any, expected: Any, key: Any) -> None:
    if actual != expected:
        raise ValueError(f"{label} mismatch for {key}: {actual} != {expected}")


def assert_close(label: str, actual: float, expected: float, key: Any) -> None:
    if not math.isclose(actual, expected, rel_tol=0.0, abs_tol=TOLERANCE):
        raise ValueError(f"{label} mismatch for {key}: {actual} != {expected}")


if __name__ == "__main__":
    raise SystemExit(main())
