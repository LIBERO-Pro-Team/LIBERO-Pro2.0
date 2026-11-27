"""Whole-layout sampling for scenes with size-changing asset replacements."""
from robosuite.utils.errors import RandomizationError
from robosuite.utils.placement_samplers import SequentialCompositeSampler


class RetryingSequentialCompositeSampler(SequentialCompositeSampler):
    """Resample earlier objects when a later object has no valid placement."""

    def sample(self, fixtures=None, reference=None, on_top=True):
        for attempt in range(20):
            try:
                return super().sample(fixtures=fixtures, reference=reference, on_top=on_top)
            except RandomizationError:
                if attempt == 19:
                    raise

