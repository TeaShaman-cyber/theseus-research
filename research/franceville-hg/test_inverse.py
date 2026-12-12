import unittest

import numpy as np

from inverse import ObservationMap
from model import TIMES, forcing, trajectory


class InverseTests(unittest.TestCase):
    def test_affine_prediction_matches_forward(self):
        f = forcing()
        model = ObservationMap(f, TIMES)
        alternative = f.copy()
        alternative[1:, 0] *= 0.8
        alternative[1:, 1] *= 0.7
        alternative[1:, 2] *= 1.4
        x = alternative[1:].ravel() / 1000
        mif = trajectory("mif", alternative, TIMES)
        mdf = trajectory("mdf", alternative, TIMES)
        expected = np.stack((mif[:, 0], mif[:, 1], mdf[:, 1]))
        np.testing.assert_allclose(model.predict(x), expected, atol=1e-10)

    def test_jacobian_matches_central_difference(self):
        f = forcing()
        model = ObservationMap(f, TIMES)
        x = f[1:].ravel() / 1000
        step = np.linspace(-1, 1, len(x))
        h = 1e-5
        observed = (model.predict(x + h * step) - model.predict(x - h * step)) / (2 * h)
        np.testing.assert_allclose(model.jacobian(x) @ step, observed.ravel(), atol=1e-8)

    def test_constrained_synthetic_fit(self):
        f = forcing()
        model = ObservationMap(f, TIMES)
        actual = f.copy()
        actual[:, 1] = 300
        target = model.predict(actual[1:].ravel() / 1000)
        result = model.fit(target, np.ones(3), 0.3, 10)
        self.assertTrue(result["success"])
        self.assertLess(result["mean_scaled_squared_error"], 1e-10)
        self.assertLessEqual(result["peaks_tonnes_per_model_year"][1], 300.000001)
