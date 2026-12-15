"""Regression tests for placement triggers with a held or offset grasp."""

from types import SimpleNamespace
from unittest import TestCase, mock

import numpy as np
from test_nonphysical_perturbation_runtime import ASSET_ROOT, PARSER, PUBLISHED_BDDL_ROOT, RUNTIME


class GraspTriggerTests(TestCase):
    def setUp(self):
        self.target = SimpleNamespace(joints=None)
        self.gripper = object()
        self.data = SimpleNamespace(
            body_xpos=np.array([[0.0, 0.0, 0.9], [0.1, 0.0, 0.9]]),
            body_xquat=np.array([[1.0, 0.0, 0.0, 0.0]] * 2),
            site_xpos=np.array([[0.0, 0.0, 0.94]]),
        )
        self.env = SimpleNamespace(
            obj_body_id={"moka_pot_1": 0, "flat_stove_1": 1},
            objects_dict={"moka_pot_1": self.target},
            parsed_problem={"goal_state": [["on", "moka_pot_1", "flat_stove_1"]]},
            robots=[SimpleNamespace(eef_site_id=0, gripper=self.gripper)],
            sim=SimpleNamespace(data=self.data),
            _check_grasp=mock.Mock(return_value=True),
        )

    def runtime(self, case):
        path = (
            PUBLISHED_BDDL_ROOT
            / "libero_10"
            / "02_dynamic"
            / (
                "D03__KITCHEN_SCENE3_turn_on_the_stove_and_put_the_moka_pot_on_it.bddl"
                if case == "D03"
                else f"{case}__KITCHEN_SCENE8_put_both_moka_pots_on_the_stove.bddl"
            )
        )
        plan = RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT)
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan)
        runtime._saved_poses["moka_pot_1"] = RUNTIME._entity_pose(self.env, "moka_pot_1")
        runtime.transform_action(np.array([0.0] * 6 + [1.0]), step=0)
        return runtime

    def test_d17_confirmed_handle_grasp_outside_center_threshold(self):
        runtime = self.runtime("D17")
        self.data.site_xpos[0, 0] = 0.13
        self.env._check_grasp.return_value = False
        runtime.before_simulation_step(self.env, step=1)
        self.assertIsNone(runtime.diagnostics()["trigger_step"])
        self.env._check_grasp.return_value = True
        runtime.before_simulation_step(self.env, step=2)
        self.assertEqual(runtime.diagnostics()["trigger_step"], 2)
        self.env._check_grasp.assert_called_with(self.gripper, self.target)
        self.assertEqual(runtime.transform_action(np.zeros(7), step=2)[-1], -1.0)

    def test_d17_confirmed_grasp_cannot_trigger_on_release_or_after_lift(self):
        runtime = self.runtime("D17")
        runtime.transform_action(-np.ones(7), step=1)
        self.assertFalse(runtime._dynamic_triggered(self.env, step=2))
        runtime.transform_action(np.ones(7), step=2)
        self.data.body_xpos[0, 2] += 0.05
        self.assertFalse(runtime._dynamic_triggered(self.env, step=3))

    def check_hold(self, case):
        runtime = self.runtime(case)
        runtime.transform_action(np.zeros(7), step=1)
        if case != "D17":
            self.assertFalse(runtime._dynamic_triggered(self.env, step=2))
            self.data.body_xpos[0, 2] += 0.05
        self.env._check_grasp.return_value = False
        self.assertFalse(runtime._dynamic_triggered(self.env, step=2))
        self.env._check_grasp.return_value = True
        self.assertTrue(runtime._dynamic_triggered(self.env, step=2))
        self.env._check_grasp.assert_called_with(self.gripper, self.target)
        runtime.transform_action(-np.ones(7), step=2)
        self.assertFalse(runtime._dynamic_triggered(self.env, step=3))

    def test_d03_grasp_required_on_hold(self):
        self.check_hold("D03")

    def test_d17_grasp_required_on_hold(self):
        self.check_hold("D17")

    def test_d18_grasp_required_on_hold(self):
        self.check_hold("D18")

    def test_d18_close_then_hold_drops_once_during_transport(self):
        runtime = self.runtime("D18")
        self.env.sim.model = SimpleNamespace(
            body_pos=self.data.body_xpos, body_quat=self.data.body_xquat
        )
        self.env.sim.forward = lambda: None
        runtime.transform_action(np.zeros(7), step=1)
        self.data.body_xpos[0, 2] += 0.05
        runtime.before_simulation_step(self.env, step=2)
        self.assertEqual(runtime.diagnostics()["trigger_step"], 2)
        self.assertEqual(runtime.events[-1]["event"], "dynamic_state_change")
        self.assertAlmostEqual(self.data.body_xpos[0, 2], 0.9)
        self.assertGreater(np.linalg.norm(self.data.body_xpos[0, :2]), 0.0)

        self.data.body_xpos[0, 2] += 0.05
        runtime.before_simulation_step(self.env, step=3)
        self.assertAlmostEqual(self.data.body_xpos[0, 2], 0.95)
        self.assertEqual(runtime.diagnostics()["trigger_step"], 2)

    def test_d18_no_grasp_api_does_not_turn_zero_into_close(self):
        runtime = self.runtime("D18")
        del self.env._check_grasp
        self.data.body_xpos[0, 2] += 0.05
        self.assertTrue(runtime._dynamic_triggered(self.env, step=1))
        runtime.transform_action(np.zeros(7), step=1)
        self.assertFalse(runtime._dynamic_triggered(self.env, step=2))
