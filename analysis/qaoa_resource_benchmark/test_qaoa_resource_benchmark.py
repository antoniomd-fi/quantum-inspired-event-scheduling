import copy
import unittest

from qaoa_resource_benchmark import (
    build_quadratic_program,
    canonical_quadratic_terms,
    connected_component_count,
    instance_problem_hash,
    interaction_graph_metrics,
    select_one_per_variable_count,
)


class QaoaResourceBenchmarkTest(unittest.TestCase):
    def test_selects_lexicographically_first_instance_per_size(self) -> None:
        instances = [
            {"instance_id": "b", "variable_count": 6},
            {"instance_id": "a", "variable_count": 6},
            {"instance_id": "c", "variable_count": 9},
        ]
        selected = select_one_per_variable_count(
            sorted(instances, key=lambda item: item["instance_id"])
        )
        self.assertEqual([row["instance_id"] for row in selected], ["a", "c"])

    def test_combines_duplicate_quadratic_terms(self) -> None:
        instance = {
            "quadratic": [
                {"left": 0, "right": 1, "coefficient": 2.0},
                {"left": 1, "right": 0, "coefficient": 3.0},
                {"left": 1, "right": 2, "coefficient": 4.0},
                {"left": 2, "right": 2, "coefficient": 9.0},
            ]
        }
        terms = canonical_quadratic_terms(instance)
        self.assertEqual(terms[(0, 1)]["coefficient"], 5.0)
        self.assertEqual(terms[(1, 2)]["coefficient"], 4.0)
        self.assertEqual(len(terms), 2)

    def test_folds_diagonal_quadratic_terms_into_linear_objective(self) -> None:
        class Objective:
            def __init__(self) -> None:
                self.arguments = None

            def minimize(self, **arguments) -> None:
                self.arguments = arguments

        class Problem:
            def __init__(self, name: str) -> None:
                self.name = name
                self.variables = []
                self.objective = Objective()

            def binary_var(self, name: str) -> None:
                self.variables.append(name)

            def minimize(self, **arguments) -> None:
                self.objective.minimize(**arguments)

        instance = {
            "instance_id": "diagonal",
            "constant": 0.0,
            "variables": [
                {"index": 0, "name": "x_0"},
                {"index": 1, "name": "x_1"},
            ],
            "linear": [
                {"index": 0, "coefficient": 2.0},
                {"index": 1, "coefficient": 3.0},
            ],
            "quadratic": [
                {"left": 0, "right": 0, "coefficient": 5.0},
                {"left": 0, "right": 1, "coefficient": 7.0},
            ],
        }
        problem = build_quadratic_program(Problem, instance)
        self.assertEqual(problem.objective.arguments["linear"], {"x_0": 7.0, "x_1": 3.0})
        self.assertEqual(problem.objective.arguments["quadratic"], {("x_0", "x_1"): 7.0})

    def test_calculates_interaction_graph_metrics(self) -> None:
        instance = {
            "variable_count": 4,
            "linear": [
                {"index": 0, "coefficient": 1.0},
                {"index": 1, "coefficient": 0.0},
            ],
            "quadratic": [
                {"left": 0, "right": 1, "coefficient": 2.0},
                {"left": 1, "right": 2, "coefficient": 3.0},
            ],
        }
        metrics = interaction_graph_metrics(instance)
        self.assertEqual(metrics["linear_term_count"], 1)
        self.assertEqual(metrics["quadratic_term_count"], 2)
        self.assertAlmostEqual(metrics["interaction_density"], 1 / 3)
        self.assertEqual(metrics["mean_interaction_degree"], 1.0)
        self.assertEqual(metrics["max_interaction_degree"], 2)
        self.assertEqual(metrics["connected_component_count"], 2)

    def test_counts_isolated_graph_components(self) -> None:
        adjacency = {0: {1}, 1: {0}, 2: set(), 3: set()}
        self.assertEqual(connected_component_count(adjacency), 3)

    def test_problem_hash_ignores_only_exact_solver_time(self) -> None:
        first = {
            "constant": 1.0,
            "exact_solution": {"objective_value": 2.0, "solver_time_ms": 3.0},
        }
        second = copy.deepcopy(first)
        second["exact_solution"]["solver_time_ms"] = 99.0
        self.assertEqual(instance_problem_hash([first]), instance_problem_hash([second]))
        second["constant"] = 2.0
        self.assertNotEqual(instance_problem_hash([first]), instance_problem_hash([second]))


if __name__ == "__main__":
    unittest.main()
