from types import SimpleNamespace
from unittest import TestCase, mock
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from test_nonphysical_perturbation_runtime import ASSET_ROOT, PARSER, PUBLISHED_BDDL_ROOT, RUNTIME


class S06ContactStabilityTests(TestCase):
    def runtime(self, params):
        return RUNTIME.NonPhysicalPerturbationRuntime(RUNTIME.ExecutionPlan(
            case_id='S06', schedule='static', operator='asset_or_appearance',
            variant='same_class_or_unseen_instance', targets=('cream_cheese_1',),
            references=(), mechanisms=('asset_replacement',), assets=(), params=params))

    def test_mesh_contacts_are_enabled_at_reset_without_clearing_existing_flags(self):
        runtime = self.runtime({'mesh_multiple_contacts': True})
        env = SimpleNamespace(sim=SimpleNamespace(model=SimpleNamespace(
            opt=SimpleNamespace(enableflags=2))))
        with mock.patch.object(RUNTIME, '_restore_geometry_initial_relations'), \
             mock.patch.object(RUNTIME, '_set_entity_pose') as set_pose:
            runtime.apply_static(env)
            runtime.apply_static(env)
        self.assertEqual(env.sim.model.opt.enableflags, 2 | (1 << 4))
        set_pose.assert_not_called()

    def test_unconfigured_s06_does_not_access_solver_options(self):
        runtime = self.runtime({})
        with mock.patch.object(RUNTIME, '_restore_geometry_initial_relations'):
            runtime.apply_static(SimpleNamespace())

    def test_disabled_s06_does_not_access_solver_options(self):
        runtime = self.runtime({'mesh_multiple_contacts': False})
        with mock.patch.object(RUNTIME, '_restore_geometry_initial_relations'):
            runtime.apply_static(SimpleNamespace())

    def test_only_four_published_mesh_support_cases_enable_multiple_contacts(self):
        manifest = json.loads((PUBLISHED_BDDL_ROOT.parents[1] / 'task_manifest.json').read_text())
        found = set()
        for row in manifest['tasks']:
            if row['case_id'] != 'S06':
                continue
            path = PUBLISHED_BDDL_ROOT.parents[1] / row['bddl_path']
            if 'mesh_multiple_contacts' not in path.read_text():
                continue
            plan = RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT)
            self.assertEqual(plan.case_id, 'S06')
            self.assertIs(plan.params['mesh_multiple_contacts'], True)
            found.add((row['suite'], row['base_task_id']))
        self.assertEqual(found, {('libero_10', 1), ('libero_10', 6),
                                 ('libero_10', 7), ('libero_goal', 6)})

    def inject_support(self, params, case='S06'):
        body = ET.fromstring('<body><geom type="mesh" mesh="original" group="0" '
                             'friction="0.95 0.3 0.1" solref="0.001 1" density="100"/></body>')
        replacement = SimpleNamespace(get_obj=lambda: body, _contact_geoms=['original'])
        original = object()
        objects = {'cream_cheese_1': original, 'basket_1': original}
        plan = RUNTIME.ExecutionPlan(case_id=case, schedule='static',
            operator='asset_or_appearance', variant='same_class_or_unseen_instance',
            targets=('cream_cheese_1',), references=(), mechanisms=('asset_replacement',),
            assets=(SimpleNamespace(replacement=True, xml_path=Path('unused.xml'), scale=1.),),
            params=params)
        with mock.patch.object(RUNTIME, '_scale_mujoco_object'):
            RUNTIME.inject_plan_assets(objects, plan, lambda *args, **kwargs: replacement)
        self.assertIs(objects['basket_1'], original)
        self.assertEqual(replacement._contact_geoms,
                         ['original', 'flat_support'] if 'asset_support_box' in params else ['original'])
        return body

    def test_flat_support_preserves_mesh_friction_and_adds_no_mass(self):
        body = self.inject_support({'asset_support_box': [.02, .01, .0005, 0, 0, -.01]})
        mesh, support = list(body)
        self.assertEqual(mesh.attrib, dict(type='mesh', mesh='original', group='0',
                         friction='0.95 0.3 0.1', solref='0.001 1', density='100'))
        self.assertEqual(support.get('type'), 'box')
        self.assertEqual(support.get('mass'), '0')
        self.assertEqual(support.get('friction'), mesh.get('friction'))
        self.assertEqual(support.get('solref'), mesh.get('solref'))
        self.assertEqual(support.get('size'), '0.02 0.01 0.0005')

    def test_flat_support_rejects_invalid_dimensions_and_unrelated_case(self):
        with self.assertRaises(RUNTIME.PerturbationConfigurationError):
            self.inject_support({'asset_support_box': [-.02, .01, .0005, 0, 0, -.01]})
        with self.assertRaises(RUNTIME.PerturbationConfigurationError):
            self.inject_support({'asset_support_box': [.02, .01, .0005, 0, 0, -.01]}, 'S11')

    def test_flat_support_is_opt_in(self):
        self.assertEqual(len(self.inject_support({})), 1)
