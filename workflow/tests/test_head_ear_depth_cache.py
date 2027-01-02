import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from scripts import head_ear_depth_cache as cache


class EarDepthCacheTests(unittest.TestCase):
    def test_changed_model_and_changed_archive_stop_reuse(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)
            archive = out / cache.ARCHIVE
            np.savez(archive, depth2=np.ones((2, 2)))
            stamp = {"model": "first"}
            (out / cache.REPORT).write_text(
                json.dumps({"inputs": stamp, "archive": cache.digest(archive)})
            )
            with patch.object(cache, "identity", return_value=stamp):
                np.testing.assert_array_equal(cache.load(out, out, out)["depth2"], 1)
                stamp["model"] = "changed"
                with self.assertRaises(ValueError):
                    cache.load(out, out, out)
                stamp["model"] = "first"
                archive.write_bytes(b"bad")
                with self.assertRaises(ValueError):
                    cache.load(out, out, out)

    def test_six_reference_guides_include_independent_helix(self):
        mask = np.zeros((414, 414), bool)
        mask[:, 40:370] = True
        y, x = np.indices(mask.shape)
        field = np.hypot(160 - x, (210 - y) / 1.23)
        lines = cache.side_guides(field, mask)
        self.assertEqual(
            set(lines), {"forehead", "occiput", "jaw", "nose", "philtrum", "helix"}
        )
        self.assertEqual(lines["helix"].shape, (221, 2))
        self.assertTrue(np.all(lines["helix"][:, 0] < 250))

    def test_large_mesh_error_is_reported_without_warping_reference(self):
        field = np.zeros((414, 414))
        coords = np.indices(field.shape, dtype=float)
        traces = np.full((len(cache.warp.helix.ANGLES), 3), 30.0)
        with patch.object(cache.warp.helix, "trace", side_effect=[traces, traces - 6]):
            result = cache.check_side(coords, field, None, field, None)
        self.assertGreater(result["after"][cache.warp.EDGE_MAE][0], 5)

    def test_outer_fit_does_not_hide_internal_error(self):
        field = np.zeros((414, 414))
        coords = np.indices(field.shape, dtype=float)
        traces = np.full((len(cache.warp.helix.ANGLES), 3), 30.0)
        with patch.object(
            cache.warp.helix, "trace", side_effect=[traces, traces - [0, 4, 7]]
        ):
            result = cache.check_side(coords, field, None, field, None)
        edge, peak, groove = result["after"][cache.warp.EDGE_MAE]
        self.assertEqual(edge, 0)
        self.assertGreater(peak, 3)
        self.assertGreater(groove, 6)

    def test_front_is_not_warped_even_if_outer_error_would_improve(self):
        from scripts.head_front_ear_fit import check_front

        mask = np.ones((6, 6), bool)
        rgb = np.zeros((6, 6, 3), np.uint8)
        depth = np.arange(36).reshape(mask.shape)
        data = {
            "coords0": np.indices(mask.shape),
            "rgb0": rgb,
            "depth0": depth,
            "mask0": mask,
        }
        check_front(data, rgb, mask, depth)
        for key, value in data.items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_front({**data, key: value + 1}, rgb, mask, depth)
