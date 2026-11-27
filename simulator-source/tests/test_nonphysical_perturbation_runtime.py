from __future__ import annotations

import importlib.util
import sys
import types
import unittest
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path
from unittest import mock

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
ENVS_ROOT = ROOT / "libero" / "libero" / "envs"
ASSET_ROOT = ROOT / "libero" / "libero" / "assets" / "perturbation_assets"
BDDL_ROOT = Path(__file__).parent / "fixtures" / "runtime_bddls"
PUBLISHED_BDDL_ROOT = ROOT.parent / "assets" / "bddl" / "libero-pro2.0-1680-v1"


def load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, ENVS_ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


PARSER = load_module("libero_pro_schema_parser", "perturbation_config.py")
RUNTIME = load_module("libero_pro_nonphysical_runtime", "nonphysical_perturbations.py")


class SchemaExecutionPlanTests(unittest.TestCase):
    def test_repo_d08_declares_one_camera_target(self):
        path = next(
            (
                ROOT.parent
                / "assets"
                / "bddl"
                / "libero-pro2.0-1680-v1"
                / "libero_goal"
                / "02_dynamic"
            ).glob("D08__*.bddl")
        )
        config = PARSER.parse_bddl_perturbation_config(path)
        plan = RUNTIME.build_execution_plan(config, ASSET_ROOT)

        self.assertEqual(plan.case_id, "D08")
        self.assertEqual(plan.targets, ("agentview", "robot0_eye_in_hand"))

    def test_repo_d15_declares_replay_chunk_parameters(self):
        path = next(
            (
                ROOT.parent
                / "assets"
                / "bddl"
                / "libero-pro2.0-1680-v1"
                / "libero_goal"
                / "02_dynamic"
            ).glob("D15__*.bddl")
        )
        config = PARSER.parse_bddl_perturbation_config(path)
        plan = RUNTIME.build_execution_plan(config, ASSET_ROOT)

        self.assertEqual(plan.case_id, "D15")
        self.assertEqual(plan.params["chunk_size"], 24)
        self.assertEqual(plan.params["stale_chunk_steps"], 24)

    def test_repo_d17_declares_bounded_recovery_window_parameters(self):
        path = next(
            (
                ROOT.parent
                / "assets"
                / "bddl"
                / "libero-pro2.0-1680-v1"
                / "libero_goal"
                / "02_dynamic"
            ).glob("D17__*.bddl")
        )
        config = PARSER.parse_bddl_perturbation_config(path)
        plan = RUNTIME.build_execution_plan(config, ASSET_ROOT)

        self.assertEqual(plan.case_id, "D17")
        self.assertEqual(plan.params["event_duration_steps"], 40)
        self.assertEqual(plan.params["recovery_retreat_m"], 0.07)
        self.assertEqual(plan.params["grasp_distance_m"], 0.12)
        self.assertEqual(plan.params["grasp_initial_tolerance_m"], 0.035)
        self.assertEqual(plan.params["contact_fallback_distance_m"], 0.055)
        self.assertEqual(plan.params["wrapper_fallback_distance_m"], 0.12)
        self.assertEqual(plan.params["articulation_grasp_distance_m"], 0.14)

    def test_repo_d16_declares_bounded_action_takeover_duration(self):
        path = next(
            (
                ROOT.parent
                / "assets"
                / "bddl"
                / "libero-pro2.0-1680-v1"
                / "libero_goal"
                / "02_dynamic"
            ).glob("D16__*.bddl")
        )
        config = PARSER.parse_bddl_perturbation_config(path)
        plan = RUNTIME.build_execution_plan(config, ASSET_ROOT)

        self.assertEqual(plan.case_id, "D16")
        self.assertEqual(plan.params["event_duration_steps"], 6)

    def test_repo_d06_declares_task_level_disturbance_targets(self):
        path = next(
            (
                ROOT.parent
                / "assets"
                / "bddl"
                / "libero-pro2.0-1680-v1"
                / "libero_spatial"
                / "02_dynamic"
            ).glob("D06__*.bddl")
        )
        config = PARSER.parse_bddl_perturbation_config(path)
        plan = RUNTIME.build_execution_plan(config, ASSET_ROOT)

        self.assertEqual(
            plan.disturbance_targets,
            ("cookies_1", "glazed_rim_porcelain_ramekin_1"),
        )

    def test_goal_weak_fields_are_task_local_and_runtime_resolved(self):
        goal_dynamic = (
            ROOT.parent / "assets" / "bddl" / "libero-pro2.0-1680-v1"
            / "libero_goal" / "02_dynamic"
        )
        d01 = next(goal_dynamic.glob("D01__open_the_middle_drawer_of_the_cabinet.bddl"))
        d03 = next(goal_dynamic.glob("D03__put_the_bowl_on_the_stove.bddl"))
        d04 = next(goal_dynamic.glob("D04__open_the_top_drawer_and_put_the_bowl_inside.bddl"))
        d08 = next(goal_dynamic.glob("D08__put_the_wine_bottle_on_top_of_the_cabinet.bddl"))
        d09 = next(goal_dynamic.glob("D09__put_the_wine_bottle_on_top_of_the_cabinet.bddl"))

        d01_plan = RUNTIME.build_execution_plan(
            PARSER.parse_bddl_perturbation_config(d01), ASSET_ROOT
        )
        d03_plan = RUNTIME.build_execution_plan(
            PARSER.parse_bddl_perturbation_config(d03), ASSET_ROOT
        )
        d04_plan = RUNTIME.build_execution_plan(
            PARSER.parse_bddl_perturbation_config(d04), ASSET_ROOT
        )
        self.assertEqual(d01_plan.params["trigger_distance_m"], 0.20)
        self.assertTrue(d03_plan.params["persistent_movable_asset"])
        self.assertEqual(d03_plan.params["receiver_trigger_distance_m"], 0.24)
        self.assertEqual(
            d03_plan.variant, "persistent_triggered_receiver_occupation"
        )
        self.assertEqual(len(d03_plan.assets), 1)
        self.assertEqual(d03_plan.assets[0].asset_id, "prl/plastic_plate")
        self.assertEqual(d04_plan.params["event_duration_steps"], 50)
        self.assertEqual(d04_plan.assets[0].scale, 1.25)
        self.assertEqual(
            RUNTIME.build_execution_plan(
                PARSER.parse_bddl_perturbation_config(d08), ASSET_ROOT
            ).params["event_duration_steps"],
            50,
        )
        self.assertEqual(
            RUNTIME.build_execution_plan(
                PARSER.parse_bddl_perturbation_config(d09), ASSET_ROOT
            ).params["event_duration_steps"],
            50,
        )

    def test_d01_uses_task_level_trigger_distance(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D01",
            schedule="dynamic",
            operator="pose_transform",
            variant="xy_yaw_update",
            targets=("target",),
            references=(),
            mechanisms=("dynamic_pose",),
            assets=(),
            trigger="approach_or_pregrasp",
            params={"trigger_distance_m": 0.17},
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)
        data = types.SimpleNamespace(
            body_xpos=np.array([[0.0, 0.0, 0.9]]),
            body_xquat=np.array([[1.0, 0.0, 0.0, 0.0]]),
            site_xpos=np.array([[0.16, 0.0, 0.9]]),
        )
        env = types.SimpleNamespace(
            obj_body_id={"target": 0},
            sim=types.SimpleNamespace(data=data),
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        self.assertTrue(runtime._dynamic_triggered(env, 0))
        runtime.plan.params["trigger_distance_m"] = 0.12
        self.assertFalse(runtime._dynamic_triggered(env, 0))

    def test_generated_ycb_asset_id_survives_bddl_atom_lowercasing(self):
        path = next(
            (
                ROOT.parent
                / "assets"
                / "bddl"
                / "libero-pro2.0-1680-v1"
                / "libero_object"
                / "01_static"
            ).glob("S06__pick_up_the_alphabet_soup_and_place_it_in_the_basket.bddl")
        )
        config = PARSER.parse_bddl_perturbation_config(path)
        plan = RUNTIME.build_execution_plan(config, ASSET_ROOT)

        self.assertEqual(plan.case_id, "S06")
        self.assertEqual([asset.asset_id for asset in plan.assets], ["same_class/alphabet_soup"])
        lowercase_asset = RUNTIME._resolve_asset(
            "ycb/ycbtomatosoupcan", ASSET_ROOT, RUNTIME._asset_index(ASSET_ROOT), staged=False
        )
        self.assertEqual(lowercase_asset.asset_id, "ycb/YcbTomatoSoupCan")
        self.assertTrue(plan.assets[0].xml_path.is_file())

    def test_all_published_bddls_resolve_to_an_executable_case(self):
        files = sorted(PUBLISHED_BDDL_ROOT.rglob("*.bddl"))
        self.assertEqual(len(files), 1688)
        self.assertNotIn(
            "S04__KITCHEN_SCENE8_put_both_moka_pots_on_the_stove.bddl",
            {path.name for path in files},
        )

        seen = set()
        for path in files:
            config = PARSER.parse_bddl_perturbation_config(path)
            plan = RUNTIME.build_execution_plan(config, ASSET_ROOT)
            expected = path.name.split("__", 1)[0]
            self.assertEqual(plan.case_id, expected, path)
            self.assertTrue(plan.mechanisms, path)
            for asset in plan.assets:
                self.assertTrue(asset.xml_path.is_file(), asset.xml_path)
            if expected != "BASE":
                seen.add(expected)

        self.assertEqual(
            seen,
            {f"S{i:02d}" for i in range(1, 23)}
            | {f"D{i:02d}" for i in range(1, 19)}
            | {"D19", "D20"},
        )

    def test_only_the_selected_case_is_active(self):
        path = next((BDDL_ROOT / "libero_10" / "01_static").glob("S12__*.bddl"))
        config = PARSER.parse_bddl_perturbation_config(path)
        plan = RUNTIME.build_execution_plan(config, ASSET_ROOT)

        self.assertEqual(plan.case_id, "S12")
        self.assertEqual(plan.operator, "occlusion_or_obstacle")
        self.assertEqual(plan.variant, "persistent_front_occlusion")
        self.assertEqual([asset.asset_id for asset in plan.assets], ["generated/occlusion_screen"])

    def test_dynamic_asset_cases_start_staged_outside_the_workspace(self):
        path = next((BDDL_ROOT / "libero_goal" / "02_dynamic").glob("D04__*.bddl"))
        config = PARSER.parse_bddl_perturbation_config(path)
        plan = RUNTIME.build_execution_plan(config, ASSET_ROOT)

        self.assertEqual(plan.schedule, "dynamic")
        self.assertTrue(plan.assets)
        self.assertTrue(all(asset.staged for asset in plan.assets))

    def test_execution_plan_description_is_stable_and_path_independent(self):
        path = next((BDDL_ROOT / "libero_goal" / "02_dynamic").glob("D04__*.bddl"))
        plan = RUNTIME.build_execution_plan(
            PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT
        )

        description = RUNTIME.describe_execution_plan(plan, 142, 24)

        self.assertEqual(description["version"], "libero_nonphysical_plan_v2")
        self.assertEqual(description["case_id"], "D04")
        self.assertEqual(description["seed"], 142)
        self.assertEqual(description["trigger"], "task_phase")
        self.assertEqual(description["event_duration_steps"], 24)
        self.assertNotIn("event_start", description)
        self.assertNotIn("event_end", description)
        self.assertEqual(description["targets"], list(plan.targets))
        self.assertEqual(
            [asset["asset_id"] for asset in description["assets"]],
            [asset.asset_id for asset in plan.assets],
        )
        self.assertNotIn(str(ASSET_ROOT), repr(description))

    def test_s04_uses_suite_specific_planar_swap_pairs(self):
        expected_pairs = {
            "libero_10": ("white_yellow_mug_1", "porcelain_mug_1"),
            "libero_object": ("alphabet_soup_1", "salad_dressing_1"),
            "libero_goal": ("wine_bottle_1", "akita_black_bowl_1"),
            "libero_spatial": ("akita_black_bowl_1", "akita_black_bowl_2"),
        }
        for suite, expected in expected_pairs.items():
            with self.subTest(suite=suite):
                path = next((BDDL_ROOT / suite / "01_static").glob("S04__*.bddl"))
                plan = RUNTIME.build_execution_plan(
                    PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT
                )
                self.assertEqual(plan.variant, "planar_object_position_swap")
                self.assertEqual(plan.targets, expected)


class SceneInjectionTests(unittest.TestCase):
    def test_s12_adds_a_real_mjcf_object_before_scene_compilation(self):
        class FakeAssetObject:
            def __init__(self, xml_path, name, joints):
                self.xml_path = Path(xml_path)
                self.name = name
                self.joints = joints

        path = next((BDDL_ROOT / "libero_10" / "01_static").glob("S12__*.bddl"))
        plan = RUNTIME.build_execution_plan(
            PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT
        )
        objects = {"white_yellow_mug_1": object()}

        result = RUNTIME.inject_plan_assets(objects, plan, FakeAssetObject)

        self.assertIn("perturbation_s12_0", objects)
        injected = objects["perturbation_s12_0"]
        self.assertEqual(injected.xml_path, plan.assets[0].xml_path)
        self.assertEqual(injected.joints, None)
        self.assertEqual(result.injected_names, ("perturbation_s12_0",))

    def test_s06_replaces_the_target_with_a_semantically_compatible_asset(self):
        class Original:
            category_name = "wine_bottle"

        class FakeAssetObject:
            def __init__(self, xml_path, name, joints):
                self.xml_path = Path(xml_path)
                self.name = name
                self.joints = joints
                self.category_name = "unset"

        path = next((BDDL_ROOT / "libero_goal" / "01_static").glob("S06__*.bddl"))
        plan = RUNTIME.build_execution_plan(
            PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT
        )
        objects = {"wine_bottle_1": Original()}

        result = RUNTIME.inject_plan_assets(objects, plan, FakeAssetObject)

        replacement = objects["wine_bottle_1"]
        self.assertEqual(replacement.category_name, "wine_bottle")
        self.assertEqual(replacement.joints, "default")
        self.assertEqual(result.replaced_names, ("wine_bottle_1",))

    def test_s07_s08_s09_have_distinct_compiled_geometry_contracts(self):
        class Receiver:
            def __init__(self):
                self.asset = ET.fromstring(
                    '<asset><mesh name="mesh" scale="1 1 1" /></asset>'
                )
                self.worldbody = ET.fromstring(
                    '<worldbody><body pos="0 0 0.2">'
                    '<geom size="0.1 0.2 0.3" pos="0 0 0.1" />'
                    '<site size="0.08 0.08 0.1" pos="0 0 0.15" />'
                    "</body></worldbody>"
                )

            def get_obj(self):
                return ET.fromstring(ET.tostring(self.worldbody.find("body")))

        cases = {
            "S07": {
                "objects": {"basket_1": Receiver()},
                "expected": ("basket_1",),
                "mesh": {"basket_1": [1.0, 0.64, 1.20]},
            },
            "S08": {
                "objects": {"alphabet_soup_1": Receiver()},
                "expected": ("alphabet_soup_1",),
                "mesh": {"alphabet_soup_1": [1.35, 0.72, 1.0]},
            },
            "S09": {
                "objects": {
                    "alphabet_soup_1": Receiver(),
                    "basket_1": Receiver(),
                },
                "expected": ("alphabet_soup_1", "basket_1"),
                "mesh": {
                    "alphabet_soup_1": [1.12, 1.12, 1.12],
                    "basket_1": [0.90, 0.90, 0.90],
                },
            },
        }
        for case_id, expected in cases.items():
            with self.subTest(case_id=case_id):
                changed = RUNTIME.apply_precompile_geometry(
                    expected["objects"], {}, self._plan("libero_object", case_id)
                )
                self.assertEqual(changed, expected["expected"])
                for name, scale in expected["mesh"].items():
                    np.testing.assert_allclose(
                        np.fromstring(
                            expected["objects"][name].asset.find("mesh").get("scale"),
                            sep=" ",
                        ),
                        scale,
                    )

        receiver = cases["S09"]["objects"]["basket_1"]
        site = receiver.worldbody.find(".//site")
        np.testing.assert_allclose(
            np.fromstring(site.get("size"), sep=" "), [0.072, 0.072, 0.09]
        )
        np.testing.assert_allclose(
            np.fromstring(site.get("pos"), sep=" "), [0.0, 0.0, 0.135]
        )

    def test_s07_task_parameters_scale_geometry_and_goal_region_independently(self):
        class Receiver:
            def __init__(self):
                self.asset = ET.fromstring(
                    '<asset><mesh name="mesh" scale="1 1 1" /></asset>'
                )
                self.worldbody = ET.fromstring(
                    '<worldbody><body pos="0 0 0.2">'
                    '<geom size="0.1 0.2 0.3" pos="0 0 0.1" />'
                    '<site size="0.08 0.08 0.1" pos="0 0 0.15" />'
                    "</body></worldbody>"
                )

        receiver = Receiver()
        plan = RUNTIME.ExecutionPlan(
            case_id="S07",
            schedule="static",
            operator="geometry_variant",
            variant="functional_part_geometry",
            targets=("receiver",),
            references=(),
            mechanisms=("geometry",),
            assets=(),
            params={
                "geometry_factors": (1.0, 0.82, 1.05),
                "goal_region_scale": (0.5, 0.6, 0.7),
            },
        )

        RUNTIME.apply_precompile_geometry({"receiver": receiver}, {}, plan)

        np.testing.assert_allclose(
            np.fromstring(receiver.asset.find("mesh").get("scale"), sep=" "),
            [1.0, 0.82, 1.05],
        )
        np.testing.assert_allclose(
            np.fromstring(receiver.worldbody.find(".//site").get("size"), sep=" "),
            [0.04, 0.048, 0.07],
        )

    def test_s07_scales_rotated_drawer_boxes_in_cabinet_axes(self):
        class Cabinet:
            def __init__(self):
                self.worldbody = ET.fromstring(
                    '<worldbody><body><geom type="box" size="0.004 0.08 0.107" '
                    'quat="0.7071067811865476 0 0.7071067811865476 0" />'
                    '</body></worldbody>'
                )

        cabinet = Cabinet()
        path = next((PUBLISHED_BDDL_ROOT / "libero_goal" / "01_static").glob(
            "S07__open_the_middle_drawer_of_the_cabinet.bddl"
        ))
        plan = RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT)
        plan = replace(plan, targets=("cabinet",))
        RUNTIME.apply_precompile_geometry({}, {"cabinet": cabinet}, plan)
        size = np.fromstring(cabinet.worldbody.find(".//geom").get("size"), sep=" ")
        # A local Z axis is cabinet X after the 90-degree rotation. It must
        # retain its width, rather than grow into the cabinet side walls.
        np.testing.assert_allclose(size, [0.004 * 1.2, 0.08 * 0.64, 0.107])

    def test_s07_scales_joint_ranges_in_the_compiled_body_too(self):
        class Cabinet:
            def __init__(self):
                self.worldbody = ET.fromstring(
                    '<worldbody><body><joint type="slide" range="-0.16 0.01" />'
                    '<geom type="box" size="0.004 0.08 0.107" />'
                    '</body></worldbody>'
                )
                self.compiled = ET.fromstring(ET.tostring(self.worldbody.find("body")))
                self.object_properties = {
                    "articulation": {"default_open_ranges": [-0.16, -0.14]}
                }

            def get_obj(self):
                return self.compiled

        cabinet = Cabinet()
        path = next((PUBLISHED_BDDL_ROOT / "libero_goal" / "01_static").glob(
            "S07__open_the_middle_drawer_of_the_cabinet.bddl"
        ))
        plan = RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT)
        plan = replace(plan, targets=("cabinet",))
        RUNTIME.apply_precompile_geometry({}, {"cabinet": cabinet}, plan)
        for root in (cabinet.worldbody, cabinet.compiled):
            np.testing.assert_allclose(
                np.fromstring(root.find(".//joint").get("range"), sep=" "),
                [-0.1024, 0.0064],
            )
        np.testing.assert_allclose(
            cabinet.object_properties["articulation"]["default_open_ranges"],
            [-0.1024, -0.0896],
        )

    @staticmethod
    def _plan(suite: str, case_id: str):
        folder = "01_static" if case_id.startswith("S") else "02_dynamic"
        root = PUBLISHED_BDDL_ROOT if case_id in {"D17", "S07", "S13", "S14"} else BDDL_ROOT
        path = next((root / suite / folder).glob(f"{case_id}__*.bddl"))
        return RUNTIME.build_execution_plan(
            PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT
        )


class RuntimeBehaviorTests(unittest.TestCase):
    def plan(self, suite: str, folder: str, case_id: str):
        root = PUBLISHED_BDDL_ROOT if case_id in {"D17", "S07", "S13", "S14"} else BDDL_ROOT
        path = next((root / suite / folder).glob(f"{case_id}__*.bddl"))
        config = PARSER.parse_bddl_perturbation_config(path)
        return RUNTIME.build_execution_plan(config, ASSET_ROOT)

    def test_s09_closes_only_explicit_initial_articulation_regions(self):
        regions = (
            "wooden_cabinet_1_top_region",
            "wooden_cabinet_1_middle_region",
            "wooden_cabinet_1_bottom_region",
        )
        joints = tuple(region.replace("_region", "_level") for region in regions)
        qpos = np.array([-0.08, -0.07, -0.01], dtype=float)
        qvel = np.array([0.4, -0.3, 0.2], dtype=float)
        joint_indices = {joint: index for index, joint in enumerate(joints)}

        data = types.SimpleNamespace(qpos=qpos, qvel=qvel)
        data.set_joint_qpos = lambda joint, value: qpos.__setitem__(
            joint_indices[joint], value
        )
        model = types.SimpleNamespace(
            get_joint_qvel_addr=lambda joint: joint_indices[joint]
        )
        sites = {
            region: types.SimpleNamespace(
                parent_name="wooden_cabinet_1",
                joints=[joint],
                object_properties={
                    "articulation": {"default_close_ranges": [0.0, 0.005]}
                },
            )
            for region, joint in zip(regions, joints)
        }
        env = types.SimpleNamespace(
            object_sites_dict=sites,
            sim=types.SimpleNamespace(model=model, data=data, forward=lambda: None),
        )
        plan = RUNTIME.ExecutionPlan(
            case_id="S09",
            schedule="static",
            operator="geometry_variant",
            variant="container_opening_clearance_and_pose_coupling",
            targets=("wine_bottle_1", "wooden_cabinet_1"),
            references=(),
            mechanisms=("geometry",),
            assets=(),
            params={"initial_closed_regions": list(regions)},
        )

        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=143)
        runtime.apply_static(env)

        np.testing.assert_allclose(qpos, [0.0025, 0.0025, 0.0025])
        np.testing.assert_allclose(qvel, 0.0)
        self.assertEqual(
            runtime.events[-1]["event"], "initial_articulation_regions_closed"
        )
        self.assertEqual(runtime.events[-1]["regions"], list(regions))

        qpos[:] = [-0.09, -0.06, -0.02]
        qvel[:] = [0.1, 0.2, 0.3]
        runtime.begin_rollout(env)

        np.testing.assert_allclose(qpos, [0.0025, 0.0025, 0.0025])
        np.testing.assert_allclose(qvel, 0.0)

    def test_s09_without_initial_closed_regions_preserves_joint_state(self):
        qpos = np.array([-0.08], dtype=float)
        plan = RUNTIME.ExecutionPlan(
            case_id="S09",
            schedule="static",
            operator="geometry_variant",
            variant="container_opening_clearance_and_pose_coupling",
            targets=("target", "receiver"),
            references=(),
            mechanisms=("geometry",),
            assets=(),
        )
        env = types.SimpleNamespace(
            object_sites_dict={},
            sim=types.SimpleNamespace(
                model=types.SimpleNamespace(),
                data=types.SimpleNamespace(qpos=qpos),
            ),
        )

        RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=143).apply_static(env)

        np.testing.assert_allclose(qpos, [-0.08])

    def test_s09_can_close_explicit_regions_at_the_closed_endpoint(self):
        region = "wooden_cabinet_1_middle_region"
        joint = "wooden_cabinet_1_middle_level"
        qpos = np.array([-0.08], dtype=float)
        qvel = np.array([0.4], dtype=float)
        data = types.SimpleNamespace(qpos=qpos, qvel=qvel)
        data.set_joint_qpos = lambda name, value: qpos.__setitem__(0, value)
        model = types.SimpleNamespace(get_joint_qvel_addr=lambda name: 0)
        site = types.SimpleNamespace(
            parent_name="wooden_cabinet_1",
            joints=[joint],
            object_properties={
                "articulation": {"default_close_ranges": [0.0, 0.005]}
            },
        )
        env = types.SimpleNamespace(
            object_sites_dict={region: site},
            sim=types.SimpleNamespace(model=model, data=data, forward=lambda: None),
        )
        plan = RUNTIME.ExecutionPlan(
            case_id="S09",
            schedule="static",
            operator="geometry_variant",
            variant="container_opening_clearance_and_pose_coupling",
            targets=("wine_bottle_1", "wooden_cabinet_1"),
            references=(),
            mechanisms=("geometry",),
            assets=(),
            params={
                "initial_closed_regions": [region],
                "initial_closed_region_endpoint": True,
            },
        )

        RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=143).apply_static(env)

        np.testing.assert_allclose(qpos, [0.0])
        np.testing.assert_allclose(qvel, [0.0])

    def test_s05_grounded_opt_in_rejects_an_occupied_path_position(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="S05",
            schedule="static",
            operator="asset_or_appearance",
            variant="path_barrier",
            targets=("target", "receiver"),
            references=(),
            mechanisms=("physical_obstacle",),
            assets=(
                RUNTIME.AssetSpec(
                    "generated/barrier_panel", Path("unused.xml"), staged=False
                ),
            ),
            params={
                "barrier_path_fraction": 0.45,
                "barrier_lateral_offset_m": 0.0,
                "ground_barrier_to_support": True,
                "support_surface": "main_table",
            },
        )
        poses = {
            "target": np.array([0.0, 0.0, 1.0], dtype=float),
            "receiver": np.array([1.0, 0.0, 1.0], dtype=float),
        }

        with mock.patch.object(RUNTIME, "_entity_exists", return_value=True), mock.patch.object(
            RUNTIME, "_static_asset_reference_name", return_value="target"
        ), mock.patch.object(
            RUNTIME,
            "_entity_pose",
            side_effect=lambda env, name: (poses[name].copy(), np.array([1.0, 0.0, 0.0, 0.0])),
        ), mock.patch.object(
            RUNTIME,
            "_functional_anchor",
            return_value=(poses["receiver"].copy(), "receiver"),
        ), mock.patch.object(
            RUNTIME,
            "_grounded_entity_position",
            return_value=(np.array([0.45, 0.0, 0.9]), "table_collision"),
        ), mock.patch.object(
            RUNTIME, "_candidate_is_clear", return_value=False
        ), mock.patch.object(
            RUNTIME, "_set_entity_pose"
        ) as set_pose:
            with self.assertRaisesRegex(
                RUNTIME.PerturbationValidationError,
                "grounded barrier position is occupied",
            ):
                RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=143).apply_static(
                    types.SimpleNamespace()
                )

        set_pose.assert_not_called()

    def test_s05_without_grounding_opt_in_keeps_the_original_y_fallback(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="S05",
            schedule="static",
            operator="asset_or_appearance",
            variant="path_barrier",
            targets=("target", "receiver"),
            references=(),
            mechanisms=("physical_obstacle",),
            assets=(
                RUNTIME.AssetSpec(
                    "generated/barrier_panel", Path("unused.xml"), staged=False
                ),
            ),
            params={"barrier_path_fraction": 0.45, "barrier_lateral_offset_m": 0.0},
        )
        poses = {
            "target": np.array([0.0, 0.0, 1.0], dtype=float),
            "receiver": np.array([1.0, 0.0, 1.0], dtype=float),
        }

        with mock.patch.object(RUNTIME, "_entity_exists", return_value=True), mock.patch.object(
            RUNTIME, "_static_asset_reference_name", return_value="target"
        ), mock.patch.object(
            RUNTIME,
            "_entity_pose",
            side_effect=lambda env, name: (poses[name].copy(), np.array([1.0, 0.0, 0.0, 0.0])),
        ), mock.patch.object(
            RUNTIME,
            "_functional_anchor",
            return_value=(poses["receiver"].copy(), "receiver"),
        ), mock.patch.object(
            RUNTIME, "_candidate_is_clear", return_value=False
        ), mock.patch.object(
            RUNTIME, "_set_entity_pose"
        ) as set_pose:
            RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=143).apply_static(
                types.SimpleNamespace()
            )

        np.testing.assert_allclose(set_pose.call_args.args[2], [0.45, 0.11, 1.0])

    def test_static_clutter_and_similar_distractor_use_distinct_anchors(self):
        clutter = self.plan("libero_spatial", "01_static", "S10")
        distractor = self.plan("libero_spatial", "01_static", "S11")
        # Exercise explicit task references, independent of the released asset layout.
        clutter = replace(clutter, references=("glazed_rim_porcelain_ramekin_1",))

        self.assertEqual(
            RUNTIME._static_asset_reference_name(clutter),
            "glazed_rim_porcelain_ramekin_1",
        )
        self.assertEqual(
            RUNTIME._static_asset_reference_name(distractor),
            "akita_black_bowl_2",
        )

    def test_d06_moves_every_explicit_disturbance_target_by_at_least_ten_cm(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D06",
            schedule="dynamic",
            operator="pose_transform",
            variant="distractor_move_or_local_rearrangement",
            targets=("goal",),
            references=(),
            mechanisms=("dynamic_pose",),
            assets=(),
            disturbance_targets=("a", "b"),
            trigger="task_phase",
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)

        class Sim:
            def __init__(self):
                self.model = types.SimpleNamespace(
                    body_pos=np.array(
                        [
                            [0.00, 0.00, 0.90],
                            [0.25, 0.25, 0.90],
                            [-0.25, 0.25, 0.90],
                        ],
                        dtype=float,
                    ),
                    body_quat=np.tile([1.0, 0.0, 0.0, 0.0], (3, 1)),
                )
                self.data = types.SimpleNamespace(
                    body_xpos=self.model.body_pos.copy(),
                    body_xquat=self.model.body_quat.copy(),
                )

            def forward(self):
                self.data.body_xpos[:] = self.model.body_pos
                self.data.body_xquat[:] = self.model.body_quat

        sim = Sim()
        env = types.SimpleNamespace(
            obj_body_id={"a": 0, "b": 1, "goal": 2},
            objects_dict={
                "a": types.SimpleNamespace(joints=None),
                "b": types.SimpleNamespace(joints=None),
                "goal": types.SimpleNamespace(joints=None),
            },
            workspace_offset=np.array([0.0, 0.0, 0.9]),
            sim=sim,
        )
        runtime._dynamic_triggered = lambda _env, _step: True
        before = {name: sim.data.body_xpos[index].copy() for name, index in {"a": 0, "b": 1}.items()}

        runtime.before_simulation_step(env, step=48)

        self.assertEqual(runtime.events[-1]["targets"], ["a", "b"])
        for name, index in {"a": 0, "b": 1}.items():
            displacement = np.linalg.norm(sim.data.body_xpos[index, :2] - before[name][:2])
            self.assertGreaterEqual(displacement, 0.10)

    def test_d06_explicit_empty_disturbance_list_is_a_noop_event(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D06",
            schedule="dynamic",
            operator="pose_transform",
            variant="distractor_move_or_local_rearrangement",
            targets=("goal",),
            references=(),
            mechanisms=("dynamic_pose",),
            assets=(),
            disturbance_targets=(),
            trigger="task_phase",
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)
        runtime._dynamic_triggered = lambda _env, _step: True
        env = types.SimpleNamespace(
            obj_body_id={"goal": 0},
            objects_dict={"goal": types.SimpleNamespace(joints=None)},
            sim=types.SimpleNamespace(
                model=types.SimpleNamespace(
                    body_pos=np.array([[0.0, 0.0, 0.9]]),
                    body_quat=np.array([[1.0, 0.0, 0.0, 0.0]]),
                ),
                data=types.SimpleNamespace(
                    body_xpos=np.array([[0.0, 0.0, 0.9]]),
                    body_xquat=np.array([[1.0, 0.0, 0.0, 0.0]]),
                ),
            ),
        )
        env.sim.forward = lambda: None

        runtime.before_simulation_step(env, step=48)

        self.assertEqual(runtime.events[-1]["targets"], [])

    def test_d06_rolls_back_all_targets_when_a_later_move_penetrates(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D06",
            schedule="dynamic",
            operator="pose_transform",
            variant="distractor_move_or_local_rearrangement",
            targets=("goal",),
            references=(),
            mechanisms=("dynamic_pose",),
            assets=(),
            disturbance_targets=("a", "b"),
            trigger="task_phase",
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)

        class Sim:
            def __init__(self):
                self.initial = np.array(
                    [[0.00, 0.00, 0.90], [0.25, 0.25, 0.90], [-0.25, 0.25, 0.90]],
                    dtype=float,
                )
                self.model = types.SimpleNamespace(
                    nbody=3,
                    body_parentid=np.array([-1, -1, -1]),
                    body_pos=self.initial.copy(),
                    body_quat=np.tile([1.0, 0.0, 0.0, 0.0], (3, 1)),
                    geom_bodyid=np.array([1, 2]),
                    body_id2name=lambda body_id: ("a", "b", "goal")[body_id],
                )
                self.data = types.SimpleNamespace(
                    body_xpos=self.model.body_pos.copy(),
                    body_xquat=self.model.body_quat.copy(),
                    ncon=0,
                    contact=[],
                )

            def forward(self):
                self.data.body_xpos[:] = self.model.body_pos
                self.data.body_xquat[:] = self.model.body_quat
                moved_b = not np.allclose(self.model.body_pos[1], self.initial[1])
                self.data.ncon = int(moved_b)
                self.data.contact = (
                    [types.SimpleNamespace(dist=-0.01, geom1=0, geom2=1)]
                    if moved_b
                    else []
                )

        sim = Sim()
        env = types.SimpleNamespace(
            obj_body_id={"a": 0, "b": 1, "goal": 2},
            objects_dict={
                "a": types.SimpleNamespace(joints=None),
                "b": types.SimpleNamespace(joints=None),
                "goal": types.SimpleNamespace(joints=None),
            },
            workspace_offset=np.array([0.0, 0.0, 0.9]),
            sim=sim,
        )
        runtime._dynamic_triggered = lambda _env, _step: True

        with self.assertRaises(RUNTIME.PerturbationValidationError):
            runtime.before_simulation_step(env, step=48)

        np.testing.assert_allclose(sim.data.body_xpos, sim.initial)
        self.assertFalse(runtime.events)

    def test_s19_degrades_rgb_without_mutating_the_simulator_observation(self):
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_10", "01_static", "S19"), seed=7
        )
        image = np.full((32, 32, 3), 128, dtype=np.uint8)
        obs = {"agentview_image": image}

        changed = runtime.transform_observation(obs, step=0)

        self.assertFalse(np.array_equal(changed["agentview_image"], image))
        self.assertTrue(np.all(image == 128))

    def test_runtime_seed_can_be_replayed_for_identical_observation_noise(self):
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_10", "01_static", "S19")
        )
        observation = {"agentview_image": np.full((16, 16, 3), 128, dtype=np.uint8)}

        runtime.set_seed(142)
        first = runtime.transform_observation(observation, step=0)
        runtime.set_seed(142)
        second = runtime.transform_observation(observation, step=0)
        runtime.set_seed(143)
        changed = runtime.transform_observation(observation, step=0)

        np.testing.assert_array_equal(first["agentview_image"], second["agentview_image"])
        self.assertFalse(
            np.array_equal(first["agentview_image"], changed["agentview_image"])
        )

    def test_s14_changes_scene_domain_without_flat_s13_green(self):
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_goal", "01_static", "S14"), seed=7
        )

        class Sim:
            def __init__(self):
                self.model = types.SimpleNamespace(
                    ngeom=2,
                    geom_rgba=np.array(
                        [[0.8, 0.4, 0.2, 1.0], [0.2, 0.6, 0.9, 1.0]], dtype=float
                    ),
                    light_diffuse=np.ones((1, 3), dtype=float),
                    light_ambient=np.full((1, 3), 0.5, dtype=float),
                )

            def forward(self):
                pass

        sim = Sim()
        before = sim.model.geom_rgba.copy()
        env = types.SimpleNamespace(sim=sim)

        changed = runtime._change_scene_domain(env)

        self.assertEqual(changed, 2)
        self.assertFalse(np.array_equal(sim.model.geom_rgba, before))
        self.assertFalse(
            np.allclose(sim.model.geom_rgba[0, :3], np.array([0.18, 0.72, 0.38]))
        )

    def test_s04_swaps_xy_without_changing_height_or_orientation(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="S04",
            schedule="static",
            operator="pose_transform",
            variant="planar_object_position_swap",
            targets=("target", "distractor"),
            references=(),
            mechanisms=("pose",),
            assets=(),
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)

        class Sim:
            def __init__(self):
                self.model = types.SimpleNamespace(
                    body_pos=np.array(
                        [[-0.20, -0.10, 0.91], [0.16, 0.22, 0.96]], dtype=float
                    ),
                    body_quat=np.array(
                        [[1.0, 0.0, 0.0, 0.0], [0.9239, 0.0, 0.0, 0.3827]],
                        dtype=float,
                    ),
                )
                self.data = types.SimpleNamespace(
                    body_xpos=self.model.body_pos.copy(),
                    body_xquat=self.model.body_quat.copy(),
                )

            def forward(self):
                self.data.body_xpos[:] = self.model.body_pos
                self.data.body_xquat[:] = self.model.body_quat

        sim = Sim()
        before_positions = sim.data.body_xpos.copy()
        before_quaternions = sim.data.body_xquat.copy()
        env = types.SimpleNamespace(
            obj_body_id={"target": 0, "distractor": 1},
            objects_dict={
                "target": types.SimpleNamespace(joints=None),
                "distractor": types.SimpleNamespace(joints=None),
            },
            sim=sim,
        )

        runtime.apply_static(env)

        np.testing.assert_allclose(sim.data.body_xpos[0, :2], before_positions[1, :2])
        np.testing.assert_allclose(sim.data.body_xpos[1, :2], before_positions[0, :2])
        np.testing.assert_allclose(sim.data.body_xpos[:, 2], before_positions[:, 2])
        np.testing.assert_allclose(sim.data.body_xquat, before_quaternions)
        self.assertEqual(runtime.events[-1]["event"], "planar_object_position_swap")

    def test_d08_camera_dropout_is_bounded_and_restores(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D08",
            schedule="dynamic",
            operator="observation_fault",
            variant="camera_dropout_then_restore",
            targets=("robot0_eye_in_hand",),
            references=(),
            mechanisms=("observation",),
            assets=(),
            trigger="task_phase",
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)
        agentview = np.full((8, 8, 3), 200, dtype=np.uint8)
        wrist = np.full((8, 8, 3), 100, dtype=np.uint8)
        obs = {
            "agentview_image": agentview,
            "robot0_eye_in_hand_image": wrist,
        }
        target = np.array([0.0, 0.0, 0.90])
        data = types.SimpleNamespace(
            body_xpos=np.array([target, [0.30, 0.0, 0.90]]),
            body_xquat=np.tile([1.0, 0.0, 0.0, 0.0], (2, 1)),
            site_xpos=np.array([[0.50, 0.50, 1.10]]),
        )
        env = types.SimpleNamespace(
            obj_body_id={"goal_object": 0, "receiver": 1},
            object_sites_dict={},
            parsed_problem={"goal_state": [["on", "goal_object", "receiver"]]},
            sim=types.SimpleNamespace(data=data),
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )

        runtime.before_simulation_step(env, step=200)
        before = runtime.transform_observation(obs, step=200)
        data.site_xpos[0] = target + np.array([0.0, 0.0, 0.10])
        runtime.before_simulation_step(env, step=201)
        during = runtime.transform_observation(obs, step=201)
        after = runtime.transform_observation(obs, step=225)

        self.assertTrue(np.array_equal(before["agentview_image"], agentview))
        self.assertTrue(np.array_equal(before["robot0_eye_in_hand_image"], wrist))
        self.assertTrue(np.array_equal(during["agentview_image"], agentview))
        self.assertTrue(np.all(during["robot0_eye_in_hand_image"] == 0))
        self.assertTrue(np.array_equal(after["agentview_image"], agentview))
        self.assertTrue(np.array_equal(after["robot0_eye_in_hand_image"], wrist))
        self.assertEqual(runtime.events[-1]["step"], 201)

    def test_d09_restores_mujoco_lighting_when_the_event_window_ends(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D09",
            schedule="dynamic",
            operator="observation_fault",
            variant="light_shadow_or_exposure_change",
            targets=("rgb",),
            references=(),
            mechanisms=("lighting", "observation"),
            assets=(),
            trigger="task_phase",
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)
        target = np.array([0.0, 0.0, 0.90])

        class Sim:
            def __init__(self):
                self.model = types.SimpleNamespace(
                    light_diffuse=np.array([[0.8, 0.7, 0.6]], dtype=float),
                    light_ambient=np.array([[0.2, 0.3, 0.4]], dtype=float),
                )
                self.data = types.SimpleNamespace(
                    body_xpos=np.array([target, [0.30, 0.0, 0.90]]),
                    body_xquat=np.tile([1.0, 0.0, 0.0, 0.0], (2, 1)),
                    site_xpos=np.array([[0.50, 0.50, 1.10]]),
                )

            def forward(self):
                pass

        sim = Sim()
        env = types.SimpleNamespace(
            obj_body_id={"goal_object": 0, "receiver": 1},
            object_sites_dict={},
            parsed_problem={"goal_state": [["on", "goal_object", "receiver"]]},
            sim=sim,
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        baseline_diffuse = sim.model.light_diffuse.copy()
        baseline_ambient = sim.model.light_ambient.copy()
        runtime.prepare_reset(env)

        sim.data.site_xpos[0] = target + np.array([0.0, 0.0, 0.10])
        runtime.before_simulation_step(env, step=201)
        np.testing.assert_allclose(sim.model.light_diffuse, baseline_diffuse * 0.48)
        np.testing.assert_allclose(sim.model.light_ambient, baseline_ambient * 0.48)
        changed = runtime.events[-1]
        self.assertEqual(changed["event"], "dynamic_lighting_change")
        self.assertEqual(changed["requested_value"], {"lighting_factor": 0.48})
        np.testing.assert_array_equal(
            changed["baseline_value"]["light_diffuse"], baseline_diffuse
        )
        np.testing.assert_array_equal(
            changed["baseline_value"]["light_ambient"], baseline_ambient
        )
        np.testing.assert_allclose(
            changed["applied_value"]["light_diffuse"], baseline_diffuse * 0.48
        )
        np.testing.assert_allclose(
            changed["applied_value"]["light_ambient"], baseline_ambient * 0.48
        )

        runtime.before_simulation_step(env, step=225)

        np.testing.assert_array_equal(sim.model.light_diffuse, baseline_diffuse)
        np.testing.assert_array_equal(sim.model.light_ambient, baseline_ambient)
        restored = runtime.events[-1]
        self.assertEqual(restored["event"], "dynamic_lighting_restored")
        self.assertEqual(restored["step"], 225)
        np.testing.assert_array_equal(
            restored["restored_value"]["light_diffuse"], baseline_diffuse
        )
        np.testing.assert_array_equal(
            restored["restored_value"]["light_ambient"], baseline_ambient
        )

    def test_d14_triggers_on_task_target_approach_not_rollout_step(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D14",
            schedule="dynamic",
            operator="timing_or_action_fault",
            variant="command_drop_or_repeat",
            targets=("action",),
            references=(),
            mechanisms=("action_timing",),
            assets=(),
            trigger="task_phase",
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)
        target = np.array([0.0, 0.0, 0.90])
        receiver = np.array([0.30, 0.0, 0.90])
        data = types.SimpleNamespace(
            body_xpos=np.array([target, receiver]),
            body_xquat=np.tile([1.0, 0.0, 0.0, 0.0], (2, 1)),
            site_xpos=np.array([[0.50, 0.50, 1.10]]),
        )
        env = types.SimpleNamespace(
            obj_body_id={"goal_object": 0, "receiver": 1},
            object_sites_dict={},
            parsed_problem={"goal_state": [["on", "goal_object", "receiver"]]},
            sim=types.SimpleNamespace(data=data),
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        previous = np.array([0.1, 0, 0, 0, 0, 0, -1.0])
        far_action = np.array([0.8, 0, 0, 0, 0, 0, 1.0])
        trigger_action = np.array([-0.4, 0, 0, 0, 0, 0, -1.0])
        runtime.transform_action(previous, step=0)
        runtime.transform_gripper_force_command(0.25, step=0)

        runtime.before_simulation_step(env, step=300)
        np.testing.assert_array_equal(
            runtime.transform_action(far_action, step=300), far_action
        )

        data.site_xpos[0] = target + np.array([0.0, 0.0, 0.10])
        runtime.before_simulation_step(env, step=301)

        np.testing.assert_array_equal(
            runtime.transform_action(trigger_action, step=301), far_action
        )
        self.assertEqual(runtime.transform_gripper_force_command(0.90, step=301), 0.25)
        self.assertEqual(runtime.events[-1]["event"], "command_drop_repeat")
        self.assertEqual(runtime.events[-1]["step"], 301)

    def test_d15_replays_a_stale_action_chunk_in_order_then_resumes(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D15",
            schedule="dynamic",
            operator="timing_or_action_fault",
            variant="stale_chunk_late_chunk_or_replan_interrupt",
            targets=("action_chunk", "replan"),
            references=(),
            mechanisms=("action_timing",),
            assets=(),
            trigger="state_change",
            params={"chunk_size": 4, "stale_chunk_steps": 4},
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)
        target = np.array([0.0, 0.0, 0.90])

        class Sim:
            def __init__(self):
                self.data = types.SimpleNamespace(
                    body_xpos=np.array([target, [0.30, 0.0, 0.90]], dtype=float),
                    body_xquat=np.tile([1.0, 0.0, 0.0, 0.0], (2, 1)),
                    site_xpos=np.array([[0.50, 0.50, 1.10]], dtype=float),
                )

        sim = Sim()
        env = types.SimpleNamespace(
            obj_body_id={"goal_object": 0, "receiver": 1},
            objects_dict={
                "goal_object": types.SimpleNamespace(joints=None),
                "receiver": types.SimpleNamespace(joints=None),
            },
            object_sites_dict={},
            parsed_problem={"goal_state": [["on", "goal_object", "receiver"]]},
            sim=sim,
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        runtime.apply_static(env)
        old_chunk = [
            np.full(7, value, dtype=np.float64) for value in (0.1, 0.2, 0.3, 0.4)
        ]
        for index, action in enumerate(old_chunk, start=44):
            runtime.before_simulation_step(env, step=index)
            np.testing.assert_array_equal(runtime.transform_action(action, step=index), action)

        sim.data.body_xpos[0] = target + np.array([0.08, 0.0, 0.08])
        sim.data.site_xpos[0] = sim.data.body_xpos[0] + np.array([0.0, 0.0, 0.04])
        runtime.before_simulation_step(env, step=97)
        new_actions = [np.full(7, value, dtype=np.float64) for value in (1.1, 1.2, 1.3, 1.4)]
        replayed = [
            runtime.transform_action(action, step=97 + index)
            for index, action in enumerate(new_actions)
        ]
        for actual, expected in zip(replayed, old_chunk):
            np.testing.assert_array_equal(actual, expected)

        resumed = np.full(7, 2.0, dtype=np.float64)
        np.testing.assert_array_equal(runtime.transform_action(resumed, step=101), resumed)
        self.assertEqual(runtime.events[-1]["event"], "stale_action_chunk")
        self.assertEqual(runtime.events[-1]["chunk_length"], 4)
        self.assertEqual(runtime.events[-1]["step"], 97)

    def test_d14_and_d15_diagnostics_report_their_effective_action_steps(self):
        plans = (
            RUNTIME.ExecutionPlan(
                case_id="D14",
                schedule="dynamic",
                operator="timing_or_action_fault",
                variant="command_drop_or_repeat",
                targets=("action",),
                references=(),
                mechanisms=("action_timing",),
                assets=(),
                params={"event_duration_steps": 99},
            ),
            RUNTIME.ExecutionPlan(
                case_id="D15",
                schedule="dynamic",
                operator="timing_or_action_fault",
                variant="stale_chunk_late_chunk_or_replan_interrupt",
                targets=("action_chunk", "replan"),
                references=(),
                mechanisms=("action_timing",),
                assets=(),
                params={
                    "chunk_size": 4,
                    "stale_chunk_steps": 4,
                    "event_duration_steps": 99,
                },
            ),
        )

        durations = [
            RUNTIME.NonPhysicalPerturbationRuntime(plan).diagnostics()[
                "event_duration_steps"
            ]
            for plan in plans
        ]

        self.assertEqual(durations, [99, 4])

    def test_d16_uses_the_configured_bounded_takeover_duration(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D16",
            schedule="dynamic",
            operator="state_or_language_event",
            variant="bounded_action_takeover_or_reachable_state_offset",
            targets=("robot0",),
            references=(),
            mechanisms=("action_takeover",),
            assets=(),
            trigger="task_phase",
            params={"event_duration_steps": 2},
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)
        target = np.array([0.0, 0.0, 0.90])
        data = types.SimpleNamespace(
            body_xpos=np.array([target, [0.30, 0.0, 0.90]]),
            body_xquat=np.tile([1.0, 0.0, 0.0, 0.0], (2, 1)),
            site_xpos=np.array([target + np.array([0.0, 0.0, 0.10])]),
        )
        env = types.SimpleNamespace(
            obj_body_id={"goal_object": 0, "receiver": 1},
            object_sites_dict={},
            parsed_problem={"goal_state": [["on", "goal_object", "receiver"]]},
            sim=types.SimpleNamespace(data=data),
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        action = np.array([0.3, -0.2, 0.1, 0.0, 0.0, 0.0, 1.0])

        runtime.before_simulation_step(env, step=50)
        first = runtime.transform_action(action, step=50)
        second = runtime.transform_action(action, step=51)
        resumed = runtime.transform_action(action, step=52)

        self.assertEqual(first[0], 0.12)
        self.assertEqual(second[0], 0.12)
        np.testing.assert_array_equal(resumed, action)
        self.assertEqual(runtime.diagnostics()["event_duration_steps"], 2)

    def test_d17_grasp_failure_window_starts_when_the_event_actually_triggers(self):
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_spatial", "02_dynamic", "D17"), seed=7
        )
        target = runtime.plan.targets[0]
        data = types.SimpleNamespace(
            body_xpos=np.array([[0.4, 0.4, 0.9]]),
            body_xquat=np.array([[1.0, 0.0, 0.0, 0.0]]),
            site_xpos=np.array([[0.4, 0.4, 0.98]]),
        )
        env = types.SimpleNamespace(
            obj_body_id={target: 0},
            sim=types.SimpleNamespace(data=data),
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        runtime.previous_action = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0])
        runtime.before_simulation_step(env, step=37)

        changed = runtime.transform_action(
            np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0]), step=37
        )

        self.assertEqual(changed[-1], -1.0)
        self.assertEqual(runtime.transform_gripper_force_command(0.8, step=37), 0.0)

    def test_d17_does_not_use_a_time_fallback_without_a_grasp_attempt(self):
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_spatial", "02_dynamic", "D17"), seed=7
        )
        target = runtime.plan.targets[0]
        env = types.SimpleNamespace(
            obj_body_id={target: 0},
            sim=types.SimpleNamespace(
                data=types.SimpleNamespace(
                    body_xpos=np.array([[0.4, 0.4, 0.9]]),
                    body_xquat=np.array([[1.0, 0.0, 0.0, 0.0]]),
                    site_xpos=np.array([[0.4, 0.4, 0.98]]),
                )
            ),
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )

        runtime.before_simulation_step(env, step=300)

        self.assertFalse(runtime.events)

    def test_d17_releases_after_seven_centimeter_retreat_and_does_not_retrigger(self):
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_spatial", "02_dynamic", "D17"), seed=7
        )
        target_name = runtime.plan.targets[0]
        target = np.array([0.4, 0.4, 0.9])
        trigger_eef = target + np.array([0.0, 0.0, 0.08])
        data = types.SimpleNamespace(
            body_xpos=np.array([target]),
            body_xquat=np.array([[1.0, 0.0, 0.0, 0.0]]),
            site_xpos=np.array([trigger_eef]),
        )
        env = types.SimpleNamespace(
            obj_body_id={target_name: 0},
            sim=types.SimpleNamespace(data=data),
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        closing = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0])

        runtime.previous_action = closing.copy()
        runtime.before_simulation_step(env, step=37)
        self.assertEqual(runtime.transform_action(closing, step=37)[-1], -1.0)

        data.site_xpos[0] = trigger_eef + np.array([0.069, 0.0, 0.0])
        runtime.before_simulation_step(env, step=38)
        self.assertEqual(runtime.transform_action(closing, step=38)[-1], -1.0)

        data.site_xpos[0] = trigger_eef + np.array([0.071, 0.0, 0.0])
        runtime.before_simulation_step(env, step=39)
        self.assertEqual(runtime.transform_action(closing, step=39)[-1], 1.0)

        data.site_xpos[0] = trigger_eef
        runtime.before_simulation_step(env, step=40)
        self.assertEqual(runtime.transform_action(closing, step=40)[-1], 1.0)
        self.assertEqual(
            [event["event"] for event in runtime.events],
            [
                "grasp_failure_window_started",
                "recoverable_grasp_failure",
                "grasp_failure_window_ended",
            ],
        )
        self.assertEqual(runtime.events[-1]["reason"], "retreated")

    def test_d17_releases_when_the_bounded_window_expires_without_a_retreat(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D17",
            schedule="dynamic",
            operator="state_or_language_event",
            variant="grasp_failure_result",
            targets=("goal_object", "gripper"),
            references=(),
            mechanisms=("state_event",),
            assets=(),
            trigger="grasp_attempt",
            params={
                "interaction_mode": "placement",
                "event_duration_steps": 3,
                "recovery_retreat_m": 0.07,
                "grasp_distance_m": 0.12,
                "grasp_initial_tolerance_m": 0.035,
                "contact_fallback_distance_m": 0.055,
                "wrapper_fallback_distance_m": 0.12,
                "articulation_grasp_distance_m": 0.14,
            },
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)
        target = np.array([0.4, 0.4, 0.9])
        data = types.SimpleNamespace(
            body_xpos=np.array([target]),
            body_xquat=np.array([[1.0, 0.0, 0.0, 0.0]]),
            site_xpos=np.array([target + np.array([0.0, 0.0, 0.08])]),
        )
        env = types.SimpleNamespace(
            obj_body_id={"goal_object": 0},
            sim=types.SimpleNamespace(data=data),
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        closing = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0])

        runtime.previous_action = closing.copy()
        runtime.before_simulation_step(env, step=37)
        self.assertEqual(runtime.transform_action(closing, step=39)[-1], -1.0)

        runtime.before_simulation_step(env, step=40)

        self.assertEqual(runtime.transform_action(closing, step=40)[-1], 1.0)
        self.assertEqual(runtime.events[-1]["event"], "grasp_failure_window_ended")
        self.assertEqual(runtime.events[-1]["reason"], "duration_elapsed")
        self.assertEqual(runtime.events[-1]["step"], 40)

    def test_d01_combines_xy_translation_with_yaw_rotation(self):
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_goal", "02_dynamic", "D01"), seed=7
        )
        target = runtime.plan.targets[0]

        class Sim:
            def __init__(self):
                self.model = types.SimpleNamespace(
                    body_pos=np.array([[0.0, 0.0, 0.9]]),
                    body_quat=np.array([[1.0, 0.0, 0.0, 0.0]]),
                )
                self.data = types.SimpleNamespace(
                    body_xpos=self.model.body_pos.copy(),
                    body_xquat=self.model.body_quat.copy(),
                    site_xpos=np.array([[0.05, 0.05, 0.95]]),
                )

            def forward(self):
                self.data.body_xpos[:] = self.model.body_pos
                self.data.body_xquat[:] = self.model.body_quat

        sim = Sim()
        env = types.SimpleNamespace(
            obj_body_id={target: 0},
            objects_dict={target: types.SimpleNamespace(joints=None)},
            workspace_offset=np.array([0.0, 0.0, 0.9]),
            sim=sim,
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        runtime.before_simulation_step(env, step=23)

        self.assertFalse(np.allclose(sim.data.body_xpos[0, :2], [0.0, 0.0]))
        self.assertFalse(np.allclose(sim.data.body_xquat[0], [1.0, 0.0, 0.0, 0.0]))

    def test_d02_moves_wine_rack_across_its_narrow_goal_axis(self):
        delta = RUNTIME._dynamic_pose_requested_delta("D02", "wine_rack_1")

        np.testing.assert_allclose(delta, [0.0, 0.09])
        self.assertGreater(np.linalg.norm(delta), 0.08)

    def test_repo_d02_moves_basket_far_enough_from_a_held_can(self):
        path = next(
            (
                ROOT.parent
                / "assets"
                / "bddl"
                / "libero-pro2.0-1680-v1"
                / "libero_object"
                / "02_dynamic"
            ).glob("D02__*.bddl")
        )
        plan = RUNTIME.build_execution_plan(
            PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)

        class Sim:
            def __init__(self):
                self.model = types.SimpleNamespace(
                    body_pos=np.array(
                        [
                            [0.01448, 0.25723, 0.9],
                            [0.01448, 0.25723, 0.9],
                        ]
                    ),
                    body_quat=np.tile([1.0, 0.0, 0.0, 0.0], (2, 1)),
                )
                self.data = types.SimpleNamespace(
                    body_xpos=self.model.body_pos.copy(),
                    body_xquat=self.model.body_quat.copy(),
                )

            def forward(self):
                self.data.body_xpos[:] = self.model.body_pos
                self.data.body_xquat[:] = self.model.body_quat

        sim = Sim()
        env = types.SimpleNamespace(
            obj_body_id={"basket_1": 0, "alphabet_soup_1": 1},
            objects_dict={
                "basket_1": types.SimpleNamespace(joints=None),
                "alphabet_soup_1": types.SimpleNamespace(joints=None),
            },
            workspace_offset=np.array([0.0, 0.0, 0.9]),
            sim=sim,
        )
        runtime._dynamic_triggered = lambda env, step: True

        runtime.before_simulation_step(env, step=48)

        np.testing.assert_allclose(plan.params["offset_xy"], [-0.12, 0.09])
        np.testing.assert_allclose(
            runtime.events[-1]["delta_xy"], plan.params["offset_xy"]
        )
        self.assertAlmostEqual(
            np.linalg.norm(
                sim.data.body_xpos[0, :2] - sim.data.body_xpos[1, :2]
            ),
            0.15,
        )

    def test_safe_offset_pose_expands_search_when_primary_offsets_are_blocked(self):
        requested = np.array([-0.055, 0.035])
        primary_offsets = (
            requested,
            np.array([-requested[0], requested[1]]),
            np.array([requested[0], -requested[1]]),
            -requested,
            np.array([requested[1], requested[0]]),
            np.array([-requested[1], -requested[0]]),
        )

        class Sim:
            def __init__(self):
                positions = [np.array([0.0, 0.0, 0.9])]
                positions.extend(
                    np.array([offset[0], offset[1], 0.9])
                    for offset in primary_offsets
                )
                self.model = types.SimpleNamespace(
                    body_pos=np.asarray(positions),
                    body_quat=np.tile([1.0, 0.0, 0.0, 0.0], (7, 1)),
                )
                self.data = types.SimpleNamespace(
                    body_xpos=self.model.body_pos.copy(),
                    body_xquat=self.model.body_quat.copy(),
                )

            def forward(self):
                self.data.body_xpos[:] = self.model.body_pos
                self.data.body_xquat[:] = self.model.body_quat

        sim = Sim()
        names = ["moving"] + [f"blocker_{index}" for index in range(6)]
        env = types.SimpleNamespace(
            obj_body_id={name: index for index, name in enumerate(names)},
            objects_dict={name: types.SimpleNamespace(joints=None) for name in names},
            workspace_offset=np.array([0.0, 0.0, 0.9]),
            sim=sim,
        )

        before, after, applied = RUNTIME._safe_offset_pose(
            env, "moving", tuple(requested)
        )

        np.testing.assert_allclose(before, [0.0, 0.0, 0.9])
        self.assertGreater(np.linalg.norm(applied), np.linalg.norm(requested))
        self.assertTrue(
            RUNTIME._candidate_is_clear(
                env, "moving", after[:2], minimum_gap=0.08
            )
        )

    def test_d18_moves_a_carried_object_to_a_reachable_support_height(self):
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_goal", "02_dynamic", "D18"), seed=7
        )
        target = runtime.plan.targets[0]

        class Sim:
            def __init__(self):
                self.model = types.SimpleNamespace(
                    body_pos=np.array([[0.0, 0.0, 0.9]]),
                    body_quat=np.array([[1.0, 0.0, 0.0, 0.0]]),
                )
                self.data = types.SimpleNamespace(
                    body_xpos=self.model.body_pos.copy(),
                    body_xquat=self.model.body_quat.copy(),
                    site_xpos=np.array([[0.0, 0.0, 1.15]]),
                )

            def forward(self):
                self.data.body_xpos[:] = self.model.body_pos
                self.data.body_xquat[:] = self.model.body_quat

        sim = Sim()
        env = types.SimpleNamespace(
            obj_body_id={target: 0},
            objects_dict={target: types.SimpleNamespace(joints=None)},
            workspace_offset=np.array([0.0, 0.0, 0.9]),
            sim=sim,
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        runtime.apply_static(env)
        runtime.previous_action = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0])
        sim.model.body_pos[0, 2] = 1.15
        sim.forward()

        runtime.before_simulation_step(env, step=2)

        self.assertAlmostEqual(sim.data.body_xpos[0, 2], 0.9)
        self.assertFalse(np.allclose(sim.data.body_xpos[0, :2], [0.0, 0.0]))

    def test_d18_does_not_use_a_time_fallback_before_transport(self):
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_goal", "02_dynamic", "D18"), seed=7
        )
        target = runtime.plan.targets[0]
        env = types.SimpleNamespace(
            obj_body_id={target: 0},
            objects_dict={target: types.SimpleNamespace(joints=None)},
            object_sites_dict={},
            parsed_problem={"goal_state": []},
            sim=types.SimpleNamespace(
                data=types.SimpleNamespace(
                    body_xpos=np.array([[0.0, 0.0, 0.9]]),
                    body_xquat=np.array([[1.0, 0.0, 0.0, 0.0]]),
                    site_xpos=np.array([[0.0, 0.0, 1.0]]),
                )
            ),
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        runtime.apply_static(env)

        runtime.before_simulation_step(env, step=300)

        self.assertFalse(runtime.events)

    def test_d19_requires_transport_progress_and_receiver_approach(self):
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_goal", "02_dynamic", "D19"), seed=7
        )
        runtime.plan.params.update(
            {
                "misplace_offset_xy": (0.065, 0.0),
                "misplace_height_m": 0.035,
            }
        )
        target, receiver = runtime.plan.targets

        class Sim:
            def __init__(self):
                self.model = types.SimpleNamespace(
                    body_pos=np.array([[0.0, 0.0, 0.9], [0.30, 0.0, 0.9]]),
                    body_quat=np.tile([1.0, 0.0, 0.0, 0.0], (2, 1)),
                )
                self.data = types.SimpleNamespace(
                    body_xpos=self.model.body_pos.copy(),
                    body_xquat=self.model.body_quat.copy(),
                    site_xpos=np.array([[0.30, 0.0, 0.98]]),
                )

            def forward(self):
                self.data.body_xpos[:] = self.model.body_pos
                self.data.body_xquat[:] = self.model.body_quat

            def get_site_xpos(self, name):
                return np.array([0.30, 0.0, 0.95])

        sim = Sim()
        site_name = "wine_rack_1_top_region"
        env = types.SimpleNamespace(
            obj_body_id={target: 0, receiver: 1},
            objects_dict={
                target: types.SimpleNamespace(joints=None),
                receiver: types.SimpleNamespace(joints=None),
            },
            object_sites_dict={site_name: types.SimpleNamespace(parent_name=receiver)},
            parsed_problem={"goal_state": [["on", target, site_name]]},
            workspace_offset=np.array([0.0, 0.0, 0.9]),
            sim=sim,
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        runtime.apply_static(env)

        runtime.before_simulation_step(env, step=200)
        self.assertFalse(runtime.events)

        sim.model.body_pos[0, :2] = np.array([0.25, 0.0])
        sim.model.body_pos[0, 2] += 0.08
        sim.forward()
        runtime.before_simulation_step(env, step=201)

        self.assertEqual(runtime.events[-1]["event"], "dynamic_state_change")
        self.assertEqual(runtime.events[-1]["target"], target)
        self.assertLess(sim.data.body_xpos[0, 0], 0.25)
        self.assertGreater(sim.data.body_xpos[0, 2], 0.98)

    def test_dynamic_schedule_can_restart_after_environment_settling(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D14",
            schedule="dynamic",
            operator="timing_or_action_fault",
            variant="command_drop_or_repeat",
            targets=("action",),
            references=(),
            mechanisms=("action_timing",),
            assets=(),
            trigger="task_phase",
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)
        target = np.array([0.0, 0.0, 0.90])
        data = types.SimpleNamespace(
            body_xpos=np.array([target, [0.30, 0.0, 0.90]]),
            body_xquat=np.tile([1.0, 0.0, 0.0, 0.0], (2, 1)),
            site_xpos=np.array([[0.0, 0.0, 1.0]]),
        )
        env = types.SimpleNamespace(
            obj_body_id={"goal_object": 0, "receiver": 1},
            object_sites_dict={},
            parsed_problem={"goal_state": [["on", "goal_object", "receiver"]]},
            sim=types.SimpleNamespace(data=data),
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        previous = np.array([0.1, 0, 0, 0, 0, 0, -1.0])
        current = np.array([0.8, 0, 0, 0, 0, 0, 1.0])
        runtime.transform_action(previous, step=9)
        runtime.before_simulation_step(env, step=10)
        np.testing.assert_array_equal(runtime.transform_action(current, step=10), previous)

        runtime.begin_rollout(env)

        np.testing.assert_array_equal(runtime.transform_action(current, step=10), current)

    def test_d05_resolves_a_direct_on_object_receiver_goal(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D05",
            schedule="dynamic",
            operator="occlusion_or_obstacle",
            variant="obstacle_enters_path",
            targets=("robot_future_path",),
            references=("plate_1",),
            mechanisms=("asset", "dynamic_pose"),
            assets=(),
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)

        class Sim:
            def __init__(self):
                self.model = types.SimpleNamespace(
                    body_pos=np.array(
                        [[-0.2, 0.0, 0.9], [0.2, 0.0, 0.9], [0.0, 0.0, -5.0]]
                    ),
                    body_quat=np.tile([1.0, 0.0, 0.0, 0.0], (3, 1)),
                )
                self.data = types.SimpleNamespace(
                    body_xpos=self.model.body_pos.copy(),
                    body_xquat=self.model.body_quat.copy(),
                    site_xpos=np.array([[-0.2, 0.0, 1.0]]),
                )

            def forward(self):
                self.data.body_xpos[:] = self.model.body_pos
                self.data.body_xquat[:] = self.model.body_quat

        sim = Sim()
        env = types.SimpleNamespace(
            obj_body_id={
                "akita_black_bowl_1": 0,
                "plate_1": 1,
                "perturbation_d05_0": 2,
            },
            objects_dict={
                "akita_black_bowl_1": types.SimpleNamespace(joints=None),
                "plate_1": types.SimpleNamespace(joints=None),
                "perturbation_d05_0": types.SimpleNamespace(joints=None),
            },
            object_sites_dict={},
            parsed_problem={
                "goal_state": [["on", "akita_black_bowl_1", "plate_1"]]
            },
            workspace_offset=np.array([0.0, 0.0, 0.9]),
            sim=sim,
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        runtime.apply_static(env)
        runtime.previous_action = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0])
        sim.model.body_pos[0, 2] += 0.08
        sim.forward()
        runtime.before_simulation_step(env, step=37)

        self.assertNotEqual(sim.data.body_xpos[2, 2], -5.0)
        self.assertEqual(runtime.events[-1]["anchor"], "plate_1")

    def test_d05_ignores_early_target_motion_without_a_grasp(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D05",
            schedule="dynamic",
            operator="occlusion_or_obstacle",
            variant="obstacle_enters_path",
            targets=("robot_future_path",),
            references=("basket_1",),
            mechanisms=("asset", "dynamic_pose"),
            assets=(),
        )
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)

        class Sim:
            def __init__(self):
                self.model = types.SimpleNamespace(
                    body_pos=np.array(
                        [[0.0, 0.0, 0.9], [0.3, 0.0, 0.9], [0.0, 0.0, -5.0]]
                    ),
                    body_quat=np.tile([1.0, 0.0, 0.0, 0.0], (3, 1)),
                )
                self.data = types.SimpleNamespace(
                    body_xpos=self.model.body_pos.copy(),
                    body_xquat=self.model.body_quat.copy(),
                    site_xpos=np.array([[0.4, 0.4, 1.0]]),
                )

            def forward(self):
                self.data.body_xpos[:] = self.model.body_pos
                self.data.body_xquat[:] = self.model.body_quat

        sim = Sim()
        env = types.SimpleNamespace(
            obj_body_id={
                "alphabet_soup_1": 0,
                "basket_1": 1,
                "perturbation_d05_0": 2,
            },
            objects_dict={
                "alphabet_soup_1": types.SimpleNamespace(joints=None),
                "basket_1": types.SimpleNamespace(joints=None),
                "perturbation_d05_0": types.SimpleNamespace(joints=None),
            },
            object_sites_dict={},
            parsed_problem={
                "goal_state": [["in", "alphabet_soup_1", "basket_1"]]
            },
            workspace_offset=np.array([0.0, 0.0, 0.9]),
            sim=sim,
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )
        runtime.apply_static(env)
        runtime.begin_rollout(env)
        runtime.previous_action = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0])
        sim.model.body_pos[0, 2] += 0.03
        sim.forward()

        runtime.before_simulation_step(env, step=20)

        self.assertFalse(runtime.events)
        self.assertFalse(runtime._dynamic_applied)

    def test_s21_uses_the_audited_equivalent_instruction(self):
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_object", "01_static", "S21"), seed=7
        )
        original = "Pick the alphabet soup and place it in the basket"

        changed = runtime.language_instruction(original, step=0)

        self.assertNotEqual(changed.lower(), original.lower())
        self.assertIn("basket", changed.lower())

    def test_d21_logs_the_event_when_the_runtime_trigger_fires(self):
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_goal", "02_dynamic", "D21"), seed=7
        )
        target = runtime.plan.references[0] if runtime.plan.references else "goal_object"
        data = types.SimpleNamespace(
            body_xpos=np.array([[0.0, 0.0, 0.90], [0.30, 0.0, 0.90]]),
            body_xquat=np.tile([1.0, 0.0, 0.0, 0.0], (2, 1)),
            site_xpos=np.array([[0.0, 0.0, 1.0]]),
        )
        env = types.SimpleNamespace(
            obj_body_id={target: 0, "receiver": 1},
            object_sites_dict={},
            parsed_problem={"goal_state": [["on", target, "receiver"]]},
            sim=types.SimpleNamespace(data=data),
            robots=[types.SimpleNamespace(eef_site_id=0)],
        )

        runtime.before_simulation_step(env, step=83)

        self.assertEqual(runtime.events[-1]["event"], "runtime_language_clarification")
        self.assertEqual(runtime.events[-1]["step"], 83)

    def test_prepare_reset_restores_model_changes_between_episodes(self):
        class Model:
            def __init__(self):
                self.body_pos = np.array([[0.0, 0.0, 0.2]])
                self.body_quat = np.array([[1.0, 0.0, 0.0, 0.0]])
                self.cam_pos = np.array([[1.0, 2.0, 3.0]])
                self.cam_quat = np.array([[1.0, 0.0, 0.0, 0.0]])
                self.cam_fovy = np.array([45.0])
                self.geom_rgba = np.array([[0.5, 0.6, 0.7, 1.0]])
                self.light_diffuse = np.array([[0.8, 0.8, 0.8]])
                self.light_ambient = np.array([[0.2, 0.2, 0.2]])

        model = Model()
        env = types.SimpleNamespace(sim=types.SimpleNamespace(model=model))
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_goal", "02_dynamic", "D07"), seed=7
        )
        runtime.prepare_reset(env)
        baseline = model.cam_pos.copy()

        model.body_pos[:] += 2.0
        model.cam_pos[:] += 1.0
        model.cam_fovy[:] *= 1.2
        model.geom_rgba[:] = 0.0
        model.light_diffuse[:] *= 0.5
        model.light_ambient[:] *= 0.5
        runtime.prepare_reset(env)

        np.testing.assert_array_equal(model.body_pos, [[0.0, 0.0, 0.2]])
        np.testing.assert_array_equal(model.cam_pos, baseline)
        np.testing.assert_array_equal(model.cam_fovy, [45.0])
        np.testing.assert_array_equal(model.geom_rgba, [[0.5, 0.6, 0.7, 1.0]])
        np.testing.assert_array_equal(model.light_diffuse, [[0.8, 0.8, 0.8]])
        np.testing.assert_array_equal(model.light_ambient, [[0.2, 0.2, 0.2]])

    def test_reset_baseline_is_recaptured_after_fixture_placement(self):
        class Model:
            def __init__(self):
                self.body_pos = np.zeros((1, 3), dtype=float)
                self.body_quat = np.array([[1.0, 0.0, 0.0, 0.0]])
                self.cam_pos = np.zeros((1, 3), dtype=float)
                self.cam_quat = np.array([[1.0, 0.0, 0.0, 0.0]])
                self.cam_fovy = np.array([45.0])
                self.geom_rgba = np.ones((1, 4), dtype=float)
                self.light_diffuse = np.ones((1, 3), dtype=float)
                self.light_ambient = np.ones((1, 3), dtype=float)

        model = Model()
        env = types.SimpleNamespace(sim=types.SimpleNamespace(model=model))
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(
            self.plan("libero_goal", "00_base", "BASE"), seed=7
        )
        runtime.prepare_reset(env)

        placed_fixture_pose = np.array([[0.18, -0.27, 0.905]])
        model.body_pos[:] = placed_fixture_pose
        runtime.capture_model_baseline(env)
        model.body_pos[:] = np.array([[0.0, 0.0, -5.0]])

        runtime.prepare_reset(env)

        np.testing.assert_array_equal(model.body_pos, placed_fixture_pose)


if __name__ == "__main__":
    unittest.main()
