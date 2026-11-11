#!/usr/bin/env python
"""Benchmark exported QUBO instances with local simulated annealing."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import platform
import time
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INSTANCES = REPO_ROOT / "results" / "raw" / "local_qubo_solver_instances"
DEFAULT_OUTPUT = REPO_ROOT / "results" / "raw" / "local_qubo_solver_benchmark"
DEFAULT_SEEDS = [7101, 7102, 7103, 7104, 7105]
DEFAULT_OBJECTIVE_WEIGHTS = {
    "latency_ms": 1.0,
    "waiting_time_ms": 0.6,
    "deadline_overrun_ms": 4.0,
    "critical_waiting_time_ms": 1.5,
    "starvation_overrun_ms": 3.0,
    "utilization_imbalance": 1_000.0,
}
REL_TOLERANCE = 1.0e-9
ABS_TOLERANCE = 1.0e-4
TIMING_FIELDS = {"preprocessing_ms", "sampling_ms", "decoding_ms"}


def main() -> int:
    args = parse_args()
    instances = load_instances(args.instances)
    if args.one_per_variable_count:
        instances = select_one_per_variable_count(instances)
    if args.expected_instances is not None and len(instances) != args.expected_instances:
        raise ValueError(
            f"Expected {args.expected_instances} selected instances, found {len(instances)}"
        )

    args.output.mkdir(parents=True, exist_ok=True)
    attempts = []
    for instance in instances:
        for solver_seed in args.seeds:
            attempts.append(
                run_attempt(
                    instance,
                    solver_seed=solver_seed,
                    num_reads=args.reads,
                    num_sweeps=args.sweeps,
                )
            )

    validate_attempts(attempts, len(instances), len(args.seeds))
    summary = summarize_attempts(attempts)
    instance_summary = summarize_instances(attempts)
    write_csv(args.output / "attempts.csv", attempts)
    write_json(args.output / "attempts.json", attempts)
    write_csv(args.output / "summary.csv", summary)
    write_json(args.output / "summary.json", summary)
    write_csv(args.output / "instance_summary.csv", instance_summary)
    write_json(args.output / "instance_summary.json", instance_summary)
    write_manifest(args, instances, attempts)

    print(f"Selected instances: {len(instances)}")
    print(f"Solver attempts: {len(attempts)}")
    print(f"Output: {args.output}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instances", type=Path, default=DEFAULT_INSTANCES)
    parser.add_argument("--out", dest="output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seeds", type=parse_integer_list, default=DEFAULT_SEEDS)
    parser.add_argument("--reads", type=positive_integer, default=50)
    parser.add_argument("--sweeps", type=positive_integer, default=1000)
    parser.add_argument("--one-per-variable-count", action="store_true")
    parser.add_argument("--expected-instances", type=positive_integer)
    return parser.parse_args()


def parse_integer_list(value: str) -> list[int]:
    values = [int(item.strip()) for item in value.split(",") if item.strip()]
    if not values:
        raise argparse.ArgumentTypeError("at least one integer is required")
    return values


def positive_integer(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("value must be positive")
    return parsed


def load_instances(directory: Path) -> list[dict[str, Any]]:
    if not directory.exists():
        raise ValueError(f"Instance directory not found: {directory}")
    paths = sorted(path for path in directory.rglob("*.json") if path.name != "manifest.json")
    instances = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    ids = [instance["instance_id"] for instance in instances]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate instance ids found in solver corpus")
    return sorted(instances, key=lambda item: item["instance_id"])


def select_one_per_variable_count(instances: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected = {}
    for instance in instances:
        selected.setdefault(int(instance["variable_count"]), instance)
    return [selected[count] for count in sorted(selected)]


def run_attempt(
    instance: dict[str, Any], solver_seed: int, num_reads: int, num_sweeps: int
) -> dict[str, Any]:
    from dimod import BINARY, BinaryQuadraticModel
    from dwave.samplers import SimulatedAnnealingSampler

    preprocessing_started = time.perf_counter_ns()
    linear = {int(term["index"]): float(term["coefficient"]) for term in instance["linear"]}
    quadratic = {
        (int(term["left"]), int(term["right"])): float(term["coefficient"])
        for term in instance["quadratic"]
    }
    bqm = BinaryQuadraticModel(linear, quadratic, float(instance["constant"]), BINARY)
    exact_vector = tuple(int(value) for value in instance["exact_solution"]["assignment_vector"])
    exact_energy = float(instance["exact_solution"]["objective_value"])
    exported_energy = evaluate_qubo(instance, exact_vector)
    dimod_energy = float(bqm.energy(dict(enumerate(exact_vector))))
    assert_energy_close("exported exact", exported_energy, exact_energy, instance["instance_id"])
    assert_energy_close("dimod exact", dimod_energy, exact_energy, instance["instance_id"])
    if not is_feasible(instance, exact_vector):
        raise ValueError(f"Exported exact assignment is infeasible: {instance['instance_id']}")
    exact_decoded = decode_objective(instance, exact_vector)
    preprocessing_ms = elapsed_ms(preprocessing_started)

    sampler = SimulatedAnnealingSampler()
    sampling_started = time.perf_counter_ns()
    sampleset = sampler.sample(
        bqm,
        num_reads=num_reads,
        num_sweeps=num_sweeps,
        beta_schedule_type="geometric",
        seed=solver_seed,
        randomize_order=True,
        proposal_acceptance_criteria="Metropolis",
        initial_states_generator="random",
    )
    sampling_ms = elapsed_ms(sampling_started)

    decoding_started = time.perf_counter_ns()
    best_raw = None
    best_feasible = None
    feasible_reads = 0
    returned_reads = 0
    for datum in sampleset.data(fields=["sample", "energy", "num_occurrences"], sorted_by="energy"):
        vector = tuple(int(datum.sample[index]) for index in range(instance["variable_count"]))
        candidate = (float(datum.energy), vector)
        occurrences = int(datum.num_occurrences)
        returned_reads += occurrences
        if best_raw is None or candidate < best_raw:
            best_raw = candidate
        if is_feasible(instance, vector):
            feasible_reads += occurrences
            if best_feasible is None or candidate < best_feasible:
                best_feasible = candidate

    if returned_reads != num_reads:
        raise ValueError(
            f"Sampler returned {returned_reads} reads for {instance['instance_id']}, expected {num_reads}"
        )
    if best_raw is None:
        raise ValueError(f"Sampler returned no samples for {instance['instance_id']}")

    best_raw_energy, best_raw_vector = best_raw
    best_raw_feasible = is_feasible(instance, best_raw_vector)
    if best_feasible is None:
        feasible_energy = None
        feasible_vector = None
        absolute_gap = None
        relative_gap = None
        exact_recovered = False
        decoded = None
        decoded_gap = None
        decoded_gap_pct = None
    else:
        feasible_energy, feasible_vector = best_feasible
        if feasible_energy < exact_energy and not energies_close(feasible_energy, exact_energy):
            raise ValueError(
                f"Simulated annealing energy is below the exact reference for "
                f"{instance['instance_id']}: {feasible_energy} < {exact_energy}"
            )
        absolute_gap = normalized_gap(feasible_energy, exact_energy)
        relative_gap = absolute_gap / max(abs(exact_energy), 1.0e-12)
        exact_recovered = energies_close(feasible_energy, exact_energy)
        decoded = decode_objective(instance, feasible_vector)
        decoded_gap = rounded(decoded - exact_decoded)
        decoded_gap_pct = rounded(decoded_gap / max(abs(exact_decoded), 1.0e-12) * 100.0)
    decoding_ms = elapsed_ms(decoding_started)

    metadata = instance.get("scenario_metadata", {})
    return {
        "attempt_key": f"{instance['instance_id']}|{solver_seed}",
        "instance_id": instance["instance_id"],
        "profile": metadata.get("profile", instance.get("scenario", "unknown")),
        "load_level": metadata.get("load_level", "unknown"),
        "scenario_seed": metadata.get("seed", ""),
        "batch_index": instance["batch_index"],
        "batch_size": instance["batch_size"],
        "variable_count": instance["variable_count"],
        "solver": "dwave_simulated_annealing_cpu",
        "solver_seed": solver_seed,
        "num_reads": num_reads,
        "num_sweeps": num_sweeps,
        "beta_schedule_type": "geometric",
        "beta_range": "automatic",
        "randomize_order": True,
        "acceptance_criterion": "Metropolis",
        "coefficient_scaling": "none",
        "returned_reads": returned_reads,
        "feasible_reads": feasible_reads,
        "feasible_read_rate": rounded(feasible_reads / returned_reads),
        "has_feasible_sample": best_feasible is not None,
        "best_raw_feasible": best_raw_feasible,
        "exact_recovered": exact_recovered,
        "exact_energy": rounded(exact_energy),
        "best_raw_energy": rounded(best_raw_energy),
        "best_feasible_energy": optional_rounded(feasible_energy),
        "absolute_energy_gap": optional_rounded(absolute_gap),
        "relative_energy_gap": optional_rounded(relative_gap),
        "exact_decoded_objective": rounded(exact_decoded),
        "best_feasible_decoded_objective": optional_rounded(decoded),
        "decoded_objective_gap": optional_rounded(decoded_gap),
        "decoded_objective_gap_pct": optional_rounded(decoded_gap_pct),
        "best_raw_vector": vector_string(best_raw_vector),
        "best_feasible_vector": vector_string(feasible_vector),
        "preprocessing_ms": rounded(preprocessing_ms),
        "sampling_ms": rounded(sampling_ms),
        "decoding_ms": rounded(decoding_ms),
        "exact_solver_time_ms": instance["exact_solution"]["solver_time_ms"],
    }


def evaluate_qubo(instance: dict[str, Any], vector: Iterable[int]) -> float:
    values = tuple(vector)
    energy = float(instance["constant"])
    for term in instance["linear"]:
        energy += float(term["coefficient"]) * values[int(term["index"])]
    for term in instance["quadratic"]:
        energy += (
            float(term["coefficient"])
            * values[int(term["left"])]
            * values[int(term["right"])]
        )
    return energy


def is_feasible(instance: dict[str, Any], vector: Iterable[int]) -> bool:
    values = tuple(vector)
    selected_by_event: dict[str, int] = defaultdict(int)
    for variable in instance["variables"]:
        selected_by_event[variable["event_id"]] += values[int(variable["index"])]
    return all(selected_by_event[event["id"]] == 1 for event in instance["events"])


def decode_objective(
    instance: dict[str, Any],
    vector: Iterable[int],
    objective_weights: dict[str, float] | None = None,
) -> float:
    values = tuple(vector)
    selected_worker = {}
    for variable in instance["variables"]:
        if values[int(variable["index"])] == 1:
            selected_worker[variable["event_id"]] = variable["worker_id"]
    if len(selected_worker) != len(instance["events"]):
        raise ValueError("Cannot decode an infeasible assignment")

    workers = {worker["id"]: worker for worker in instance["workers"]}
    state = {
        "availability": dict(instance["state_before"]["availability"]),
        "busy_time": dict(instance["state_before"]["busy_time"]),
    }
    events = sorted(
        instance["events"],
        key=lambda event: (
            event["arrival_time"],
            -event["priority"],
            event["deadline_ms"] if event["deadline_ms"] is not None else 9_999_999_999,
            event["id"],
        ),
    )
    assignments = []
    for event in events:
        worker = workers[selected_worker[event["id"]]]
        processing_time = max(1, math.ceil(event["duration_ms"] / worker["speed"]))
        start_time = max(state["availability"][worker["id"]], event["arrival_time"])
        finish_time = start_time + processing_time
        waiting_time = start_time - event["arrival_time"]
        latency = finish_time - event["arrival_time"]
        assignments.append(
            {
                "worker_id": worker["id"],
                "processing_time": processing_time,
                "waiting_time_ms": waiting_time,
                "latency_ms": latency,
                "deadline_overrun_ms": (
                    0 if event["deadline_ms"] is None else max(0, latency - event["deadline_ms"])
                ),
                "critical_waiting_time_ms": (
                    waiting_time
                    if event["type"] == "critical" or event["priority"] >= 8
                    else 0
                ),
                "starvation_overrun_ms": max(
                    0, waiting_time - int(instance["starvation_threshold_ms"])
                ),
                "arrival_time": event["arrival_time"],
                "finish_time": finish_time,
            }
        )
        state["availability"][worker["id"]] = finish_time
        state["busy_time"][worker["id"]] += processing_time

    components = {
        name: sum(assignment[name] for assignment in assignments)
        for name in (
            "latency_ms",
            "waiting_time_ms",
            "deadline_overrun_ms",
            "critical_waiting_time_ms",
            "starvation_overrun_ms",
        )
    }
    components["utilization_imbalance"] = utilization_imbalance(assignments, workers)
    weights = dict(DEFAULT_OBJECTIVE_WEIGHTS)
    if objective_weights is not None:
        weights.update(objective_weights)
    rounded_components = {name: rounded(value, 4) for name, value in components.items()}
    weighted = [rounded(rounded_components[name] * weights[name], 4) for name in weights]
    return rounded(sum(weighted), 4)


def utilization_imbalance(
    assignments: list[dict[str, Any]], workers: dict[str, dict[str, Any]]
) -> float:
    if not assignments:
        return 0.0
    makespan = max(item["finish_time"] for item in assignments) - min(
        item["arrival_time"] for item in assignments
    )
    if makespan == 0:
        return 1.0
    busy = {worker_id: 0.0 for worker_id in workers}
    for assignment in assignments:
        busy[assignment["worker_id"]] += assignment["processing_time"]
    utilizations = [value / makespan for value in busy.values()]
    total = sum(utilizations)
    square_total = sum(value * value for value in utilizations)
    if total == 0 or square_total == 0:
        return 1.0
    jain = total * total / (len(utilizations) * square_total)
    return rounded(1.0 - jain, 4)


def summarize_attempts(attempts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for attempt in attempts:
        groups[("variable_count", str(attempt["variable_count"]))].append(attempt)
        groups[("profile", str(attempt["profile"]))].append(attempt)
    summaries = []
    for (group_type, group_value), rows in sorted(groups.items()):
        absolute_gaps = [
            float(row["absolute_energy_gap"])
            for row in rows
            if row["absolute_energy_gap"] != ""
        ]
        feasible_gaps = [float(row["relative_energy_gap"]) for row in rows if row["relative_energy_gap"] != ""]
        decoded_gaps = [float(row["decoded_objective_gap_pct"]) for row in rows if row["decoded_objective_gap_pct"] != ""]
        sampling_times = [float(row["sampling_ms"]) for row in rows]
        exact_times = [float(row["exact_solver_time_ms"]) for row in rows]
        summaries.append(
            {
                "group_type": group_type,
                "group_value": group_value,
                "attempts": len(rows),
                "feasible_attempt_rate": rounded(mean(bool(row["has_feasible_sample"]) for row in rows)),
                "mean_feasible_read_rate": rounded(mean(float(row["feasible_read_rate"]) for row in rows)),
                "exact_recovery_rate": rounded(mean(bool(row["exact_recovered"]) for row in rows)),
                "median_absolute_energy_gap": optional_statistic(absolute_gaps, median),
                "p95_absolute_energy_gap": optional_percentile(absolute_gaps, 0.95),
                "median_relative_energy_gap": optional_statistic(feasible_gaps, median),
                "p95_relative_energy_gap": optional_percentile(feasible_gaps, 0.95),
                "median_decoded_gap_pct": optional_statistic(decoded_gaps, median),
                "p95_decoded_gap_pct": optional_percentile(decoded_gaps, 0.95),
                "median_sampling_ms": rounded(median(sampling_times)),
                "p95_sampling_ms": rounded(percentile(sampling_times, 0.95)),
                "median_exact_solver_ms": rounded(median(exact_times)),
                "p95_exact_solver_ms": rounded(percentile(exact_times, 0.95)),
            }
        )
    return summaries


def summarize_instances(attempts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for attempt in attempts:
        grouped[str(attempt["instance_id"])].append(attempt)
    rows = []
    for instance_id, instance_attempts in sorted(grouped.items()):
        first = instance_attempts[0]
        feasible = [row for row in instance_attempts if row["absolute_energy_gap"] != ""]
        best = min(
            feasible,
            key=lambda row: (
                float(row["absolute_energy_gap"]),
                int(row["solver_seed"]),
            ),
        ) if feasible else None
        rows.append(
            {
                "instance_id": instance_id,
                "profile": first["profile"],
                "scenario_seed": first["scenario_seed"],
                "batch_index": first["batch_index"],
                "batch_size": first["batch_size"],
                "variable_count": first["variable_count"],
                "solver_attempts": len(instance_attempts),
                "total_reads": sum(int(row["returned_reads"]) for row in instance_attempts),
                "all_attempts_feasible": all(bool(row["has_feasible_sample"]) for row in instance_attempts),
                "mean_feasible_read_rate": rounded(
                    mean(float(row["feasible_read_rate"]) for row in instance_attempts)
                ),
                "exact_recovered_any": any(bool(row["exact_recovered"]) for row in instance_attempts),
                "exact_recovery_attempts": sum(
                    bool(row["exact_recovered"]) for row in instance_attempts
                ),
                "best_absolute_energy_gap": (
                    "" if best is None else best["absolute_energy_gap"]
                ),
                "best_relative_energy_gap": (
                    "" if best is None else best["relative_energy_gap"]
                ),
                "best_decoded_objective_gap_pct": (
                    "" if best is None else best["decoded_objective_gap_pct"]
                ),
                "best_solver_seed": "" if best is None else best["solver_seed"],
            }
        )
    return rows


def validate_attempts(attempts: list[dict[str, Any]], instance_count: int, seed_count: int) -> None:
    expected = instance_count * seed_count
    if len(attempts) != expected:
        raise ValueError(f"Expected {expected} attempts, found {len(attempts)}")
    keys = [row["attempt_key"] for row in attempts]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate solver attempt keys")
    for row in attempts:
        for field in TIMING_FIELDS:
            value = float(row[field])
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"Invalid timing {field} for {row['attempt_key']}: {value}")


def energies_close(left: float, right: float) -> bool:
    return math.isclose(left, right, rel_tol=REL_TOLERANCE, abs_tol=ABS_TOLERANCE)


def assert_energy_close(label: str, actual: float, expected: float, instance_id: str) -> None:
    if not energies_close(actual, expected):
        raise ValueError(f"{label} energy mismatch for {instance_id}: {actual} != {expected}")


def normalized_gap(candidate: float, exact: float) -> float:
    gap = candidate - exact
    return 0.0 if energies_close(candidate, exact) else gap


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = probability * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + fraction * (ordered[upper] - ordered[lower])


def optional_percentile(values: list[float], probability: float) -> float | str:
    return rounded(percentile(values, probability)) if values else ""


def optional_statistic(values: list[float], statistic: Any) -> float | str:
    return rounded(statistic(values)) if values else ""


def optional_rounded(value: float | None) -> float | str:
    return "" if value is None else rounded(value)


def vector_string(vector: Iterable[int] | None) -> str:
    return "" if vector is None else "".join(str(value) for value in vector)


def elapsed_ms(started_ns: int) -> float:
    return (time.perf_counter_ns() - started_ns) / 1_000_000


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


def write_manifest(
    args: argparse.Namespace,
    instances: list[dict[str, Any]],
    attempts: list[dict[str, Any]],
) -> None:
    manifest = {
        "schema_version": "local-qubo-solver-benchmark-v1",
        "instance_count": len(instances),
        "attempt_count": len(attempts),
        "instance_summary_count": len(instances),
        "instance_problem_sha256": instance_problem_hash(instances),
        "solver": "dwave.samplers.SimulatedAnnealingSampler",
        "solver_seeds": args.seeds,
        "num_reads": args.reads,
        "num_sweeps": args.sweeps,
        "beta_schedule_type": "geometric",
        "beta_range": "automatic",
        "randomize_order": True,
        "acceptance_criterion": "Metropolis",
        "coefficient_scaling": "none",
        "dimod_version": importlib.metadata.version("dimod"),
        "dwave_samplers_version": importlib.metadata.version("dwave-samplers"),
        "networkx_version": importlib.metadata.version("networkx"),
        "numpy_version": importlib.metadata.version("numpy"),
        "python_version": platform.python_version(),
        "energy_relative_tolerance": REL_TOLERANCE,
        "energy_absolute_tolerance": ABS_TOLERANCE,
    }
    write_json(args.output / "manifest.json", manifest)


def instance_problem_hash(instances: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for instance in instances:
        canonical_instance = json.loads(json.dumps(instance))
        canonical_instance["exact_solution"].pop("solver_time_ms", None)
        digest.update(
            json.dumps(canonical_instance, sort_keys=True, separators=(",", ":")).encode()
        )
    return digest.hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
