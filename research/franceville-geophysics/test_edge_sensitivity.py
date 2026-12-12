import tempfile
import unittest
from pathlib import Path

import numpy as np

from baseline import local_input
from edge_sensitivity import compare


class EdgeSensitivityTests(unittest.TestCase):
    def test_constant_field_has_no_boundary_error(self):
        result = compare(np.full((20, 20), 8.0), (slice(4, 16), slice(4, 16)), 1.0)
        self.assertAlmostEqual(result["rmse_mgal"], 0.0, places=12)
        self.assertAlmostEqual(result["outer_mode_max_abs_mgal"], 0.0, places=12)

    def test_truncated_kernel_requires_full_padding(self):
        with self.assertRaises(ValueError):
            compare(np.ones((20, 20)), (slice(3, 16), slice(4, 16)), 1.0)

    def test_signal_outside_core_changes_boundary_result(self):
        z = np.zeros((20, 20))
        z[:4, :] = 100
        result = compare(z, (slice(4, 16), slice(4, 16)), 1.0)
        self.assertGreater(result["max_abs_mgal"], 10)
        self.assertEqual(result["outer_mode_max_abs_mgal"], 0)

    def test_local_input_is_fixed_and_regular(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "emag2.jp2").write_bytes(b"fixture")
            self.assertEqual(local_input(root, "emag2.jp2"), root / "emag2.jp2")
            with self.assertRaises(ValueError):
                local_input(root, "../other.jp2")
            (root / "bouguer.xyz").symlink_to(root / "emag2.jp2")
            with self.assertRaises(ValueError):
                local_input(root, "bouguer.xyz")


if __name__ == "__main__":
    unittest.main()
