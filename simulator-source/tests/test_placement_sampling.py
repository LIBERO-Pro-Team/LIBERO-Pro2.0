"""Exercise whole-layout retries through the real robosuite composite sampler."""
import importlib.util
import os
from pathlib import Path
import unittest

from robosuite.utils.errors import RandomizationError

SOURCE = Path(os.environ.get('LIBERO_PLACEMENT_SAMPLING_PATH',
    str(Path(__file__).resolve().parents[1] /
        'libero/libero/envs/placement_sampling.py')))
spec = importlib.util.spec_from_file_location('placement_sampling_under_test', SOURCE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Sampler:
    mujoco_objects = []

    def __init__(self, name, operation):
        self.name = name
        self.operation = operation
        self.calls = 0

    def sample(self, fixtures, **kwargs):
        self.calls += 1
        return self.operation(fixtures, self.calls)


class LayoutRetries(unittest.TestCase):
    def test_later_object_failure_resamples_earlier_objects(self):
        sampler = module.RetryingSequentialCompositeSampler('test')
        first = Sampler('first', lambda fixtures, calls: dict(fixtures, first=calls))
        def place_second(fixtures, calls):
            if fixtures['first'] == 1:
                raise RandomizationError('First object blocks the second')
            return dict(fixtures, second=True)
        sampler.append_sampler(first)
        sampler.append_sampler(Sampler('second', place_second))
        result = sampler.sample()
        self.assertEqual(first.calls, 2)
        self.assertEqual(result, dict(first=2, second=True))

    def test_healthy_first_attempt_is_not_resampled(self):
        sampler = module.RetryingSequentialCompositeSampler('test')
        first = Sampler('first', lambda fixtures, calls: dict(fixtures, object=True))
        sampler.append_sampler(first)
        self.assertEqual(sampler.sample(), dict(object=True))
        self.assertEqual(first.calls, 1)

    def test_impossible_layout_stops_after_bounded_attempts(self):
        sampler = module.RetryingSequentialCompositeSampler('test')
        def impossible(fixtures, calls):
            raise RandomizationError('Impossible layout')
        first = Sampler('first', impossible)
        sampler.append_sampler(first)
        with self.assertRaises(RandomizationError): sampler.sample()
        self.assertEqual(first.calls, 20)

    def test_other_errors_are_not_retried(self):
        sampler = module.RetryingSequentialCompositeSampler('test')
        def invalid(fixtures, calls): raise ValueError('Invalid object')
        first = Sampler('first', invalid)
        sampler.append_sampler(first)
        with self.assertRaises(ValueError): sampler.sample()
        self.assertEqual(first.calls, 1)


if __name__ == '__main__': unittest.main()
