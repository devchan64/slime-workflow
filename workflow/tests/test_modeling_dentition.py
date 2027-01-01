import unittest
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from workflow.domains.modeling_studio import (
    dentition,
    contacts,
    geometry,
    surface,
    topology,
    modeling,
)


class DentitionTests(unittest.TestCase):
    def test_separate_symmetric_crowns_and_clearance(self):
        parts = []
        for name, radius, height in [
            ("UpperTeeth", 17.7, 6.7),
            ("LowerTeeth", 15.6, 6.0),
        ]:
            crowns, gums = dentition.build_arch(name, radius, height)
            for points, triangles in (crowns, gums):
                self.assertLess(
                    cKDTree(points).query(points * [-1, 1, 1])[0].max(), 1e-8
                )
                edges, counts, winding = surface.edge_table(triangles)
                self.assertTrue((counts == 2).all())
                self.assertEqual(winding, 0)
                self.assertEqual(
                    topology.self_intersections(points, triangles)["count"], 0
                )
                graph = csr_matrix(
                    (np.ones(len(edges)), edges.T), shape=(len(points),) * 2
                )
                self.assertEqual(
                    connected_components(graph, directed=False, return_labels=False),
                    14 if points is crowns[0] else 1,
                )
            parts.extend([crowns, gums])
        self.assertEqual(contacts.inspect(parts, set(range(4))), [])
        self.assertLess(parts[0][0][:, 1].min(), parts[2][0][:, 1].max())

    def test_missing_gums_or_invalid_scale(self):
        model = geometry.StudioBinaryModel()
        modeling.append_mesh_geometry(
            model, "Head", np.eye(3), np.array([[0, 1, 2]]), [1, 1, 1, 1]
        )
        source = model.serialize_binary_model()
        for scale in (0, 1, np.inf):
            with self.assertRaises(ValueError):
                dentition.generate(source, scale=scale)
