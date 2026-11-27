"""Lock the compiled geometry and replacement appearance contracts."""
import unittest
import xml.etree.ElementTree as ET
from types import SimpleNamespace
import numpy as np
from test_nonphysical_perturbation_runtime import RUNTIME


class RedesignGeometryTests(unittest.TestCase):
    def test_scaled_geometry_matches_compiled_body_and_sites(self):
        source=ET.fromstring('<worldbody><body><geom type="box" size=".02 .03 .04" pos=".1 .2 .3"/><site type="box" size=".1 .2 .3" pos=".2 .3 .4"/></body></worldbody>')
        compiled=ET.fromstring(ET.tostring(source))
        obj=SimpleNamespace(worldbody=source,get_obj=lambda:compiled)
        plan=RUNTIME.ExecutionPlan(case_id='S08',schedule='static',operator='geometry_variant',variant='scale',targets=('cup',),references=(),mechanisms=('geometry',),assets=(),params={'geometry_factors':[.8,.9,1.1], 'task_local_geometry_repair':True})
        RUNTIME.apply_precompile_geometry({'cup':obj},{},plan)
        for root in [source,compiled]:
            np.testing.assert_allclose(np.fromstring(root.find('.//geom').get('size'),sep=' '),[.016,.027,.044])
            np.testing.assert_allclose(np.fromstring(root.find('.//site').get('size'),sep=' '),[.08,.18,.33])

    def test_replacement_axis_scale_scales_rotated_box_in_body_frame(self):
        body=ET.fromstring('<body><geom type="box" size=".01 .02 .03" quat=".7071067811865476 0 .7071067811865476 0"/><site type="box" size=".01 .02 .03"/></body>')
        obj=SimpleNamespace(get_obj=lambda:body)
        RUNTIME._scale_revised_object_axes(obj,(1,1,.8))
        np.testing.assert_allclose(np.fromstring(body.find('geom').get('size'),sep=' '),[.008,.02,.03])
        np.testing.assert_allclose(np.fromstring(body.find('site').get('size'),sep=' '),[.01,.02,.024])

    def test_smooth_visual_hides_only_generated_collision_copies(self):
        body=ET.fromstring('<body><geom name="cup_wall" group="0" friction=".8 .1 .01"/><geom name="cup_wall_visual" group="1" rgba=".8 .8 .8 .3"/><geom name="cup_mesh" group="1" material="cup_mat"/></body>')
        before=ET.tostring(body.find('geom'))
        RUNTIME._hide_replacement_collision_visuals(SimpleNamespace(get_obj=lambda:body))
        self.assertEqual(ET.tostring(body.find('geom')),before)
        self.assertEqual(body[1].get('rgba'),'0 0 0 0')
        self.assertEqual(body[2].get('material'),'cup_mat')

if __name__=='__main__':unittest.main()
