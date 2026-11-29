"""The reported geometry cases must resolve table contacts before settling."""
import unittest
from test_nonphysical_perturbation_runtime import ASSET_ROOT, PARSER, PUBLISHED_BDDL_ROOT, RUNTIME


class SceneResetSupportTests(unittest.TestCase):
    def test_reusing_a_scene_restores_staged_obstacle_contacts_before_reset(self):
        from types import SimpleNamespace
        import numpy as np
        plan = RUNTIME.ExecutionPlan(case_id='D03', schedule='dynamic', operator='occlusion_or_obstacle',
            variant='occupy_or_release_receiver', targets=('receiver',), references=(), mechanisms=(), assets=(), params={})
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan)
        model = SimpleNamespace(body_gravcomp=np.array([0.]), geom_contype=np.array([1]), geom_conaffinity=np.array([1]))
        env = SimpleNamespace(sim=SimpleNamespace(model=model, forward=lambda: None))
        runtime.capture_model_baseline(env)
        runtime._staged_persistent_obstacle = ('obstacle', ((0, 0.),), ((0, 1, 1),))
        model.body_gravcomp[0] = 1.
        model.geom_contype[0] = model.geom_conaffinity[0] = 0
        runtime.prepare_reset(env)
        self.assertEqual(model.geom_contype[0], 1)
        self.assertEqual(model.geom_conaffinity[0], 1)
        self.assertIsNone(runtime._staged_persistent_obstacle)

    def test_support_swap_grounds_the_stack_after_exchanging_positions(self):
        from types import SimpleNamespace
        from unittest import mock
        import numpy as np
        poses = {
            'first': (np.array([0., 0., 1.11]), np.array([1., 0., 0., 0.])),
            'second': (np.array([.2, .2, 1.]), np.array([1., 0., 0., 0.])),
            'support': (np.array([0., 0., 1.]), np.array([1., 0., 0., 0.])),
        }
        env = SimpleNamespace(sim=SimpleNamespace(data=SimpleNamespace(qvel=np.zeros(1)), forward=lambda: None))
        params = dict(support_object='support', support_ground_surface='cabinet',
            second_ground_surface='table', group_minimum_clearance_m=.018, ground_swapped_stack=True)
        placed = {}
        with mock.patch.object(RUNTIME, '_entity_exists', return_value=True), \
             mock.patch.object(RUNTIME, '_entity_pose', side_effect=lambda e, n: poses[n]), \
             mock.patch.object(RUNTIME, '_grounded_entity_position', side_effect=lambda e,n,xy,p,**kw: (np.array([*xy, 1.]), 'support_geom')), \
             mock.patch.object(RUNTIME, '_support_geom_belongs_to_entity', return_value=True), \
             mock.patch.object(RUNTIME, '_candidate_is_clear', return_value=True), \
             mock.patch.object(RUNTIME, '_entity_vertical_offsets', side_effect=lambda e,n: (.002, .05) if n=='first' else (-.01, .01)), \
             mock.patch.object(RUNTIME, '_set_entity_pose', side_effect=lambda e,n,p,q: placed.update({n:p.copy()})), \
             mock.patch.object(RUNTIME, '_entity_deep_contacts', return_value=[]), \
             mock.patch.object(RUNTIME, '_zero_entity_free_joint_velocity'):
            RUNTIME._single_support_group_swap_transform(env, ('first', 'second'), params)
        self.assertAlmostEqual(placed['first'][2]+.002, placed['support'][2]+.01+.001)
        np.testing.assert_array_equal(placed['first'][:2], [.2, .2])

    def test_reported_geometry_cases_opt_in_to_initial_support_repair(self):
        cases = [
            ('libero_10', 'S08__LIVING_ROOM_SCENE2_put_both_the_alphabet_soup_and_the_tomato_sauce_in_the_basket.bddl'),
            ('libero_goal', 'S08__put_the_bowl_on_the_stove.bddl'),
            ('libero_goal', 'S08__push_the_plate_to_the_front_of_the_stove.bddl'),
            ('libero_spatial', 'S07__pick_up_the_black_bowl_from_table_center_and_place_it_on_the_plate.bddl'),
            ('libero_spatial', 'S07__pick_up_the_black_bowl_next_to_the_plate_and_place_it_on_the_plate.bddl'),
            ('libero_spatial', 'S08__pick_up_the_black_bowl_next_to_the_plate_and_place_it_on_the_plate.bddl'),
        ]
        for suite, name in cases:
            with self.subTest(suite=suite, name=name):
                path = next((PUBLISHED_BDDL_ROOT / suite).rglob(name))
                plan = RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT)
                self.assertTrue(plan.params.get('repair_initial_table_support'))
                self.assertTrue(plan.params.get('exact_initial_mesh_support'))


if __name__ == '__main__':
    unittest.main()
