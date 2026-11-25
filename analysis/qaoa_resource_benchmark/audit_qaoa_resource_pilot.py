#!/usr/bin/env python
"""Audit two repeated QAOA circuit-resource pilot runs."""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict, deque
from pathlib import Path
from typing import Any


EXPECTED_VARIABLE_COUNTS = {6, 9, 12, 15, 18}
EXPECTED_REPS = {1, 2}
EXPECTED_TOPOLOGIES = {"logical", "full", "line", "heavy_hex"}
PILOT_SEED = 7300
TIMING_FIELDS = {"transpilation_ms"}


def main() -> int:
    args = parse_args()
    first = load_json(args.first)
    second = load_json(args.second)
    first_manifest = load_json(args.first_manifest)
    second_manifest = load_json(args.second_manifest)
    instances = load_instances(args.instances)
    audit(first, second, first_manifest, second_manifest, instances)
    report = {
        "schema_version": "qaoa-circuit-resource-pilot-audit-v1",
        "passed": True,
        "resource_rows_per_run": len(first),
        "variable_counts": sorted(EXPECTED_VARIABLE_COUNTS),
        "qaoa_reps": sorted(EXPECTED_REPS),
        "topologies": sorted(EXPECTED_TOPOLOGIES),
        "ignored_determinism_fields": sorted(TIMING_FIELDS),
        "instance_problem_sha256": first_manifest["instance_problem_sha256"],
        "checks": [
            "one instance per frozen variable count",
            "complete topology and QAOA-depth coverage",
            "unique attempt keys",
            "successful QUBO-to-Ising conversion and transpilation",
            "logical and Ising interaction-count agreement",
            "independent source-JSON graph-metric agreement",
            "finite non-negative structural metrics",
            "matching package versions and corpus hashes",
            "deterministic repeated structural fields",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"QAOA resource pilot audit passed: {args.output}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", type=Path, required=True)
    parser.add_argument("--second", type=Path, required=True)
    parser.add_argument("--first-manifest", type=Path, required=True)
    parser.add_argument("--second-manifest", type=Path, required=True)
    parser.add_argument("--instances", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_instances(directory: Path) -> dict[str, dict[str, Any]]:
    paths = sorted(
        path for path in directory.rglob("*.json") if path.name != "manifest.json"
    )
    instances = [load_json(path) for path in paths]
    by_id = {instance["instance_id"]: instance for instance in instances}
    if len(by_id) != len(instances):
        raise ValueError("Duplicate instance ids in source corpus")
    return by_id


def audit(
    first: list[dict[str, Any]],
    second: list[dict[str, Any]],
    first_manifest: dict[str, Any],
    second_manifest: dict[str, Any],
    instances: dict[str, dict[str, Any]],
) -> None:
    expected_rows = 40
    if len(first) != expected_rows or len(second) != expected_rows:
        raise ValueError(f"Expected {expected_rows} rows per run, found {len(first)} and {len(second)}")
    for label, rows in (("first", first), ("second", second)):
        keys = [row["attempt_key"] for row in rows]
        if len(keys) != len(set(keys)):
            raise ValueError(f"Duplicate attempt keys in {label} pilot")
        audit_coverage(rows, instances, label)
        for row in rows:
            audit_row(row, instances)

    manifest_fields = {
        "schema_version",
        "protocol_version",
        "instance_count",
        "resource_row_count",
        "instance_problem_sha256",
        "qaoa_reps",
        "topologies",
        "transpiler_seeds",
        "basis_gates",
        "optimization_level",
        "heavy_hex_distance",
        "qiskit_version",
        "qiskit_optimization_version",
        "python_version",
    }
    if {key: first_manifest[key] for key in manifest_fields} != {
        key: second_manifest[key] for key in manifest_fields
    }:
        raise ValueError("Repeated pilot manifests differ")

    first_by_key = {row["attempt_key"]: stable_fields(row) for row in first}
    second_by_key = {row["attempt_key"]: stable_fields(row) for row in second}
    if first_by_key != second_by_key:
        mismatches = sorted(
            key
            for key in set(first_by_key) | set(second_by_key)
            if first_by_key.get(key) != second_by_key.get(key)
        )
        raise ValueError(f"Repeated pilot structural fields differ: {mismatches}")


def audit_coverage(
    rows: list[dict[str, Any]], instances: dict[str, dict[str, Any]], label: str
) -> None:
    first_by_size: dict[int, str] = {}
    for instance_id, instance in sorted(instances.items()):
        first_by_size.setdefault(int(instance["variable_count"]), instance_id)
    if set(first_by_size) != EXPECTED_VARIABLE_COUNTS:
        raise ValueError("Unexpected variable counts in source corpus")

    expected = {
        (instance_id, reps, topology, "" if topology == "logical" else PILOT_SEED)
        for instance_id in first_by_size.values()
        for reps in EXPECTED_REPS
        for topology in EXPECTED_TOPOLOGIES
    }
    actual = {
        (row["instance_id"], row["qaoa_reps"], row["topology"], row["transpiler_seed"])
        for row in rows
    }
    if actual != expected or len(actual) != len(rows):
        raise ValueError(f"Incomplete or unexpected configuration coverage in {label} pilot")


def audit_row(
    row: dict[str, Any], instances: dict[str, dict[str, Any]]
) -> None:
    if not row["success"] or row["error"]:
        raise ValueError(f"Failed pilot row: {row['attempt_key']}: {row['error']}")
    if int(row["ising_zz_term_count"]) != int(row["quadratic_term_count"]):
        raise ValueError(f"Interaction mismatch: {row['attempt_key']}")
    instance = instances.get(row["instance_id"])
    if instance is None:
        raise ValueError(f"Unknown source instance: {row['instance_id']}")
    expected_graph = source_graph_metrics(instance)
    for field, expected in expected_graph.items():
        actual = float(row[field])
        if not math.isclose(actual, float(expected), rel_tol=1.0e-8, abs_tol=1.0e-8):
            raise ValueError(
                f"Source metric mismatch for {row['attempt_key']} field {field}: "
                f"{actual} != {expected}"
            )
    expected_2mp = (
        2 * expected_graph["quadratic_term_count"] * int(row["qaoa_reps"])
    )
    if int(row["analytical_2mp_cx"]) != expected_2mp:
        raise ValueError(f"Analytical 2mp mismatch: {row['attempt_key']}")
    for field in (
        "physical_circuit_width",
        "circuit_size",
        "circuit_depth",
        "two_qubit_depth",
        "two_qubit_gate_count",
        "cx_count",
        "swap_count",
        "analytical_2mp_cx",
        "transpilation_ms",
    ):
        value = float(row[field])
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"Invalid {field} for {row['attempt_key']}: {value}")
    if int(row["physical_circuit_width"]) < int(row["variable_count"]):
        raise ValueError(f"Circuit width is too small: {row['attempt_key']}")


def source_graph_metrics(instance: dict[str, Any]) -> dict[str, float | int]:
    variable_count = int(instance["variable_count"])
    coefficients: defaultdict[tuple[int, int], float] = defaultdict(float)
    for term in instance["quadratic"]:
        left, right = sorted((int(term["left"]), int(term["right"])))
        if left != right:
            coefficients[(left, right)] += float(term["coefficient"])
    edges = {
        pair
        for pair, coefficient in coefficients.items()
        if not math.isclose(coefficient, 0.0, abs_tol=1.0e-15)
    }
    degrees = [0] * variable_count
    adjacency = {index: set() for index in range(variable_count)}
    for left, right in edges:
        degrees[left] += 1
        degrees[right] += 1
        adjacency[left].add(right)
        adjacency[right].add(left)
    possible_edges = variable_count * (variable_count - 1) / 2
    linear_count = sum(
        not math.isclose(float(term["coefficient"]), 0.0, abs_tol=1.0e-15)
        for term in instance["linear"]
    )
    return {
        "variable_count": variable_count,
        "linear_term_count": linear_count,
        "quadratic_term_count": len(edges),
        "interaction_density": round(
            len(edges) / possible_edges if possible_edges else 0.0, 8
        ),
        "mean_interaction_degree": round(sum(degrees) / variable_count, 8),
        "max_interaction_degree": max(degrees, default=0),
        "connected_component_count": component_count(adjacency),
    }


def component_count(adjacency: dict[int, set[int]]) -> int:
    unseen = set(adjacency)
    components = 0
    while unseen:
        components += 1
        queue = deque([unseen.pop()])
        while queue:
            node = queue.popleft()
            for neighbor in adjacency[node] & unseen:
                unseen.remove(neighbor)
                queue.append(neighbor)
    return components


def stable_fields(row: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in row.items() if key not in TIMING_FIELDS}


if __name__ == "__main__":
    raise SystemExit(main())
