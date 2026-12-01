"""Check contact opt-in against every active published execution plan."""
import importlib.util
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "published_contact_audit", ROOT / "scripts/audit_contact_scope.py"
)
AUDIT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT)


class PublishedContactScopeTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = AUDIT.audit(ROOT)

    def test_every_published_instance_has_a_valid_selected_plan(self):
        summary = self.result["summary"]
        self.assertEqual(summary["errors"], [])
        self.assertEqual(summary["audited_instances"], summary["manifest_instances"])
        self.assertEqual(summary["base_instances"], 40)
        self.assertEqual(summary["perturbation_instances"], 1648)

    def test_contact_solver_and_geometry_response_overrides_remain_task_local(self):
        summary = self.result["summary"]
        expected = {"libero_10/task_8/S09"}
        groups = {
            ("libero_10", "S06"): (1, 6, 7),
            ("libero_goal", "S06"): (6,),
            ("libero_10", "S10"): range(10),
            ("libero_object", "S10"): (1, 7),
            ("libero_spatial", "S10"): range(10),
            ("libero_10", "S11"): (0, 4, 6, 7, 9),
            ("libero_goal", "S11"): (0, 2, 9),
            ("libero_object", "S11"): (1,),
            ("libero_spatial", "S11"): (5, 9),
        }
        for (suite, case), task_ids in groups.items():
            expected.update(f"{suite}/task_{task}/{case}" for task in task_ids)
        self.assertEqual(set(summary["active_solver_overrides"]), expected)
        self.assertEqual(set(summary["active_contact_overrides"]), expected)

    def test_dormant_catalogue_entries_do_not_enable_a_repair(self):
        rows = {row["instance"]: row for row in self.result["instances"]}
        repaired = rows["libero_10/task_8/S09"]
        self.assertEqual(repaired["contact_settings"]["contact_friction_cone"], "pyramidal")
        for case in ("BASE", "S03", "S06", "S07", "S08", "D02"):
            self.assertEqual(rows[f"libero_10/task_8/{case}"]["contact_settings"], {})

    def test_case_identity_matches_the_production_scanner_lowercase_tokens(self):
        original_load = AUDIT.load_module

        def lower_tokens(value):
            if isinstance(value, list):
                return [lower_tokens(item) for item in value]
            return value.lower() if isinstance(value, str) else value

        def load_with_production_case(name, path):
            module = original_load(name, path)
            if name == "contact_audit_schema":
                original_scan = module.scan_tokens
                module.scan_tokens = lambda **kw: lower_tokens(original_scan(**kw))
            return module

        with patch.object(AUDIT, "load_module", side_effect=load_with_production_case):
            result = AUDIT.audit(ROOT)
        self.assertEqual(result["summary"]["errors"], [])
