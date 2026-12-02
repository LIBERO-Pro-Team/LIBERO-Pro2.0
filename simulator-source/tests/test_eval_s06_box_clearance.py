import json
import struct
import xml.etree.ElementTree as ET
from unittest import TestCase

import numpy as np

from test_nonphysical_perturbation_runtime import (
    ASSET_ROOT,
    PARSER,
    PUBLISHED_BDDL_ROOT,
    RUNTIME,
)


class EvaluationBoxClearanceTests(TestCase):
    def test_three_evaluation_boxes_are_83_millimetres_long(self):
        root = PUBLISHED_BDDL_ROOT.parents[1]
        manifest = json.loads((root / 'task_manifest.json').read_text())
        expected = {('libero_object', 1), ('libero_object', 8), ('libero_goal', 6)}
        found = set()
        for row in manifest['tasks']:
            key = (row['suite'], row['base_task_id'])
            if row['case_id'] != 'S06' or key not in expected:
                continue
            found.add(key)
            with self.subTest(suite=row['suite'], task=row['base_task_id']):
                plan = RUNTIME.build_execution_plan(
                    PARSER.parse_bddl_perturbation_config(root / row['bddl_path']), ASSET_ROOT
                )
                self.assertEqual(RUNTIME._name_tuple(plan.params['initial_yaw_targets']), plan.targets)
                self.assertAlmostEqual(float(plan.params['initial_yaw_offset_rad']), np.pi / 2)
                factors = np.asarray(plan.params['asset_axis_scale'], dtype=float)
                np.testing.assert_array_equal(factors[1:], [1., 1.])
                xml = ET.parse(plan.assets[0].xml_path)
                mesh = next(m for m in xml.findall('.//mesh') if m.get('name') == 'shape_collision_1')
                path = plan.assets[0].xml_path.parent / mesh.get('file')
                data = path.read_bytes()
                count = struct.unpack('<i', data[:4])[0]
                vertices = np.frombuffer(data, offset=16, count=count * 3, dtype='<f4').reshape(-1, 3)
                span = np.ptp(vertices[:, 0]) * float(plan.assets[0].scale) * factors[0]
                self.assertAlmostEqual(span, .083, places=6)
        self.assertEqual(found, expected)

    def test_axis_extension_does_not_leak_to_other_cases(self):
        root = PUBLISHED_BDDL_ROOT.parents[1]
        manifest = json.loads((root / 'task_manifest.json').read_text())
        selected = []
        for row in manifest['tasks']:
            if row['case_id'] != 'S06':
                continue
            plan = RUNTIME.build_execution_plan(
                PARSER.parse_bddl_perturbation_config(root / row['bddl_path']), ASSET_ROOT
            )
            if 'asset_axis_scale' in plan.params and float(plan.params['asset_axis_scale'][0]) != 1.:
                selected.append((row['suite'], row['base_task_id']))
        self.assertEqual(
            set(selected), {('libero_object', 1), ('libero_object', 8), ('libero_goal', 6)}
        )
