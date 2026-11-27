"""Public numbering must retain historical mechanisms without ID collisions."""
import copy
from dataclasses import replace
import unittest

from test_nonphysical_perturbation_runtime import ASSET_ROOT, PARSER, PUBLISHED_BDDL_ROOT, RUNTIME


class DynamicNumberingTests(unittest.TestCase):
    def test_public_tail_ids_keep_their_original_execution_plans(self):
        for public, legacy, mechanism in [('D19', 'D20', 'robot_state'), ('D20', 'D21', 'language')]:
            for path in PUBLISHED_BDDL_ROOT.rglob(public + '__*.bddl'):
                config = PARSER.parse_bddl_perturbation_config(path)
                current = RUNTIME.build_execution_plan(config, ASSET_ROOT)
                historical = copy.deepcopy(config)
                mapping = {'D19': 'D20', 'D20': 'D21'}
                historical['schema_version'] = 4
                historical['case_id'] = legacy
                historical['active_cases'] = legacy
                for row in historical['perturbations']:
                    row[0] = mapping.get(str(row[0]).upper(), row[0])
                # Schema 4 requires the withdrawn definition but never selects it.
                historical['perturbations'].append(['D19'])
                old = RUNTIME.build_execution_plan(historical, ASSET_ROOT)
                self.assertEqual(current.mechanisms, (mechanism,))
                self.assertEqual(current.execution_case_id, legacy)
                self.assertEqual(replace(current, case_id=legacy, legacy_case_id=None), old)

    def test_runtime_events_keep_public_ids(self):
        path = next(PUBLISHED_BDDL_ROOT.rglob('D20__*.bddl'))
        plan = RUNTIME.build_execution_plan(PARSER.parse_bddl_perturbation_config(path), ASSET_ROOT)
        runtime = RUNTIME.NonPhysicalPerturbationRuntime(plan, seed=7)
        runtime._log_once('runtime_language_clarification', 83)
        self.assertEqual(runtime.events[0]['case_id'], 'D20')
        runtime._dynamic_event_step = 83
        self.assertEqual(runtime.language_instruction('original', step=84), 'Please continue: original')

    def test_schema6_rejects_the_old_tail_id(self):
        path = next(PUBLISHED_BDDL_ROOT.rglob('D20__*.bddl'))
        config = PARSER.parse_bddl_perturbation_config(path)
        config.update(case_id='D21', active_cases='D21')
        with self.assertRaises(RUNTIME.PerturbationConfigurationError):
            RUNTIME.build_execution_plan(config, ASSET_ROOT)


if __name__ == '__main__':
    unittest.main()
