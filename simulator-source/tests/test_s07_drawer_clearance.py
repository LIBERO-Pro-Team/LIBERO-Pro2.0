"""Check physical clearance for the S07 bowl drawer task."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
import xml.etree.ElementTree as ET

import numpy as np

from test_nonphysical_perturbation_runtime import ASSET_ROOT, PARSER, PUBLISHED_BDDL_ROOT, RUNTIME


TASK_PATH = PUBLISHED_BDDL_ROOT / (
    "libero_10/01_static/S07__KITCHEN_SCENE4_put_the_black_bowl_in_the_"
    "bottom_drawer_of_the_cabinet_and_close_it.bddl"
)


def y_interval(box):
    size = np.fromstring(box.get("size"), sep=" ")
    rotation = RUNTIME._quaternion_to_rotation_matrix(
        np.fromstring(box.get("quat"), sep=" ")
    )
    extent = np.abs(rotation) @ size
    center = np.fromstring(box.get("pos"), sep=" ")
    return center[1] - extent[1], center[1] + extent[1]


class DrawerClearanceTests(TestCase):
    def test_bowl_drawer_plan_targets_only_its_cabinet(self):
        plan = RUNTIME.build_execution_plan(
            PARSER.parse_bddl_perturbation_config(TASK_PATH), ASSET_ROOT
        )
        self.assertEqual(plan.targets, ("white_cabinet_1",))
        self.assertEqual(plan.params["initial_drawer_position_m"], -.1632)
        self.assertEqual(tuple(plan.params["geometry_factors"]), (1.0, 1.02, 1.2))
        self.assertEqual(tuple(plan.params["goal_region_scale"]), (1.0, 1.02, 1.2))

    def test_drawer_cavity_and_opening_exceed_bowl_rim_by_one_centimeter(self):
        root = Path(__file__).resolve().parents[1] / "libero/libero/assets"
        cabinet = SimpleNamespace(
            worldbody=ET.parse(
                root / "articulated_objects/white_cabinet.xml"
            ).getroot().find("worldbody"),
            object_properties={"articulation": {"default_open_ranges": [-.16, -.14]}},
        )
        plan = RUNTIME.build_execution_plan(
            PARSER.parse_bddl_perturbation_config(TASK_PATH), ASSET_ROOT
        )
        RUNTIME.apply_precompile_geometry({}, {"white_cabinet_1": cabinet}, plan)
        drawer = cabinet.worldbody.find(".//body[@name='cabinet_bottom']")
        boxes = drawer.findall("geom[@type='box']")
        front, back = boxes[2], boxes[1]
        bowl_rim = .1072
        free_depth = y_interval(back)[0] - y_interval(front)[1]
        self.assertGreaterEqual(free_depth - bowl_rim, .01)
        self.assertLess(free_depth - bowl_rim, .05)
        upper_parts = [
            geom
            for level in ("cabinet_middle", "cabinet_top")
            for geom in cabinet.worldbody.findall(
                f".//body[@name='{level}']/geom[@type='box']"
            )
        ]
        joint = drawer.find("joint")
        travel = -float(joint.get("range").split()[0])
        exposed_opening = travel + min(y_interval(part)[0] for part in upper_parts) - y_interval(front)[1]
        self.assertGreaterEqual(exposed_opening - bowl_rim, .01)

    def test_s07_initial_drawer_position_applies_only_when_configured(self):
        plan = RUNTIME.build_execution_plan(
            PARSER.parse_bddl_perturbation_config(TASK_PATH), ASSET_ROOT
        )
        data = SimpleNamespace(
            qvel=np.ones(1), set_joint_qpos=lambda joint, value: positions.update({joint: value})
        )
        positions = {}
        model = SimpleNamespace(
            joint_name2id=lambda name: 0, jnt_type=np.array([2]),
            jnt_range=np.array([[-.1632, .0102]]), get_joint_qvel_addr=lambda name: 0
        )
        env = SimpleNamespace(
            object_sites_dict={"white_cabinet_1_bottom_region": SimpleNamespace(
                parent_name="white_cabinet_1", joints=("bottom_level",)
            )}, sim=SimpleNamespace(model=model, data=data, forward=lambda: None)
        )
        self.assertEqual(
            RUNTIME._set_initial_drawer_position(env, plan), {"bottom_level": -.1632}
        )
        self.assertEqual(positions, {"bottom_level": -.1632})
        plan.params.pop("initial_drawer_region")
        positions.clear()
        self.assertEqual(RUNTIME._set_initial_drawer_position(env, plan), {})
        self.assertFalse(positions)
