#!/usr/bin/env python
"""Audit and summarize the frozen QAOA circuit-resource benchmark."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median, quantiles
from typing import Any

from audit_qaoa_resource_pilot import audit_row, load_json
from qaoa_resource_benchmark import (
    DEFAULT_INSTANCES,
    DEFAULT_OUTPUT,
    DEFAULT_REPS,
    DEFAULT_SEEDS,
    DEFAULT_TOPOLOGIES,
    REPO_ROOT,
    instance_problem_hash,
    load_instances,
    write_csv,
    write_json,
)

METRICS = (
    "quadratic_term_count",
    "interaction_density",
    "circuit_depth",
    "two_qubit_depth",
    "two_qubit_gate_count",
    "two_qubit_ratio_vs_2mp",
)
PAIRED_METRICS = ("circuit_depth", "two_qubit_depth", "two_qubit_gate_count")
Key = tuple[str, int, str, int | str]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--instances", type=Path, default=DEFAULT_INSTANCES)
    parser.add_argument(
        "--out",
        type=Path,
        default=REPO_ROOT / "results" / "processed" / "qaoa_resource_benchmark",
    )
    args = parser.parse_args()
    instances = load_instances(args.instances)
    manifest = load_json(args.raw / "manifest.json")
    rows = load_json(args.raw / "resource_rows.json")
    audit(rows, instances, manifest)
    per_instance = summarize_instances(rows)
    pairs = paired_comparisons(per_instance)
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "by_instance.csv", per_instance)
    write_csv(args.out / "by_size_depth_topology.csv", aggregate(per_instance))
    write_csv(args.out / "by_profile_size_depth_topology.csv", aggregate(per_instance, by_profile=True))
    write_csv(args.out / "paired_comparisons.csv", pairs)
    write_json(
        args.out / "validation.json",
        {
            "passed": True,
            "instance_problem_sha256": manifest["instance_problem_sha256"],
            "expected_raw_rows": 2400,
            "successful_raw_rows": len(rows),
            "instance_depth_topology_rows": len(per_instance),
            "paired_comparisons": len(pairs),
        },
    )


def row_key(row: dict[str, Any]) -> Key:
    return row["instance_id"], row["qaoa_reps"], row["topology"], row["transpiler_seed"]


def audit(rows: list[dict], instances: list[dict], manifest: dict) -> None:
    if Counter(item["variable_count"] for item in instances) != dict.fromkeys((6, 9, 12, 15, 18), 24):
        raise ValueError("Unexpected frozen corpus composition")
    if manifest["instance_problem_sha256"] != instance_problem_hash(instances):
        raise ValueError("Raw benchmark does not match the frozen source corpus")
    by_id = {item["instance_id"]: item for item in instances}
    expected = {
        (instance_id, reps, topology, seed)
        for instance_id in by_id
        for reps in DEFAULT_REPS
        for topology in DEFAULT_TOPOLOGIES
        for seed in ([""] if topology == "logical" else DEFAULT_SEEDS)
    }
    actual = {row_key(row) for row in rows}
    if actual != expected or len(actual) != len(rows):
        raise ValueError("Incomplete or duplicate benchmark configurations")
    if len({row["attempt_key"] for row in rows}) != len(rows):
        raise ValueError("Duplicate benchmark attempt keys")
    expected_manifest = {
        "instance_count": len(instances),
        "resource_row_count": len(expected),
        "successful_row_count": len(expected),
        "failed_row_count": 0,
        "qaoa_reps": DEFAULT_REPS,
        "topologies": DEFAULT_TOPOLOGIES,
        "transpiler_seeds": DEFAULT_SEEDS,
        "basis_gates": ["rz", "sx", "x", "cx"],
        "optimization_level": 3,
        "heavy_hex_distance": 3,
    }
    for field, value in expected_manifest.items():
        if manifest[field] != value:
            raise ValueError(f"Unexpected benchmark manifest field: {field}")
    for row in rows:
        audit_row(row, by_id)
        for field in ("qiskit_version", "qiskit_optimization_version", "python_version"):
            if row[field] != manifest[field]:
                raise ValueError(f"Package version mismatch: {row['attempt_key']} ({field})")


def summarize_instances(rows: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[row_key(row)[:3]].append(row)
    summary = []
    for (instance_id, reps, topology), runs in sorted(groups.items()):
        first = runs[0]
        item = {
            "instance_id": instance_id,
            "profile": first["profile"],
            "variable_count": first["variable_count"],
            "qaoa_reps": reps,
            "topology": topology,
            "compilation_count": len(runs),
            "successful_compilation_count": sum(row["success"] for row in runs),
        }
        for metric in METRICS:
            values = [float(row[metric]) for row in runs]
            item[f"{metric}_median"] = median(values)
            item[f"{metric}_min"] = min(values)
            item[f"{metric}_max"] = max(values)
        summary.append(item)
    return summary


def aggregate(instances: list[dict], *, by_profile: bool = False) -> list[dict]:
    fields = ("variable_count", "qaoa_reps", "topology")
    if by_profile:
        fields = ("profile", *fields)
    groups = defaultdict(list)
    for row in instances:
        groups[tuple(row[field] for field in fields)].append(row)
    results = []
    for key, rows in sorted(groups.items()):
        item = dict(zip(fields, key))
        item["instance_count"] = len(rows)
        item["compilation_count"] = sum(row["compilation_count"] for row in rows)
        item["success_rate"] = (
            sum(row["successful_compilation_count"] for row in rows)
            / item["compilation_count"]
        )
        for metric in METRICS:
            values = [row[f"{metric}_median"] for row in rows]
            item[f"{metric}_median"] = median(values)
            item[f"{metric}_min"] = min(values)
            item[f"{metric}_max"] = max(values)
            item[f"{metric}_p95"] = round(quantiles(values, n=100, method="inclusive")[94], 8)
            item[f"{metric}_max_across_seeds"] = max(row[f"{metric}_max"] for row in rows)
        results.append(item)
    return results


def paired_comparisons(instances: list[dict]) -> list[dict]:
    by_config = {
        (row["instance_id"], row["qaoa_reps"], row["topology"]): row
        for row in instances
    }
    pairs = []
    for row in instances:
        instance_id, reps, topology = row["instance_id"], row["qaoa_reps"], row["topology"]
        references = []
        if topology != "logical":
            references.append(("vs_logical", reps, "logical"))
        if reps == 2:
            references.append(("vs_p1", 1, topology))
        for comparison, ref_reps, ref_topology in references:
            baseline = by_config[(instance_id, ref_reps, ref_topology)]
            item = {
                field: row[field]
                for field in ("instance_id", "profile", "variable_count", "qaoa_reps", "topology")
            }
            item["comparison"] = comparison
            for metric in PAIRED_METRICS:
                value = row[f"{metric}_median"]
                reference = baseline[f"{metric}_median"]
                item[f"{metric}_delta"] = value - reference
                item[f"{metric}_ratio"] = round(value / reference, 8) if reference else ""
            pairs.append(item)
    return pairs


if __name__ == "__main__":
    main()
