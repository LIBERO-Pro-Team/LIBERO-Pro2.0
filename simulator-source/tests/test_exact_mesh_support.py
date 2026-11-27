"""An inclined mesh's bounding box must not raise a stacked bowl."""
from types import SimpleNamespace
import unittest
from unittest import mock

import numpy as np

from test_nonphysical_perturbation_runtime import RUNTIME


class ExactMeshSupportTests(unittest.TestCase):
    def environment(self):
        c = 2**-.5
        rotation = np.array([[c,0,c],[0,1,0],[-c,0,c]])
        model = SimpleNamespace(geom_type=[7],geom_dataid=[0],mesh_vertadr=[0],mesh_vertnum=[3],
            mesh_vert=np.array([[0.,0,0],[2,0,2],[0,1,0]]),
            geom_aabb=np.array([[1.,.5,1,1,.5,1]]))
        data = SimpleNamespace(body_xpos=np.array([[0.,0,5]]),
            geom_xpos=np.array([[0.,0,5]]),geom_xmat=rotation.reshape(1,9))
        return SimpleNamespace(sim=SimpleNamespace(model=model,data=data))

    def test_exact_mesh_avoids_aabb_height_overestimate(self):
        env = self.environment()
        with mock.patch.object(RUNTIME,'_entity_body_id',return_value=0), \
             mock.patch.object(RUNTIME,'_collision_geom_ids',return_value=(0,)):
            low,high = RUNTIME._entity_vertical_offsets(env,'bowl',exact_mesh=True)
        self.assertAlmostEqual(low,0)
        self.assertAlmostEqual(high,0)

    def test_default_bounds_keep_existing_behavior(self):
        env = self.environment()
        with mock.patch.object(RUNTIME,'_entity_body_id',return_value=0), \
             mock.patch.object(RUNTIME,'_collision_geom_ids',return_value=(0,)):
            low,high = RUNTIME._entity_vertical_offsets(env,'bowl')
        self.assertAlmostEqual(low,-2**.5)
        self.assertAlmostEqual(high,2**.5)


if __name__=='__main__':
    unittest.main()
