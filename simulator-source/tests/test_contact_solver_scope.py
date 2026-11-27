"""Keep the task-local contact repair opt-in and leave other tasks identical."""
from types import SimpleNamespace
from unittest import TestCase, mock
import numpy as np
from test_nonphysical_perturbation_runtime import RUNTIME

class ContactSolverScopeTests(TestCase):
    def environment(self):
        return SimpleNamespace(sim=SimpleNamespace(model=SimpleNamespace(opt=SimpleNamespace(impratio=20.,timestep=.002,cone=1))),model_timestep=.002,control_timestep=.05,robots=[SimpleNamespace(controller=SimpleNamespace(model_timestep=.002))])

    def test_default_retains_existing_contact_solver(self):
        env=self.environment();plan=SimpleNamespace(case_id='S09',params={})
        RUNTIME._configure_contact_solver(env,plan)
        self.assertEqual(env.sim.model.opt.impratio,20.)
        self.assertEqual(env.sim.model.opt.timestep,.002)
        self.assertEqual(env.sim.model.opt.cone,1)

    def test_explicit_s09_uses_stable_friction_constraint_ratio(self):
        env=self.environment();plan=SimpleNamespace(case_id='S09',params={'contact_impedance_ratio':1.})
        RUNTIME._configure_contact_solver(env,plan)
        self.assertEqual(env.sim.model.opt.impratio,1.)

    def test_contact_repair_rejects_an_unrelated_case(self):
        with self.assertRaises(RUNTIME.PerturbationConfigurationError):
            RUNTIME._configure_contact_solver(self.environment(),SimpleNamespace(case_id='S08',params={'contact_impedance_ratio':1.}))

    def test_finer_contact_integration_preserves_policy_time(self):
        env=self.environment();plan=SimpleNamespace(case_id='S09',params={'contact_impedance_ratio':1.,'contact_simulation_timestep_s':.0005})
        RUNTIME._configure_contact_solver(env,plan)
        self.assertEqual(env.sim.model.opt.timestep,.0005)
        self.assertEqual(env.model_timestep,.0005)
        self.assertEqual(env.robots[0].controller.model_timestep,.0005)
        self.assertEqual(env.control_timestep,.05)

    def test_explicit_pyramidal_cone_avoids_elliptic_knob_instability(self):
        env=self.environment();plan=SimpleNamespace(case_id='S09',params={'contact_friction_cone':'pyramidal'})
        RUNTIME._configure_contact_solver(env,plan)
        self.assertEqual(env.sim.model.opt.cone,0)

class ReceiverContactScopeTests(TestCase):
    def test_unconfigured_scene_does_not_access_contact_geometry(self):
        RUNTIME._configure_receiver_contact(SimpleNamespace(),SimpleNamespace(params={}))

    def test_receiver_descendant_collision_response_is_scoped(self):
        # The articulated knob is a descendant; its hard response caused the
        # recorded launch. Visuals, the pot and other fixtures must retain theirs.
        original=np.array([[.004,1.],[.02,1.],[.001,1.],[.001,1.],[.02,1.]])
        impedance=np.tile([.998,.998,.001,.5,2.],(5,1))
        model=SimpleNamespace(geom_bodyid=np.array([1,2,3,3,4]),geom_group=np.array([0,0,0,1,0]),geom_solref=original.copy(),geom_solimp=impedance.copy())
        env=SimpleNamespace(sim=SimpleNamespace(model=model))
        plan=SimpleNamespace(case_id='S09',targets=('pot','stove'),params={'receiver_contact_time_constant_s':.02,'receiver_contact_impedance':(.9,.9)})
        with mock.patch.object(RUNTIME,'_entity_body_ids',return_value=(2,3)) as ids:
            RUNTIME._configure_receiver_contact(env,plan)
        ids.assert_called_once_with(env,'stove')
        expected=original.copy();expected[[1,2]]=[.02,1.]
        np.testing.assert_array_equal(model.geom_solref,expected)
        impedance[[1,2],:2]=[.9,.9]
        np.testing.assert_array_equal(model.geom_solimp,impedance)

    def test_receiver_repair_rejects_unrelated_case(self):
        plan=SimpleNamespace(case_id='S08',targets=('pot','stove'),params={'receiver_contact_time_constant_s':.02})
        with self.assertRaises(RUNTIME.PerturbationConfigurationError):
            RUNTIME._configure_receiver_contact(SimpleNamespace(),plan)
