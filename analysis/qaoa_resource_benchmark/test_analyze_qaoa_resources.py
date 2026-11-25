import unittest

from analyze_qaoa_resources import METRICS, aggregate, paired_comparisons, summarize_instances


def raw_row(instance_id, reps, topology, seed, value):
    return {
        "instance_id": instance_id,
        "profile": "test",
        "variable_count": 6,
        "qaoa_reps": reps,
        "topology": topology,
        "transpiler_seed": seed,
        "success": True,
        **dict.fromkeys(METRICS, value),
    }


class AnalyzeQaoaResourcesTest(unittest.TestCase):
    def test_each_instance_contributes_once_and_seed_ranges_are_retained(self):
        rows = [raw_row("a", 1, "line", seed, value) for seed, value in enumerate((1, 4, 50))]
        rows.extend(raw_row("b", 1, "line", seed, 10) for seed in range(3))
        per_instance = summarize_instances(rows)
        metric = "two_qubit_gate_count"
        self.assertEqual(per_instance[0][f"{metric}_median"], 4)
        self.assertEqual(per_instance[0][f"{metric}_min"], 1)
        self.assertEqual(per_instance[0][f"{metric}_max"], 50)
        summary = aggregate(per_instance)[0]
        self.assertEqual(summary["instance_count"], 2)
        self.assertEqual(summary["compilation_count"], 6)
        self.assertEqual(summary[f"{metric}_median"], 7)
        self.assertEqual(summary[f"{metric}_max"], 10)
        self.assertEqual(summary[f"{metric}_max_across_seeds"], 50)

    def test_pairs_each_configuration_with_its_own_baseline(self):
        rows = [
            raw_row("a", 1, "logical", "", 4),
            raw_row("a", 1, "line", 7301, 8),
            raw_row("a", 2, "logical", "", 5),
            raw_row("a", 2, "line", 7301, 24),
        ]
        pairs = paired_comparisons(summarize_instances(rows))
        ratios = {
            (row["qaoa_reps"], row["topology"], row["comparison"]): row["circuit_depth_ratio"]
            for row in pairs
        }
        self.assertEqual(ratios[(2, "line", "vs_p1")], 3)
        self.assertEqual(ratios[(2, "line", "vs_logical")], 4.8)
