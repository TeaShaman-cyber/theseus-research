"""Independent linear-system reconstruction of the published Hg box model.

Source: He et al., doi:10.1038/s41467-026-80021-w;
Zenodo 22120082, equations and parameters in FG_function.m and FG_main.m.
State: three masses followed by three mass-weighted isotope moments.
"""

import numpy as np
from scipy.linalg import expm

TIMES = np.array(
    [
        0,
        5000,
        28500,
        39700,
        58400,
        65200,
        72000,
        115300,
        143300,
        146000,
        166500,
        180000,
    ],
    dtype=float,
)


def matrices(mode):
    """Return state and forcing matrices; forcing order: aerial, marine, weathering."""
    ox, red, dep0, dep2 = 2730 / 560, 1840 / 140, 280 / 560, 280 / 140
    ev, bur = 530 / 120000, 330 / 120000
    k = np.array([[-dep0 - ox, red, ev], [ox, -red - dep2, 0], [dep0, dep2, -ev - bur]])
    if mode == "mif":
        eo, er = -0.25, -1.75
        ia, im, iw = 0.10, 0.0, 0.0
    elif mode == "mdf":
        eo, er = -0.85, -0.80
        ia, im, iw = -0.30, -1.32, -2.19
    else:
        raise ValueError("Expected mif or mdf")
    e = np.array([[-eo * ox, er * red, 0], [eo * ox, -er * red, 0], [0, 0, 0]])
    a = np.block([[k, np.zeros((3, 3))], [e, k]])
    b = np.array([[1, 0, 0], [0, 0, 0], [0, 1, 1], [ia, 0, 0], [0, 0, 0], [0, im, iw]])
    return a, b


def forcing():
    """Published piecewise-linear source intensities, tonnes per model year."""
    return np.column_stack(
        (
            300 * np.array([1] * 9 + [38, 5, 2]),
            300 * np.array([1, 1, 3, 11, 6, 15, 6, 1, 1, 1, 1, 1]),
            100 * np.array([1, 1, 1, 1, 1, 1, 1, 1, 5, 1, 1, 1]),
        )
    ).astype(float)


def advance(a, state, left, right, dt):
    """Exact affine-forcing solution in real arithmetic, evaluated in float64."""
    if not np.isfinite(dt) or dt <= 0:
        raise ValueError("Positive finite interval required")
    slope = (right - left) / dt
    correction = np.linalg.solve(a, np.linalg.solve(a, slope))
    p0 = -np.linalg.solve(a, left) - correction
    p1 = -np.linalg.solve(a, right) - correction
    return p1 + expm(a * dt) @ (state - p0)


def trajectory(mode, flux, sample_times, age_scale=100.0):
    """Observe ocean enrichment and isotope ratio at selected reference times.

    age_scale is geological years per model year. Keep the geological forcing
    knots fixed when changing age_scale; rate constants remain fixed.
    """
    flux = np.asarray(flux, dtype=float)
    sample_times = np.asarray(sample_times, dtype=float)
    if (
        flux.shape != (len(TIMES), 3)
        or not np.isfinite(flux).all()
        or np.any(flux < 0)
        or not np.isfinite(age_scale)
        or age_scale <= 0
    ):
        raise ValueError("Invalid forcing or time scale")
    if (
        sample_times.ndim != 1
        or not sample_times.size
        or not np.isfinite(sample_times).all()
        or sample_times.min() < 0
        or sample_times.max() > TIMES[-1]
    ):
        raise ValueError("Invalid observation times")
    a, b = matrices(mode)
    ratios = [-0.15, 0.60, 0.04] if mode == "mif" else [-0.11, -0.61, -1.01]
    masses = np.array([560, 140, 120000], dtype=float)
    initial = np.r_[masses, masses * ratios]
    base = b @ flux[0]
    steady = -np.linalg.solve(a, base)
    y = steady + expm(a * 10000) @ (initial - steady)
    ocean0 = y[2]
    all_times = np.unique(np.r_[TIMES, sample_times])
    forces = (
        np.column_stack([np.interp(all_times, TIMES, flux[:, i]) for i in range(3)])
        @ b.T
    )
    states = np.empty((len(all_times), 2))
    for i, t in enumerate(all_times):
        if i:
            y = advance(
                a, y, forces[i - 1], forces[i], (t - all_times[i - 1]) * 100 / age_scale
            )
        states[i] = y[2] / ocean0, y[5] / y[2]
    return states[np.searchsorted(all_times, sample_times)]


def sampled_response(flux, sample_times, perturbation=1000.0):
    """Affine response of EF and normalized isotope moments to noninitial knots.

    Initial flux is fixed, so the spin-up and normalization are identical.
    Channel blocks: EF, EF*MIF, EF*MDF. One column per free knot/source.
    """
    if not np.isfinite(perturbation) or perturbation <= 0:
        raise ValueError("Positive finite perturbation required")

    def outputs(values):
        mif = trajectory("mif", values, sample_times)
        mdf = trajectory("mdf", values, sample_times)
        return np.concatenate((mif[:, 0], mif[:, 0] * mif[:, 1], mdf[:, 0] * mdf[:, 1]))

    base = outputs(flux)
    columns = []
    for i in range(1, len(TIMES)):
        for j in range(3):
            varied = flux.copy()
            varied[i, j] += perturbation
            columns.append(outputs(varied) - base)
    return np.column_stack(columns)
