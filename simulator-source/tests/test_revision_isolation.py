"""Revised geometry and support repair must not change unselected tasks."""
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET

import numpy as np

from test_nonphysical_perturbation_runtime import ASSET_ROOT, PARSER, PUBLISHED_BDDL_ROOT, RUNTIME


class RevisionIsolationTests(unittest.TestCase):
    def test_bowl_clearance_override_is_only_enabled_for_cabinet_s08(self):
        enabled = []
        for path in PUBLISHED_BDDL_ROOT.rglob('*.bddl'):
            config = PARSER.parse_bddl_perturbation_config(path)
            plan = RUNTIME.build_execution_plan(config, ASSET_ROOT)
            if 'initial_table_clearance_targets' in plan.params:
                enabled.append(path.relative_to(PUBLISHED_BDDL_ROOT).as_posix())
                self.assertEqual(plan.case_id, 'S08')
                self.assertEqual(plan.targets, ('akita_black_bowl_1',))
                self.assertEqual(tuple(plan.params['geometry_factors']), (1.28, 1.28, .72))
                self.assertEqual(plan.params['initial_table_clearance_targets'], 'plate_1')
                self.assertTrue(plan.params['repair_initial_table_support'])
                self.assertTrue(plan.params['exact_initial_mesh_support'])
        self.assertEqual(enabled, ['libero_goal/01_static/S08__put_the_bowl_on_top_of_the_cabinet.bddl'])

    def test_unmodified_s08_preserves_compiled_geometry_and_regions(self):
        path = next((PUBLISHED_BDDL_ROOT/'libero_object').rglob('S08__pick_up_the_alphabet_soup*.bddl'))
        plan = RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT)
        self.assertNotIn('task_local_geometry_repair', plan.params)
        worldbody = ET.fromstring('<worldbody><body><geom type="box" size=".02 .03 .04"/><site size=".1 .2 .3"/></body></worldbody>')
        compiled = ET.fromstring(ET.tostring(worldbody))
        before = ET.tostring(compiled)
        obj = SimpleNamespace(worldbody=worldbody, get_obj=lambda: compiled)
        RUNTIME.apply_precompile_geometry({plan.targets[0]: obj}, {}, plan)
        self.assertEqual(ET.tostring(compiled), before)
        np.testing.assert_array_equal(np.fromstring(worldbody.find('.//site').get('size'), sep=' '), [.1, .2, .3])

    def test_unmodified_s09_does_not_read_or_change_initial_drawer_state(self):
        path = next((PUBLISHED_BDDL_ROOT/'libero_goal').rglob('S09__open_the_top_drawer*.bddl'))
        plan = RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT)
        self.assertNotIn('task_local_geometry_repair', plan.params)
        self.assertNotIn('repair_initial_table_support', plan.params)
        self.assertEqual(RUNTIME._restore_geometry_initial_relations(SimpleNamespace(), plan), {})

    def test_revised_s07_keeps_independent_goal_region_scale(self):
        body = ET.fromstring('<worldbody><body><geom type="box" size="1 1 1"/><site type="box" size="1 1 1"/></body></worldbody>')
        compiled = ET.fromstring(ET.tostring(body))
        plan = RUNTIME.ExecutionPlan(case_id='S07', schedule='static', operator='geometry_variant',
            variant='functional_part_geometry', targets=('receiver',), references=(),
            mechanisms=('geometry',), assets=(), params={'geometry_factors':(1,2,3),
            'goal_region_scale':(.5,.6,.7), 'task_local_geometry_repair':True})
        RUNTIME.apply_precompile_geometry({'receiver':SimpleNamespace(worldbody=body, get_obj=lambda:compiled)}, {}, plan)
        for root in (body, compiled):
            np.testing.assert_array_equal(np.fromstring(root.find('.//geom').get('size'), sep=' '), [1,2,3])
            np.testing.assert_array_equal(np.fromstring(root.find('.//site').get('size'), sep=' '), [.5,.6,.7])


if __name__ == '__main__':
    unittest.main()
