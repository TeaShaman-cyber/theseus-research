"""Read fixed public WGM2012 CDF-1 ranges and compare historical residuals."""

import hashlib
import io
import json
import struct
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

import numpy as np
from scipy.ndimage import gaussian_filter

BASE = "https://cdn.obs-mip.fr/bgi/wgm_grid/data/WGM2012_{}_ponc_2min.grd"
TYPES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 4, 6: 8}
FIELDS = ("Bouguer", "Isostatic", "Freeair")
HIST = {
    "Bouguer": [
        -5.82,
        -8.77,
        1.52,
        -8.91,
        -3.01,
        2.48,
        -0.86,
        9.82,
        7.19,
        3.09,
        0.31,
        -8.86,
        -12.29,
        -1.28,
        5.2,
    ],
    "Isostatic": [
        -0.18,
        -4.71,
        3.98,
        -6.91,
        -1.4,
        2.47,
        -3.4,
        5.69,
        3.76,
        1.72,
        0.86,
        -7.32,
        -10.57,
        -0.62,
        3.98,
    ],
}


def fetch(url, start, stop, etag=None):
    if not 0 <= start <= stop or stop - start + 1 > 16_000_000:
        raise ValueError("Invalid or oversized source range")
    headers = {"Range": f"bytes={start}-{stop}", "Accept-Encoding": "identity"}
    if etag is not None:
        headers["If-Match"] = etag
    with urlopen(Request(url, headers=headers), timeout=60) as r:
        if r.status != 206:
            raise RuntimeError(f"Expected 206, got {r.status}")
        expected = f"bytes {start}-{stop}/"
        if not r.headers.get("Content-Range", "").startswith(expected):
            raise RuntimeError("Incorrect Content-Range")
        tag = r.headers.get("ETag")
        if not tag or tag.startswith("W/") or (etag is not None and tag != etag):
            raise RuntimeError("Missing or changed ETag")
        if r.headers.get("Content-Encoding", "identity") != "identity":
            raise RuntimeError("Unexpected content encoding")
        data = r.read(stop - start + 2)
        if len(data) != stop - start + 1:
            raise RuntimeError("Incorrect range size")
        return data, tag, int(r.headers["Content-Range"].split("/")[1])


def header(buf):
    f = io.BytesIO(buf)
    if not (f.read(4) == b"CDF\x01"):
        raise ValueError("Unexpected WGM source layout")

    def u():
        return struct.unpack(">I", f.read(4))[0]

    def string():
        n = u()
        if n > 65536:
            raise ValueError("Invalid name length")
        v = f.read(n)
        f.read((-n) % 4)
        return v.decode()

    def attrs():
        tag, n = u(), u()
        if not ((tag == 12 or (tag == 0 and n == 0)) and n < 128):
            raise ValueError("Unexpected WGM source layout")
        a = {}
        for _ in range(n):
            key, t, size = string(), u(), u()
            size *= TYPES[t]
            if size > 65536:
                raise ValueError("Oversized attribute")
            val = f.read(size)
            f.read((-size) % 4)
            a[key] = (t, val)
        return a

    if not (u() == 0):
        raise ValueError("Unexpected WGM source layout")
    if not (u() == 10):
        raise ValueError("Unexpected WGM source layout")
    n = u()
    if n != 2:
        raise ValueError("Expected two dimensions")
    dims = [(string(), u()) for _ in range(n)]
    global_attrs = attrs()
    if global_attrs.get("node_offset") != (4, bytes(4)):
        raise ValueError("Expected gridline registration")
    if not (u() == 11):
        raise ValueError("Unexpected WGM source layout")
    n = u()
    if n != 3:
        raise ValueError("Expected three variables")
    out = {}
    for _ in range(n):
        k, nd = string(), u()
        if nd not in (1, 2):
            raise ValueError("Unexpected variable rank")
        ids = [u() for _ in range(nd)]
        a = attrs()
        t, size, offset = u(), u(), u()
        out[k] = (ids, a, t, size, offset)
    if set(out) != {"x", "y", "z"}:
        raise ValueError("Unexpected variable names")
    return dims, out


def load_grid(field):
    if field not in FIELDS:
        raise ValueError("Unknown WGM field")
    url = BASE.format(field)
    h, tag, size = fetch(url, 0, 131071)
    dims, v = header(h)
    if not (dims == [("x", 10801), ("y", 5401)]):
        raise ValueError("Unexpected WGM source layout")
    nx, ny = dims[0][1], dims[1][1]
    if not (v["x"][0] == [0] and v["y"][0] == [1] and (v["z"][0] == [1, 0])):
        raise ValueError("Unexpected WGM source layout")
    if not all(v[k][2] == 5 for k in ("x", "y", "z")) or any(
        name in v["z"][1] for name in ("scale_factor", "add_offset")
    ):
        raise ValueError("Unexpected WGM source layout")
    if v["x"][3] != nx * 4 or v["y"][3] != ny * 4:
        raise ValueError("Invalid axis sizes")
    x = np.frombuffer(h, dtype=">f4", count=nx, offset=v["x"][4]).astype(float)
    y = np.frombuffer(h, dtype=">f4", count=ny, offset=v["y"][4]).astype(float)
    if not (np.allclose(x, np.linspace(-180, 180, nx), atol=2e-05, rtol=0)):
        raise ValueError("Unexpected WGM source layout")
    if not (np.allclose(y, np.linspace(-90, 90, ny), atol=1e-05, rtol=0)):
        raise ValueError("Unexpected WGM source layout")

    def ix(a, p):
        return int(np.argmin(abs(a - p)))

    a, b, c, d = ix(x, 7), ix(x, 19), ix(y, -7), ix(y, 4)
    off = v["z"][4]
    if not (v["z"][3] == nx * ny * 4 and off + nx * ny * 4 == size):
        raise ValueError("Unexpected WGM source layout")
    start, stop = off + c * nx * 4, off + (d + 1) * nx * 4 - 1
    data, _tag2, size2 = fetch(url, start, stop, tag)
    if not (size2 == size):
        raise ValueError("Unexpected WGM source layout")
    z = (
        np.frombuffer(data, dtype=">f4")
        .reshape(d - c + 1, nx)[:, a : b + 1]
        .astype(float)
    )
    if not (z.shape == (331, 361) and np.isfinite(z).all()):
        raise ValueError("Unexpected WGM source layout")
    xc, yc = x[a : b + 1], y[c : d + 1]
    s = (slice(120, 211), slice(120, 241))
    core = z[s]
    if not (core.shape == (91, 121)):
        raise ValueError("Unexpected WGM source layout")
    if not (
        np.allclose(
            [xc[120], yc[120], xc[240], yc[210]], [11, -3, 15, 0], atol=2e-05, rtol=0
        )
    ):
        raise ValueError("Unexpected WGM source layout")
    provenance = {
        "field": field,
        "url": url,
        "etag": tag,
        "total_bytes": size,
        "header_range": [0, len(h) - 1],
        "header_sha256": hashlib.sha256(h).hexdigest(),
        "data_range": [start, stop],
        "data_sha256": hashlib.sha256(data).hexdigest(),
        "bytes_transferred": len(h) + len(data),
        "padded_shape": list(z.shape),
        "original_core_stats": {"min": float(core.min()), "max": float(core.max())},
    }
    return xc, yc, z, provenance


def run(field):
    xc, yc, z, provenance = load_grid(field)
    s = (slice(120, 211), slice(120, 241))
    core = z[s]

    def ix(a, p):
        return int(np.argmin(abs(a - p)))

    profile_lons = np.linspace(12, 14.8, 15)
    pidx = [ix(xc[120:241], p) for p in profile_lons]
    row = ix(yc[120:211], -1.4)
    reports = []
    for index, sigma in enumerate((0.25, 0.5, 1.0)):
        pad = (z - gaussian_filter(z, sigma * 30, mode="reflect", truncate=4))[s]
        other = (z - gaussian_filter(z, sigma * 30, mode="nearest", truncate=4))[s]
        small = core - gaussian_filter(core, sigma * 30, mode="reflect", truncate=4)
        delta = small - pad
        flips = np.signbit(small) != np.signbit(pad)
        report = {
            "sigma_deg": sigma,
            "rmse_mgal": float(np.sqrt(np.mean(delta**2))),
            "max_abs_mgal": float(np.max(abs(delta))),
            "sign_flip_fraction": float(np.mean(flips)),
            "robust_sign_flip_fraction": float(
                np.mean(flips & (abs(small) >= 1) & (abs(pad) >= 1))
            ),
            "outer_mode_max_abs_mgal": float(np.max(abs(pad - other))),
            "small_profile_mgal": small[row, pidx].tolist(),
            "padded_profile_mgal": pad[row, pidx].tolist(),
        }
        if index == 1 and field in HIST:
            report["historical_small_profile_rmse_mgal"] = float(
                np.sqrt(np.mean((small[row, pidx] - HIST[field]) ** 2))
            )
        reports.append(report)
    return {**provenance, "results": reports}


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=3) as pool:
        out = list(pool.map(run, FIELDS))
    print(json.dumps(out, indent=2, allow_nan=False))
