#!/usr/bin/env python
"""Analyze the predeclared QUBO operating-frontier matrix."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Any, Callable, Iterable


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = REPO_ROOT / "results" / "raw" / "qubo_operating_frontier_matrix" / "runs.csv"
DEFAULT_OUTPUT = REPO_ROOT / "results" / "processed" / "qubo_operating_frontier"

FULL_QUBO = "qubo_batch_exact_sequencing"
CLASSICAL_STRATEGIES = [
    "priority_aware",
    "deadline_aware_dispatch",
    "duration_aware_dispatch",
    "shortest_queue",
    "min_cost_greedy",
]
EXPECTED_STRATEGIES = [FULL_QUBO, *CLASSICAL_STRATEGIES]
SEEDS = list(range(31, 61))
PRIMARY_METRIC = "objective_average_cost_per_event"
NUMERIC_METRICS = {
    PRIMARY_METRIC,
    "critical_deadline_hit_rate",
    "p99_latency_ms",
    "starvation_count",
    "worker_utilization_fairness_jain_index",
    "event_count_fairness_jain_index",
}
BASELINE_CONFIG = {
    "critical_ratio": 0.32,
    "burst_size": 12,
    "target_utilization": 0.95,
    "batch_size": 4,
}
DESIGN_POINTS = [
    ("baseline", "baseline", "baseline"),
    ("critical_ratio_0p16", "critical_ratio", 0.16),
    ("critical_ratio_0p24", "critical_ratio", 0.24),
    ("critical_ratio_0p40", "critical_ratio", 0.40),
    ("burst_size_6", "burst_size", 6),
    ("burst_size_9", "burst_size", 9),
    ("burst_size_15", "burst_size", 15),
    ("target_utilization_0p85", "target_utilization", 0.85),
    ("target_utilization_1p05", "target_utilization", 1.05),
    ("target_utilization_1p15", "target_utilization", 1.15),
    ("batch_size_2", "batch_size", 2),
    ("batch_size_3", "batch_size", 3),
]
FACTOR_VALUES = {
    "critical_ratio": [0.16, 0.24, 0.32, 0.40],
    "burst_size": [6, 9, 12, 15],
    "target_utilization": [0.85, 0.95, 1.05, 1.15],
    "batch_size": [2, 3, 4],
}
TIE_TOLERANCE = 1.0e-9
DEFAULT_BOOTSTRAP_RESAMPLES = 10_000
DEFAULT_ANALYSIS_SEED = 20_261_111


def main() -> int:
    args = parse_args()
    rows = load_runs(args.input)
    validate_matrix(rows)
    args.output.mkdir(parents=True, exist_ok=True)

    indexed = {run_key(row): row for row in rows}
    per_seed = build_per_seed_comparisons(indexed)
    summaries = summarize_design_points(
        per_seed,
        bootstrap_resamples=args.bootstrap_resamples,
        analysis_seed=args.analysis_seed,
    )
    frontier = build_factor_frontier(summaries)
    selections = summarize_classical_selections(per_seed)
    batch_pairs = build_batch_size_pairs(indexed)
    batch_summary = summarize_batch_size_pairs(
        batch_pairs,
        bootstrap_resamples=args.bootstrap_resamples,
        analysis_seed=args.analysis_seed,
    )

    write_csv(args.output / "per_seed_comparison.csv", per_seed)
    write_csv(args.output / "design_summary.csv", summaries)
    write_csv(args.output / "factor_frontier.csv", frontier)
    write_csv(args.output / "classical_strategy_selection.csv", selections)
    write_csv(args.output / "batch_size_pairs.csv", batch_pairs)
    write_csv(args.output / "batch_size_summary.csv", batch_summary)
    write_summary(args.output / "key_findings.md", summaries, batch_summary)
    write_manifest(args, per_seed, summaries, frontier, batch_pairs)

    print(f"Validated runs: {len(rows)}")
    print(f"Seed-level comparisons: {len(per_seed)}")
    print(f"Design summaries: {len(summaries)}")
    print(f"Factor frontier rows: {len(frontier)}")
    print(f"Batch-size paired rows: {len(batch_pairs)}")
    print(f"Output: {args.output}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--bootstrap-resamples", type=int, default=DEFAULT_BOOTSTRAP_RESAMPLES)
    parser.add_argument("--analysis-seed", type=int, default=DEFAULT_ANALYSIS_SEED)
    args = parser.parse_args()
    if args.bootstrap_resamples <= 0:
        parser.error("--bootstrap-resamples must be positive")
    return args


def load_runs(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise SystemExit(f"Input matrix not found: {path}")
    rows = []
    with path.open(newline="", encoding="utf-8") as handle:
        for raw in csv.DictReader(handle):
            row: dict[str, Any] = dict(raw)
            row["seed"] = int(raw["seed"])
            row["critical_ratio"] = float(raw["critical_ratio"])
            row["burst_size"] = int(raw["burst_size"])
            row["target_utilization"] = float(raw["target_utilization"])
            row["batch_size"] = int(raw["batch_size"])
            for metric in NUMERIC_METRICS:
                row[metric] = float(raw[metric])
            rows.append(row)
    return rows


def validate_matrix(rows: list[dict[str, Any]]) -> None:
    expected_count = len(DESIGN_POINTS) * len(SEEDS) * len(EXPECTED_STRATEGIES)
    if len(rows) != expected_count:
        raise ValueError(f"Expected {expected_count} rows, found {len(rows)}")
    keys = [run_key(row) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("The sensitivity matrix contains duplicate experiment keys")

    assert_exact_set("design points", (row["design_id"] for row in rows), (item[0] for item in DESIGN_POINTS))
    assert_exact_set("seeds", (row["seed"] for row in rows), SEEDS)
    assert_exact_set("strategies", (row["strategy"] for row in rows), EXPECTED_STRATEGIES)

    expected_designs = {design_id: (factor, value) for design_id, factor, value in DESIGN_POINTS}
    indexed_keys = set(keys)
    for design_id, (factor, factor_value) in expected_designs.items():
        expected_config = dict(BASELINE_CONFIG)
        if factor != "baseline":
            expected_config[factor] = factor_value
        for row in (item for item in rows if item["design_id"] == design_id):
            if row["varied_factor"] != factor:
                raise ValueError(f"Unexpected varied factor for {design_id}: {row['varied_factor']}")
            if factor == "baseline":
                if row["factor_value"] != "baseline":
                    raise ValueError(f"Unexpected factor value for {design_id}: {row['factor_value']}")
            elif normalize_factor_value(row["factor_value"]) != normalize_factor_value(factor_value):
                raise ValueError(f"Unexpected factor value for {design_id}: {row['factor_value']}")
            for field, expected in expected_config.items():
                if not math.isclose(float(row[field]), float(expected), rel_tol=0.0, abs_tol=1.0e-12):
                    raise ValueError(f"Unexpected {field} for {design_id}: {row[field]} != {expected}")
            if row["strategy"] == FULL_QUBO and int(row["qubo_batch_size"]) != row["batch_size"]:
                raise ValueError(
                    f"Effective QUBO batch size mismatch for {design_id}: "
                    f"{row['qubo_batch_size']} != {row['batch_size']}"
                )
        for seed in SEEDS:
            for strategy in EXPECTED_STRATEGIES:
                key = (design_id, seed, strategy)
                if key not in indexed_keys:
                    raise ValueError(f"Missing experiment row: {key}")


def assert_exact_set(name: str, actual: Iterable[Any], expected: Iterable[Any]) -> None:
    actual_set = set(actual)
    expected_set = set(expected)
    if actual_set != expected_set:
        raise ValueError(
            f"Unexpected {name}: missing={sorted(expected_set - actual_set)}, "
            f"extra={sorted(actual_set - expected_set)}"
        )


def run_key(row: dict[str, Any]) -> tuple[str, int, str]:
    return row["design_id"], row["seed"], row["strategy"]


def build_per_seed_comparisons(
    indexed: dict[tuple[str, int, str], dict[str, Any]],
) -> list[dict[str, Any]]:
    comparisons = []
    for design_id, varied_factor, factor_value in DESIGN_POINTS:
        for seed in SEEDS:
            qubo = indexed[(design_id, seed, FULL_QUBO)]
            classical = [indexed[(design_id, seed, strategy)] for strategy in CLASSICAL_STRATEGIES]
            best = min(classical, key=lambda row: (row[PRIMARY_METRIC], row["strategy"]))
            gap = percent_gap(qubo[PRIMARY_METRIC], best[PRIMARY_METRIC])
            comparisons.append(
                {
                    "design_id": design_id,
                    "varied_factor": varied_factor,
                    "factor_value": factor_value,
                    "critical_ratio": qubo["critical_ratio"],
                    "burst_size": qubo["burst_size"],
                    "target_utilization": qubo["target_utilization"],
                    "batch_size": qubo["batch_size"],
                    "seed": seed,
                    "best_classical_strategy": best["strategy"],
                    "qubo_objective": rounded(qubo[PRIMARY_METRIC]),
                    "best_classical_objective": rounded(best[PRIMARY_METRIC]),
                    "qubo_minus_best_classical": rounded(qubo[PRIMARY_METRIC] - best[PRIMARY_METRIC]),
                    "qubo_gap_vs_best_classical_pct": rounded(gap),
                    "qubo_outcome": outcome(qubo[PRIMARY_METRIC], best[PRIMARY_METRIC]),
                    "qubo_within_5pct": gap <= 5.0 + TIE_TOLERANCE,
                    "critical_deadline_delta": rounded(
                        qubo["critical_deadline_hit_rate"] - best["critical_deadline_hit_rate"]
                    ),
                    "p99_improvement_pct": rounded(
                        percent_improvement(best["p99_latency_ms"], qubo["p99_latency_ms"])
                    ),
                    "starvation_reduction": rounded(best["starvation_count"] - qubo["starvation_count"]),
                    "worker_fairness_delta": rounded(
                        qubo["worker_utilization_fairness_jain_index"]
                        - best["worker_utilization_fairness_jain_index"]
                    ),
                    "event_fairness_delta": rounded(
                        qubo["event_count_fairness_jain_index"]
                        - best["event_count_fairness_jain_index"]
                    ),
                }
            )
    return comparisons


def summarize_design_points(
    per_seed: list[dict[str, Any]], bootstrap_resamples: int, analysis_seed: int
) -> list[dict[str, Any]]:
    grouped = group_by(per_seed, ("design_id",))
    summaries = []
    for design_id, varied_factor, factor_value in DESIGN_POINTS:
        rows = grouped[(design_id,)]
        gaps = [float(row["qubo_gap_vs_best_classical_pct"]) for row in rows]
        critical = [float(row["critical_deadline_delta"]) for row in rows]
        p99 = [float(row["p99_improvement_pct"]) for row in rows]
        starvation = [float(row["starvation_reduction"]) for row in rows]
        worker_fairness = [float(row["worker_fairness_delta"]) for row in rows]
        event_fairness = [float(row["event_fairness_delta"]) for row in rows]
        gap_ci = bootstrap_ci(gaps, mean, bootstrap_resamples, f"{analysis_seed}|gap|{design_id}")
        critical_ci = bootstrap_ci(
            critical, mean, bootstrap_resamples, f"{analysis_seed}|critical|{design_id}"
        )
        p99_ci = bootstrap_ci(p99, mean, bootstrap_resamples, f"{analysis_seed}|p99|{design_id}")
        summaries.append(
            {
                "design_id": design_id,
                "varied_factor": varied_factor,
                "factor_value": factor_value,
                "critical_ratio": rows[0]["critical_ratio"],
                "burst_size": rows[0]["burst_size"],
                "target_utilization": rows[0]["target_utilization"],
                "batch_size": rows[0]["batch_size"],
                "pairs": len(rows),
                "qubo_wins": sum(row["qubo_outcome"] == "win" for row in rows),
                "qubo_losses": sum(row["qubo_outcome"] == "loss" for row in rows),
                "ties": sum(row["qubo_outcome"] == "tie" for row in rows),
                "within_5pct": sum(bool(row["qubo_within_5pct"]) for row in rows),
                "mean_gap_vs_best_classical_pct": rounded(mean(gaps)),
                "median_gap_vs_best_classical_pct": rounded(median(gaps)),
                "gap_ci95_low": rounded(gap_ci[0]),
                "gap_ci95_high": rounded(gap_ci[1]),
                "mean_critical_deadline_delta": rounded(mean(critical)),
                "critical_delta_ci95_low": rounded(critical_ci[0]),
                "critical_delta_ci95_high": rounded(critical_ci[1]),
                "mean_p99_improvement_pct": rounded(mean(p99)),
                "p99_improvement_ci95_low": rounded(p99_ci[0]),
                "p99_improvement_ci95_high": rounded(p99_ci[1]),
                "mean_starvation_reduction": rounded(mean(starvation)),
                "mean_worker_fairness_delta": rounded(mean(worker_fairness)),
                "mean_event_fairness_delta": rounded(mean(event_fairness)),
            }
        )
    return summaries


def build_factor_frontier(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_design = {row["design_id"]: row for row in summaries}
    design_by_factor_value = {
        (factor, normalize_factor_value(value)): design_id
        for design_id, factor, value in DESIGN_POINTS
        if factor != "baseline"
    }
    rows = []
    for factor, values in FACTOR_VALUES.items():
        baseline_value = BASELINE_CONFIG[factor]
        for value in values:
            design_id = (
                "baseline"
                if normalize_factor_value(value) == normalize_factor_value(baseline_value)
                else design_by_factor_value[(factor, normalize_factor_value(value))]
            )
            summary = by_design[design_id]
            rows.append(
                {
                    "factor": factor,
                    "factor_value": value,
                    "is_baseline": design_id == "baseline",
                    "design_id": design_id,
                    "qubo_wins": summary["qubo_wins"],
                    "within_5pct": summary["within_5pct"],
                    "mean_gap_vs_best_classical_pct": summary["mean_gap_vs_best_classical_pct"],
                    "gap_ci95_low": summary["gap_ci95_low"],
                    "gap_ci95_high": summary["gap_ci95_high"],
                    "mean_critical_deadline_delta": summary["mean_critical_deadline_delta"],
                    "mean_p99_improvement_pct": summary["mean_p99_improvement_pct"],
                }
            )
    return rows


def summarize_classical_selections(per_seed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped = group_by(per_seed, ("design_id",))
    rows = []
    for design_id, _, _ in DESIGN_POINTS:
        counts = Counter(row["best_classical_strategy"] for row in grouped[(design_id,)])
        for strategy in CLASSICAL_STRATEGIES:
            rows.append(
                {"design_id": design_id, "classical_strategy": strategy, "selection_count": counts[strategy]}
            )
    return rows


def build_batch_size_pairs(
    indexed: dict[tuple[str, int, str], dict[str, Any]],
) -> list[dict[str, Any]]:
    rows = []
    for candidate_size in (2, 3):
        design_id = f"batch_size_{candidate_size}"
        for seed in SEEDS:
            baseline = indexed[("baseline", seed, FULL_QUBO)]
            candidate = indexed[(design_id, seed, FULL_QUBO)]
            rows.append(
                {
                    "candidate_batch_size": candidate_size,
                    "reference_batch_size": 4,
                    "seed": seed,
                    "candidate_objective": rounded(candidate[PRIMARY_METRIC]),
                    "reference_objective": rounded(baseline[PRIMARY_METRIC]),
                    "candidate_minus_reference": rounded(candidate[PRIMARY_METRIC] - baseline[PRIMARY_METRIC]),
                    "candidate_improvement_pct": rounded(
                        percent_improvement(baseline[PRIMARY_METRIC], candidate[PRIMARY_METRIC])
                    ),
                    "candidate_outcome": outcome(candidate[PRIMARY_METRIC], baseline[PRIMARY_METRIC]),
                    "critical_deadline_delta": rounded(
                        candidate["critical_deadline_hit_rate"] - baseline["critical_deadline_hit_rate"]
                    ),
                    "p99_improvement_pct": rounded(
                        percent_improvement(baseline["p99_latency_ms"], candidate["p99_latency_ms"])
                    ),
                }
            )
    return rows


def summarize_batch_size_pairs(
    pairs: list[dict[str, Any]], bootstrap_resamples: int, analysis_seed: int
) -> list[dict[str, Any]]:
    grouped = group_by(pairs, ("candidate_batch_size",))
    summaries = []
    for size in (2, 3):
        rows = grouped[(size,)]
        improvements = [float(row["candidate_improvement_pct"]) for row in rows]
        critical = [float(row["critical_deadline_delta"]) for row in rows]
        p99 = [float(row["p99_improvement_pct"]) for row in rows]
        improvement_ci = bootstrap_ci(
            improvements, mean, bootstrap_resamples, f"{analysis_seed}|batch|{size}|objective"
        )
        summaries.append(
            {
                "candidate_batch_size": size,
                "reference_batch_size": 4,
                "pairs": len(rows),
                "candidate_wins": sum(row["candidate_outcome"] == "win" for row in rows),
                "candidate_losses": sum(row["candidate_outcome"] == "loss" for row in rows),
                "ties": sum(row["candidate_outcome"] == "tie" for row in rows),
                "mean_candidate_improvement_pct": rounded(mean(improvements)),
                "improvement_ci95_low": rounded(improvement_ci[0]),
                "improvement_ci95_high": rounded(improvement_ci[1]),
                "mean_critical_deadline_delta": rounded(mean(critical)),
                "mean_p99_improvement_pct": rounded(mean(p99)),
            }
        )
    return summaries


def normalize_factor_value(value: Any) -> str:
    return f"{float(value):.12g}"


def outcome(candidate: float, comparator: float) -> str:
    difference = candidate - comparator
    if abs(difference) <= TIE_TOLERANCE:
        return "tie"
    return "win" if difference < 0 else "loss"


def percent_improvement(baseline: float, candidate: float) -> float:
    return ((baseline - candidate) / max(abs(baseline), 1.0e-12)) * 100.0


def percent_gap(candidate: float, baseline: float) -> float:
    return ((candidate - baseline) / max(abs(baseline), 1.0e-12)) * 100.0


def bootstrap_ci(
    values: list[float], statistic: Callable[[list[float]], float], resamples: int, seed: str
) -> tuple[float, float]:
    rng = random.Random(seed)
    sample_size = len(values)
    estimates = []
    for _ in range(resamples):
        sample = [values[rng.randrange(sample_size)] for _ in range(sample_size)]
        estimates.append(statistic(sample))
    estimates.sort()
    return percentile(estimates, 0.025), percentile(estimates, 0.975)


def percentile(sorted_values: list[float], probability: float) -> float:
    if len(sorted_values) == 1:
        return sorted_values[0]
    position = probability * (len(sorted_values) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return sorted_values[lower]
    fraction = position - lower
    return sorted_values[lower] + fraction * (sorted_values[upper] - sorted_values[lower])


def group_by(rows: list[dict[str, Any]], keys: tuple[str, ...]) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[tuple(row[key] for key in keys)].append(row)
    return grouped


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def rounded(value: float) -> float:
    return round(float(value), 8)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"Refusing to write empty analysis table: {path}")
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_manifest(
    args: argparse.Namespace,
    per_seed: list[dict[str, Any]],
    summaries: list[dict[str, Any]],
    frontier: list[dict[str, Any]],
    batch_pairs: list[dict[str, Any]],
) -> None:
    input_path = args.input.resolve()
    try:
        input_label = input_path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        input_label = str(input_path)
    manifest = {
        "schema_version": "qubo-operating-frontier-analysis-v1",
        "input": input_label,
        "input_sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(),
        "analysis_seed": args.analysis_seed,
        "bootstrap_resamples": args.bootstrap_resamples,
        "primary_metric": PRIMARY_METRIC,
        "comparison_reference": "retrospective best classical strategy per seed",
        "seed_level_comparison_count": len(per_seed),
        "design_summary_count": len(summaries),
        "factor_frontier_count": len(frontier),
        "batch_size_pair_count": len(batch_pairs),
        "tie_tolerance": TIE_TOLERANCE,
        "inferential_tests": [],
    }
    (args.output / "analysis_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def write_summary(
    path: Path, summaries: list[dict[str, Any]], batch_summary: list[dict[str, Any]]
) -> None:
    lines = [
        "# QUBO Operating-Frontier Analysis",
        "",
        "## Scope",
        "",
        "- Validation seeds: 31 through 60.",
        "- Each non-baseline point changes one declared factor.",
        "- Negative objective gaps favor QUBO v1.",
        "- The best classical strategy is selected retrospectively per seed and is not an online policy.",
        "- Bootstrap intervals describe seed-to-seed uncertainty; no sensitivity point is promoted through post-hoc hypothesis testing.",
        "",
        "## Operating Frontier",
        "",
        "| design | factor | value | W/L/T | within 5% | mean gap % | 95% bootstrap CI | critical deadline delta | p99 improvement % |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |",
    ]
    for row in summaries:
        lines.append(
            f"| {row['design_id']} | {row['varied_factor']} | {row['factor_value']} | "
            f"{row['qubo_wins']}/{row['qubo_losses']}/{row['ties']} | {row['within_5pct']}/{row['pairs']} | "
            f"{row['mean_gap_vs_best_classical_pct']:.4f} | "
            f"[{row['gap_ci95_low']:.4f}, {row['gap_ci95_high']:.4f}] | "
            f"{row['mean_critical_deadline_delta']:.4f} | {row['mean_p99_improvement_pct']:.4f} |"
        )
    lines.extend(
        [
            "",
            "## Direct QUBO Batch-Size Comparison",
            "",
            "Batch-size comparisons reuse identical workload seeds and compare QUBO directly against the declared batch-size 4 reference.",
            "",
            "| candidate batch | W/L/T vs 4 | mean improvement % | 95% bootstrap CI | critical deadline delta | p99 improvement % |",
            "| ---: | ---: | ---: | --- | ---: | ---: |",
        ]
    )
    for row in batch_summary:
        lines.append(
            f"| {row['candidate_batch_size']} | {row['candidate_wins']}/{row['candidate_losses']}/{row['ties']} | "
            f"{row['mean_candidate_improvement_pct']:.4f} | "
            f"[{row['improvement_ci95_low']:.4f}, {row['improvement_ci95_high']:.4f}] | "
            f"{row['mean_critical_deadline_delta']:.4f} | {row['mean_p99_improvement_pct']:.4f} |"
        )
    lines.extend(
        [
            "",
            "## Interpretation Boundaries",
            "",
            "- Differences across workload factors locate an operating region; they do not isolate a universal causal threshold.",
            "- Only the batch-size sweep holds the generated workload fixed and supports a direct paired QUBO comparison.",
            "- These results evaluate a QUBO formulation solved exactly, not quantum hardware or quantum advantage.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
