"""Adapter for the real LIBERO-PRO OffScreenRenderEnv."""

import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from libero_remote.reproducibility import (
    canonical_fingerprint,
    numerical_state_fingerprint,
)

from .base import EnvironmentAdapter
from .observations import describe_observation, normalize_standard_observation
from .task_manifest import TaskManifest

SUPPORTED_SUITES = {"libero_goal", "libero_spatial", "libero_object", "libero_10"}
LIBERO_SETTLING_STEPS = 10
LIBERO_NOOP_ACTION = np.array([0, 0, 0, 0, 0, 0, -1], dtype=np.float32)


class LiberoEnvironmentAdapter(EnvironmentAdapter):
    def __init__(self) -> None:
        self._env: Any = None
        self._suite: Any = None
        self._task: Any = None
        self._init_states: Any = None
        self._camera_names: List[str] = []
        self._max_steps = 0
        self._step_index = 0
        self._control_mode = "relative"

    def create(self, spec: Dict[str, Any]) -> Dict[str, Any]:
        self._configure_import_path()
        from libero.libero import benchmark
        from libero.libero.envs import OffScreenRenderEnv

        suite_name = str(spec["suite"])
        if suite_name not in SUPPORTED_SUITES:
            raise ValueError(f"Unsupported LIBERO suite: {suite_name}")

        suite_class = benchmark.get_benchmark_dict().get(suite_name)
        if suite_class is None:
            raise ValueError(f"LIBERO suite is not registered: {suite_name}")
        self._suite = suite_class()

        task_id = int(spec["task_id"])
        if task_id >= self._suite.get_num_tasks():
            raise ValueError("task_id is outside the selected suite")
        self._task = self._suite.get_task(task_id)
        self._init_states = self._suite.get_task_init_states(task_id)
        self._camera_names = list(spec["camera_names"])
        self._max_steps = int(spec["max_steps"])
        self._control_mode = str(spec.get("control_mode", "relative"))

        try:
            self._env = OffScreenRenderEnv(
                bddl_file_name=_resolve_task_bddl_file(
                    self._suite,
                    self._task,
                    task_id,
                    suite_name=suite_name,
                    variant=str(spec.get("variant", "base")),
                    explicit_path=spec.get("_bddl_path"),
                ),
                camera_names=self._camera_names,
                camera_heights=int(spec["camera_height"]),
                camera_widths=int(spec["camera_width"]),
            )
            first = self.reset(int(spec["init_state_id"]), int(spec["seed"]))
        except Exception:
            self.close()
            raise

        low, high = self._env.env.action_spec
        action_low, action_high = _controller_action_bounds(
            np.asarray(low, dtype=np.float32),
            np.asarray(high, dtype=np.float32),
            self._control_mode,
        )
        first.update(
            {
                "language_instruction": str(self._env.language_instruction),
                "action_schema": {
                    "version": "libero_action_v1",
                    "shape": list(action_low.shape),
                    "dtype": "float32",
                    "low": action_low.tolist(),
                    "high": action_high.tolist(),
                    "controller": "OSC_POSE",
                    "control_mode": self._control_mode,
                    "translation_frame": "world",
                    "rotation_frame": "world",
                    "rotation_representation": "axis_angle",
                    "gripper_semantics": "negative_open_positive_close_zero_hold",
                    "control_freq": int(getattr(self._env.env, "control_freq", 20)),
                    "action_repeat": 1,
                },
                "observation_schema_version": "libero_standard_v1",
                "observation_schema": describe_observation(first["observation"]),
            }
        )
        return first

    def reset(self, init_state_id: int, seed: int) -> Dict[str, Any]:
        if self._env is None or self._init_states is None:
            raise RuntimeError("Environment has not been created")
        if init_state_id < 0 or init_state_id >= len(self._init_states):
            raise ValueError("init_state_id is outside the selected task")
        self._env.seed(seed)
        _set_perturbation_seed(self._env, seed)
        self._env.reset()
        raw = self._env.set_init_state(self._init_states[init_state_id])
        raw = _settle_environment(self._env)
        _set_perturbation_seed(self._env, seed)
        raw = _begin_perturbation_rollout(self._env)
        _set_controller_mode(self._env, self._control_mode)
        self._step_index = 0
        plan = _perturbation_plan(self._env)
        return {
            "observation": normalize_standard_observation(raw, self._camera_names),
            "worker_step_index": 0,
            "environment_reproducibility": {
                "initial_state_fingerprint": numerical_state_fingerprint(
                    self._env.get_sim_state()
                ),
                "perturbation_plan_fingerprint": canonical_fingerprint(plan),
                "perturbation_plan": plan,
            },
        }

    def step(self, action: np.ndarray) -> Dict[str, Any]:
        raw, reward, done, info = self._env.step(action)
        self._step_index += 1
        success = bool(self._env.check_success())
        terminated = bool(done or success)
        truncated = self._step_index >= self._max_steps and not terminated
        scalar_info = _scalar_info(info)
        if (terminated or truncated) and isinstance(info, dict):
            scalar_info.update(_terminal_perturbation_info(self._env.env, info.get("perturbation")))
        scalar_info["language_instruction"] = str(self._env.language_instruction)
        return {
            "observation": normalize_standard_observation(raw, self._camera_names),
            "reward": float(reward),
            "terminated": terminated,
            "truncated": truncated,
            "success": success,
            "info": scalar_info,
            "worker_step_index": self._step_index,
        }

    def close(self) -> None:
        env, self._env = self._env, None
        if env is not None:
            try:
                env.close()
            except Exception:
                pass

    @staticmethod
    def _configure_import_path() -> None:
        root: Optional[str] = os.environ.get("LIBERO_PRO_ROOT")
        if root:
            root = os.path.abspath(root)
            if root not in sys.path:
                sys.path.insert(0, root)


def _terminal_perturbation_info(domain: Any, diagnostics: Any) -> Dict[str, Any]:
    """Report trigger coverage without exposing simulator state during policy execution."""
    if not isinstance(diagnostics, dict) or diagnostics.get("case_id") not in {"D03", "D17", "D18"}:
        return {}
    result = {"perturbation_trigger_step": diagnostics["trigger_step"]}
    if diagnostics["case_id"] != "D03" or diagnostics["trigger_step"] is None:
        return result

    # Use the receiver selected at entry, including the second path in a multi-goal task.
    for event in diagnostics["events"]:
        if event["event"] != "persistent_dynamic_obstacle_entered":
            continue
        obstacle = event["obstacle"]
        if obstacle not in domain.object_states_dict:
            break
        for goal in domain.parsed_problem["goal_state"]:
            if len(goal) != 3 or goal[0] not in {"on", "in", "insupported"}:
                continue
            if goal[2] in (event["receiver"], event["anchor"]):
                result["d03_obstacle_at_receiver"] = bool(
                    domain._eval_predicate([goal[0], obstacle, goal[2]])
                )
                return result
    return result


def _scalar_info(info: Any) -> Dict[str, Any]:
    if not isinstance(info, dict):
        return {}
    result: Dict[str, Any] = {}
    for key, value in info.items():
        if isinstance(value, np.generic):
            result[str(key)] = value.item()
        elif isinstance(value, (str, bool, int, float)) or value is None:
            result[str(key)] = value
    return result


def _settle_environment(environment: Any) -> Any:
    raw: Any = None
    runtime = getattr(getattr(environment, "env", None), "perturbation_runtime", None)
    if runtime is not None and runtime._persistent_d03_obstacle_name() is None:
        runtime = None
    if runtime is not None:
        suspended = runtime._suspend_persistent_obstacle_trigger
        runtime._suspend_persistent_obstacle_trigger = True
    try:
        for _ in range(LIBERO_SETTLING_STEPS):
            raw, _, _, _ = environment.step(LIBERO_NOOP_ACTION.copy())
    finally:
        if runtime is not None:
            runtime._suspend_persistent_obstacle_trigger = suspended
    return raw


def _set_perturbation_seed(environment: Any, seed: int) -> None:
    setter = getattr(environment, "set_perturbation_seed", None)
    if not callable(setter):
        raise RuntimeError(
            "LIBERO-PRO does not expose set_perturbation_seed; use the pinned runtime"
        )
    setter(seed)


def _begin_perturbation_rollout(environment: Any) -> Any:
    begin = getattr(environment, "begin_perturbation_rollout", None)
    if not callable(begin):
        raise RuntimeError(
            "LIBERO-PRO does not expose begin_perturbation_rollout; use the pinned runtime"
        )
    return begin()


def _perturbation_plan(environment: Any) -> Dict[str, Any]:
    describe = getattr(environment, "get_perturbation_plan", None)
    if not callable(describe):
        raise RuntimeError(
            "LIBERO-PRO does not expose get_perturbation_plan; use the pinned runtime"
        )
    plan = describe()
    if not isinstance(plan, dict):
        raise RuntimeError("LIBERO-PRO returned an invalid perturbation plan")
    return plan


def _set_controller_mode(environment: Any, control_mode: str) -> None:
    if control_mode not in {"relative", "absolute"}:
        raise ValueError(f"Unsupported LIBERO control mode: {control_mode}")

    robots = getattr(environment, "robots", None)
    if robots is None:
        robots = getattr(getattr(environment, "env", None), "robots", None)
    if not robots:
        raise RuntimeError("LIBERO environment does not expose robot controllers")

    use_delta = control_mode == "relative"
    for robot in robots:
        controller = getattr(robot, "controller", None)
        if controller is None or not hasattr(controller, "use_delta"):
            raise RuntimeError("LIBERO robot controller does not expose use_delta")
        controller.use_delta = use_delta


def _controller_action_bounds(
    low: np.ndarray, high: np.ndarray, control_mode: str
) -> Tuple[np.ndarray, np.ndarray]:
    if control_mode == "relative":
        return low.copy(), high.copy()
    if control_mode != "absolute":
        raise ValueError(f"Unsupported LIBERO control mode: {control_mode}")
    if low.shape != (7,) or high.shape != (7,):
        raise RuntimeError("Absolute OSC_POSE control requires a 7-dimensional action")

    position_limit = np.float32(2.0)
    rotation_limit = np.float32(np.pi)
    absolute_low = np.array(
        [-position_limit] * 3 + [-rotation_limit] * 3 + [low[-1]],
        dtype=np.float32,
    )
    absolute_high = np.array(
        [position_limit] * 3 + [rotation_limit] * 3 + [high[-1]],
        dtype=np.float32,
    )
    return absolute_low, absolute_high


def _resolve_task_bddl_file(
    suite: Any,
    task: Any,
    task_id: int,
    suite_name: Optional[str] = None,
    variant: str = "base",
    explicit_path: Optional[str] = None,
) -> str:
    if explicit_path:
        path = Path(explicit_path).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Manifest BDDL does not exist: {path}")
        return str(path)

    manifest_path = os.environ.get("LIBERO_REMOTE_TASK_MANIFEST")
    if manifest_path:
        if suite_name is None:
            raise ValueError("suite_name is required when using the task manifest")
        return str(
            TaskManifest.load(manifest_path).resolve_bddl(
                suite_name, task_id, variant
            )
        )

    configured_root = os.environ.get("LIBERO_REMOTE_BDDL_ROOT")
    if not configured_root:
        return str(suite.get_task_bddl_file_path(task_id))

    root = Path(configured_root).resolve()
    candidate = (root / str(task.problem_folder) / str(task.bddl_file)).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("Resolved BDDL path is outside LIBERO_REMOTE_BDDL_ROOT") from exc
    if not candidate.is_file():
        raise FileNotFoundError(f"Configured BDDL file does not exist: {candidate}")
    return str(candidate)
