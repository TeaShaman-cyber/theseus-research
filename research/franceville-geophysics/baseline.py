"""Regional potential-field baseline; no extrapolation across missing cells."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

REGION = (11.0, -3.0, 15.0, 0.0)  # west, south, east, north
STEP = 1.0 / 30.0
EMAG_SCALE = 0.4
EMAG_OFFSET = 2600.0
EMAG_NODATA = -32768
FIELDS = ("bouguer", "isostatic", "free-air")
INPUT_NAMES = frozenset(("emag2.jp2", "faa-v33.jp2", "bouguer.xyz", "isostatic.xyz", "free-air.xyz"))


def local_input(root, name):
    """Select a known scientific input in an operator-controlled scratch directory."""
    if name not in INPUT_NAMES:
        raise ValueError("Unexpected input name")
    path = root / name
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular, non-symlink input file")
    return path


def decode_magnetic(raw):
    """GMT earth_mag4km_02m_p packing, not generic JP2 metadata."""
    raw = np.asarray(raw)
    if raw.dtype != np.int16:
        raise ValueError("Expected signed int16 GMT tile")
    return np.where(raw == EMAG_NODATA, np.nan, raw * EMAG_SCALE + EMAG_OFFSET)


def grid_from_xyz(xyz):
    """Create an ascending latitude/longitude grid from finite lon, lat, value rows."""
    xyz = np.asarray(xyz, dtype=float)
    if xyz.ndim != 2 or xyz.shape[1] != 3 or not np.isfinite(xyz).all():
        raise ValueError("Expected finite longitude, latitude, value columns")
    lon, ix = np.unique(xyz[:, 0], return_inverse=True)
    lat, iy = np.unique(xyz[:, 1], return_inverse=True)
    if min(len(lon), len(lat)) < 2:
        raise ValueError("Expected two-dimensional grid")
    for axis in (lon, lat):
        ideal = np.linspace(axis[0], axis[-1], axis.size)
        if not np.allclose(axis, ideal, atol=1e-4, rtol=0):
            raise ValueError("Irregular coordinate spacing")
    cells = iy * len(lon) + ix
    if len(cells) != len(lon) * len(lat) or len(np.unique(cells)) != len(cells):
        raise ValueError("Grid incomplete or duplicated")
    z = np.empty((len(lat), len(lon)))
    z[iy, ix] = xyz[:, 2]
    return lon, lat, z


def residuals(z, sigma_nodes):
    """Independent plane and Gaussian residuals; reflect boundaries explicitly."""
    z = np.asarray(z, dtype=float)
    if z.ndim != 2 or min(z.shape) < 2 or not np.isfinite(z).all():
        raise ValueError("Residuals require a complete finite 2-D grid")
    if not np.isfinite(sigma_nodes) or sigma_nodes <= 0:
        raise ValueError("Sigma must be finite and positive")
    y, x = np.indices(z.shape, dtype=float)
    design = np.column_stack((np.ones(z.size), x.ravel(), y.ravel()))
    plane = (design @ np.linalg.lstsq(design, z.ravel(), rcond=None)[0]).reshape(z.shape)
    return {
        "planar": z - plane,
        "gaussian": z - gaussian_filter(z, sigma=sigma_nodes, mode="reflect", truncate=4.0),
    }


def file_hash(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stats(z):
    valid = z[np.isfinite(z)]
    return {
        "cells": int(z.size),
        "valid": int(valid.size),
        "missing": int(z.size - valid.size),
        "valid_fraction": float(valid.size / z.size),
        "min": float(valid.min()) if valid.size else None,
        "max": float(valid.max()) if valid.size else None,
        "mean": float(valid.mean()) if valid.size else None,
        "std": float(valid.std()) if valid.size else None,
    }


def magnetic(path):
    import rasterio
    from rasterio.windows import from_bounds

    with rasterio.open(path) as src:
        expected = (0.0, -30.0, 60.0, 30.0)
        if (
            src.count != 1
            or (src.height, src.width) != (1800, 1800)
            or not np.allclose(tuple(src.bounds), expected)
            or not np.allclose(src.res, (STEP, STEP))
            or src.transform.e >= 0
            or src.transform.b != 0
            or src.transform.d != 0
        ):
            raise ValueError("Unexpected GMT tile geometry")
        window = from_bounds(*REGION, transform=src.transform).round_offsets().round_lengths()
        transform = src.window_transform(window)
        z = decode_magnetic(src.read(1, window=window))
        if z.shape != (90, 120):
            raise ValueError("Unexpected regional pixel grid")
        x = transform.c + (np.arange(z.shape[1]) + 0.5) * transform.a
        y = transform.f + (np.arange(z.shape[0]) + 0.5) * transform.e
    return {
        "dataset": "EMAG2v3 GMT 4 km 02m pixel tile",
        "sha256": file_hash(path),
        "region_w_s_e_n": REGION,
        "shape_lat_lon": z.shape,
        "unit": "nT",
        "scale": EMAG_SCALE,
        "offset": EMAG_OFFSET,
        "nodata": EMAG_NODATA,
        "first_pixel_center_lon_lat": [float(x[0]), float(y[0])],
        "last_pixel_center_lon_lat": [float(x[-1]), float(y[-1])],
        "coverage": stats(z),
        "valid_cells_per_row_north_to_south": np.count_nonzero(np.isfinite(z), axis=1).tolist(),
        "interpolation": "none",
    }


def gravity(path, skiprows, output):
    lon, lat, z = grid_from_xyz(np.loadtxt(path, skiprows=skiprows))
    if (
        z.shape != (91, 121)
        or not np.allclose([lon[0], lat[0], lon[-1], lat[-1]], REGION, atol=1e-4)
        or not np.allclose(np.diff(lon), STEP, atol=1e-4, rtol=0)
        or not np.allclose(np.diff(lat), STEP, atol=1e-4, rtol=0)
    ):
        raise ValueError("Expected the historical WGM gridline extent and spacing")
    arrays = {"lon": lon, "lat": lat, "original": z}
    for sigma in (0.25, 0.5, 1.0):
        result = residuals(z, sigma / STEP)
        arrays["planar"] = result["planar"]
        arrays[f"gaussian_{sigma:g}deg"] = result["gaussian"]
    if output is not None:
        with output.open("xb") as stream:
            np.savez_compressed(stream, **arrays)
    return {
        "sha256": file_hash(path),
        "region_w_s_e_n": REGION,
        "shape_lat_lon": z.shape,
        "unit": "mGal (input must be WGM2012 mGal)",
        "boundary": "reflect, truncate=4",
        "stats": {key: stats(a) for key, a in arrays.items() if a.ndim == 2},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("magnetic")
    grav = sub.add_parser("gravity")
    grav.add_argument("field", choices=FIELDS)
    grav.add_argument("--skiprows", type=int, default=0)
    grav.add_argument("--write-npz", action="store_true")
    args = parser.parse_args()
    root = Path.cwd()
    if args.command == "magnetic":
        result = magnetic(local_input(root, "emag2.jp2"))
    else:
        source = local_input(root, args.field + ".xyz")
        output = root / (args.field + ".npz") if args.write_npz else None
        result = gravity(source, args.skiprows, output)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
