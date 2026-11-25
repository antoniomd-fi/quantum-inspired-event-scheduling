#!/usr/bin/env python
"""Measure QAOA circuit resources for exported QUBO instances."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import platform
import time
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any, Iterable


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INSTANCES = REPO_ROOT / "results" / "raw" / "local_qubo_solver_instances"
DEFAULT_OUTPUT = REPO_ROOT / "results" / "raw" / "qaoa_resource_benchmark"
DEFAULT_REPS = [1, 2]
DEFAULT_SEEDS = [7301, 7302, 7303]
DEFAULT_TOPOLOGIES = ["logical", "full", "line", "heavy_hex"]
BASIS_GATES = ["rz", "sx", "x", "cx"]


def main() -> int:
    args = parse_args()
    instances = load_instances(args.instances)
    if args.one_per_variable_count:
        instances = select_one_per_variable_count(instances)
    if args.expected_instances is not None and len(instances) != args.expected_instances:
        raise ValueError(
            f"Expected {args.expected_instances} selected instances, found {len(instances)}"
        )

    qiskit_api = import_qiskit()
    rows: list[dict[str, Any]] = []
    for instance in instances:
        for reps in args.reps:
            for topology in args.topologies:
                seeds: Iterable[int | None] = [None] if topology == "logical" else args.seeds
                for seed in seeds:
                    rows.append(run_attempt(qiskit_api, instance, reps, topology, seed))

    validate_rows(rows, instances, args)
    args.output.mkdir(parents=True, exist_ok=True)
    write_csv(args.output / "resource_rows.csv", rows)
    write_json(args.output / "resource_rows.json", rows)
    write_manifest(args, instances, rows)

    failures = sum(not row["success"] for row in rows)
    print(f"Selected instances: {len(instances)}")
    print(f"Resource rows: {len(rows)}")
    print(f"Failed transpilation rows: {failures}")
    print(f"Output: {args.output}")
    return 0 if failures == 0 else 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instances", type=Path, default=DEFAULT_INSTANCES)
    parser.add_argument("--out", dest="output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--reps", type=parse_integer_list, default=DEFAULT_REPS)
    parser.add_argument("--seeds", type=parse_integer_list, default=DEFAULT_SEEDS)
    parser.add_argument(
        "--topologies", type=parse_topology_list, default=DEFAULT_TOPOLOGIES
    )
    parser.add_argument("--one-per-variable-count", action="store_true")
    parser.add_argument("--expected-instances", type=positive_integer)
    return parser.parse_args()


def parse_integer_list(value: str) -> list[int]:
    values = [int(item.strip()) for item in value.split(",") if item.strip()]
    if not values or any(item <= 0 for item in values):
        raise argparse.ArgumentTypeError("a comma-separated list of positive integers is required")
    return values


def parse_topology_list(value: str) -> list[str]:
    values = [item.strip() for item in value.split(",") if item.strip()]
    unknown = sorted(set(values) - set(DEFAULT_TOPOLOGIES))
    if not values or unknown:
        raise argparse.ArgumentTypeError(f"unknown topology values: {unknown}")
    return values


def positive_integer(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("value must be positive")
    return parsed


def import_qiskit() -> dict[str, Any]:
    from qiskit import transpile
    from qiskit.circuit.library import qaoa_ansatz
    from qiskit.transpiler import CouplingMap
    from qiskit_optimization.problems import QuadraticProgram

    return {
        "CouplingMap": CouplingMap,
        "QuadraticProgram": QuadraticProgram,
        "qaoa_ansatz": qaoa_ansatz,
        "transpile": transpile,
        "python_version": platform.python_version(),
        "qiskit_version": importlib.metadata.version("qiskit"),
        "qiskit_optimization_version": importlib.metadata.version(
            "qiskit-optimization"
        ),
    }


def load_instances(directory: Path) -> list[dict[str, Any]]:
    if not directory.exists():
        raise ValueError(f"Instance directory not found: {directory}")
    paths = sorted(path for path in directory.rglob("*.json") if path.name != "manifest.json")
    instances = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    ids = [instance["instance_id"] for instance in instances]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate instance ids found in QUBO corpus")
    return sorted(instances, key=lambda item: item["instance_id"])


def select_one_per_variable_count(instances: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected: dict[int, dict[str, Any]] = {}
    for instance in instances:
        selected.setdefault(int(instance["variable_count"]), instance)
    return [selected[count] for count in sorted(selected)]


def run_attempt(
    qiskit_api: dict[str, Any],
    instance: dict[str, Any],
    reps: int,
    topology: str,
    transpiler_seed: int | None,
) -> dict[str, Any]:
    graph = interaction_graph_metrics(instance)
    analytical_cx = 2 * graph["quadratic_term_count"] * reps
    metadata = instance.get("scenario_metadata", {})
    attempt_key = "|".join(
        [instance["instance_id"], f"p={reps}", topology, f"seed={transpiler_seed or 0}"]
    )
    base_row = {
        "attempt_key": attempt_key,
        "instance_id": instance["instance_id"],
        "scenario": instance.get("scenario", "unknown"),
        "profile": metadata.get("profile", instance.get("profile", "unknown")),
        "load_level": metadata.get("load_level", "unknown"),
        "scenario_seed": metadata.get("seed", ""),
        "batch_index": instance.get("batch_index", ""),
        "batch_size": instance.get("batch_size", instance.get("event_count", "")),
        "event_count": instance.get("event_count", len(instance.get("events", []))),
        "worker_count": instance.get("worker_count", len(instance.get("workers", []))),
        "variable_count": int(instance["variable_count"]),
        **graph,
        "qaoa_reps": reps,
        "topology": topology,
        "transpiler_seed": "" if transpiler_seed is None else transpiler_seed,
        "analytical_2mp_cx": analytical_cx,
        "python_version": qiskit_api["python_version"],
        "qiskit_version": qiskit_api["qiskit_version"],
        "qiskit_optimization_version": qiskit_api[
            "qiskit_optimization_version"
        ],
    }

    started = time.perf_counter_ns()
    try:
        problem = build_quadratic_program(qiskit_api["QuadraticProgram"], instance)
        cost_operator, offset = problem.to_ising()
        if cost_operator.num_qubits != int(instance["variable_count"]):
            raise ValueError(
                f"Ising width mismatch: {cost_operator.num_qubits} != {instance['variable_count']}"
            )
        ising_zz_terms = count_ising_zz_terms(cost_operator)
        if ising_zz_terms != graph["quadratic_term_count"]:
            raise ValueError(
                f"Ising interaction mismatch: {ising_zz_terms} != "
                f"{graph['quadratic_term_count']}"
            )

        circuit = qiskit_api["qaoa_ansatz"](cost_operator, reps=reps, flatten=True)
        circuit = bind_placeholder_parameters(circuit)
        coupling_map = topology_coupling_map(
            qiskit_api["CouplingMap"], topology, int(instance["variable_count"])
        )
        compiled = qiskit_api["transpile"](
            circuit,
            basis_gates=BASIS_GATES,
            coupling_map=coupling_map,
            optimization_level=3,
            seed_transpiler=0 if transpiler_seed is None else transpiler_seed,
        )
        operation_counts = {str(name): int(count) for name, count in compiled.count_ops().items()}
        two_qubit_count = count_two_qubit_operations(compiled)
        cx_count = operation_counts.get("cx", 0)
        delta = cx_count - analytical_cx
        ratio = cx_count / analytical_cx if analytical_cx else 0.0
        relative_delta = delta / analytical_cx if analytical_cx else 0.0
        return {
            **base_row,
            "success": True,
            "error": "",
            "ising_offset": rounded(float(offset.real)),
            "ising_zz_term_count": ising_zz_terms,
            "physical_circuit_width": compiled.num_qubits,
            "circuit_size": compiled.size(),
            "circuit_depth": compiled.depth(),
            "two_qubit_depth": two_qubit_depth(compiled),
            "two_qubit_gate_count": two_qubit_count,
            "cx_count": cx_count,
            "swap_count": operation_counts.get("swap", 0),
            "two_qubit_delta_vs_2mp": delta,
            "two_qubit_absolute_delta_vs_2mp": abs(delta),
            "two_qubit_relative_delta_vs_2mp": rounded(relative_delta),
            "two_qubit_ratio_vs_2mp": rounded(ratio),
            "operation_counts": json.dumps(operation_counts, sort_keys=True),
            "transpilation_ms": elapsed_ms(started),
        }
    except Exception as error:  # Preserve failed rows for independent auditing.
        return {
            **base_row,
            "success": False,
            "error": f"{type(error).__name__}: {error}",
            "ising_offset": "",
            "ising_zz_term_count": "",
            "physical_circuit_width": "",
            "circuit_size": "",
            "circuit_depth": "",
            "two_qubit_depth": "",
            "two_qubit_gate_count": "",
            "cx_count": "",
            "swap_count": "",
            "two_qubit_delta_vs_2mp": "",
            "two_qubit_absolute_delta_vs_2mp": "",
            "two_qubit_relative_delta_vs_2mp": "",
            "two_qubit_ratio_vs_2mp": "",
            "operation_counts": "{}",
            "transpilation_ms": elapsed_ms(started),
        }


def build_quadratic_program(quadratic_program_type: Any, instance: dict[str, Any]) -> Any:
    problem = quadratic_program_type(name=instance["instance_id"])
    for variable in instance["variables"]:
        problem.binary_var(name=variable["name"])
    names = {int(variable["index"]): variable["name"] for variable in instance["variables"]}
    linear_coefficients: defaultdict[int, float] = defaultdict(float)
    for term in instance["linear"]:
        linear_coefficients[int(term["index"])] += float(term["coefficient"])
    for term in instance["quadratic"]:
        left = int(term["left"])
        right = int(term["right"])
        if left == right:
            # Binary variables satisfy x_i^2 = x_i.
            linear_coefficients[left] += float(term["coefficient"])
    linear = {
        names[index]: coefficient
        for index, coefficient in linear_coefficients.items()
        if not math.isclose(coefficient, 0.0, abs_tol=1.0e-15)
    }
    quadratic = {
        (names[int(term["left"])], names[int(term["right"])]): float(term["coefficient"])
        for term in canonical_quadratic_terms(instance).values()
    }
    problem.minimize(
        constant=float(instance["constant"]), linear=linear, quadratic=quadratic
    )
    return problem


def canonical_quadratic_terms(instance: dict[str, Any]) -> dict[tuple[int, int], dict[str, Any]]:
    coefficients: defaultdict[tuple[int, int], float] = defaultdict(float)
    for term in instance["quadratic"]:
        left, right = sorted((int(term["left"]), int(term["right"])))
        if left == right:
            continue
        coefficients[(left, right)] += float(term["coefficient"])
    return {
        pair: {"left": pair[0], "right": pair[1], "coefficient": coefficient}
        for pair, coefficient in coefficients.items()
        if not math.isclose(coefficient, 0.0, abs_tol=1.0e-15)
    }


def interaction_graph_metrics(instance: dict[str, Any]) -> dict[str, Any]:
    variable_count = int(instance["variable_count"])
    edges = set(canonical_quadratic_terms(instance))
    degrees = [0] * variable_count
    adjacency: dict[int, set[int]] = {index: set() for index in range(variable_count)}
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
        "linear_term_count": linear_count,
        "quadratic_term_count": len(edges),
        "interaction_density": rounded(len(edges) / possible_edges if possible_edges else 0.0),
        "mean_interaction_degree": rounded(sum(degrees) / variable_count),
        "max_interaction_degree": max(degrees, default=0),
        "connected_component_count": connected_component_count(adjacency),
    }


def connected_component_count(adjacency: dict[int, set[int]]) -> int:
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


def count_ising_zz_terms(cost_operator: Any) -> int:
    return sum(
        1
        for label, coefficient in cost_operator.label_iter()
        if label.count("Z") == 2 and not math.isclose(abs(complex(coefficient)), 0.0, abs_tol=1.0e-15)
    )


def bind_placeholder_parameters(circuit: Any) -> Any:
    parameters = sorted(circuit.parameters, key=lambda parameter: parameter.name)
    values = {
        parameter: 0.2718281828 + index * 0.113
        for index, parameter in enumerate(parameters)
    }
    return circuit.assign_parameters(values, inplace=False)


def topology_coupling_map(coupling_map_type: Any, topology: str, qubits: int) -> Any:
    if topology == "logical":
        return None
    if topology == "full":
        return coupling_map_type.from_full(qubits)
    if topology == "line":
        return coupling_map_type.from_line(qubits)
    if topology == "heavy_hex":
        coupling_map = coupling_map_type.from_heavy_hex(3)
        if coupling_map.size() < qubits:
            raise ValueError(f"Heavy-hex map has {coupling_map.size()} positions for {qubits} qubits")
        return coupling_map
    raise ValueError(f"Unsupported topology: {topology}")


def count_two_qubit_operations(circuit: Any) -> int:
    return sum(
        1 for instruction in circuit.data if instruction.operation.num_qubits == 2
    )


def two_qubit_depth(circuit: Any) -> int:
    return circuit.depth(
        filter_function=lambda instruction: instruction.operation.num_qubits == 2
    )


def validate_rows(
    rows: list[dict[str, Any]], instances: list[dict[str, Any]], args: argparse.Namespace
) -> None:
    expected_per_instance = len(args.reps) * (
        (1 if "logical" in args.topologies else 0)
        + (len(args.topologies) - (1 if "logical" in args.topologies else 0)) * len(args.seeds)
    )
    expected = len(instances) * expected_per_instance
    if len(rows) != expected:
        raise ValueError(f"Expected {expected} resource rows, found {len(rows)}")
    keys = [row["attempt_key"] for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate QAOA resource attempt keys")
    for row in rows:
        timing = float(row["transpilation_ms"])
        if not math.isfinite(timing) or timing < 0:
            raise ValueError(f"Invalid transpilation time for {row['attempt_key']}")


def write_manifest(
    args: argparse.Namespace,
    instances: list[dict[str, Any]],
    rows: list[dict[str, Any]],
) -> None:
    manifest = {
        "schema_version": "qaoa-circuit-resource-benchmark-v1",
        "protocol_version": "1.0",
        "instance_count": len(instances),
        "resource_row_count": len(rows),
        "successful_row_count": sum(bool(row["success"]) for row in rows),
        "failed_row_count": sum(not row["success"] for row in rows),
        "instance_problem_sha256": instance_problem_hash(instances),
        "qaoa_reps": args.reps,
        "topologies": args.topologies,
        "transpiler_seeds": args.seeds,
        "basis_gates": BASIS_GATES,
        "optimization_level": 3,
        "heavy_hex_distance": 3,
        "qiskit_version": rows[0]["qiskit_version"],
        "qiskit_optimization_version": rows[0]["qiskit_optimization_version"],
        "python_version": rows[0]["python_version"],
    }
    write_json(args.output / "manifest.json", manifest)


def instance_problem_hash(instances: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for instance in instances:
        canonical = json.loads(json.dumps(instance))
        canonical.get("exact_solution", {}).pop("solver_time_ms", None)
        digest.update(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode())
    return digest.hexdigest()


def elapsed_ms(started_ns: int) -> float:
    return rounded((time.perf_counter_ns() - started_ns) / 1_000_000)


def rounded(value: float, digits: int = 8) -> float:
    return round(float(value), digits)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"Refusing to write empty output: {path}")
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
