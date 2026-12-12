"""Conditional joint fit of the Hg records, with explicit exploratory bounds."""

import json

import numpy as np
from scipy.optimize import least_squares

from experiment import DIGEST, read_archive
from model import forcing, sampled_response, trajectory


class ObservationMap:
    """Fixed initial flux, knot times, rates and age mapping; amplitudes in 1000 t/yr."""

    def __init__(self, flux, times):
        self.x0 = flux[1:].ravel() / 1000
        self.initial = flux[0]
        self.n = len(times)
        p = trajectory("mif", flux, times)
        q = trajectory("mdf", flux, times)
        self.base = np.concatenate((p[:, 0], p[:, 0] * p[:, 1], q[:, 0] * q[:, 1]))
        self.response = sampled_response(flux, times)

    def moments(self, x):
        a, b, c = (self.base + self.response @ (x - self.x0)).reshape(3, self.n)
        if np.any(a <= 0) or not np.isfinite(a).all():
            raise ValueError("Nonpositive ocean mass")
        return a, b, c

    def predict(self, x):
        a, b, c = self.moments(x)
        return np.stack((a, b / a, c / a))

    def jacobian(self, x):
        a, b, c = self.moments(x)
        da, db, dc = self.response.reshape(3, self.n, -1)
        return np.stack(
            (
                da,
                (db - da * (b / a)[:, None]) / a[:, None],
                (dc - da * (c / a)[:, None]) / a[:, None],
            )
        ).reshape(3 * self.n, -1)

    def fit(self, target, scales, marine_cap, weather_cap):
        if not np.isfinite(target).all() or target.shape != (3, self.n):
            raise ValueError("Complete aligned observations required")
        if not np.isfinite(scales).all() or np.any(scales <= 0):
            raise ValueError("Positive scales required")
        upper = np.tile([100.0, marine_cap, weather_cap], len(self.x0) // 3)
        lower = np.full(len(self.x0), 1e-8)
        x0 = np.minimum(self.x0, upper * 0.999)

        def residual(x):
            return ((self.predict(x) - target) / scales[:, None]).ravel()

        def jac(x):
            return self.jacobian(x) / np.repeat(scales, self.n)[:, None]

        opt = least_squares(
            residual,
            x0,
            jac=jac,
            bounds=(lower, upper),
            max_nfev=1500,
            ftol=1e-10,
            gtol=1e-10,
            xtol=1e-10,
        )
        values = np.vstack((self.initial, opt.x.reshape(-1, 3) * 1000))
        return {
            "marine_cap": marine_cap * 1000,
            "weathering_cap": weather_cap * 1000,
            "success": bool(opt.success),
            "nfev": int(opt.nfev),
            "optimality": float(opt.optimality),
            "mean_scaled_squared_error": float(np.mean(residual(opt.x) ** 2)),
            "rmse_EF_MIF_MDF": np.sqrt(
                np.mean((self.predict(opt.x) - target) ** 2, axis=1)
            ).tolist(),
            "peaks_tonnes_per_model_year": values.max(axis=0).tolist(),
            "fitted_flux_knots": values.tolist(),
        }


def run():
    obs, _, ref = read_archive()
    times = (ref[0, 0] - obs[:, 0]) * 10000
    f = forcing()
    model = ObservationMap(f, times)
    target = obs[:, [1, 3, 2]].T
    scales = np.sqrt(np.mean((model.predict(model.x0) - target) ** 2, axis=1))
    out = []
    for factor in (0.5, 1.0, 2.0):
        weights = scales * np.array([1.0, 1.0, factor])
        fits = [
            model.fit(target, weights, m, w)
            for m, w in (
                (100, 100),
                (0.3, 100),
                (100, 0.5),
                (0.3, 0.5),
                (0.3, 1),
                (0.3, 2),
                (0.3, 5),
            )
        ]
        out.append(
            {
                "mdf_scale_factor": factor,
                "residual_scales": weights.tolist(),
                "published_mean_scaled_squared_error": float(
                    np.mean(
                        ((model.predict(model.x0) - target) / weights[:, None]) ** 2
                    )
                ),
                "fits": fits,
            }
        )
    return {
        "source_sha256": DIGEST,
        "observations": len(times),
        "weighting": "baseline residual RMS per channel; MDF scale sensitivity; not measurement errors",
        "bounds": "exploratory upper caps; all 33 noninitial amplitudes positive; aerial cap 100000",
        "runs": out,
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, allow_nan=False))
