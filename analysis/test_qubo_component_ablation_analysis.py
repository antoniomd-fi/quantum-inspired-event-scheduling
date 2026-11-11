import unittest

from qubo_component_ablation_analysis import add_holm_adjustment, percentile, sign_test_p


class QuboComponentAblationAnalysisTest(unittest.TestCase):
    def test_exact_two_sided_sign_test(self) -> None:
        self.assertEqual(sign_test_p(0, 0), 1.0)
        self.assertEqual(sign_test_p(5, 0), 0.0625)
        self.assertEqual(sign_test_p(4, 1), 0.375)

    def test_holm_adjustment_is_monotone_in_sorted_order(self) -> None:
        rows = [
            {"sign_test_p": 0.01},
            {"sign_test_p": 0.04},
            {"sign_test_p": 0.03},
        ]

        adjusted = add_holm_adjustment(rows)

        self.assertEqual([row["holm_adjusted_p"] for row in adjusted], [0.03, 0.06, 0.06])
        self.assertEqual(
            [row["holm_reject_0_05"] for row in adjusted],
            [True, False, False],
        )

    def test_percentile_uses_linear_interpolation(self) -> None:
        self.assertEqual(percentile([0.0, 10.0], 0.25), 2.5)
        self.assertEqual(percentile([5.0], 0.75), 5.0)


if __name__ == "__main__":
    unittest.main()
