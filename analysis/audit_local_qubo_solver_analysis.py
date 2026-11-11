#!/usr/bin/env python3
"""Independently audit the processed Local QUBO solver benchmark."""

from __future__ import annotations

import argparse
import csv
import json
import math
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from statistics import median


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ATTEMPTS = REPO_ROOT / "results" / "raw" / "local_qubo_solver_benchmark" / "attempts.csv"
DEFAULT_PROCESSED = REPO_ROOT / "results" / "processed" / "local_qubo_solver_benchmark"
NUMERIC_FIELDS = [
    "feasible_attempt_rate",
    "feasible_read_rate",
    "exact_attempt_rate",
    "exact_instance_rate",
    "attempt_median_relative_energy_gap_pct",
    "attempt_p95_relative_energy_gap_pct",
    "best_instance_median_relative_energy_gap_pct",
    "best_instance_p95_relative_energy_gap_pct",
    "best_instance_max_relative_energy_gap_pct",
    "attempt_median_decoded_gap_pct",
    "attempt_p95_decoded_gap_pct",
    "best_instance_median_decoded_gap_pct",
    "best_instance_p95_decoded_gap_pct",
    "median_sampling_ms",
    "p95_sampling_ms",
    "median_exact_solver_ms",
    "p95_exact_solver_ms",
]
INTEGER_FIELDS = [
    "instance_count",
    "attempt_count",
    "total_reads",
    "exact_attempt_count",
    "exact_instance_count",
]


def main() -> int:
    args = parse_args()
    raw = load_raw(args.attempts)
    size_summary = load_summary(args.processed / "variable_count_summary.csv", int)
    profile_summary = load_summary(args.processed / "profile_summary.csv", str)
    checks: list[dict[str, object]] = []

    audit_group(raw, "variable_count", size_summary, checks)
    audit_group(raw, "profile", profile_summary, checks)
    audit_figures(args.processed, checks)
    if not all(bool(check["passed"]) for check in checks):
        failures = [str(check["name"]) for check in checks if not check["passed"]]
        raise ValueError(f"Independent audit failed: {failures}")

    report = {
        "status": "passed",
        "attempt_count": len(raw),
        "instance_count": len({row["instance_id"] for row in raw}),
        "checks": checks,
    }
    output = args.output or args.processed / "independent_audit.json"
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Independent audit passed: {len(checks)} checks")
    print(f"Output: {output}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempts", type=Path, default=DEFAULT_ATTEMPTS)
    parser.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED)
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def load_raw(path: Path) -> list[dict[str, object]]:
    rows = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            rows.append(
                {
                    "instance_id": row["instance_id"],
                    "profile": row["profile"],
                    "variable_count": int(row["variable_count"]),
                    "returned_reads": int(row["returned_reads"]),
                    "feasible_reads": int(row["feasible_reads"]),
                    "has_feasible_sample": row["has_feasible_sample"] == "True",
                    "exact_recovered": row["exact_recovered"] == "True",
                    "energy_gap_pct": 100.0 * float(row["relative_energy_gap"]),
                    "decoded_gap_pct": float(row["decoded_objective_gap_pct"]),
                    "sampling_ms": float(row["sampling_ms"]),
                    "exact_ms": float(row["exact_solver_time_ms"]),
                }
            )
    return rows


def load_summary(path: Path, group_cast: object) -> dict[object, dict[str, object]]:
    output = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for raw in csv.DictReader(handle):
            group = group_cast(raw["group"])
            row: dict[str, object] = {"group": group}
            for field in INTEGER_FIELDS:
                row[field] = int(raw[field])
            for field in NUMERIC_FIELDS:
                row[field] = float(raw[field])
            output[group] = row
    return output


def audit_group(
    raw: list[dict[str, object]],
    field: str,
    reported: dict[object, dict[str, object]],
    checks: list[dict[str, object]],
) -> None:
    grouped: dict[object, list[dict[str, object]]] = defaultdict(list)
    for row in raw:
        grouped[row[field]].append(row)
    check(set(grouped) == set(reported), f"{field}: group coverage", checks)

    for group, rows in grouped.items():
        instances: dict[str, list[dict[str, object]]] = defaultdict(list)
        for row in rows:
            instances[str(row["instance_id"])].append(row)
        energy = [float(row["energy_gap_pct"]) for row in rows]
        decoded = [float(row["decoded_gap_pct"]) for row in rows]
        best_energy = [min(float(row["energy_gap_pct"]) for row in values) for values in instances.values()]
        best_decoded = [min(float(row["decoded_gap_pct"]) for row in values) for values in instances.values()]
        feasible_reads = sum(int(row["feasible_reads"]) for row in rows)
        total_reads = sum(int(row["returned_reads"]) for row in rows)
        exact_attempts = sum(bool(row["exact_recovered"]) for row in rows)
        exact_instances = sum(any(bool(row["exact_recovered"]) for row in values) for values in instances.values())
        expected = {
            "instance_count": len(instances),
            "attempt_count": len(rows),
            "total_reads": total_reads,
            "feasible_attempt_rate": sum(bool(row["has_feasible_sample"]) for row in rows) / len(rows),
            "feasible_read_rate": feasible_reads / total_reads,
            "exact_attempt_count": exact_attempts,
            "exact_attempt_rate": exact_attempts / len(rows),
            "exact_instance_count": exact_instances,
            "exact_instance_rate": exact_instances / len(instances),
            "attempt_median_relative_energy_gap_pct": median(energy),
            "attempt_p95_relative_energy_gap_pct": percentile(energy, 0.95),
            "best_instance_median_relative_energy_gap_pct": median(best_energy),
            "best_instance_p95_relative_energy_gap_pct": percentile(best_energy, 0.95),
            "best_instance_max_relative_energy_gap_pct": max(best_energy),
            "attempt_median_decoded_gap_pct": median(decoded),
            "attempt_p95_decoded_gap_pct": percentile(decoded, 0.95),
            "best_instance_median_decoded_gap_pct": median(best_decoded),
            "best_instance_p95_decoded_gap_pct": percentile(best_decoded, 0.95),
            "median_sampling_ms": median(float(row["sampling_ms"]) for row in rows),
            "p95_sampling_ms": percentile([float(row["sampling_ms"]) for row in rows], 0.95),
            "median_exact_solver_ms": median(float(row["exact_ms"]) for row in rows),
            "p95_exact_solver_ms": percentile([float(row["exact_ms"]) for row in rows], 0.95),
        }
        for name, value in expected.items():
            actual = reported[group][name]
            passed = actual == value if isinstance(value, int) else math.isclose(float(actual), float(value), rel_tol=0, abs_tol=1e-7)
            check(passed, f"{field}={group}: {name}", checks)


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower, upper = math.floor(position), math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def audit_figures(processed: Path, checks: list[dict[str, object]]) -> None:
    for language in ("es", "en"):
        for name in ("solver_exact_recovery_by_size.svg", "solver_runtime_scaling.svg"):
            path = processed / "figures" / language / name
            passed = False
            if path.exists():
                root = ET.parse(path).getroot()
                passed = root.tag.endswith("svg") and path.stat().st_size > 1000
            check(passed, f"valid SVG: {language}/{name}", checks)


def check(passed: bool, name: str, checks: list[dict[str, object]]) -> None:
    checks.append({"name": name, "passed": passed})


if __name__ == "__main__":
    raise SystemExit(main())
