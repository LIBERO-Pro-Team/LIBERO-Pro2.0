"""The floor-height override is opt-in and does not change other S06 resets."""
from types import SimpleNamespace
import unittest
from unittest import mock

import numpy as np

from test_nonphysical_perturbation_runtime import RUNTIME


class ShapeGroundingTests(unittest.TestCase):
    def run_grounding(self, params):
        plan = RUNTIME.ExecutionPlan(case_id='S06', schedule='static', operator='asset_or_appearance',
            variant='same_class_or_unseen_instance', targets=('salad_dressing_1',), references=(),
            mechanisms=('asset_replacement',), assets=(), params=params)
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan)
        with mock.patch.object(RUNTIME, '_restore_geometry_initial_relations'), \
             mock.patch.object(RUNTIME, '_entity_pose', return_value=(np.array([.1, .2, .015]), np.array([1., 0, 0, 0]))), \
             mock.patch.object(RUNTIME, '_entity_vertical_offsets', return_value=(-.075, .075)), \
             mock.patch.object(RUNTIME, '_grounded_entity_position', return_value=(np.array([.1, .2, .078]), 'floor')) as ground, \
             mock.patch.object(RUNTIME, '_set_entity_pose'):
            runtime.apply_static(SimpleNamespace())
            return ground.call_args.kwargs['maximum_support_height']

    def test_explicit_floor_height_does_not_exclude_floor(self):
        height = self.run_grounding({'grounded_replacement': True, 'grounded_maximum_support_height_m': 0})
        self.assertEqual(height, 0)

    def test_existing_s06_height_budget_is_preserved(self):
        height = self.run_grounding({'grounded_replacement': True})
        self.assertIsNone(height)

    def test_revised_s06_preserves_its_initial_support_level(self):
        height = self.run_grounding({
            'grounded_replacement': True, 'task_local_geometry_repair': True,
        })
        self.assertAlmostEqual(height, -.03)


if __name__ == '__main__':
    unittest.main()
