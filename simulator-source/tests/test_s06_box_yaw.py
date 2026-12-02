from types import SimpleNamespace
import json
from unittest import TestCase, mock

import numpy as np

from test_nonphysical_perturbation_runtime import RUNTIME, PARSER, ASSET_ROOT, PUBLISHED_BDDL_ROOT


class S06BoxYawTests(TestCase):
    def test_yaw_is_enabled_only_for_the_requested_s06_tasks(self):
        manifest = json.loads((PUBLISHED_BDDL_ROOT.parents[1] / 'task_manifest.json').read_text())
        expected = {
            ('libero_object', 6): ('butter_1',),
            ('libero_10', 1): ('cream_cheese_1', 'butter_1'),
            ('libero_10', 6): ('chocolate_pudding_1',),
            ('libero_10', 7): ('cream_cheese_1',),
            ('libero_object', 1): ('cream_cheese_1',),
            ('libero_object', 8): ('chocolate_pudding_1',),
            ('libero_goal', 6): ('cream_cheese_1',),
        }
        found = {}
        for row in manifest['tasks']:
            path = PUBLISHED_BDDL_ROOT.parents[1] / row['bddl_path']
            if 'initial_yaw_targets' not in path.read_text():
                continue
            plan = RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT)
            self.assertEqual(plan.case_id, 'S06')
            names = RUNTIME._name_tuple(plan.params['initial_yaw_targets'])
            found[row['suite'], row['base_task_id']] = names
            self.assertAlmostEqual(plan.params['initial_yaw_offset_rad'], np.pi / 2)
            if row['suite'] == 'libero_object':
                self.assertNotIn('asset_quat', plan.params)
        self.assertEqual(found, expected)

    def make_runtime(self, params):
        return RUNTIME.NonPhysicalPerturbationRuntime(RUNTIME.ExecutionPlan(
            case_id='S06', schedule='static', operator='asset_or_appearance',
            variant='same_class_or_unseen_instance', targets=('mug',),
            references=(), mechanisms=('asset_replacement',), assets=(), params=params))

    def test_only_requested_boxes_rotate_once_and_keep_their_position(self):
        runtime = self.make_runtime({'initial_yaw_targets': ['box'],
                                     'initial_yaw_offset_rad': np.pi / 2})
        initial = RUNTIME._quaternion_multiply(
            RUNTIME._yaw_quaternion(.3), np.array([.995, .0998749218, 0., 0.]))
        poses = {'box': (np.array([.2, -.1, .8]), initial),
                 'mug': (np.array([.1, .1, .8]), np.array([1., 0., 0., 0.]))}
        untouched = tuple(x.copy() for x in poses['mug'])
        env = SimpleNamespace(objects_dict={'box': object(), 'mug': object()})

        def set_pose(env, name, position, quaternion):
            poses[name] = position.copy(), quaternion.copy()

        with mock.patch.object(RUNTIME, '_restore_geometry_initial_relations'), \
             mock.patch.object(RUNTIME, '_entity_pose', side_effect=lambda env, name: poses[name]), \
             mock.patch.object(RUNTIME, '_set_entity_pose', side_effect=set_pose), \
             mock.patch.object(RUNTIME, '_zero_entity_free_joint_velocity'):
            runtime.apply_static(env)
            runtime.apply_static(env)
            expected = RUNTIME._quaternion_multiply(RUNTIME._yaw_quaternion(np.pi / 2), initial)
            np.testing.assert_allclose(poses['box'][1], expected)
            np.testing.assert_array_equal(poses['box'][0], [.2, -.1, .8])
            for actual, original in zip(poses['mug'], untouched):
                np.testing.assert_array_equal(actual, original)
            runtime.reset()
            poses['box'] = poses['box'][0], initial
            runtime.apply_static(env)
            np.testing.assert_allclose(poses['box'][1], expected)

    def test_default_s06_does_not_rotate_objects(self):
        runtime = self.make_runtime({})
        with mock.patch.object(RUNTIME, '_restore_geometry_initial_relations'), \
             mock.patch.object(RUNTIME, '_set_entity_pose') as set_pose:
            runtime.apply_static(SimpleNamespace())
        set_pose.assert_not_called()

    def test_unknown_box_is_rejected(self):
        runtime = self.make_runtime({'initial_yaw_targets': ['missing'],
                                     'initial_yaw_offset_rad': np.pi / 2})
        with mock.patch.object(RUNTIME, '_restore_geometry_initial_relations'):
            with self.assertRaises(RUNTIME.PerturbationConfigurationError):
                runtime.apply_static(SimpleNamespace(objects_dict={'mug': object()}))
