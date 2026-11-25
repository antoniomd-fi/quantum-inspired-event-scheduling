import unittest

from audit_qaoa_resource_pilot import audit_coverage


class PilotCoverageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.instances = {
            f"{prefix}{size}": {"variable_count": size}
            for prefix in ("b", "a")
            for size in (6, 9, 12, 15, 18)
        }
        self.rows = [
            {
                "instance_id": f"a{size}",
                "qaoa_reps": reps,
                "topology": topology,
                "transpiler_seed": "" if topology == "logical" else 7300,
            }
            for size in (6, 9, 12, 15, 18)
            for reps in (1, 2)
            for topology in ("logical", "full", "line", "heavy_hex")
        ]

    def test_accepts_the_frozen_matrix(self) -> None:
        audit_coverage(self.rows, self.instances, "test")

    def test_rejects_a_repeated_configuration_in_place_of_another(self) -> None:
        self.rows[-1] = dict(self.rows[-2])
        with self.assertRaisesRegex(ValueError, "configuration coverage"):
            audit_coverage(self.rows, self.instances, "test")

    def test_rejects_another_instance_of_the_same_size(self) -> None:
        self.rows[0]["instance_id"] = "b6"
        with self.assertRaisesRegex(ValueError, "configuration coverage"):
            audit_coverage(self.rows, self.instances, "test")

    def test_rejects_an_unexpected_seed(self) -> None:
        self.rows[-1]["transpiler_seed"] = 7301
        with self.assertRaisesRegex(ValueError, "configuration coverage"):
            audit_coverage(self.rows, self.instances, "test")
