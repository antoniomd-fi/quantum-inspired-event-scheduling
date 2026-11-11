#!/usr/bin/env python
"""Independently audit the complete local QUBO solver benchmark."""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from typing import Any


EXPECTED_SEEDS = {7101, 7102, 7103, 7104, 7105}
EXPECTED_PROFILES = {
    "burst_critical",
    "flooding_critical",
    "heterogeneous_pressure",
    "fairness_starvation",
}
EXPECTED_VARIABLE_COUNTS = {6, 9, 12, 15, 18}
EXPECTED_ATTEMPTS = 600
ABS_TOLERANCE = 1.0e-7


def main() -> int:
    args = parse_args()
    attempts = load_csv(args.attempts)
    summaries = load_csv(args.summary)
    instance_summaries = load_csv(args.instance_summary)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    audit_attempts(attempts, manifest)
    audit_summaries(attempts, summaries)
    audit_instance_summaries(attempts, instance_summaries)

    report = {
        "schema_version": "local-qubo-solver-independent-audit-v1",
        "passed": True,
        "attempt_count": len(attempts),
        "summary_count": len(summaries),
        "instance_summary_count": len(instance_summaries),
        "instance_count": len({row["instance_id"] for row in attempts}),
        "checks": [
            "attempt and instance cardinality",
            "frozen solver seeds and parameters",
            "profile and variable-count coverage",
            "unique attempt keys",
            "feasibility and energy-gap consistency",
            "independent grouped rates medians and 95th percentiles",
            "instance-level recovery and best gaps",
            "manifest parameter agreement",
        ],
    }
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Independent solver benchmark audit passed: {args.output}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempts", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--instance-summary", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def audit_attempts(rows: list[dict[str, str]], manifest: dict[str, Any]) -> None:
    if len(rows) != EXPECTED_ATTEMPTS:
        raise ValueError(f"Expected {EXPECTED_ATTEMPTS} attempts, found {len(rows)}")
    keys = [row["attempt_key"] for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate solver attempt keys")
    instance_ids = {row["instance_id"] for row in rows}
    if len(instance_ids) != 120:
        raise ValueError(f"Expected 120 instances, found {len(instance_ids)}")

    if {int(row["solver_seed"]) for row in rows} != EXPECTED_SEEDS:
        raise ValueError("Unexpected solver seeds")
    if {row["profile"] for row in rows} != EXPECTED_PROFILES:
        raise ValueError("Unexpected profile coverage")
    if {int(row["variable_count"]) for row in rows} != EXPECTED_VARIABLE_COUNTS:
        raise ValueError("Unexpected variable-count coverage")

    by_instance: dict[str, set[int]] = defaultdict(set)
    for row in rows:
        by_instance[row["instance_id"]].add(int(row["solver_seed"]))
        if int(row["num_reads"]) != 50 or int(row["returned_reads"]) != 50:
            raise ValueError(f"Unexpected reads for {row['attempt_key']}")
        if int(row["num_sweeps"]) != 1000:
            raise ValueError(f"Unexpected sweeps for {row['attempt_key']}")
        feasible_reads = int(row["feasible_reads"])
        feasible_rate = float(row["feasible_read_rate"])
        assert_close("feasible-read rate", feasible_rate, feasible_reads / 50, row["attempt_key"])
        has_feasible = parse_bool(row["has_feasible_sample"])
        if has_feasible != (feasible_reads > 0):
            raise ValueError(f"Feasibility mismatch for {row['attempt_key']}")
        if has_feasible:
            gap = float(row["absolute_energy_gap"])
            if gap < -1.0e-6:
                raise ValueError(f"Negative exact energy gap for {row['attempt_key']}: {gap}")
            recovered = parse_bool(row["exact_recovered"])
            if recovered != math.isclose(gap, 0.0, rel_tol=0.0, abs_tol=1.0e-6):
                raise ValueError(f"Exact-recovery mismatch for {row['attempt_key']}")
        elif row["absolute_energy_gap"] != "" or row["best_feasible_energy"] != "":
            raise ValueError(f"Infeasible attempt contains feasible metrics: {row['attempt_key']}")

    for instance_id, seeds in by_instance.items():
        if seeds != EXPECTED_SEEDS:
            raise ValueError(f"Incomplete seed coverage for {instance_id}: {sorted(seeds)}")

    if manifest["instance_count"] != 120 or manifest["attempt_count"] != EXPECTED_ATTEMPTS:
        raise ValueError("Manifest cardinality mismatch")
    if set(manifest["solver_seeds"]) != EXPECTED_SEEDS:
        raise ValueError("Manifest seed mismatch")
    if manifest["num_reads"] != 50 or manifest["num_sweeps"] != 1000:
        raise ValueError("Manifest solver-parameter mismatch")


def audit_summaries(attempts: list[dict[str, str]], summaries: list[dict[str, str]]) -> None:
    if len(summaries) != 9:
        raise ValueError(f"Expected nine grouped summaries, found {len(summaries)}")
    groups: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in attempts:
        groups[("variable_count", row["variable_count"])].append(row)
        groups[("profile", row["profile"])].append(row)
    summary_by_key = {(row["group_type"], row["group_value"]): row for row in summaries}
    if set(summary_by_key) != set(groups):
        raise ValueError("Summary groups do not match attempt groups")

    for key, rows in groups.items():
        summary = summary_by_key[key]
        absolute_gaps = numeric_values(rows, "absolute_energy_gap")
        relative_gaps = numeric_values(rows, "relative_energy_gap")
        decoded_gaps = numeric_values(rows, "decoded_objective_gap_pct")
        sampling_times = numeric_values(rows, "sampling_ms")
        exact_times = numeric_values(rows, "exact_solver_time_ms")
        expected = {
            "attempts": len(rows),
            "feasible_attempt_rate": mean(parse_bool(row["has_feasible_sample"]) for row in rows),
            "mean_feasible_read_rate": mean(float(row["feasible_read_rate"]) for row in rows),
            "exact_recovery_rate": mean(parse_bool(row["exact_recovered"]) for row in rows),
            "median_absolute_energy_gap": median(absolute_gaps),
            "p95_absolute_energy_gap": percentile(absolute_gaps, 0.95),
            "median_relative_energy_gap": median(relative_gaps),
            "p95_relative_energy_gap": percentile(relative_gaps, 0.95),
            "median_decoded_gap_pct": median(decoded_gaps),
            "p95_decoded_gap_pct": percentile(decoded_gaps, 0.95),
            "median_sampling_ms": median(sampling_times),
            "p95_sampling_ms": percentile(sampling_times, 0.95),
            "median_exact_solver_ms": median(exact_times),
            "p95_exact_solver_ms": percentile(exact_times, 0.95),
        }
        for field, value in expected.items():
            if field == "attempts":
                if int(summary[field]) != value:
                    raise ValueError(f"{field} mismatch for {key}")
            else:
                assert_close(field, float(summary[field]), float(value), key)


def audit_instance_summaries(
    attempts: list[dict[str, str]], summaries: list[dict[str, str]]
) -> None:
    if len(summaries) != 120:
        raise ValueError(f"Expected 120 instance summaries, found {len(summaries)}")
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in attempts:
        grouped[row["instance_id"]].append(row)
    summary_by_id = {row["instance_id"]: row for row in summaries}
    if set(summary_by_id) != set(grouped):
        raise ValueError("Instance-summary ids do not match attempt ids")

    for instance_id, rows in grouped.items():
        summary = summary_by_id[instance_id]
        feasible = [row for row in rows if row["absolute_energy_gap"] != ""]
        best = min(feasible, key=lambda row: (float(row["absolute_energy_gap"]), int(row["solver_seed"])))
        if int(summary["solver_attempts"]) != 5 or int(summary["total_reads"]) != 250:
            raise ValueError(f"Unexpected instance effort for {instance_id}")
        if parse_bool(summary["exact_recovered_any"]) != any(
            parse_bool(row["exact_recovered"]) for row in rows
        ):
            raise ValueError(f"Instance exact-recovery mismatch for {instance_id}")
        if int(summary["exact_recovery_attempts"]) != sum(
            parse_bool(row["exact_recovered"]) for row in rows
        ):
            raise ValueError(f"Instance recovery-count mismatch for {instance_id}")
        assert_close(
            "best instance absolute gap",
            float(summary["best_absolute_energy_gap"]),
            float(best["absolute_energy_gap"]),
            instance_id,
        )
        if int(summary["best_solver_seed"]) != int(best["solver_seed"]):
            raise ValueError(f"Best solver seed mismatch for {instance_id}")


def numeric_values(rows: list[dict[str, str]], field: str) -> list[float]:
    values = [float(row[field]) for row in rows if row[field] != ""]
    if not values:
        raise ValueError(f"No values available for {field}")
    return values


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + fraction * (ordered[upper] - ordered[lower])


def parse_bool(value: str) -> bool:
    return value.lower() == "true"


def assert_close(label: str, actual: float, expected: float, key: Any) -> None:
    if not math.isclose(actual, expected, rel_tol=0.0, abs_tol=ABS_TOLERANCE):
        raise ValueError(f"{label} mismatch for {key}: {actual} != {expected}")


if __name__ == "__main__":
    raise SystemExit(main())
