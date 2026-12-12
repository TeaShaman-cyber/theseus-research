# Franceville regional geophysics baseline

Research tracker: [#186](https://github.com/TeaShaman-cyber/theseus-research/issues/186).
This is a regional geological potential-field baseline, not a reconstruction of a
deep-time magnetic field or a demonstrated interpretation of subsurface structures.

## Status

- Recovered historical extent: longitude 11–15° E, latitude 3° S–0°,
  WGM2012 2-arc-minute gridline registration, 121 × 91 = 11,011 nodes per field.
- Original October archive and hashes remain unavailable. The 15-point historical
  Bouguer and isostatic profiles have now been independently recomputed from BGI
  WGM2012, agreeing at 0.00415 and 0.00364 mGal RMSE, respectively.
- New magnetic coverage audit executed against an actual downloaded GMT tile.
- Boundary sensitivity quantified on all three original WGM2012 grids and on
  the alternative IGPP free-air v33 model.
- No regional magnetic interpolation, gravity/magnetic inversion, or inference
  about ancient conditions is justified by this checkpoint.

## Sources and reproducibility

Gravity: [BGI WGM2012 global grids](https://doi.org/10.18168/bgi.23), including
complete spherical Bouguer, complete spherical isostatic (Airy–Heiskanen, Tc=30 km),
and surface free-air (Molodenski) anomalies, in mGal.
[Regional extraction](https://bgi.obs-mip.fr/data-products/outils/wgm2012-visualizationextraction/).
The current official export form requests researcher/institution information.
The [historical BGI download page](https://bgi.obs-mip.fr/data-products/grids-and-models/wgm2012-global-model/)
listed direct public NetCDF grids. All three are still accessible by HTTPS from
CDN. No registration information was submitted. See also
[BGI terms](https://bgi.obs-mip.fr/data-products/terms-of-use/).

Magnetics: [EMAG2v3](https://doi.org/10.7289/V5H70CVX), Meyer et al. (2017),
via the [GMT magnetic dataset](https://www.generic-mapping-tools.org/remote-datasets/earth-mag.html).
The 4 km product is a compiled magnetic anomaly grid, not a complete local
aeromagnetic survey. Native registration is pixel, not gridline. Units: nT.
GMT packs signed integers with scale 0.4 and offset 2600 (see
[server metadata](https://oceania.generic-mapping-tools.org/server/earth/earth_mag4km/earth_mag4km_server.txt)).
The [GMT reader](https://github.com/GenericMappingTools/gmt/blob/bff17f544012c5f5da47670b7a11ddfcd19af282/src/gmt_gdalread.c)
explicitly handles -32768 as missing for JP2 tiles. The original source also
documents intentional gaps (Meyer et al., DOI 10.1002/2017GC007280).
The GMT tile lacks the original cell-level source/error columns.

Run with Python 3.12; direct dependency versions in requirements.txt.
The following commands use an isolated uv environment and a caller-managed scratch
directory. Do not commit raw downloads or generated NPZ files.

```sh
cd research/franceville-geophysics
mkdir -p /tmp/franceville-inputs
curl -fL 'https://oceania.generic-mapping-tools.org/server/earth/earth_mag4km/earth_mag4km_02m_p/S30E000.earth_mag4km_02m_p.jp2' -o /tmp/franceville-inputs/emag2.jp2
echo '0383ba96af8240377930706c846f279aa55ecad1ec852069a131473e3b9b7a4a  /tmp/franceville-inputs/emag2.jp2' | sha256sum -c -
uv run --python 3.12 --no-project --with-requirements requirements.txt python -m unittest -v test_baseline test_edge_sensitivity test_wgm_range test_geology_contacts
research_dir="$PWD"
cd /tmp/franceville-inputs
uv run --python 3.12 --no-project --with-requirements "$research_dir/requirements.txt" python "$research_dir/baseline.py" magnetic
```

Actual result in magnetic-coverage.json: 381 of 10,800 pixel cells valid (3.53%),
10,419 missing. Valid cells occur only in the northernmost 27 rows; no valid
values south of approximately 0.8833° S. No gap filling was performed.
The study therefore cannot use this tile as a spatially complete magnetic field.

For each original WGM2012 field, provide the extracted numeric longitude,
latitude, anomaly columns (after removing any textual header, or specifying
--skiprows). The parser rejects incomplete, duplicated or irregular grids;
it checks the historical region and spacing. Run, for example:

```sh
uv run --python 3.12 --no-project --with-requirements "$research_dir/requirements.txt" python "$research_dir/baseline.py" gravity bouguer --write-npz
```

The local CLI runs in the operator-controlled scratch directory. Input names
are fixed: emag2.jp2, bouguer.xyz, isostatic.xyz, free-air.xyz and faa-v33.jp2;
symlink inputs and arbitrary command-line paths are rejected. Optional NPZ
output uses exclusive creation, so existing outputs are not overwritten.
Do not expose this research CLI as a remote service or use an untrusted
working directory.

The program independently computes least-squares planar residuals and Gaussian
high-pass residuals. The latter subtract smoothing of the original field with
sigma = 0.25, 0.5, 1.0 degrees (0.5 is recovered from the archive; the other two
are explicit new sensitivity scales). Reflect padding and truncation at 4 sigma
are declared new reconstruction choices, not recovered October settings.

**Boundary caveat:** at sigma 0.5°, the truncated kernel extends 2° each way.
A 3° latitude span therefore has no latitude row wholly outside the kernel's
boundary support. A rigorous comparison needs larger source windows, then
filtering followed by cropping, and an edge-mode sensitivity check.

## Real-field boundary sensitivity control (IGPP v33)

Source: [GMT IGPP Earth Free-Air Anomaly](https://www.generic-mapping-tools.org/remote-datasets/earth-faa.html),
[server packing metadata](https://oceania.generic-mapping-tools.org/server/earth/earth_faa/earth_faa_server.txt).
The 2-minute pixel product is v33, generated by Gaussian Cartesian filtering
of the 1-minute grid. It is not the WGM2012 free-air product and must not be
compared with historical WGM2012 Bouguer or isostatic values as a replication.

From the same scratch directory:

```sh
curl -fL 'https://oceania.generic-mapping-tools.org/server/earth/earth_faa/earth_faa_02m_p/S30E000.earth_faa_02m_p.jp2' -o faa-v33.jp2
echo '63c204882dace0578c09e564369f477e3639771926e6f24309ee14761c3ef1af  faa-v33.jp2' | sha256sum -c -
uv run --python 3.12 --no-project --with-requirements "$research_dir/requirements.txt" python "$research_dir/edge_sensitivity.py"
```

The padded grid (7–19° E, 7° S–4° N) has 330 × 360 finite cells and a
4° margin on every side of the historical region. Compare high-pass filtering
of the crop alone with filtering the padded grid before cropping.
The finite kernel radius is int(4 * sigma_nodes + 0.5). The margin contains
the full kernel at all three tested scales; padded reflect and nearest modes
give exactly identical core results in the actual experiment.

| Sigma (degree) | RMSE (mGal) | Max abs (mGal) | Sign flips (%) | Sign flips with both magnitudes ≥1 mGal (%) |
| --- | ---: | ---: | ---: | ---: |
| 0.25 | 2.391 | 17.023 | 4.796 | 2.157 |
| 0.5 | 4.045 | 16.263 | 8.056 | 4.093 |
| 1.0 | 6.924 | 15.312 | 16.361 | 10.194 |

Exact machine-readable results: edge-sensitivity.json. The 1 mGal threshold
is an explicit robustness diagnostic, not a sensor noise model. Gaussian
scales are angular, not a claim of exact metric isotropy. This experiment
quantifies the edge effect for one modern gravity model; it does not
establish the same error magnitude for WGM2012.

## Original WGM2012 recovery and boundary sensitivity

From repository root:

```sh
cd research/franceville-geophysics
uv run --python 3.12 --no-project --with-requirements requirements.txt python wgm_range.py
```

The script uses fixed BGI URLs, HTTP 206 with checked Content-Range, strong
ETag consistency and bounded reads. It parses the actual CDF-1 header,
validates 10801 × 5401 float32 gridline geometry and coordinates, then reads
only the latitude band needed for the padded rectangle. No global file is
written. Total source payload: 43,294,788 bytes (three fields, each
14,431,596 bytes), versus 700,231,116 bytes for the complete global grids.
The regional grid (7–19° E, 7° S–4° N) is 361 × 331 nodes, with a 4°
margin, cropped to 121 × 91 after filtering. Exact URLs, byte ranges, ETags
and SHA-256 digests of retrieved ranges are in wgm-range-results.json.
These hashes attest to the retrieved ranges, not to the full files.
The initial calculation and replay with a different HTTP client produced
byte-identical JSON; both use the same SciPy Gaussian implementation. This
is a reproducibility check, not independent physical validation.

At sigma 0.5°, comparison of crop-first versus padded filtering:

| Field | RMSE (mGal) | Max abs (mGal) | Sign flips (%) |
| --- | ---: | ---: | ---: |
| Bouguer | 1.776 | 9.620 | 4.795 |
| Isostatic | 3.254 | 12.370 | 11.607 |
| Free air | 3.989 | 16.148 | 7.710 |

At all three scales the padded reflect and nearest results are exactly equal
within the core. The 15-point historical crop-first Bouguer/isostatic profiles
show close numerical agreement (RMSE 0.00415 and 0.00364 mGal; maximum
absolute discrepancies 0.00860 and 0.00657 mGal, respectively). Four Bouguer
and three isostatic points differ after rounding to two decimals. The cause
of the residual discrepancy is unresolved; exact historical source identity
is not established. At sigma 0.5° the positive structure
near 13.4–13.6° E and negative structure near 14.2–14.4° E persist after
padding, in both Bouguer and isostatic fields. At 13.2° E the Bouguer
residual remains modest and negative (-0.85 mGal); the isostatic residual
is -3.39 mGal. These are sample points on the historical profile, not
site-specific measurements. The two corrected fields are not independent.
No claim of a unique geological source follows from these patterns.

## Historical numerical checkpoints (rounded archive values)

The prior experiment reported a residual profile along 1.4° S at sigma 0.5°.
Values below are rounded archival results, not current measurements. The new
calculation closely reproduces this profile; see the unresolved numerical
differences reported above.

| Longitude E | Bouguer residual (mGal) | Isostatic residual (mGal) |
| --- | ---: | ---: |
| 12.0 | -5.82 | -0.18 |
| 12.2 | -8.77 | -4.71 |
| 12.4 | 1.52 | 3.98 |
| 12.6 | -8.91 | -6.91 |
| 12.8 | -3.01 | -1.40 |
| 13.0 | 2.48 | 2.47 |
| 13.2 | -0.86 | -3.40 |
| 13.4 | 9.82 | 5.69 |
| 13.6 | 7.19 | 3.76 |
| 13.8 | 3.09 | 1.72 |
| 14.0 | 0.31 | 0.86 |
| 14.2 | -8.86 | -7.32 |
| 14.4 | -12.29 | -10.57 |
| 14.6 | -1.28 | -0.62 |
| 14.8 | 5.20 | 3.98 |

Historical work noted a regional structure, not a stable local gravity extremum.
Bouguer and isostatic anomalies are related transforms of the same model, not
independent measurements. Spatial correspondence does not prove a causal link.

## Broad regional geology contact diagnostic

The [USGS geology layer](https://services.arcgis.com/v01gqwM5QqNysAAi/ArcGIS/rest/services/Africa_Geology/FeatureServer/2)
of [Persits et al.](https://doi.org/10.3133/ofr97470A) is a coarse age-unit map.
It is an ancestor of the [BGS Africa Groundwater Atlas geology map](https://earthwise.bgs.ac.uk/index.php/Africa_Groundwater_Atlas_Hydrogeology_Maps),
not an independent second geological map. The BGS Gabon ZIP download failed
with a connection reset, so the public USGS geology layer was used instead.

From repository root:

```sh
cd research/franceville-geophysics
uv run --python 3.12 --no-project --with-requirements requirements.txt python geology_contacts.py
```

The live map query was count-checked (7 polygon features, four age classes).
Rasterize at WGM2012 node centers; 11,011 classified nodes, zero overlaps or
unclassified nodes. Mark adjacent differing valid age labels; 520 contact
nodes. Distances are approximate local planar distances to these raster
contact nodes, not to individually surveyed faults. Evaluate the magnitude
of the horizontal gradient of padded Gaussian high-pass residuals. Use median
gradient in the near band divided by that in a disjoint far band. Approximate
grid steps are 3.69 km north–south and 3.71 km east–west. This is descriptive;
no independent-cell p-values, no causal or site-specific interpretation.

At sigma 0.5 degrees with near <=15 km and far >=45 km:

| Field | Near median (mGal/km) | Far median (mGal/km) | Near/far |
| --- | ---: | ---: | ---: |
| Bouguer | 0.627 | 0.705 | 0.889 |
| Isostatic | 0.626 | 0.702 | 0.891 |
| Free air | 0.690 | 0.827 | 0.835 |

Across all 27 combinations (three fields, three Gaussian scales, three
predeclared-for-the-script distance-band pairs 10/30, 15/45, 20/60 km),
ratios are 0.758–0.940. The simple broad-contact enrichment hypothesis
is not supported by this descriptive comparison. Bands and scales were
selected during this exploratory study; this is not a preregistered test.
Age classes, regional trends, source correlation, and map generalization
confound the comparison. The map is not detailed enough to test individual
faults. The outputs in geology-contacts-results.json are aggregate only;
no geometry is redistributed.

## Next evidence

- Original WGM2012 recovery and broad regional age-contact comparison completed.
  A higher-resolution geological map is needed for finer geological interpretation.
  The 2026 study [Tectonic evolution of the Paleoproterozoic Francevillian Basin](https://doi.org/10.1016/j.epsl.2026.119947)
  offers independent geochronological constraints on regional basin evolution,
  but does not independently validate the modern potential-field anomalies.
- Investigate availability of local survey data behind Simon Fleury's 2011
  study, *Magnetic method for multi-scale exploration of the Franceville Basin*
  ([bibliographic record](https://www.oieau.fr/eaudoc/oai/Magnetic-method-multi-scale-exploration-Franceville-Basin)).
  A published image or global gap-filled model is not a replacement for measured
  values with survey provenance and uncertainty.
- Only compare independent fields where actual data and compatible spatial
  support exist. Keep model-based gap fills separate from observations.

Methodological comparator: [Vetamore analysis](https://github.com/byrohan/Vetamore/tree/4c0c9f41228f1bb76d35c0c925cd0fcc4a3e461d),
particularly provenance, alternative hypotheses, and the distinction between
algorithmic checks and independent physical evidence.
