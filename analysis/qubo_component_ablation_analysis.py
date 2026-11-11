#!/usr/bin/env python
"""Analyze the predeclared QUBO v1 component-ablation matrix."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Any, Callable, Iterable


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = REPO_ROOT / "results" / "raw" / "qubo_component_ablation_matrix" / "runs.csv"
DEFAULT_OUTPUT = REPO_ROOT / "results" / "processed" / "qubo_component_ablation"

PROFILES = [
    "burst_critical",
    "flooding_critical",
    "heterogeneous_pressure",
    "fairness_starvation",
]
LOADS = ["high", "overload"]
SEEDS = list(range(31, 61))
FULL_QUBO = "qubo_batch_exact_sequencing"
ABLATIONS = [
    "qubo_batch_exact_v1_arrival",
    "qubo_batch_exact_v1_no_sequencing",
    "qubo_batch_exact_v1_no_critical_pair",
]
QUBO_V0 = "qubo_batch_exact"
CLASSICAL_STRATEGIES = [
    "priority_aware",
    "deadline_aware_dispatch",
    "duration_aware_dispatch",
    "shortest_queue",
    "min_cost_greedy",
]
EXPECTED_STRATEGIES = [FULL_QUBO, *ABLATIONS, QUBO_V0, *CLASSICAL_STRATEGIES]
PRIMARY_METRIC = "objective_average_cost_per_event"
SECONDARY_METRICS = {
    "critical_deadline_hit_rate": "higher",
    "p99_latency_ms": "lower",
    "starvation_count": "lower",
    "worker_utilization_fairness_jain_index": "higher",
    "event_count_fairness_jain_index": "higher",
}
NUMERIC_METRICS = {PRIMARY_METRIC, *SECONDARY_METRICS.keys()}
TIE_TOLERANCE = 1.0e-9
DEFAULT_BOOTSTRAP_RESAMPLES = 10_000
DEFAULT_ANALYSIS_SEED = 20_261_110


def main() -> int:
    args = parse_args()
    rows = load_runs(args.input)
    validate_matrix(rows)
    args.output.mkdir(parents=True, exist_ok=True)

    indexed = index_runs(rows)
    paired_rows = build_primary_pairs(indexed)
    primary_rows = summarize_primary(
        paired_rows,
        bootstrap_resamples=args.bootstrap_resamples,
        analysis_seed=args.analysis_seed,
    )
    secondary_rows = summarize_secondary(
        indexed,
        bootstrap_resamples=args.bootstrap_resamples,
        analysis_seed=args.analysis_seed,
    )
    reference_rows = summarize_references(
        indexed,
        bootstrap_resamples=args.bootstrap_resamples,
        analysis_seed=args.analysis_seed,
    )

    write_csv(args.output / "paired_primary_runs.csv", paired_rows)
    write_csv(args.output / "primary_contrasts.csv", primary_rows)
    write_csv(args.output / "secondary_effects.csv", secondary_rows)
    write_csv(args.output / "reference_summary.csv", reference_rows)
    write_summary(args.output / "key_findings.md", primary_rows, reference_rows)
    write_manifest(args, primary_rows, secondary_rows, reference_rows)

    print(f"Validated runs: {len(rows)}")
    print(f"Primary paired rows: {len(paired_rows)}")
    print(f"Primary contrasts: {len(primary_rows)}")
    print(f"Secondary effect rows: {len(secondary_rows)}")
    print(f"Reference rows: {len(reference_rows)}")
    print(f"Output: {args.output}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--bootstrap-resamples",
        type=int,
        default=DEFAULT_BOOTSTRAP_RESAMPLES,
    )
    parser.add_argument("--analysis-seed", type=int, default=DEFAULT_ANALYSIS_SEED)
    args = parser.parse_args()

    if args.bootstrap_resamples <= 0:
        parser.error("--bootstrap-resamples must be positive")

    return args


def load_runs(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise SystemExit(f"Input matrix not found: {path}")

    with path.open(newline="", encoding="utf-8") as handle:
        rows = []

        for raw in csv.DictReader(handle):
            row: dict[str, Any] = dict(raw)
            row["seed"] = int(raw["seed"])

            for metric in NUMERIC_METRICS:
                row[metric] = float(raw[metric])

            rows.append(row)

    return rows


def validate_matrix(rows: list[dict[str, Any]]) -> None:
    expected_count = len(PROFILES) * len(LOADS) * len(SEEDS) * len(EXPECTED_STRATEGIES)

    if len(rows) != expected_count:
        raise ValueError(f"Expected {expected_count} rows, found {len(rows)}")

    keys = [run_key(row) for row in rows]

    if len(keys) != len(set(keys)):
        raise ValueError("The matrix contains duplicate experiment keys")

    assert_exact_set("profiles", (row["profile"] for row in rows), PROFILES)
    assert_exact_set("loads", (row["load_level"] for row in rows), LOADS)
    assert_exact_set("seeds", (row["seed"] for row in rows), SEEDS)
    assert_exact_set("strategies", (row["strategy"] for row in rows), EXPECTED_STRATEGIES)

    indexed_keys = set(keys)

    for profile in PROFILES:
        for load in LOADS:
            for seed in SEEDS:
                for strategy in EXPECTED_STRATEGIES:
                    key = (profile, load, seed, strategy)

                    if key not in indexed_keys:
                        raise ValueError(f"Missing experiment row: {key}")


def assert_exact_set(name: str, actual: Iterable[Any], expected: Iterable[Any]) -> None:
    actual_set = set(actual)
    expected_set = set(expected)

    if actual_set != expected_set:
        missing = sorted(expected_set - actual_set)
        extra = sorted(actual_set - expected_set)
        raise ValueError(f"Unexpected {name}: missing={missing}, extra={extra}")


def run_key(row: dict[str, Any]) -> tuple[str, str, int, str]:
    return row["profile"], row["load_level"], row["seed"], row["strategy"]


def index_runs(rows: list[dict[str, Any]]) -> dict[tuple[str, str, int, str], dict[str, Any]]:
    return {run_key(row): row for row in rows}


def build_primary_pairs(
    indexed: dict[tuple[str, str, int, str], dict[str, Any]],
) -> list[dict[str, Any]]:
    paired_rows = []

    for profile in PROFILES:
        for load in LOADS:
            for seed in SEEDS:
                full = indexed[(profile, load, seed, FULL_QUBO)]

                for ablation in ABLATIONS:
                    comparator = indexed[(profile, load, seed, ablation)]
                    full_value = full[PRIMARY_METRIC]
                    comparator_value = comparator[PRIMARY_METRIC]
                    difference = full_value - comparator_value
                    improvement_pct = percent_improvement(comparator_value, full_value)

                    paired_rows.append(
                        {
                            "profile": profile,
                            "load_level": load,
                            "seed": seed,
                            "ablation": ablation,
                            "full_value": rounded(full_value),
                            "ablation_value": rounded(comparator_value),
                            "full_minus_ablation": rounded(difference),
                            "full_improvement_pct": rounded(improvement_pct),
                            "outcome": outcome(full_value, comparator_value, lower_is_better=True),
                        }
                    )

    return paired_rows


def summarize_primary(
    paired_rows: list[dict[str, Any]],
    bootstrap_resamples: int,
    analysis_seed: int,
) -> list[dict[str, Any]]:
    grouped = group_by(paired_rows, ("profile", "load_level", "ablation"))
    summaries = []

    for profile in PROFILES:
        for load in LOADS:
            for ablation in ABLATIONS:
                group = grouped[(profile, load, ablation)]
                differences = [float(row["full_minus_ablation"]) for row in group]
                improvements = [float(row["full_improvement_pct"]) for row in group]
                wins = count_outcome(group, "win")
                losses = count_outcome(group, "loss")
                ties = count_outcome(group, "tie")
                difference_ci = bootstrap_ci(
                    differences,
                    mean,
                    bootstrap_resamples,
                    f"{analysis_seed}|primary-difference|{profile}|{load}|{ablation}",
                )
                improvement_ci = bootstrap_ci(
                    improvements,
                    mean,
                    bootstrap_resamples,
                    f"{analysis_seed}|primary-improvement|{profile}|{load}|{ablation}",
                )

                summaries.append(
                    {
                        "profile": profile,
                        "load_level": load,
                        "ablation": ablation,
                        "pairs": len(group),
                        "full_wins": wins,
                        "full_losses": losses,
                        "ties": ties,
                        "mean_full_minus_ablation": rounded(mean(differences)),
                        "median_full_minus_ablation": rounded(median(differences)),
                        "mean_difference_ci95_low": rounded(difference_ci[0]),
                        "mean_difference_ci95_high": rounded(difference_ci[1]),
                        "mean_full_improvement_pct": rounded(mean(improvements)),
                        "median_full_improvement_pct": rounded(median(improvements)),
                        "mean_improvement_ci95_low": rounded(improvement_ci[0]),
                        "mean_improvement_ci95_high": rounded(improvement_ci[1]),
                        "sign_test_p": sign_test_p(wins, losses),
                    }
                )

    return add_holm_adjustment(summaries)


def summarize_secondary(
    indexed: dict[tuple[str, str, int, str], dict[str, Any]],
    bootstrap_resamples: int,
    analysis_seed: int,
) -> list[dict[str, Any]]:
    rows = []

    for profile in PROFILES:
        for load in LOADS:
            for ablation in ABLATIONS:
                for metric, direction in SECONDARY_METRICS.items():
                    raw_differences = []
                    adjusted_improvements = []

                    for seed in SEEDS:
                        full_value = indexed[(profile, load, seed, FULL_QUBO)][metric]
                        ablation_value = indexed[(profile, load, seed, ablation)][metric]
                        raw_difference = full_value - ablation_value
                        adjusted = raw_difference if direction == "higher" else -raw_difference
                        raw_differences.append(raw_difference)
                        adjusted_improvements.append(adjusted)

                    ci_low, ci_high = bootstrap_ci(
                        adjusted_improvements,
                        mean,
                        bootstrap_resamples,
                        f"{analysis_seed}|secondary|{profile}|{load}|{ablation}|{metric}",
                    )

                    rows.append(
                        {
                            "profile": profile,
                            "load_level": load,
                            "ablation": ablation,
                            "metric": metric,
                            "preferred_direction": direction,
                            "pairs": len(SEEDS),
                            "mean_full_minus_ablation": rounded(mean(raw_differences)),
                            "median_full_minus_ablation": rounded(median(raw_differences)),
                            "mean_direction_adjusted_improvement": rounded(
                                mean(adjusted_improvements)
                            ),
                            "median_direction_adjusted_improvement": rounded(
                                median(adjusted_improvements)
                            ),
                            "adjusted_mean_ci95_low": rounded(ci_low),
                            "adjusted_mean_ci95_high": rounded(ci_high),
                            "full_better_count": count_signed(adjusted_improvements, "positive"),
                            "full_worse_count": count_signed(adjusted_improvements, "negative"),
                            "ties": count_signed(adjusted_improvements, "zero"),
                        }
                    )

    return rows


def summarize_references(
    indexed: dict[tuple[str, str, int, str], dict[str, Any]],
    bootstrap_resamples: int,
    analysis_seed: int,
) -> list[dict[str, Any]]:
    rows = []

    for profile in PROFILES:
        for load in LOADS:
            v0_improvements = []
            classical_gaps = []
            critical_deltas = []
            p99_improvements = []
            v0_wins = 0
            classical_wins = 0
            within_five_pct = 0

            for seed in SEEDS:
                full = indexed[(profile, load, seed, FULL_QUBO)]
                v0 = indexed[(profile, load, seed, QUBO_V0)]
                classical = [indexed[(profile, load, seed, strategy)] for strategy in CLASSICAL_STRATEGIES]
                best_classical = min(classical, key=lambda row: row[PRIMARY_METRIC])
                v0_improvement = percent_improvement(v0[PRIMARY_METRIC], full[PRIMARY_METRIC])
                classical_gap = percent_gap(full[PRIMARY_METRIC], best_classical[PRIMARY_METRIC])

                v0_improvements.append(v0_improvement)
                classical_gaps.append(classical_gap)
                critical_deltas.append(
                    full["critical_deadline_hit_rate"]
                    - best_classical["critical_deadline_hit_rate"]
                )
                p99_improvements.append(
                    percent_improvement(best_classical["p99_latency_ms"], full["p99_latency_ms"])
                )
                v0_wins += full[PRIMARY_METRIC] < v0[PRIMARY_METRIC] - TIE_TOLERANCE
                classical_wins += (
                    full[PRIMARY_METRIC] < best_classical[PRIMARY_METRIC] - TIE_TOLERANCE
                )
                within_five_pct += classical_gap <= 5.0

            v0_ci = bootstrap_ci(
                v0_improvements,
                mean,
                bootstrap_resamples,
                f"{analysis_seed}|reference-v0|{profile}|{load}",
            )
            classical_ci = bootstrap_ci(
                classical_gaps,
                mean,
                bootstrap_resamples,
                f"{analysis_seed}|reference-classical|{profile}|{load}",
            )

            rows.append(
                {
                    "profile": profile,
                    "load_level": load,
                    "pairs": len(SEEDS),
                    "full_wins_vs_v0": v0_wins,
                    "mean_improvement_vs_v0_pct": rounded(mean(v0_improvements)),
                    "improvement_vs_v0_ci95_low": rounded(v0_ci[0]),
                    "improvement_vs_v0_ci95_high": rounded(v0_ci[1]),
                    "full_wins_vs_retrospective_best_classical": classical_wins,
                    "full_within_5pct_best_classical": within_five_pct,
                    "mean_gap_vs_retrospective_best_classical_pct": rounded(
                        mean(classical_gaps)
                    ),
                    "classical_gap_ci95_low": rounded(classical_ci[0]),
                    "classical_gap_ci95_high": rounded(classical_ci[1]),
                    "mean_critical_delta_vs_objective_best_classical": rounded(
                        mean(critical_deltas)
                    ),
                    "mean_p99_improvement_vs_objective_best_classical_pct": rounded(
                        mean(p99_improvements)
                    ),
                }
            )

    return rows


def add_holm_adjustment(rows: list[dict[str, Any]], alpha: float = 0.05) -> list[dict[str, Any]]:
    ordered = sorted(enumerate(rows), key=lambda item: item[1]["sign_test_p"])
    adjusted = [1.0] * len(rows)
    running_max = 0.0

    for rank, (original_index, row) in enumerate(ordered):
        scaled = min(1.0, row["sign_test_p"] * (len(rows) - rank))
        running_max = max(running_max, scaled)
        adjusted[original_index] = running_max

    return [
        {
            **row,
            "holm_adjusted_p": rounded(adjusted[index]),
            "holm_reject_0_05": adjusted[index] <= alpha,
        }
        for index, row in enumerate(rows)
    ]


def bootstrap_ci(
    values: list[float],
    statistic: Callable[[list[float]], float],
    resamples: int,
    seed: str,
) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0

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


def sign_test_p(wins: int, losses: int) -> float:
    trials = wins + losses

    if trials == 0:
        return 1.0

    tail = min(wins, losses)
    cumulative = sum(math.comb(trials, index) for index in range(tail + 1)) / (2**trials)
    return min(1.0, 2.0 * cumulative)


def outcome(full: float, comparator: float, lower_is_better: bool) -> str:
    difference = full - comparator

    if abs(difference) <= TIE_TOLERANCE:
        return "tie"

    if lower_is_better:
        return "win" if difference < 0 else "loss"

    return "win" if difference > 0 else "loss"


def percent_improvement(baseline: float, candidate: float) -> float:
    return ((baseline - candidate) / max(abs(baseline), 1.0e-12)) * 100.0


def percent_gap(candidate: float, baseline: float) -> float:
    return ((candidate - baseline) / max(abs(baseline), 1.0e-12)) * 100.0


def group_by(
    rows: list[dict[str, Any]], keys: tuple[str, ...]
) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)

    for row in rows:
        grouped[tuple(row[key] for key in keys)].append(row)

    return grouped


def count_outcome(rows: list[dict[str, Any]], value: str) -> int:
    return sum(row["outcome"] == value for row in rows)


def count_signed(values: list[float], target: str) -> int:
    if target == "positive":
        return sum(value > TIE_TOLERANCE for value in values)
    if target == "negative":
        return sum(value < -TIE_TOLERANCE for value in values)
    return sum(abs(value) <= TIE_TOLERANCE for value in values)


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
    primary_rows: list[dict[str, Any]],
    secondary_rows: list[dict[str, Any]],
    reference_rows: list[dict[str, Any]],
) -> None:
    input_path = args.input.resolve()

    try:
        input_label = input_path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        input_label = str(input_path)

    manifest = {
        "schema_version": "qubo-component-ablation-analysis-v1",
        "input": input_label,
        "input_sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(),
        "analysis_seed": args.analysis_seed,
        "bootstrap_resamples": args.bootstrap_resamples,
        "primary_metric": PRIMARY_METRIC,
        "primary_contrast_count": len(primary_rows),
        "holm_family_size": len(primary_rows),
        "secondary_effect_count": len(secondary_rows),
        "reference_summary_count": len(reference_rows),
        "tie_tolerance": TIE_TOLERANCE,
    }
    (args.output / "analysis_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def write_summary(
    path: Path,
    primary_rows: list[dict[str, Any]],
    reference_rows: list[dict[str, Any]],
) -> None:
    rejected = sum(bool(row["holm_reject_0_05"]) for row in primary_rows)
    lines = [
        "# QUBO v1 Component Ablation Analysis",
        "",
        "## Scope",
        "",
        "- Validation seeds: 31 through 60.",
        "- Primary metric: objective average cost per event.",
        "- Primary family: 24 paired sign tests with Holm correction.",
        "- Positive improvement percentages favor complete QUBO v1.",
        "- Secondary metrics are effect estimates with bootstrap intervals, not additional hypothesis tests.",
        f"- Holm-adjusted rejections at 0.05: {rejected}/{len(primary_rows)}.",
        "",
        "## Primary Contrasts",
        "",
        "| profile | load | ablation | W/L/T | mean improvement % | 95% bootstrap CI | raw p | Holm p | reject |",
        "| --- | --- | --- | ---: | ---: | --- | ---: | ---: | --- |",
    ]

    for row in primary_rows:
        lines.append(
            f"| {row['profile']} | {row['load_level']} | {row['ablation']} | "
            f"{row['full_wins']}/{row['full_losses']}/{row['ties']} | "
            f"{row['mean_full_improvement_pct']:.4f} | "
            f"[{row['mean_improvement_ci95_low']:.4f}, {row['mean_improvement_ci95_high']:.4f}] | "
            f"{format_p_value(row['sign_test_p'])} | "
            f"{format_p_value(row['holm_adjusted_p'])} | "
            f"{'yes' if row['holm_reject_0_05'] else 'no'} |"
        )

    lines.extend(
        [
            "",
            "## Descriptive References",
            "",
            "The best classical strategy is selected retrospectively for each seed and is therefore a demanding descriptive reference, not an online policy.",
            "",
            "| profile | load | wins vs v0 | improvement vs v0 % | wins vs best classical | within 5% | mean classical gap % |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )

    for row in reference_rows:
        lines.append(
            f"| {row['profile']} | {row['load_level']} | "
            f"{row['full_wins_vs_v0']}/{row['pairs']} | "
            f"{row['mean_improvement_vs_v0_pct']:.4f} | "
            f"{row['full_wins_vs_retrospective_best_classical']}/{row['pairs']} | "
            f"{row['full_within_5pct_best_classical']}/{row['pairs']} | "
            f"{row['mean_gap_vs_retrospective_best_classical_pct']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## Interpretation Boundaries",
            "",
            "- A non-significant sign test does not establish equality or absence of an effect.",
            "- Ablations identify the contribution of implemented components within this simulator; they do not establish quantum advantage.",
            "- Bootstrap intervals quantify seed-to-seed uncertainty for the generated workload family.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def format_p_value(value: float) -> str:
    if value < 0.000001:
        return f"{value:.3e}"

    return f"{value:.6f}"


if __name__ == "__main__":
    raise SystemExit(main())
