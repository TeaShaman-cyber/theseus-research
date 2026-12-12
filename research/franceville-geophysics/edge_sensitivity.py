"""Compare cropped versus padded Gaussian filtering of the IGPP v33 FAA grid."""

import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

from baseline import STEP, file_hash, local_input

REGION = (11.0, -3.0, 15.0, 0.0)
PADDED_REGION = (7.0, -7.0, 19.0, 4.0)
SCALES = (0.25, 0.5, 1.0)
TILE_SHA256 = "63c204882dace0578c09e564369f477e3639771926e6f24309ee14761c3ef1af"


def compare(z, core_slices, sigma_nodes):
    z = np.asarray(z, dtype=float)
    if z.ndim != 2 or not np.isfinite(z).all():
        raise ValueError("Expected complete finite 2-D grid")
    if not np.isfinite(sigma_nodes) or sigma_nodes <= 0:
        raise ValueError("Expected positive finite sigma")
    radius = int(4.0 * sigma_nodes + 0.5)
    for size, section in zip(z.shape, core_slices, strict=True):
        if (
            section.step not in (None, 1)
            or section.start is None
            or section.stop is None
            or not radius <= section.start < section.stop <= size - radius
        ):
            raise ValueError("Core requires full truncated-kernel padding")
    core = z[core_slices]
    padded = (z - gaussian_filter(z, sigma_nodes, mode="reflect", truncate=4))[core_slices]
    other = (z - gaussian_filter(z, sigma_nodes, mode="nearest", truncate=4))[core_slices]
    cropped = core - gaussian_filter(core, sigma_nodes, mode="reflect", truncate=4)
    delta = cropped - padded
    flips = np.signbit(padded) != np.signbit(cropped)
    robust = flips & (np.abs(padded) >= 1.0) & (np.abs(cropped) >= 1.0)
    return {
        "rmse_mgal": float(np.sqrt(np.mean(delta**2))),
        "max_abs_mgal": float(np.max(np.abs(delta))),
        "sign_flip_fraction": float(np.mean(flips)),
        "sign_flip_both_ge_1_mgal_fraction": float(np.mean(robust)),
        "padded_rms_mgal": float(np.sqrt(np.mean(padded**2))),
        "outer_mode_max_abs_mgal": float(np.max(np.abs(other - padded))),
    }


def run(path):
    import rasterio
    from rasterio.windows import from_bounds

    digest = file_hash(path)
    if digest != TILE_SHA256:
        raise ValueError("Unexpected source checksum")
    with rasterio.open(path) as src:
        if (
            src.count != 1
            or (src.height, src.width) != (1800, 1800)
            or not np.allclose(tuple(src.bounds), (0, -30, 60, 30))
            or not np.allclose(src.res, (STEP, STEP))
            or src.transform.e >= 0
            or src.transform.b != 0
            or src.transform.d != 0
        ):
            raise ValueError("Unexpected tile geometry")
        window = from_bounds(*PADDED_REGION, src.transform).round_offsets().round_lengths()
        raw = src.read(1, window=window)
    if raw.shape != (330, 360) or raw.dtype != np.int16 or (raw == -32768).any():
        raise ValueError("Unexpected or incomplete padded grid")
    z = raw * 0.025 + 300.0
    core = (slice(120, 210), slice(120, 240))
    return {
        "dataset": "GMT IGPP Earth Free Air Gravity Anomalies v33 02m pixel",
        "sha256": digest,
        "region_w_s_e_n": REGION,
        "padded_region_w_s_e_n": PADDED_REGION,
        "scale": 0.025,
        "offset": 300.0,
        "nodata": -32768,
        "core_cells": 10800,
        "filter": "reflect, truncate=4; padded reflect versus nearest control",
        "results": [
            {"sigma_deg": sigma, **compare(z, core, sigma / STEP)}
            for sigma in SCALES
        ],
    }


if __name__ == "__main__":
    print(json.dumps(run(local_input(Path.cwd(), "faa-v33.jp2")), indent=2, allow_nan=False))
