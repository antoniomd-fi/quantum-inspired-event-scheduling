#!/usr/bin/env python3
"""Process the frozen local QUBO solver benchmark."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import median


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = REPO_ROOT / "results" / "raw" / "local_qubo_solver_benchmark" / "attempts.csv"
DEFAULT_OUTPUT = REPO_ROOT / "results" / "processed" / "local_qubo_solver_benchmark"
EXPECTED_VARIABLE_COUNTS = [6, 9, 12, 15, 18]
EXPECTED_PROFILES = [
    "burst_critical",
    "fairness_starvation",
    "flooding_critical",
    "heterogeneous_pressure",
]
EXPECTED_ATTEMPTS = 600
EXPECTED_INSTANCES = 120
EXPECTED_ATTEMPTS_PER_INSTANCE = 5


def main() -> int:
    args = parse_args()
    rows = load_attempts(args.attempts)
    validate_attempts(rows)
    args.output.mkdir(parents=True, exist_ok=True)

    by_size = summarize_by(rows, "variable_count", EXPECTED_VARIABLE_COUNTS)
    by_profile = summarize_by(rows, "profile", EXPECTED_PROFILES)
    write_csv(args.output / "variable_count_summary.csv", by_size)
    write_csv(args.output / "profile_summary.csv", by_profile)
    write_findings(args.output / "key_findings.md", by_size, by_profile)
    write_figures(args.output, by_size)
    write_manifest(args, rows, by_size, by_profile)

    print(f"Validated attempts: {len(rows)}")
    print(f"Validated instances: {len({row['instance_id'] for row in rows})}")
    print(f"Output: {args.output}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempts", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def load_attempts(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        raise SystemExit(f"Benchmark attempts not found: {path}")
    rows: list[dict[str, object]] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for raw in csv.DictReader(handle):
            rows.append(
                {
                    **raw,
                    "variable_count": int(raw["variable_count"]),
                    "num_reads": int(raw["num_reads"]),
                    "returned_reads": int(raw["returned_reads"]),
                    "feasible_reads": int(raw["feasible_reads"]),
                    "feasible_read_rate": float(raw["feasible_read_rate"]),
                    "has_feasible_sample": parse_bool(raw["has_feasible_sample"]),
                    "exact_recovered": parse_bool(raw["exact_recovered"]),
                    "relative_energy_gap": float(raw["relative_energy_gap"]),
                    "decoded_objective_gap_pct": float(raw["decoded_objective_gap_pct"]),
                    "sampling_ms": float(raw["sampling_ms"]),
                    "exact_solver_time_ms": float(raw["exact_solver_time_ms"]),
                }
            )
    return rows


def parse_bool(value: str) -> bool:
    if value == "True":
        return True
    if value == "False":
        return False
    raise ValueError(f"Unexpected boolean value: {value!r}")


def validate_attempts(rows: list[dict[str, object]]) -> None:
    if len(rows) != EXPECTED_ATTEMPTS:
        raise ValueError(f"Expected {EXPECTED_ATTEMPTS} attempts, found {len(rows)}")
    attempt_keys = [str(row["attempt_key"]) for row in rows]
    if len(attempt_keys) != len(set(attempt_keys)):
        raise ValueError("Duplicate attempt keys found")

    instances: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        instances[str(row["instance_id"])].append(row)
        if not bool(row["has_feasible_sample"]):
            raise ValueError(f"Attempt without a feasible sample: {row['attempt_key']}")
        if int(row["returned_reads"]) != int(row["num_reads"]):
            raise ValueError(f"Incomplete reads for attempt: {row['attempt_key']}")
    if len(instances) != EXPECTED_INSTANCES:
        raise ValueError(f"Expected {EXPECTED_INSTANCES} instances, found {len(instances)}")
    if any(len(attempts) != EXPECTED_ATTEMPTS_PER_INSTANCE for attempts in instances.values()):
        raise ValueError("Every instance must have exactly five solver attempts")

    assert_set("variable counts", (row["variable_count"] for row in rows), EXPECTED_VARIABLE_COUNTS)
    assert_set("profiles", (row["profile"] for row in rows), EXPECTED_PROFILES)
    size_counts = {size: len({str(row["instance_id"]) for row in rows if row["variable_count"] == size}) for size in EXPECTED_VARIABLE_COUNTS}
    if any(count != 24 for count in size_counts.values()):
        raise ValueError(f"Unexpected instance coverage by size: {size_counts}")


def assert_set(name: str, actual: object, expected: object) -> None:
    actual_set = set(actual)
    expected_set = set(expected)
    if actual_set != expected_set:
        raise ValueError(f"Unexpected {name}: {sorted(actual_set)}")


def summarize_by(
    rows: list[dict[str, object]], group_field: str, ordered_values: list[object]
) -> list[dict[str, object]]:
    output = []
    for group_value in ordered_values:
        group = [row for row in rows if row[group_field] == group_value]
        instances: dict[str, list[dict[str, object]]] = defaultdict(list)
        for row in group:
            instances[str(row["instance_id"])].append(row)

        attempt_energy_gaps = [100.0 * float(row["relative_energy_gap"]) for row in group]
        attempt_decoded_gaps = [float(row["decoded_objective_gap_pct"]) for row in group]
        best_energy_gaps = [min(100.0 * float(row["relative_energy_gap"]) for row in values) for values in instances.values()]
        best_decoded_gaps = [min(float(row["decoded_objective_gap_pct"]) for row in values) for values in instances.values()]
        exact_instances = sum(any(bool(row["exact_recovered"]) for row in values) for values in instances.values())
        feasible_reads = sum(int(row["feasible_reads"]) for row in group)
        returned_reads = sum(int(row["returned_reads"]) for row in group)

        output.append(
            {
                "group": group_value,
                "instance_count": len(instances),
                "attempt_count": len(group),
                "total_reads": returned_reads,
                "feasible_attempt_rate": mean([float(bool(row["has_feasible_sample"])) for row in group]),
                "feasible_read_rate": feasible_reads / returned_reads,
                "exact_attempt_count": sum(bool(row["exact_recovered"]) for row in group),
                "exact_attempt_rate": mean([float(bool(row["exact_recovered"])) for row in group]),
                "exact_instance_count": exact_instances,
                "exact_instance_rate": exact_instances / len(instances),
                "attempt_median_relative_energy_gap_pct": median(attempt_energy_gaps),
                "attempt_p95_relative_energy_gap_pct": percentile(attempt_energy_gaps, 0.95),
                "best_instance_median_relative_energy_gap_pct": median(best_energy_gaps),
                "best_instance_p95_relative_energy_gap_pct": percentile(best_energy_gaps, 0.95),
                "best_instance_max_relative_energy_gap_pct": max(best_energy_gaps),
                "attempt_median_decoded_gap_pct": median(attempt_decoded_gaps),
                "attempt_p95_decoded_gap_pct": percentile(attempt_decoded_gaps, 0.95),
                "best_instance_median_decoded_gap_pct": median(best_decoded_gaps),
                "best_instance_p95_decoded_gap_pct": percentile(best_decoded_gaps, 0.95),
                "median_sampling_ms": median(float(row["sampling_ms"]) for row in group),
                "p95_sampling_ms": percentile([float(row["sampling_ms"]) for row in group], 0.95),
                "median_exact_solver_ms": median(float(row["exact_solver_time_ms"]) for row in group),
                "p95_exact_solver_ms": percentile([float(row["exact_solver_time_ms"]) for row in group], 0.95),
            }
        )
    return output


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def percentile(values: list[float], probability: float) -> float:
    if not values:
        raise ValueError("Cannot compute a percentile of an empty sequence")
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: format_csv(value) for key, value in row.items()})


def format_csv(value: object) -> object:
    if isinstance(value, float):
        return f"{value:.8f}".rstrip("0").rstrip(".")
    return value


def write_findings(path: Path, by_size: list[dict[str, object]], by_profile: list[dict[str, object]]) -> None:
    total_attempts = sum(int(row["attempt_count"]) for row in by_size)
    exact_attempts = sum(int(row["exact_attempt_count"]) for row in by_size)
    total_instances = sum(int(row["instance_count"]) for row in by_size)
    exact_instances = sum(int(row["exact_instance_count"]) for row in by_size)
    size_18 = next(row for row in by_size if row["group"] == 18)
    best_profile = max(by_profile, key=lambda row: float(row["exact_instance_rate"]))
    worst_profile = min(by_profile, key=lambda row: float(row["exact_instance_rate"]))
    lines = [
        "# Local QUBO solver benchmark: key findings",
        "",
        f"- All {total_attempts} attempts and {sum(int(row['total_reads']) for row in by_size)} reads returned feasible assignments.",
        f"- Exact recovery occurred in {exact_attempts}/{total_attempts} attempts ({100 * exact_attempts / total_attempts:.2f}%).",
        f"- At least one exact recovery occurred in {exact_instances}/{total_instances} instances ({100 * exact_instances / total_instances:.2f}%).",
        f"- At 18 variables, the best-of-five median energy gap was {float(size_18['best_instance_median_relative_energy_gap_pct']):.3f}%, while the maximum was {float(size_18['best_instance_max_relative_energy_gap_pct']):.2f}%.",
        f"- Instance-level exact recovery was highest for `{best_profile['group']}` ({int(best_profile['exact_instance_count'])}/{int(best_profile['instance_count'])}) and lowest for `{worst_profile['group']}` ({int(worst_profile['exact_instance_count'])}/{int(worst_profile['instance_count'])}).",
        "- Runtime comparisons are descriptive because exact enumeration and simulated annealing use different implementations and execution environments.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_figures(output: Path, rows: list[dict[str, object]]) -> None:
    labels = {
        "es": {
            "recovery_title": "Recuperación del óptimo exacto por tamaño",
            "recovery_y": "Tasa de recuperación",
            "attempt": "Por intento",
            "instance": "Por instancia (mejor de cinco)",
            "runtime_title": "Escalamiento temporal de los resolvedores locales",
            "runtime_y": "Mediana del tiempo (ms, escala logarítmica)",
            "exact": "Enumeración exacta",
            "annealing": "Simulated annealing",
            "x": "Número de variables binarias",
        },
        "en": {
            "recovery_title": "Exact optimum recovery by problem size",
            "recovery_y": "Recovery rate",
            "attempt": "Per attempt",
            "instance": "Per instance (best of five)",
            "runtime_title": "Local solver runtime scaling",
            "runtime_y": "Median time (ms, logarithmic scale)",
            "exact": "Exact enumeration",
            "annealing": "Simulated annealing",
            "x": "Number of binary variables",
        },
    }
    for language, text in labels.items():
        figure_dir = output / "figures" / language
        figure_dir.mkdir(parents=True, exist_ok=True)
        (figure_dir / "solver_exact_recovery_by_size.svg").write_text(
            recovery_svg(rows, text), encoding="utf-8"
        )
        (figure_dir / "solver_runtime_scaling.svg").write_text(
            runtime_svg(rows, text), encoding="utf-8"
        )


def recovery_svg(rows: list[dict[str, object]], text: dict[str, str]) -> str:
    width, height = 1120, 660
    left, right, top, bottom = 100, 1080, 95, 535
    plot_width, plot_height = right - left, bottom - top
    parts = svg_header(width, height, text["recovery_title"])
    for tick in range(0, 101, 20):
        y = bottom - plot_height * tick / 100
        parts += line(left, y, right, y, "#dfe5ea")
        parts += svg_text(left - 14, y + 5, f"{tick}%", 12, anchor="end")
    parts += line(left, bottom, right, bottom, "#17212b", 1.4)
    group_width = plot_width / len(rows)
    bar_width = 54
    for index, row in enumerate(rows):
        center = left + group_width * (index + 0.5)
        values = [float(row["exact_attempt_rate"]), float(row["exact_instance_rate"])]
        for offset, value, color in zip((-bar_width / 2, bar_width / 2), values, ("#32679b", "#21745f")):
            x = center + offset - bar_width / 2
            y = bottom - plot_height * value
            parts += rect(x, y, bar_width, bottom - y, color)
            parts += svg_text(x + bar_width / 2, y - 9, f"{100 * value:.0f}%", 12)
        parts += svg_text(center, bottom + 31, str(row["group"]), 13)
    parts += svg_text((left + right) / 2, height - 28, text["x"], 15)
    parts += rotated_text(28, (top + bottom) / 2, text["recovery_y"])
    parts += legend(715, 62, [("#32679b", text["attempt"]), ("#21745f", text["instance"])])
    return parts + "</svg>\n"


def runtime_svg(rows: list[dict[str, object]], text: dict[str, str]) -> str:
    width, height = 1120, 660
    left, right, top, bottom = 105, 1080, 95, 535
    minimum, maximum = 0.1, 10000.0
    log_min, log_max = math.log10(minimum), math.log10(maximum)

    def y_position(value: float) -> float:
        return bottom - (math.log10(value) - log_min) / (log_max - log_min) * (bottom - top)

    parts = svg_header(width, height, text["runtime_title"])
    for value in (0.1, 1, 10, 100, 1000, 10000):
        y = y_position(value)
        parts += line(left, y, right, y, "#dfe5ea")
        parts += svg_text(left - 14, y + 5, format_ms(value), 12, anchor="end")
    parts += line(left, bottom, right, bottom, "#17212b", 1.4)
    x_values = [left + (right - left) * index / (len(rows) - 1) for index in range(len(rows))]
    series = [
        ("median_sampling_ms", "#21745f", text["annealing"]),
        ("median_exact_solver_ms", "#a33d3f", text["exact"]),
    ]
    for field, color, _ in series:
        points = [(x, y_position(float(row[field]))) for x, row in zip(x_values, rows)]
        parts += polyline(points, color)
        for (x, y), row in zip(points, rows):
            value = float(row[field])
            parts += circle(x, y, 5.5, color)
            label_y = y + 22 if field == "median_sampling_ms" else y - 12
            parts += svg_text(x, label_y, format_ms(value), 11)
    for x, row in zip(x_values, rows):
        parts += svg_text(x, bottom + 31, str(row["group"]), 13)
    parts += svg_text((left + right) / 2, height - 28, text["x"], 15)
    parts += rotated_text(28, (top + bottom) / 2, text["runtime_y"])
    parts += legend(770, 62, [(color, label) for _, color, label in series])
    return parts + "</svg>\n"


def svg_header(width: int, height: int, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">\n'
        '<rect width="100%" height="100%" fill="#ffffff"/>\n'
        + svg_text(width / 2, 40, title, 23, weight=700)
    )


def svg_text(x: float, y: float, value: str, size: int, anchor: str = "middle", weight: int = 400) -> str:
    return f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="{anchor}" font-family="Arial, sans-serif" font-size="{size}" font-weight="{weight}" fill="#17212b">{html.escape(value)}</text>\n'


def rotated_text(x: float, y: float, value: str) -> str:
    return f'<text x="{x}" y="{y:.2f}" transform="rotate(-90 {x} {y:.2f})" text-anchor="middle" font-family="Arial, sans-serif" font-size="15" fill="#17212b">{html.escape(value)}</text>\n'


def line(x1: float, y1: float, x2: float, y2: float, color: str, width: float = 1.0) -> str:
    return f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{color}" stroke-width="{width}"/>\n'


def rect(x: float, y: float, width: float, height: float, color: str) -> str:
    return f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" height="{height:.2f}" rx="2" fill="{color}"/>\n'


def circle(x: float, y: float, radius: float, color: str) -> str:
    return f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius}" fill="{color}"/>\n'


def polyline(points: list[tuple[float, float]], color: str) -> str:
    value = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
    return f'<polyline points="{value}" fill="none" stroke="{color}" stroke-width="3"/>\n'


def legend(x: float, y: float, entries: list[tuple[str, str]]) -> str:
    parts = ""
    cursor = x
    for color, label in entries:
        parts += rect(cursor, y - 13, 18, 13, color)
        parts += svg_text(cursor + 26, y - 2, label, 12, anchor="start")
        cursor += 30 + max(120, len(label) * 7)
    return parts


def format_ms(value: float) -> str:
    if value < 1:
        return f"{value:.2f}"
    if value < 100:
        return f"{value:.1f}"
    if value < 1000:
        return f"{value:.0f}"
    return f"{value / 1000:.2f}k"


def write_manifest(
    args: argparse.Namespace,
    rows: list[dict[str, object]],
    by_size: list[dict[str, object]],
    by_profile: list[dict[str, object]],
) -> None:
    manifest = {
        "schema_version": 1,
        "source": str(args.attempts.resolve().relative_to(REPO_ROOT)),
        "source_sha256": sha256(args.attempts),
        "attempt_count": len(rows),
        "instance_count": len({str(row["instance_id"]) for row in rows}),
        "variable_count_rows": len(by_size),
        "profile_rows": len(by_profile),
        "figure_languages": ["es", "en"],
    }
    (args.output / "analysis_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
