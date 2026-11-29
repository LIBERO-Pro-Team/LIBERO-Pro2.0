"""Geometry repairs must preserve declared open articulation states."""
from types import SimpleNamespace
import unittest

import numpy as np

from test_nonphysical_perturbation_runtime import ASSET_ROOT, PARSER, PUBLISHED_BDDL_ROOT, RUNTIME


class InitialOpenArticulationTests(unittest.TestCase):
    def restore(self, position, limits, *, params=None, target="cabinet", joint_type=2):
        plan = RUNTIME.ExecutionPlan(
            case_id="S07", schedule="static", operator="geometry_variant",
            variant="functional_part_geometry", targets=(target,), references=(),
            mechanisms=("geometry",), assets=(),
            params={"task_local_geometry_repair": True, **(params or {})},
        )
        data = SimpleNamespace(qpos=np.array([position]), qvel=np.array([0.]))
        model = SimpleNamespace(
            joint_name2id=lambda name: 0, jnt_type=np.array([joint_type]),
            jnt_qposadr=np.array([0]), jnt_dofadr=np.array([0]),
            jnt_range=np.array([limits]),
        )
        env = SimpleNamespace(
            parsed_problem={"initial_state": [["open", "drawer_region"]]},
            object_sites_dict={"drawer_region": SimpleNamespace(
                parent_name="cabinet", joints=("drawer",))},
            sim=SimpleNamespace(model=model, data=data, forward=lambda: None),
        )
        RUNTIME._restore_geometry_initial_relations(env, plan)
        return data.qpos[0]

    def test_shortened_drawer_clips_to_full_open_physical_limit(self):
        actual = self.restore(-.150916, (-.1024, .0064))
        self.assertAlmostEqual(actual, -.1024)
        self.assertLess(actual, -.0896)

    def test_valid_open_position_is_preserved(self):
        self.assertAlmostEqual(self.restore(-.095, (-.1024, .0064)), -.095)

    def test_explicit_partial_position_is_preserved(self):
        params = {"initial_drawer_region": "drawer_region", "initial_drawer_position_m": -.09}
        self.assertAlmostEqual(self.restore(-.09, (-.144, .009), params=params), -.09)

    def test_positive_direction_drawer_clips_to_physical_limit(self):
        self.assertAlmostEqual(self.restore(.15, (-.0064, .1024)), .1024)

    def test_unselected_fixture_is_unchanged(self):
        self.assertAlmostEqual(self.restore(-.15, (-.1024, .0064), target="bowl"), -.15)

    def test_hinge_is_unchanged(self):
        self.assertAlmostEqual(self.restore(-1.8, (-2.1, 0.), joint_type=3), -1.8)

    def test_s09_initial_drawer_position_preserves_declared_open_state(self):
        path = next((PUBLISHED_BDDL_ROOT / "libero_10").rglob(
            "S09__KITCHEN_SCENE4_put_the_black_bowl_in_the_bottom_drawer_of_the_cabinet_and_close_it.bddl"))
        plan = RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT)
        self.assertAlmostEqual(plan.params["initial_drawer_position_m"], -.16 * .9)


if __name__ == "__main__":
    unittest.main()
