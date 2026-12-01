"""Audit active published contact settings and geometry exposure without MuJoCo.

Run from any directory: python scripts/audit_contact_scope.py --output DIR
The catalogue embedded in each BDDL includes inactive cases; only the selected
execution plan is audited. Exposure flags identify candidates for simulation,
not evidence that a trajectory is unstable.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOLVER_KEYS = frozenset({
    "contact_impedance_ratio", "contact_simulation_timestep_s", "contact_friction_cone",
    "mesh_multiple_contacts",
})
RECEIVER_KEYS = frozenset({"receiver_contact_time_constant_s", "receiver_contact_impedance"})
CONTACT_KEYS = SOLVER_KEYS | RECEIVER_KEYS | {"table_contact_time_constant_s"}
GEOMETRY_CASES = frozenset({"S06", "S07", "S08", "S09"})


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def typed_entities(tokens):
    """Read the scene's typed object declarations, including fixture classes."""
    entities = {}
    for group in tokens:
        if not isinstance(group, list) or not group or group[0] not in {":fixtures", ":objects"}:
            continue
        pending = []
        values = iter(group[1:])
        for value in values:
            if value == "-":
                category = next(values)
                entities.update((name, category) for name in pending)
                pending = []
            else:
                pending.append(value)
    return entities


def audit(root=ROOT):
    root = Path(root)
    envs = root / "simulator-source/libero/libero/envs"
    asset_root = envs.parent / "assets"
    schema = load_module("contact_audit_schema", envs / "perturbation_config.py")
    runtime = load_module("contact_audit_runtime", envs / "nonphysical_perturbations.py")
    manifest = json.loads((root / "assets/task_manifest.json").read_text(encoding="utf-8"))
    rows = []
    errors = []
    articulation = {}
    for path in (asset_root / "articulated_objects").glob("*.xml"):
        joints = ET.parse(path).findall(".//worldbody//joint")
        if any(j.get("type", "hinge") in {"hinge", "slide", "ball"} for j in joints):
            articulation[path.stem] = True
    identities = set()
    for task in manifest["tasks"]:
        identity = f"{task['suite']}/task_{task['base_task_id']}/{task['case_id']}"
        if identity in identities:
            errors.append({"instance": identity, "error": "Duplicate manifest identity"})
        identities.add(identity)
        path = root / "assets" / task["bddl_path"]
        raw = path.read_bytes()
        digest = hashlib.sha256(raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")).hexdigest()
        cfg = schema.parse_bddl_perturbation_config(path)
        if digest != task["bddl_sha256"]:
            errors.append({"instance": identity, "error": "Manifest checksum mismatch"})
        # bddl.scan_tokens lowercases atoms; the dependency-free fallback
        # preserves case. Match the runtime's normalized case identity.
        if str(cfg.get("case_id", "")).strip().upper() != task["case_id"]:
            errors.append({"instance": identity, "error": "Manifest case mismatch"})
        scene = schema.scan_tokens(filename=str(path))
        entities = typed_entities(scene)
        goal = next(g[1:] for g in scene if isinstance(g, list) and g and g[0] == ":goal")
        def atoms(value):
            for item in value:
                if isinstance(item, list):
                    yield from atoms(item)
                else:
                    yield str(item)
        goal_atoms = tuple(atoms(goal))
        articulated = sorted(n for n, c in entities.items() if c in articulation)
        if task["case_id"] == "BASE":
            params, targets, mechanisms, assets = {}, (), (), ()
        else:
            try:
                plan = runtime.build_execution_plan(cfg, asset_root / "perturbation_assets")
            except (ValueError, FileNotFoundError) as exc:
                errors.append({"instance": identity, "error": str(exc)})
                continue
            params, targets = plan.params, plan.targets
            mechanisms, assets = plan.mechanisms, plan.assets
            # Exercise the real opt-out functions. An accidental read/write to
            # simulation state raises here, without relying on a source grep.
            if not SOLVER_KEYS.intersection(params):
                runtime._configure_contact_solver(object(), plan)
            if not RECEIVER_KEYS.intersection(params):
                runtime._configure_receiver_contact(object(), plan)
        contact = {k: params[k] for k in sorted(CONTACT_KEYS.intersection(params))}
        geometry = task["case_id"] in GEOMETRY_CASES
        articulated_targets = sorted(set(targets).intersection(articulated))
        stove_scene = any(entities[n] in {"flat_stove", "yellow_stove"} for n in articulated)
        goal_stoves = [n for n in articulated if entities[n] in {"flat_stove", "yellow_stove"}
                       and any(a == n or a.startswith(n + "_") for a in goal_atoms)]
        rows.append({
            "instance": identity, "suite": task["suite"], "task_id": task["base_task_id"],
            "case_id": task["case_id"], "bddl_path": task["bddl_path"], "bddl_sha256": digest,
            "targets": list(targets), "mechanisms": list(mechanisms), "contact_settings": contact,
            "solver_override": bool(SOLVER_KEYS.intersection(params)),
            "receiver_override": bool(RECEIVER_KEYS.intersection(params)),
            "geometry_case": geometry, "articulated_scene": articulated,
            "articulated_geometry_targets": articulated_targets if geometry else [],
            "stove_scene": stove_scene, "goal_stoves": goal_stoves,
            "stove_geometry_candidate": bool(goal_stoves) and geometry,
            "initial_table_support_repair": bool(params.get("repair_initial_table_support", False)),
            "asset_ids": [a.asset_id for a in assets],
            "geometry_params": {k: v for k, v in params.items() if any(
                s in k for s in ("geometry_factor", "asset_scale", "axis_scale", "joint_range")
            )},
        })
    perturbed = [r for r in rows if r["case_id"] != "BASE"]
    summary = {
        "manifest_instances": len(manifest["tasks"]), "audited_instances": len(rows),
        "base_instances": len(rows) - len(perturbed), "perturbation_instances": len(perturbed),
        "environment_revision": manifest.get("environment_revision"),
        "active_solver_overrides": [r["instance"] for r in rows if r["solver_override"]],
        "active_contact_overrides": [r["instance"] for r in rows if r["contact_settings"]],
        "geometry_instances": sum(r["geometry_case"] for r in perturbed),
        "articulated_geometry_instances": sum(
            bool(r["articulated_geometry_targets"]) for r in perturbed
        ),
        "stove_geometry_candidates": [
            r["instance"] for r in perturbed if r["stove_geometry_candidate"]
        ],
        "priority_geometry_candidates": [
            r["instance"] for r in perturbed
            if r["articulated_geometry_targets"] or r["stove_geometry_candidate"]
        ],
        "stove_perturbation_instances": sum(r["stove_scene"] for r in perturbed),
        "initial_support_repair_instances": [
            r["instance"] for r in rows if r["initial_table_support_repair"]
        ],
        "by_case": dict(sorted(Counter(r["case_id"] for r in perturbed).items())),
        "errors": errors,
        "status": "passed_static_audit" if not errors else "failed_static_audit",
        "limits": "Static execution-plan audit; exposure flags are not dynamic stability verdicts.",
    }
    return {"summary": summary, "instances": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.root)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "contact-scope-audit.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    columns = [
        "instance", "solver_override", "receiver_override", "geometry_case",
        "articulated_geometry_targets", "stove_geometry_candidate", "initial_table_support_repair",
    ]
    csv_path = args.output / "contact-risk-instances.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in result["instances"]:
            if row["case_id"] != "BASE":
                writer.writerow({k: row[k] for k in columns})
    brief = dict(result["summary"])
    brief["errors"] = brief["errors"][:5]
    print(json.dumps(brief, ensure_ascii=True, indent=2))
    return 0 if not result["summary"]["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
