from types import SimpleNamespace
from unittest import TestCase, mock

import numpy as np

from test_nonphysical_perturbation_runtime import RUNTIME


class IdleContactStabilityTests(TestCase):
    def plan(self, case, params):
        return RUNTIME.ExecutionPlan(case_id=case, schedule='static', operator='pose_transform',
            variant='offset', targets=('cabinet',), references=(), mechanisms=('geometry',),
            assets=(), params=params)

    def test_non_s06_multicontact_option_preserves_existing_flags(self):
        for case in ('S10', 'S11'):
            env = SimpleNamespace(sim=SimpleNamespace(model=SimpleNamespace(
                opt=SimpleNamespace(enableflags=2))))
            runtime = RUNTIME.NonPhysicalPerturbationRuntime(
                self.plan(case, {'mesh_multiple_contacts': True}))
            runtime.plan = SimpleNamespace(execution_case_id=case,
                                           params={'mesh_multiple_contacts': True})
            # The configured option runs before placement-specific behavior.
            with mock.patch.object(RUNTIME, '_configure_contact_solver'), \
                 mock.patch.object(RUNTIME, '_restore_geometry_initial_relations',
                                   side_effect=RuntimeError('placement boundary')):
                with self.assertRaisesRegex(RuntimeError, 'placement boundary'):
                    runtime.apply_static(env)
            self.assertEqual(env.sim.model.opt.enableflags, 18)

    def test_multicontact_option_rejects_unrelated_cases(self):
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan('S02', {'mesh_multiple_contacts': True}))
        with self.assertRaises(RUNTIME.PerturbationConfigurationError):
            runtime.apply_static(SimpleNamespace())

    def test_s11_pyramidal_contact_is_opt_in_and_keeps_other_solver_values(self):
        env = SimpleNamespace(sim=SimpleNamespace(model=SimpleNamespace(
            opt=SimpleNamespace(cone=1, impratio=20., timestep=.002))))
        RUNTIME._configure_contact_solver(env, self.plan('S11', {'contact_friction_cone': 'pyramidal'}))
        self.assertEqual(env.sim.model.opt.cone, 0)
        self.assertEqual(env.sim.model.opt.impratio, 20.)
        self.assertEqual(env.sim.model.opt.timestep, .002)

    def test_pose_candidate_is_rotated_before_its_contact_validation(self):
        origin = np.array([0., 0., .8])
        original_quat = np.array([1., 0, 0, 0])
        rotated_quat = RUNTIME._yaw_quaternion(.3)
        collision = {'first': 'cabinet', 'second': 'rack', 'depth_m': .02}
        with mock.patch.object(RUNTIME, '_entity_pose', return_value=(origin, original_quat)), \
             mock.patch.object(RUNTIME, '_candidate_is_clear', return_value=True), \
             mock.patch.object(RUNTIME, '_set_entity_pose') as set_pose, \
             mock.patch.object(RUNTIME, '_entity_deep_contacts', side_effect=[[collision], []]):
            before, after, delta = RUNTIME._safe_offset_pose(
                SimpleNamespace(), 'cabinet', (.1, .2), baseline_deep_contacts=[],
                candidate_quaternion=rotated_quat)
        np.testing.assert_array_equal(before, origin)
        np.testing.assert_allclose(after, [-.1, .2, .8])
        np.testing.assert_allclose(delta, [-.1, .2])
        np.testing.assert_array_equal(set_pose.call_args_list[0].args[3], rotated_quat)
        np.testing.assert_array_equal(set_pose.call_args_list[1].args[3], original_quat)
        np.testing.assert_array_equal(set_pose.call_args_list[2].args[3], rotated_quat)

    def test_default_pose_candidate_preserves_original_quaternion(self):
        quat = np.array([1., 0, 0, 0])
        with mock.patch.object(RUNTIME, '_entity_pose', return_value=(np.array([0., 0., .8]), quat)), \
             mock.patch.object(RUNTIME, '_candidate_is_clear', return_value=True), \
             mock.patch.object(RUNTIME, '_set_entity_pose') as set_pose:
            RUNTIME._safe_offset_pose(SimpleNamespace(), 'cabinet', (.1, .2))
        np.testing.assert_array_equal(set_pose.call_args.args[3], quat)

    def contact_environment(self, contacts):
        model = SimpleNamespace(
            geom_bodyid=np.array([1, 2, 3, 1]),
            geom_id2name=lambda index: ('asset', None, 'neighbor_geom', 'asset_child')[index],
            body_id2name=lambda index: ('world', 'asset', 'table', 'neighbor')[index])
        return SimpleNamespace(sim=SimpleNamespace(model=model, data=SimpleNamespace(
            ncon=len(contacts), contact=contacts)))

    def test_clutter_allows_unnamed_support_geom_and_internal_contacts(self):
        contacts = [SimpleNamespace(geom1=0, geom2=1, dist=-.0001),
                    SimpleNamespace(geom1=0, geom2=3, dist=-.0001)]
        with mock.patch.object(RUNTIME, '_entity_body_ids', return_value=(1,)):
            self.assertFalse(RUNTIME._entity_has_non_support_contact(
                self.contact_environment(contacts), 'asset', 'table'))

    def test_clutter_rejects_shallow_and_positive_margin_neighbor_contacts(self):
        for distance in (-.0005, .0059):
            for first, second in ((0, 2), (2, 0)):
                contact = SimpleNamespace(geom1=first, geom2=second, dist=distance)
                with mock.patch.object(RUNTIME, '_entity_body_ids', return_value=(1,)):
                    self.assertTrue(RUNTIME._entity_has_non_support_contact(
                        self.contact_environment([contact]), 'asset', 'table'))

    def test_clutter_ignores_contacts_between_other_entities(self):
        with mock.patch.object(RUNTIME, '_entity_body_ids', return_value=(1,)):
            self.assertFalse(RUNTIME._entity_has_non_support_contact(
                self.contact_environment([SimpleNamespace(geom1=1, geom2=2)]),
                'asset', 'table'))

    def test_clutter_checks_settling_heights_and_restores_candidate(self):
        position, quat = np.array([.1, .2, .8]), np.array([1., 0, 0, 0])
        env = SimpleNamespace(sim=SimpleNamespace(model=SimpleNamespace(
            geom_margin=np.array([.006]))))
        with mock.patch.object(RUNTIME, '_entity_pose', return_value=(position, quat)), \
             mock.patch.object(RUNTIME, '_collision_geom_ids', return_value=(0,)), \
             mock.patch.object(RUNTIME, '_set_entity_pose') as set_pose, \
             mock.patch.object(RUNTIME, '_entity_has_non_support_contact',
                               side_effect=[False, False, False, True]):
            self.assertTrue(RUNTIME._clutter_candidate_has_non_support_contact(
                env, 'asset', 'table'))
        heights = [float(call.args[2][2] - position[2])
                   for call in set_pose.call_args_list[:-1]]
        np.testing.assert_allclose(heights, [0, -.003, 0, .003])
        np.testing.assert_array_equal(set_pose.call_args.args[2], position)
        np.testing.assert_array_equal(set_pose.call_args.args[3], quat)

    def test_clutter_restores_candidate_when_contact_query_fails(self):
        position, quat = np.array([.1, .2, .8]), np.array([1., 0, 0, 0])
        env = SimpleNamespace(sim=SimpleNamespace(model=SimpleNamespace(
            geom_margin=np.array([.006]))))
        with mock.patch.object(RUNTIME, '_entity_pose', return_value=(position, quat)), \
             mock.patch.object(RUNTIME, '_collision_geom_ids', return_value=(0,)), \
             mock.patch.object(RUNTIME, '_set_entity_pose') as set_pose, \
             mock.patch.object(RUNTIME, '_entity_has_non_support_contact',
                               side_effect=RuntimeError('contact failed')):
            with self.assertRaisesRegex(RuntimeError, 'contact failed'):
                RUNTIME._clutter_candidate_has_non_support_contact(env, 'asset', 'table')
        np.testing.assert_array_equal(set_pose.call_args.args[2], position)
