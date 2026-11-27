"""Rebuilding the catalog must retain every published S06 replacement."""
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest import TestCase, mock

from test_nonphysical_perturbation_runtime import ASSET_ROOT, PARSER, PUBLISHED_BDDL_ROOT, ROOT, RUNTIME


spec = importlib.util.spec_from_file_location(
    "catalog_builder", ROOT / "scripts/build_perturbation_asset_catalog.py"
)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
spec = importlib.util.spec_from_file_location(
    "asset_adapter", ROOT / "scripts/adapt_perturbation_assets.py"
)
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class CatalogRegenerationTests(TestCase):
    def test_readapting_vendor_assets_preserves_project_assets_and_semantics(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            custom = root / "adapted/github_objects/bowl/bowl.stl"
            custom.parent.mkdir(parents=True)
            custom.write_bytes(b"shared mesh")
            shape = root / "adapted/shape_variants_v10/bottle/bottle.msh"
            shape.parent.mkdir(parents=True)
            shape.write_bytes(b"revised mesh")
            prior = [
                {"id": "github/bowl", "path": "custom.xml", "semantic_class": "akita_black_bowl"},
                {"id": "prl/notebook", "path": "old.xml", "semantic_class": "black_book"},
            ]
            (root / "adapted_catalog.json").write_text(json.dumps({"assets": prior}))
            regenerated = [{"id": "prl/notebook", "path": "new.xml", "dimensions_m": [1, 2, 3]}]
            with mock.patch.object(adapter, "parse_args", return_value=SimpleNamespace(root=root)), \
                 mock.patch.object(adapter, "adapt_prl_assets", return_value=regenerated), \
                 mock.patch.object(adapter, "adapt_ycb_assets", return_value=[]), \
                 mock.patch.object(adapter, "adapt_robocasa_handles", return_value=[]):
                adapter.main()
            records = json.loads((root / "adapted_catalog.json").read_text())["assets"]
            self.assertEqual(len(records), 2)
            self.assertEqual(records[0], prior[0])
            self.assertEqual(records[1], {**prior[1], **regenerated[0]})
            self.assertEqual(custom.read_bytes(), b"shared mesh")
            self.assertEqual(shape.read_bytes(), b"revised mesh")

    def test_rebuild_retains_all_asset_records_and_coverage(self):
        published = json.loads((ASSET_ROOT / "asset_catalog.json").read_text())
        rebuilt = builder.build_catalog(ASSET_ROOT)
        self.assertEqual(
            {a["id"]: a for a in rebuilt["assets"]},
            {a["id"]: a for a in published["assets"]},
        )
        self.assertEqual(rebuilt["perturbation_coverage"], published["perturbation_coverage"])
        self.assertEqual(rebuilt["summary"], published["summary"])

    def test_rebuilt_catalog_resolves_all_published_s06_tasks(self):
        rebuilt = builder.build_catalog(ASSET_ROOT)
        index = {key: item for item in rebuilt["assets"]
                 for key in (item["id"], item["id"].casefold())}
        files = list(PUBLISHED_BDDL_ROOT.rglob("S06__*.bddl"))
        self.assertEqual(len(files), 40)
        with mock.patch.object(RUNTIME, "_asset_index", return_value=index):
            for path in files:
                plan = RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT)
                self.assertEqual(plan.case_id, "S06")

    def test_semantic_screening_does_not_reject_legacy_s06_configs(self):
        path = ROOT / "tests/fixtures/runtime_bddls/libero_goal/01_static/S06__put_the_wine_bottle_on_the_rack.bddl"
        config = PARSER.parse_bddl_perturbation_config(path)
        params = RUNTIME._case_entries(config)["S06"]["params"]
        params.pop("task_local_geometry_repair", None)
        params["asset_id"] = "ycb/YcbGelatinBox"
        plan = RUNTIME.build_execution_plan(config, ASSET_ROOT)
        self.assertEqual(plan.assets[0].asset_id, "ycb/YcbGelatinBox")
        params["task_local_geometry_repair"] = True
        with self.assertRaisesRegex(RUNTIME.PerturbationConfigurationError, "semantic class"):
            RUNTIME.build_execution_plan(config, ASSET_ROOT)
