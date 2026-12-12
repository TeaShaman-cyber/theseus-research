"""Replay the source archive and test a nonnegative indistinguishable history."""

import hashlib
import io
import json
from pathlib import Path

import libarchive
import numpy as np
import openpyxl

from model import TIMES, forcing, matrices, sampled_response, trajectory

ARCHIVE = "hg-model-22120082.rar"
DIGEST = "7657208576fab50ed7fac91b026accaa98186201c2b782d70b73f264d68a345b"


def read_archive():
    path = Path.cwd() / ARCHIVE
    if path.is_symlink() or not path.is_file() or path.stat().st_size != 5849274:
        raise ValueError("Expected the pinned regular Zenodo archive")
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Source checksum differs")
    observations = reference = None
    samples = np.unique(np.r_[TIMES, (TIMES[1:] + TIMES[:-1]) / 2]).astype(int)
    with libarchive.file_reader(str(path)) as archive:
        for entry in archive:
            if entry.pathname not in ("FG.xlsx", "FG_model_output.xlsx"):
                continue
            if not 0 < entry.size <= 7_000_000:
                raise ValueError("Unexpected workbook size")
            workbook = openpyxl.load_workbook(
                io.BytesIO(b"".join(entry.get_blocks())), read_only=True, data_only=True
            )
            try:
                if entry.pathname == "FG.xlsx":
                    sheet = workbook["Sheet1"]
                    if sheet.max_row != 36 or sheet.max_column != 4:
                        raise ValueError("Unexpected observation dimensions")
                    observations = np.array(
                        list(sheet.iter_rows(min_row=2, values_only=True)), dtype=float
                    )
                else:
                    sheet = workbook["Simulation"]
                    if sheet.max_row != 180002 or sheet.max_column != 3:
                        raise ValueError("Unexpected simulation dimensions")
                    wanted = set(samples)
                    reference = np.array(
                        [
                            row
                            for i, row in enumerate(
                                sheet.iter_rows(min_row=2, values_only=True)
                            )
                            if i in wanted
                        ],
                        dtype=float,
                    )
            finally:
                workbook.close()
    if (
        observations is None
        or reference is None
        or reference.shape != (len(samples), 3)
    ):
        raise ValueError("Incomplete source archive")
    if not np.isfinite(reference).all() or not np.isfinite(observations[:, 0]).all():
        raise ValueError("Nonfinite source data")
    return observations, samples, reference


def error_stats(predicted, observed):
    valid = np.isfinite(observed)
    delta = predicted[valid] - observed[valid]
    if not delta.size:
        raise ValueError("No valid comparisons")
    return {
        "n": int(delta.size),
        "rmse": float(np.sqrt(np.mean(delta**2))),
        "max_abs": float(np.max(np.abs(delta))),
    }


def run():
    obs, samples, ref = read_archive()
    f = forcing()
    alt = f.copy()
    alt[:, 2] += f[:, 1] - 300
    alt[:, 1] = 300
    t_obs = (ref[0, 0] - obs[:, 0]) * 10000
    t_obs = (
        np.clip(t_obs, 0, TIMES[-1])
        if np.all((t_obs >= -1e-5) & (t_obs <= TIMES[-1] + 1e-5))
        else t_obs
    )
    pred_ref = trajectory("mif", f, samples)
    if not np.allclose(ref[:, 0], ref[0, 0] - samples / 10000, atol=1e-8, rtol=0):
        raise ValueError("Unexpected archived age mapping")
    # Dense comparison covers all intervals, rather than only archived rows.
    dense = np.linspace(0, TIMES[-1], 1801)
    result = {
        "source_sha256": DIGEST,
        "source_doi": "10.5281/zenodo.22120082",
        "replay": {
            name: error_stats(pred_ref[:, i], ref[:, i + 1])
            for i, name in enumerate(("EF", "MIF"))
        },
        "forcing_max_tonnes_per_model_year": {
            "published": f.max(axis=0).tolist(),
            "alternative": alt.max(axis=0).tolist(),
        },
        "observation_age_range_ma": [float(obs[:, 0].min()), float(obs[:, 0].max())],
        "model_age_range_ma": [float(ref[-1, 0]), float(ref[0, 0])],
        "comparison": {},
        "time_scale_sensitivity": {},
    }
    for mode, col in (("mif", 3), ("mdf", 2)):
        _, b = matrices(mode)
        p, q = trajectory(mode, f, dense), trajectory(mode, alt, dense)
        measured_p, measured_q = (
            trajectory(mode, f, t_obs),
            trajectory(mode, alt, t_obs),
        )
        result["comparison"][mode] = {
            "forcing_matrix_rank": int(np.linalg.matrix_rank(b)),
            "null_direction_response": (b @ [0, 1, -1]).tolist(),
            "max_abs_difference_dense_EF_isotope": np.max(abs(p - q), axis=0).tolist(),
            "published_EF_vs_observed": error_stats(measured_p[:, 0], obs[:, 1]),
            "published_isotope_vs_observed": error_stats(measured_p[:, 1], obs[:, col]),
            "alternative_isotope_vs_observed": error_stats(
                measured_q[:, 1], obs[:, col]
            ),
        }
        if mode == "mdf":
            valid = np.isfinite(obs[:, col])
            d = (measured_q[:, 1] - measured_p[:, 1])[valid]
            e = (obs[:, col] - measured_p[:, 1])[valid]
            norm = d @ d
            if norm <= 0:
                raise ValueError("Transfer family is indistinguishable")
            fraction = float(np.clip(d @ e / norm, 0, 1))
            mixed = measured_p[:, 1] + fraction * (measured_q[:, 1] - measured_p[:, 1])
            result["comparison"][mode]["conditional_transfer_fraction_fit"] = {
                "fraction": fraction,
                "fit": error_stats(mixed, obs[:, col]),
                "interpretation": "unweighted fit along this one-dimensional family only",
            }
        scales = {}
        for scale in (1, 10, 100, 1000):
            p2 = trajectory(mode, f, dense, age_scale=scale)
            scales[str(scale)] = {
                "max_abs_difference_from_100_EF_isotope": np.max(
                    abs(p2 - p), axis=0
                ).tolist()
            }
        result["time_scale_sensitivity"][mode] = scales
    response = sampled_response(f, t_obs)
    spectra = {}
    for label, design in (
        ("mif_only", response[: 2 * len(t_obs)]),
        ("joint", response),
    ):
        singular = np.linalg.svd(design, compute_uv=False)
        spectra[label] = {
            "shape": list(design.shape),
            "singular_values": singular.tolist(),
            "relative_rank": {
                str(e): int(np.count_nonzero(singular > singular[0] * e))
                for e in (1e-3, 1e-6, 1e-10, 1e-12)
            },
        }
    result["sampled_response"] = {
        "fixed_initial_flux": True,
        "parameter_step_tonnes_per_model_year": 1000,
        "channels": ["EF", "EF_times_MIF", "EF_times_MDF"],
        "weighting": "unweighted raw channel units, not statistical precision",
        "spectra": spectra,
    }
    return result


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, allow_nan=False))
