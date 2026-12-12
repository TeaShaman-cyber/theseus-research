import unittest

import numpy as np

from baseline import decode_magnetic, grid_from_xyz, residuals


class BaselineTests(unittest.TestCase):
    def test_decode_mask_before_scaling(self):
        raw = np.array([[-32768, -6500, -6475]], dtype=np.int16)
        actual = decode_magnetic(raw)
        self.assertTrue(np.isnan(actual[0, 0]))
        np.testing.assert_allclose(actual[0, 1:], [0.0, 10.0])

    def test_complete_grid_accepts_shuffled_rows(self):
        xyz = np.array([[1, 1, 4], [0, 0, 1], [1, 0, 2], [0, 1, 3]])
        lon, lat, z = grid_from_xyz(xyz)
        np.testing.assert_array_equal(lon, [0, 1])
        np.testing.assert_array_equal(lat, [0, 1])
        np.testing.assert_array_equal(z, [[1, 2], [3, 4]])

    def test_four_decimal_gridline_coordinates(self):
        x, y = np.meshgrid(
            np.round(np.linspace(11, 15, 121), 4), np.round(np.linspace(-3, 0, 91), 4)
        )
        lon, lat, z = grid_from_xyz(
            np.column_stack((x.ravel(), y.ravel(), (x + y).ravel()))
        )
        self.assertEqual(z.shape, (91, 121))
        np.testing.assert_allclose(z, lat[:, None] + lon[None, :])

    def test_cumulative_axis_distortion_rejected(self):
        x, y = np.meshgrid([0, 1, 2.001, 3], [0, 1])
        with self.assertRaises(ValueError):
            grid_from_xyz(np.column_stack((x.ravel(), y.ravel(), (x + y).ravel())))

    def test_duplicate_or_incomplete_grid_rejected(self):
        for xyz in (
            [[0, 0, 1], [1, 0, 2], [0, 1, 3]],
            [[0, 0, 1], [0, 0, 2], [1, 0, 3], [0, 1, 4]],
        ):
            with self.subTest(xyz=xyz), self.assertRaises(ValueError):
                grid_from_xyz(np.array(xyz))

    def test_planar_detrending_and_constant_gaussian(self):
        x, y = np.meshgrid(np.arange(4.0), np.arange(3.0))
        plane = 3 + 2 * x - y
        result = residuals(plane, sigma_nodes=1)
        np.testing.assert_allclose(result["planar"], 0, atol=1e-12)
        constant = residuals(np.full((3, 4), 7.0), sigma_nodes=1)
        np.testing.assert_allclose(constant["gaussian"], 0, atol=1e-12)

    def test_missing_data_not_smoothed(self):
        with self.assertRaises(ValueError):
            residuals(np.array([[1.0, np.nan], [3, 4]]), sigma_nodes=1)


if __name__ == "__main__":
    unittest.main()
