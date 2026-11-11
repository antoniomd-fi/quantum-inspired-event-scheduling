import unittest

from qubo_operating_frontier_analysis import build_factor_frontier, outcome, percent_gap


class QuboOperatingFrontierAnalysisTest(unittest.TestCase):
    def test_percent_gap_uses_classical_reference(self) -> None:
        self.assertEqual(percent_gap(90.0, 100.0), -10.0)
        self.assertEqual(percent_gap(110.0, 100.0), 10.0)

    def test_lower_objective_is_a_win(self) -> None:
        self.assertEqual(outcome(90.0, 100.0), "win")
        self.assertEqual(outcome(110.0, 100.0), "loss")
        self.assertEqual(outcome(100.0, 100.0), "tie")

    def test_frontier_reuses_one_baseline_for_each_factor_view(self) -> None:
        design_ids = [
            "baseline",
            "critical_ratio_0p16",
            "critical_ratio_0p24",
            "critical_ratio_0p40",
            "burst_size_6",
            "burst_size_9",
            "burst_size_15",
            "target_utilization_0p85",
            "target_utilization_1p05",
            "target_utilization_1p15",
            "batch_size_2",
            "batch_size_3",
        ]
        summaries = [
            {
                "design_id": design_id,
                "qubo_wins": 0,
                "within_5pct": 0,
                "mean_gap_vs_best_classical_pct": 0.0,
                "gap_ci95_low": 0.0,
                "gap_ci95_high": 0.0,
                "mean_critical_deadline_delta": 0.0,
                "mean_p99_improvement_pct": 0.0,
            }
            for design_id in design_ids
        ]
        frontier = build_factor_frontier(summaries)
        self.assertEqual(len(frontier), 15)
        self.assertEqual(sum(row["is_baseline"] for row in frontier), 4)
        self.assertEqual(sum(row["design_id"] == "baseline" for row in frontier), 4)


if __name__ == "__main__":
    unittest.main()
