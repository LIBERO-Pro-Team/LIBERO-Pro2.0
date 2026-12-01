from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import json
import unittest
from unittest import mock

import numpy as np

from test_nonphysical_perturbation_runtime import ASSET_ROOT, PARSER, PUBLISHED_BDDL_ROOT, RUNTIME


class S06MultiReplacementTests(unittest.TestCase):
    def config(self):
        path = next((PUBLISHED_BDDL_ROOT / 'libero_10' / '01_static').glob(
            'S06__LIVING_ROOM_SCENE1*'))
        config = PARSER.parse_bddl_perturbation_config(path)
        entry = next(value for value in config['perturbations'] if str(value[0]).upper() == 'S06')
        fields = RUNTIME._flatten_case(entry)[1]
        fields['targets'] = ['alphabet_soup_1', 'cream_cheese_1']
        fields['params']['asset_id'] = ['same_class/alphabet_soup', 'same_class/cream_cheese']
        fields['params']['asset_scale'] = [1.0, 0.9]
        config['perturbations'] = [
            ['S06', *({key: value} for key, value in fields.items())] if str(value[0]).upper() == 'S06' else value
            for value in config['perturbations']
        ]
        return config

    def test_each_target_resolves_to_its_own_semantic_asset_and_scale(self):
        plan = RUNTIME.build_execution_plan(self.config(), ASSET_ROOT)
        self.assertEqual(plan.targets, ('alphabet_soup_1', 'cream_cheese_1'))
        self.assertEqual([asset.asset_id for asset in plan.assets],
                         ['same_class/alphabet_soup', 'same_class/cream_cheese'])
        self.assertEqual([asset.scale for asset in plan.assets], [1.0, 0.9])

    def test_swapped_semantic_classes_are_rejected(self):
        config = self.config()
        entry = next(value for value in config['perturbations'] if str(value[0]).upper() == 'S06')
        next(value['params'] for value in entry[1:] if 'params' in value)['asset_id'].reverse()
        with self.assertRaisesRegex(RUNTIME.PerturbationConfigurationError, 'semantic class mismatch'):
            RUNTIME.build_execution_plan(config, ASSET_ROOT)

    def test_incomplete_replacement_mapping_is_rejected(self):
        config = self.config()
        entry = next(value for value in config['perturbations'] if str(value[0]).upper() == 'S06')
        next(value['params'] for value in entry[1:] if 'params' in value)['asset_id'] = 'same_class/alphabet_soup'
        with self.assertRaises(RUNTIME.PerturbationConfigurationError):
            RUNTIME.build_execution_plan(config, ASSET_ROOT)

    def test_injection_changes_both_targets_and_preserves_bystander(self):
        plan = replace(RUNTIME.build_execution_plan(self.config(), ASSET_ROOT), params={})
        bystander = object()
        objects = {'alphabet_soup_1': SimpleNamespace(category_name='alphabet_soup'),
                   'cream_cheese_1': SimpleNamespace(category_name='cream_cheese'),
                   'basket_1': bystander}

        def factory(path, name, joints):
            return SimpleNamespace(path=Path(path), name=name, joints=joints)

        with mock.patch.object(RUNTIME, '_scale_mujoco_object'):
            result = RUNTIME.inject_plan_assets(objects, plan, factory)
        self.assertEqual(result.replaced_names, plan.targets)
        self.assertIs(objects['basket_1'], bystander)
        for target, asset in zip(plan.targets, plan.assets):
            self.assertEqual(objects[target].path, asset.xml_path)

    def test_runtime_reports_every_replaced_target(self):
        plan = replace(RUNTIME.build_execution_plan(self.config(), ASSET_ROOT), params={})
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan)
        with mock.patch.object(RUNTIME, '_restore_geometry_initial_relations'):
            runtime.apply_static(SimpleNamespace())
        self.assertEqual({event['target'] for event in runtime.events}, set(plan.targets))
        self.assertEqual([event['asset_id'] for event in runtime.events],
                         [asset.asset_id for asset in plan.assets])

    def test_runtime_grounds_both_targets_without_moving_the_bystander(self):
        plan = replace(RUNTIME.build_execution_plan(self.config(), ASSET_ROOT),
                       params={'grounded_replacement': True})
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan)
        poses = {
            'alphabet_soup_1': (np.array([.1, .2, .8]), np.array([1., 0, 0, 0])),
            'cream_cheese_1': (np.array([.3, .4, .8]), np.array([1., 0, 0, 0])),
            'basket_1': (np.array([.5, .6, .8]), np.array([1., 0, 0, 0])),
        }
        moved = []

        def ground(env, target, xy, params, **kwargs):
            return np.array([*xy, .9]), 'table'

        def set_pose(env, target, position, quaternion):
            moved.append(target)
            poses[target] = position.copy(), quaternion.copy()

        with mock.patch.object(RUNTIME, '_restore_geometry_initial_relations'), \
             mock.patch.object(RUNTIME, '_entity_pose', side_effect=lambda env, name: poses[name]), \
             mock.patch.object(RUNTIME, '_entity_vertical_offsets', return_value=(-.1, .1)), \
             mock.patch.object(RUNTIME, '_grounded_entity_position', side_effect=ground), \
             mock.patch.object(RUNTIME, '_set_entity_pose', side_effect=set_pose):
            runtime.apply_static(SimpleNamespace())
        self.assertEqual(moved, list(plan.targets))
        np.testing.assert_array_equal(poses['alphabet_soup_1'][0], [.1, .2, .9])
        np.testing.assert_array_equal(poses['cream_cheese_1'][0], [.3, .4, .9])
        np.testing.assert_array_equal(poses['basket_1'][0], [.5, .6, .8])

    def test_all_goal_objects_in_multi_object_transport_tasks_are_replaced(self):
        expected = {
            0: ('alphabet_soup_1', 'tomato_sauce_1'),
            1: ('cream_cheese_1', 'butter_1'),
            4: ('porcelain_mug_1', 'white_yellow_mug_1'),
            6: ('porcelain_mug_1', 'chocolate_pudding_1'),
            7: ('alphabet_soup_1', 'cream_cheese_1'),
            8: ('moka_pot_1', 'moka_pot_2'),
        }
        manifest = json.loads((PUBLISHED_BDDL_ROOT.parents[1] / 'task_manifest.json').read_text())
        for row in manifest['tasks']:
            if row['suite'] != 'libero_10' or row['case_id'] != 'S06' or row['base_task_id'] not in expected:
                continue
            with self.subTest(task=row['base_task_id']):
                plan = RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(
                    PUBLISHED_BDDL_ROOT.parents[1] / row['bddl_path']), ASSET_ROOT)
                self.assertEqual(plan.targets, expected[row['base_task_id']])
                self.assertEqual(len(plan.assets), len(plan.targets))


if __name__ == '__main__':
    unittest.main()
