#!/usr/bin/env python3
"""Unit tests for the local QUBO solver analysis."""

import unittest

from local_qubo_solver_analysis import format_ms, percentile


class LocalQuboSolverAnalysisTest(unittest.TestCase):
    def test_percentile_interpolates_linearly(self) -> None:
        self.assertAlmostEqual(percentile([0.0, 10.0, 20.0, 30.0], 0.95), 28.5)

    def test_percentile_handles_one_value(self) -> None:
        self.assertEqual(percentile([7.0], 0.95), 7.0)

    def test_percentile_rejects_empty_input(self) -> None:
        with self.assertRaises(ValueError):
            percentile([], 0.95)

    def test_millisecond_formatting(self) -> None:
        self.assertEqual(format_ms(0.34), "0.34")
        self.assertEqual(format_ms(14.48), "14.5")
        self.assertEqual(format_ms(345.45), "345")
        self.assertEqual(format_ms(3566.88), "3.57k")


if __name__ == "__main__":
    unittest.main()
