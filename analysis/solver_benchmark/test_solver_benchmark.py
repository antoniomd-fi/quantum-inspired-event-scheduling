import copy
import unittest

from solver_benchmark import (
    decode_objective,
    evaluate_qubo,
    instance_problem_hash,
    is_feasible,
    normalized_gap,
)


class SolverBenchmarkTest(unittest.TestCase):
    def test_evaluates_exported_qubo_terms(self) -> None:
        instance = {
            "constant": 3.0,
            "linear": [
                {"index": 0, "coefficient": -2.0},
                {"index": 1, "coefficient": 1.0},
            ],
            "quadratic": [{"left": 0, "right": 1, "coefficient": 4.0}],
        }
        self.assertEqual(evaluate_qubo(instance, [1, 0]), 1.0)
        self.assertEqual(evaluate_qubo(instance, [1, 1]), 6.0)

    def test_checks_exactly_one_worker_per_event(self) -> None:
        instance = {
            "events": [{"id": "e1"}, {"id": "e2"}],
            "variables": [
                {"index": 0, "event_id": "e1"},
                {"index": 1, "event_id": "e1"},
                {"index": 2, "event_id": "e2"},
                {"index": 3, "event_id": "e2"},
            ],
        }
        self.assertTrue(is_feasible(instance, [1, 0, 0, 1]))
        self.assertFalse(is_feasible(instance, [1, 1, 0, 1]))
        self.assertFalse(is_feasible(instance, [1, 0, 0, 0]))

    def test_decodes_batch_objective_in_priority_order(self) -> None:
        instance = {
            "events": [
                {
                    "id": "e1",
                    "type": "standard",
                    "arrival_time": 0,
                    "duration_ms": 10,
                    "priority": 1,
                    "deadline_ms": 100,
                },
                {
                    "id": "e2",
                    "type": "critical",
                    "arrival_time": 0,
                    "duration_ms": 10,
                    "priority": 10,
                    "deadline_ms": 100,
                },
            ],
            "workers": [{"id": "w1", "speed": 1.0}],
            "variables": [
                {"index": 0, "event_id": "e1", "worker_id": "w1"},
                {"index": 1, "event_id": "e2", "worker_id": "w1"},
            ],
            "state_before": {
                "availability": {"w1": 0},
                "busy_time": {"w1": 0},
            },
            "starvation_threshold_ms": 100,
            "metadata": {
                "objective_weights": {
                    "latency_ms": 1.0,
                    "waiting_time_ms": 1.0,
                    "deadline_overrun_ms": 0.0,
                    "critical_waiting_time_ms": 0.0,
                    "starvation_overrun_ms": 0.0,
                    "utilization_imbalance": 0.0,
                }
            },
        }
        weights = {
            "latency_ms": 1.0,
            "waiting_time_ms": 1.0,
            "deadline_overrun_ms": 0.0,
            "critical_waiting_time_ms": 0.0,
            "starvation_overrun_ms": 0.0,
            "utilization_imbalance": 0.0,
        }
        self.assertEqual(decode_objective(instance, [1, 1], weights), 40.0)

    def test_normalizes_only_floating_point_zero_gap(self) -> None:
        self.assertEqual(normalized_gap(100.0 + 1.0e-8, 100.0), 0.0)
        self.assertEqual(normalized_gap(101.0, 100.0), 1.0)

    def test_problem_hash_ignores_only_exact_solver_time(self) -> None:
        first = {"constant": 1.0, "exact_solution": {"objective_value": 2.0, "solver_time_ms": 3.0}}
        second = copy.deepcopy(first)
        second["exact_solution"]["solver_time_ms"] = 99.0

        self.assertEqual(instance_problem_hash([first]), instance_problem_hash([second]))

        second["constant"] = 2.0
        self.assertNotEqual(instance_problem_hash([first]), instance_problem_hash([second]))


if __name__ == "__main__":
    unittest.main()
