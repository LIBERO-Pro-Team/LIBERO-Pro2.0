from types import SimpleNamespace
from unittest import TestCase, mock

from test_nonphysical_perturbation_runtime import RUNTIME


class PersistentD03RolloutStartTests(TestCase):
    def runtime(self):
        plan = RUNTIME.ExecutionPlan(
            case_id="D03", schedule="dynamic", operator="occlusion_or_obstacle",
            variant="persistent_triggered_receiver_occupation", targets=("basket",),
            references=(), mechanisms=("asset",), assets=(), params={},
        )
        return RUNTIME.NonPhysicalPerturbationRuntime(plan)

    def test_static_setup_prepares_persistent_obstacle_before_first_step(self):
        runtime = self.runtime()
        env = SimpleNamespace()
        prepared = []
        with mock.patch.object(RUNTIME, "_configure_contact_solver"), \
             mock.patch.object(runtime, "_persistent_d03_obstacle_name", return_value="obstacle"), \
             mock.patch.object(runtime, "_stage_dynamic_assets"), \
             mock.patch.object(runtime, "_stage_persistent_obstacle", side_effect=lambda *args: prepared.append(True)), \
             mock.patch.object(runtime, "_dynamic_triggered", return_value=True), \
             mock.patch.object(runtime, "_enter_persistent_obstacle", side_effect=lambda *args: self.assertTrue(prepared)) as enter:
            runtime.apply_static(env)
            runtime.before_simulation_step(env, 1)
        enter.assert_called_once_with(env, 1)

    def test_other_dynamic_modes_do_not_stage_persistent_obstacle(self):
        runtime = self.runtime()
        env = SimpleNamespace()
        with mock.patch.object(RUNTIME, "_configure_contact_solver"), \
             mock.patch.object(runtime, "_stage_dynamic_assets") as stage_dynamic, \
             mock.patch.object(runtime, "_stage_persistent_obstacle") as stage_persistent:
            runtime.apply_static(env)
        stage_dynamic.assert_called_once_with(env)
        stage_persistent.assert_not_called()

    def test_settling_suspension_prevents_trigger_and_reset_clears_it(self):
        runtime = self.runtime()
        runtime._suspend_persistent_obstacle_trigger = True
        with mock.patch.object(runtime, "_dynamic_triggered", return_value=False) as trigger:
            runtime.before_simulation_step(SimpleNamespace(), 1)
            trigger.assert_not_called()
            runtime.reset()
            runtime.before_simulation_step(SimpleNamespace(), 1)
            trigger.assert_called_once()
