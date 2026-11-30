"""Exercise the reported table-zone support repair through the runtime seam."""
from types import SimpleNamespace
from unittest import TestCase, mock
import numpy as np
from test_nonphysical_perturbation_runtime import RUNTIME

class InitialSupportRepairTests(TestCase):
    def test_clearance_override_moves_plate_without_moving_bowl_xy(self):
        plan=RUNTIME.ExecutionPlan(case_id='S08',schedule='static',operator='geometry_variant',variant='scale_or_aspect_ratio',targets=('bowl',),references=(),mechanisms=('geometry',),assets=(),params={'repair_initial_table_support':True,'initial_table_clearance_targets':['plate']})
        model=SimpleNamespace(joint_name2id=lambda n:0,jnt_type=np.array([0]),geom_bodyid=np.array([],dtype=int),geom_group=np.array([]))
        env=SimpleNamespace(parsed_problem={'initial_state':[['on','bowl','zone'],['on','plate','zone']],'regions':{'zone':{'target':'table'}}},objects_dict={'bowl':SimpleNamespace(joints=['bowl_joint']),'plate':SimpleNamespace(joints=['plate_joint'])},object_sites_dict={'zone':SimpleNamespace(parent_name=None)},sim=SimpleNamespace(model=model,data=SimpleNamespace(),forward=lambda:None))
        position=np.array([.1,.2,.9]);quaternion=np.array([1.,0.,0.,0.])
        with mock.patch.object(RUNTIME,'_entity_body_ids',return_value=[1]),mock.patch.object(RUNTIME,'_entity_pose',return_value=(position,quaternion)),mock.patch.object(RUNTIME,'_entity_deep_contacts',side_effect=[[{'depth_m':.01}],[]]),mock.patch.object(RUNTIME,'_set_entity_pose') as set_pose,mock.patch.object(RUNTIME,'_zero_entity_free_joint_velocity'):
            adjusted=RUNTIME._restore_geometry_initial_relations(env,plan)
        self.assertEqual(set(adjusted),{'plate'})
        self.assertEqual({call.args[1] for call in set_pose.call_args_list},{'plate'})
        np.testing.assert_array_equal(position,[.1,.2,.9])
        np.testing.assert_array_equal(set_pose.call_args.args[3],quaternion)

    def test_clearance_override_rejects_non_table_objects(self):
        plan=RUNTIME.ExecutionPlan(case_id='S08',schedule='static',operator='geometry_variant',variant='scale_or_aspect_ratio',targets=('bowl',),references=(),mechanisms=('geometry',),assets=(),params={'repair_initial_table_support':True,'initial_table_clearance_targets':['missing']})
        env=SimpleNamespace(parsed_problem={'initial_state':[['on','bowl','zone']]},objects_dict={},object_sites_dict={},sim=SimpleNamespace(model=SimpleNamespace(),data=SimpleNamespace(),forward=lambda:None))
        with self.assertRaises(RUNTIME.PerturbationConfigurationError):
            RUNTIME._restore_geometry_initial_relations(env,plan)

    def test_opt_in_table_zone_uses_declared_parent_before_settling(self):
        plan=RUNTIME.ExecutionPlan(case_id='S08',schedule='static',operator='geometry_variant',variant='scale_or_aspect_ratio',targets=('bowl',),references=(),mechanisms=('geometry',),assets=(),params={'repair_initial_table_support':True})
        model=SimpleNamespace(joint_name2id=lambda n:0,jnt_type=np.array([0]),geom_bodyid=np.array([1]),geom_group=np.array([0]),geom_contype=np.array([1]),geom_conaffinity=np.array([1]),geom_aabb=np.array([[0.,0.,0.,1.,1.,.05]]))
        data=SimpleNamespace(geom_xmat=np.array([np.eye(3).ravel()]),geom_xpos=np.array([[0.,0.,.85]]))
        env=SimpleNamespace(parsed_problem={'initial_state':[['on','bowl','main_table_zone']],'regions':{'main_table_zone':{'target':'main_table'}}},objects_dict={'bowl':SimpleNamespace(joints=['bowl_joint'])},object_sites_dict={'main_table_zone':SimpleNamespace(parent_name=None)},sim=SimpleNamespace(model=model,data=data,forward=lambda:None))
        def body_ids(env,name):
            if name=='bowl':return [2]
            if name!='main_table':raise RUNTIME.PerturbationValidationError(str(name))
            return [1]
        with mock.patch.object(RUNTIME,'_entity_body_ids',side_effect=body_ids),mock.patch.object(RUNTIME,'_entity_pose',return_value=(np.array([0.,0.,.97]),np.array([1.,0.,0.,0.]))),mock.patch.object(RUNTIME,'_entity_vertical_offsets',return_value=(-.04,.04)),mock.patch.object(RUNTIME,'_set_entity_pose') as set_pose,mock.patch.object(RUNTIME,'_zero_entity_free_joint_velocity'):
            adjusted=RUNTIME._restore_geometry_initial_relations(env,plan)
        self.assertIn('bowl',adjusted)
        self.assertAlmostEqual(float(set_pose.call_args.args[2][2]),.9401)
