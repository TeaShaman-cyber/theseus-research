import unittest

import numpy as np
from scipy.integrate import solve_ivp

from model import TIMES, advance, forcing, matrices, sampled_response, trajectory


class ModelTests(unittest.TestCase):
    def test_internal_mass_balance(self):
        a, b = matrices("mif")
        np.testing.assert_allclose(
            a[:3, :3].sum(axis=0), [0, 0, -330 / 120000], atol=1e-14
        )
        np.testing.assert_allclose(b[:3].sum(axis=0), [1, 1, 1])

    def test_null_direction(self):
        _, b = matrices("mif")
        np.testing.assert_array_equal(b @ [0, 1, -1], np.zeros(6))
        _, b = matrices("mdf")
        self.assertAlmostEqual((b @ [0, 1, -1])[-1], 0.87)

    def test_step_against_independent_ode(self):
        a, b = matrices("mdf")
        left, right = b @ [300, 300, 100], b @ [500, 700, 400]
        y = np.array([560, 140, 120000, -61.6, -85.4, -121200])
        expected = solve_ivp(
            lambda t, x: a @ x + left + (right - left) * t / 10,
            (0, 10),
            y,
            method="Radau",
            rtol=1e-10,
            atol=1e-10,
        ).y[:, -1]
        np.testing.assert_allclose(
            advance(a, y, left, right, 10), expected, rtol=1e-8, atol=1e-7
        )

    def test_alternative_histories(self):
        f = forcing()
        g = f.copy()
        g[:, 2] += g[:, 1] - 300
        g[:, 1] = 300
        x = trajectory("mif", f, TIMES)
        y = trajectory("mif", g, TIMES)
        np.testing.assert_allclose(x, y, atol=1e-10, rtol=1e-12)
        self.assertGreater(
            np.max(
                np.abs(
                    trajectory("mdf", f, TIMES)[:, 1]
                    - trajectory("mdf", g, TIMES)[:, 1]
                )
            ),
            0.1,
        )

    def test_sampled_response_null_columns(self):
        j = sampled_response(forcing(), TIMES)
        np.testing.assert_allclose(
            j[: 2 * len(TIMES), 1::3], j[: 2 * len(TIMES), 2::3], atol=1e-12
        )
        self.assertEqual(np.linalg.matrix_rank(j, tol=1e-8), 33)

    def test_no_negative_flux(self):
        f = forcing()
        f[2, 1] = -1
        with self.assertRaises(ValueError):
            trajectory("mif", f, TIMES)


if __name__ == "__main__":
    unittest.main()
