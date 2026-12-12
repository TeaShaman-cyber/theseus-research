"""Descriptive comparison of regional gravity gradients and broad age contacts.

The result is a regional map-scale diagnostic, not an inference about local
faults or the subsurface. Spatially correlated cells are not independent.
"""

import hashlib
import json
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
from affine import Affine
from rasterio.features import rasterize
from scipy.ndimage import distance_transform_edt, gaussian_filter

from wgm_range import FIELDS, load_grid

SOURCE = "https://services.arcgis.com/v01gqwM5QqNysAAi/ArcGIS/rest/services/Africa_Geology/FeatureServer/2/query"
PARAMS = {
    "where": "1=1",
    "geometry": "11,-3,15,0",
    "geometryType": "esriGeometryEnvelope",
    "inSR": 4326,
    "outSR": 4326,
    "spatialRel": "esriSpatialRelIntersects",
    "outFields": "OBJECTID,GLG",
}
CLASSES = ("K", "QT", "Qe", "pCm")
CORE = (slice(120, 211), slice(120, 241))
BANDS = ((10, 30), (15, 45), (20, 60))
KM_STEP = (3.69, 3.71)


def contact_mask(labels):
    """Mark both sides of adjacent cells of differing nonzero classes."""
    edge = np.zeros(labels.shape, dtype=bool)
    a, b = labels[:-1, :], labels[1:, :]
    diff = (a != b) & (a > 0) & (b > 0)
    edge[:-1, :] |= diff
    edge[1:, :] |= diff
    a, b = labels[:, :-1], labels[:, 1:]
    diff = (a != b) & (a > 0) & (b > 0)
    edge[:, :-1] |= diff
    edge[:, 1:] |= diff
    return edge


def band_summary(gradient, dist, valid, near_km, far_km):
    near = gradient[valid & (dist <= near_km)]
    far = gradient[valid & (dist >= far_km)]
    if not near.size or not far.size:
        raise ValueError("Both distance bands must be populated")
    a, b = float(np.median(near)), float(np.median(far))
    return {
        "near_km": near_km,
        "far_km": far_km,
        "near_count": int(near.size),
        "far_count": int(far.size),
        "near_median_mgal_per_km": a,
        "far_median_mgal_per_km": b,
        "median_ratio": a / b if b > 0 else None,
    }


def read_json(params):
    url = SOURCE + "?" + urlencode(params)
    with urlopen(url, timeout=40) as response:
        payload = response.read(8_000_001)
    if len(payload) > 8_000_000:
        raise ValueError("Oversized source response")
    return json.loads(payload), hashlib.sha256(payload).hexdigest()


def read_map():
    count, _ = read_json({**PARAMS, "returnCountOnly": "true", "f": "json"})
    document, digest = read_json({**PARAMS, "f": "geojson"})
    features = document["features"]
    if (
        document.get("crs", {}).get("properties", {}).get("name") != "EPSG:4326"
        or count["count"] != len(features)
        or len({f["properties"]["OBJECTID"] for f in features}) != len(features)
        or document.get("exceededTransferLimit")
    ):
        raise ValueError("Unexpected or incomplete geometry response")
    return features, digest


def classify(features, lon, lat):
    step = 1 / 30
    transform = Affine(
        step, 0, float(lon[0]) - step / 2, 0, -step, float(lat[-1]) + step / 2
    )
    if {f["properties"]["GLG"] for f in features} != set(CLASSES):
        raise ValueError("Unexpected geological classes")
    masks = np.array(
        [
            rasterize(
                [(f["geometry"], 1) for f in features if f["properties"]["GLG"] == k],
                out_shape=(len(lat), len(lon)),
                transform=transform,
                dtype="uint8",
            )[::-1]
            for k in CLASSES
        ]
    )
    counts = masks.sum(axis=0)
    return np.where(counts == 1, masks.argmax(axis=0) + 1, 0), int((counts > 1).sum())


def run():
    features, digest = read_map()
    reports = []
    labels = None
    for field in FIELDS:
        lon, lat, z, provenance = load_grid(field)
        if labels is None:
            labels, overlaps = classify(features, lon[120:241], lat[120:211])
            valid = labels > 0
            edges = contact_mask(labels)
            if not edges.any():
                raise ValueError("No mapped contacts")
            dist = distance_transform_edt(~edges, sampling=KM_STEP)
        for sigma in (0.25, 0.5, 1.0):
            residual = z - gaussian_filter(z, sigma * 30, mode="reflect", truncate=4)
            dy, dx = np.gradient(residual, *KM_STEP)
            gradient = np.hypot(dx, dy)[CORE]
            reports.append(
                {
                    "field": field,
                    "source_range_sha256": provenance["data_sha256"],
                    "sigma_deg": sigma,
                    "bands": [
                        band_summary(gradient, dist, valid, a, b) for a, b in BANDS
                    ],
                }
            )
    return {
        "map_source": SOURCE,
        "map_query": PARAMS,
        "map_response_sha256": digest,
        "map_features": len(features),
        "class_counts": {
            k: int((labels == i + 1).sum()) for i, k in enumerate(CLASSES)
        },
        "unclassified_count": int((labels == 0).sum()),
        "overlap_count": overlaps,
        "contact_nodes": int(edges.sum()),
        "approximate_grid_step_km_lat_lon": KM_STEP,
        "results": reports,
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, allow_nan=False))
