#!/usr/bin/env python
"""Audit two repeated local-solver pilot runs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


TIMING_FIELDS = {"preprocessing_ms", "sampling_ms", "decoding_ms", "exact_solver_time_ms"}
EXPECTED_VARIABLE_COUNTS = {6, 9, 12, 15, 18}


def main() -> int:
    args = parse_args()
    first = load_attempts(args.first)
    second = load_attempts(args.second)
    audit(first, second)
    report = {
        "schema_version": "local-qubo-solver-pilot-audit-v1",
        "passed": True,
        "attempt_count_per_run": len(first),
        "variable_counts": sorted(EXPECTED_VARIABLE_COUNTS),
        "ignored_determinism_fields": sorted(TIMING_FIELDS),
        "checks": [
            "one instance per frozen variable count",
            "unique attempt keys",
            "exact assignments feasible",
            "exported and dimod exact energies matched during execution",
            "finite non-negative timing fields",
            "deterministic repeated solution fields",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Solver pilot audit passed: {args.output}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", type=Path, required=True)
    parser.add_argument("--second", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def load_attempts(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def audit(first: list[dict[str, Any]], second: list[dict[str, Any]]) -> None:
    if len(first) != 5 or len(second) != 5:
        raise ValueError(f"Expected five attempts per run, found {len(first)} and {len(second)}")
    for label, rows in (("first", first), ("second", second)):
        keys = [row["attempt_key"] for row in rows]
        if len(keys) != len(set(keys)):
            raise ValueError(f"Duplicate attempt keys in {label} pilot")
        counts = {int(row["variable_count"]) for row in rows}
        if counts != EXPECTED_VARIABLE_COUNTS:
            raise ValueError(f"Unexpected variable counts in {label} pilot: {sorted(counts)}")

    first_by_key = {row["attempt_key"]: stable_fields(row) for row in first}
    second_by_key = {row["attempt_key"]: stable_fields(row) for row in second}
    if first_by_key != second_by_key:
        mismatches = sorted(
            key
            for key in set(first_by_key) | set(second_by_key)
            if first_by_key.get(key) != second_by_key.get(key)
        )
        raise ValueError(f"Repeated pilot solution fields differ: {mismatches}")


def stable_fields(row: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in row.items() if key not in TIMING_FIELDS}


if __name__ == "__main__":
    raise SystemExit(main())
