"""Regression checks for semantic replacements and task-independent severity."""
from dataclasses import replace
import unittest

from test_nonphysical_perturbation_runtime import PARSER, RUNTIME, ASSET_ROOT, PUBLISHED_BDDL_ROOT


class PerturbationRevisionTests(unittest.TestCase):
    def test_s09_cabinet_geometry_keeps_slide_clearance_after_scaling(self):
        import xml.etree.ElementTree as ET
        from types import SimpleNamespace
        import numpy as np
        path=next(PUBLISHED_BDDL_ROOT.rglob('S09__put_the_wine_bottle_on_top_of_the_cabinet.bddl'))
        plan=RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path),ASSET_ROOT)
        body=ET.fromstring('<worldbody><body><geom type="box" size=".004 .08 .107" quat=".7071067811865476 0 .7071067811865476 0"/></body></worldbody>')
        RUNTIME.apply_precompile_geometry({}, {plan.targets[-1]:SimpleNamespace(worldbody=body)},plan)
        np.testing.assert_allclose(np.fromstring(body.find('.//geom').get('size'),sep=' '),np.array([.004,.08,.107])*np.array(plan.params['receiver_geometry_factors'])[[2,1,0]])

    def test_s09_rotated_region_uses_the_same_axes_as_its_drawer(self):
        import xml.etree.ElementTree as ET
        from types import SimpleNamespace
        import numpy as np
        path=next(PUBLISHED_BDDL_ROOT.rglob('S09__KITCHEN_SCENE4*.bddl'))
        plan=RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path),ASSET_ROOT)
        body=ET.fromstring('<worldbody><body><geom type="box" size=".004 .08 .107"/><site type="box" size=".03 .075 .102" quat=".7071067811865476 0 .7071067811865476 0"/></body></worldbody>')
        RUNTIME.apply_precompile_geometry({}, {plan.targets[-1]:SimpleNamespace(worldbody=body)},plan)
        np.testing.assert_allclose(np.fromstring(body.find('.//site').get('size'),sep=' '),np.array([.03,.075,.102])*np.array(plan.params['receiver_geometry_factors'])[[2,1,0]])

    def test_s09_configured_drawer_starts_partly_inside_without_locking(self):
        from types import SimpleNamespace
        import numpy as np
        joint='white_cabinet_1_bottom_level'
        region='white_cabinet_1_bottom_region'
        positions={joint:-.146}
        data=SimpleNamespace(qvel=np.array([.2]),set_joint_qpos=lambda name,value:positions.__setitem__(name,value))
        model=SimpleNamespace(get_joint_qvel_addr=lambda name:0,joint_name2id=lambda name:0,jnt_type=np.array([2]),jnt_range=np.array([[-.16,.01]]))
        env=SimpleNamespace(sim=SimpleNamespace(data=data,model=model,forward=lambda:None),object_sites_dict={region:SimpleNamespace(parent_name='white_cabinet_1',joints=[joint])})
        plan=RUNTIME.ExecutionPlan(case_id='S09',schedule='static',operator='geometry_variant',variant='container_opening_clearance_and_pose_coupling',targets=('akita_black_bowl_1','white_cabinet_1'),references=(),mechanisms=('geometry',),assets=(),params={'initial_drawer_region':region,'initial_drawer_position_m':-.09})
        runtime=RUNTIME.NonPhysicalPerturbationRuntime(plan)
        runtime.begin_rollout(env)
        self.assertEqual(positions[joint],-.09)
        self.assertEqual(float(data.qvel[0]),0.)
        # Beginning a rollout sets one initial condition; subsequent action
        # hooks must leave the slide free to move.
        positions[joint]=-.05
        runtime.before_simulation_step(env,1)
        self.assertEqual(positions[joint],-.05)

    def test_s08_scales_rotated_drawer_boxes_in_cabinet_axes(self):
        import xml.etree.ElementTree as ET
        from types import SimpleNamespace
        import numpy as np
        path=next(PUBLISHED_BDDL_ROOT.rglob('S08__open_the_middle_drawer*.bddl'))
        plan=RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path),ASSET_ROOT)
        body=ET.fromstring('<worldbody><body><geom type="box" size=".004 .08 .107" quat=".7071067811865476 0 .7071067811865476 0"/></body></worldbody>')
        RUNTIME.apply_precompile_geometry({}, {plan.targets[0]:SimpleNamespace(worldbody=body)},plan)
        factors=plan.params['geometry_factors']
        np.testing.assert_allclose(np.fromstring(body.find('.//geom').get('size'),sep=' '),np.array([.004,.08,.107])*np.array(factors)[[2,1,0]])

    def test_unmodified_s08_keeps_legacy_rotated_box_scaling(self):
        import xml.etree.ElementTree as ET
        from types import SimpleNamespace
        import numpy as np
        path=next(PUBLISHED_BDDL_ROOT.rglob('S08__put_the_cream_cheese_in_the_bowl.bddl'))
        plan=RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path),ASSET_ROOT)
        self.assertNotIn('task_local_geometry_repair',plan.params)
        body=ET.fromstring('<worldbody><body><geom type="box" size=".004 .08 .107" quat=".7071067811865476 0 .7071067811865476 0"/></body></worldbody>')
        RUNTIME.apply_precompile_geometry({plan.targets[0]:SimpleNamespace(worldbody=body)}, {},plan)
        factors=plan.params.get('geometry_factors',(1.35,.72,1.))
        np.testing.assert_allclose(np.fromstring(body.find('.//geom').get('size'),sep=' '),np.array([.004,.08,.107])*np.array(factors))

    def test_s06_rejects_cross_category_replacement(self):
        path=next(PUBLISHED_BDDL_ROOT.rglob('S06__pick_up_the_salad_dressing*.bddl'))
        config=PARSER.parse_bddl_perturbation_config(path)
        for raw in config['perturbations']:
            if raw[0].upper()=='S06':
                next(field['params'] for field in raw if isinstance(field,dict) and 'params' in field)['asset_id']='prl/cracker_box'
        with self.assertRaisesRegex(RUNTIME.PerturbationConfigurationError,'semantic class'):
            RUNTIME.build_execution_plan(config,ASSET_ROOT)

    def test_s06_asset_is_not_scaled_again_as_fixture_geometry(self):
        import xml.etree.ElementTree as ET
        from types import SimpleNamespace
        path=next(PUBLISHED_BDDL_ROOT.rglob('S06__pick_up_the_salad_dressing*.bddl'))
        plan=RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path),ASSET_ROOT)
        body=ET.fromstring('<worldbody><body><geom type="box" size=".02 .03 .04"/></body></worldbody>')
        obj=SimpleNamespace(worldbody=body)
        RUNTIME.apply_precompile_geometry({plan.targets[0]:obj},{},plan)
        self.assertEqual(body.find('.//geom').get('size'),'.02 .03 .04')

    def test_scene_independent_severity_is_identical_across_tasks(self):
        cases={'S13','S14','S15','S16','S18','S19','S20','D07','D08','D09','D10','D11','D12','D13','D14','D15','D16'}
        profiles={}
        for case in cases:
            for path in PUBLISHED_BDDL_ROOT.rglob(case+'__*.bddl'):
                cfg=PARSER.parse_bddl_perturbation_config(path)
                fields=RUNTIME._case_entries(cfg)[case]
                params={k:v for k,v in fields.get('params',{}).items() if k not in {'interaction_mode','trigger_anchor','trigger_distance_m'}}
                if case not in profiles:profiles[case]=(params,path)
                self.assertEqual(params,profiles[case][0],f'{case}: {path.name} vs {profiles[case][1].name}')


if __name__=='__main__':unittest.main()
