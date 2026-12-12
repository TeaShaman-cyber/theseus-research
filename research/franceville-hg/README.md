# Francevillian Hg model: reproduction and identifiability

Tracking: [#188](https://github.com/TeaShaman-cyber/theseus-research/issues/188).
Independent numerical analysis of He et al.,
[article](https://doi.org/10.1038/s41467-026-80021-w),
[model archive](https://zenodo.org/records/22120082).
This is not a geological inference from modern gravity or a claim that the
authors' wider multidisciplinary interpretation is wrong.

## Reproduce

From repository root, use Python 3.12 and the pinned dependencies.
The original archive is read in memory, not extracted or redistributed.
The libarchive-c binding requires system libarchive with RAR5 support.

```sh
cd research/franceville-hg
research_dir="$PWD"
uv run --python 3.12 --no-project --with-requirements requirements.txt python -m unittest -v test_model
mkdir -p /tmp/franceville-hg-input
cd /tmp/franceville-hg-input
curl -fL 'https://zenodo.org/api/records/22120082/files/Hg-ISO-FG.rar/content' -o hg-model-22120082.rar
echo '7657208576fab50ed7fac91b026accaa98186201c2b782d70b73f264d68a345b  hg-model-22120082.rar' | sha256sum -c -
OPENBLAS_NUM_THREADS=1 uv run --python 3.12 --no-project --with-requirements "$research_dir/requirements.txt" python "$research_dir/experiment.py"
```

Source archive is 5,849,274 bytes. Zenodo MD5
de9a814647d4271429e27a95a49a4704 independently matched on download.
The aggregate output is results.json; no source spreadsheets are committed.
MATLAB was not executed. The archived default output is Delta199Hg (MIF).
The main script's sign_type switch is overwritten in FG_data.m, so the MDF
(delta202Hg) calculation here is an independent interpretation of the supplied
MDF parameters, not a replay of a published MDF output table.

## Linear-system reconstruction

Let m be the three masses and q the three mass-weighted isotope moments.
Then the six-state equation is y'=Ay+Bu with y=(m,q),
A=[[K,0],[E,K]], and u=(aerial,marine,weathering) in tonnes/model year.
All exchange and fractionation terms are linear in m,q. On each interval the
source is affine in model time. If b(t)=Bu(t)=b0+s*t, a particular solution is
p(t)=-A^{-1}b(t)-A^{-2}s, giving
y(t+h)=p(t+h)+exp(A*h)(y(t)-p(t)).
The spin-up uses constant initial forcing for 10,000 model years.
A focused test compares an affine interval against SciPy Radau.
The mass-transfer column sums are (0,0,-330/120000), so external input and
ocean burial alone change total mass.

For 23 archived output samples at forcing knots and midpoints, RMSE is
0.00692747 in enrichment factor (EF), 0.0000123377 per mil in MIF;
maximum errors are 0.0299492 and 0.0000429653 per mil. This is close numerical
agreement, not exact equality or independent physical validation.

## Exact forcing symmetry and counterexample

The marine and weathering columns of B in MIF are identical: both add mass
to the ocean and have zero end-member Delta199Hg. Hence B(0,1,-1)=0.
For any time-dependent redistribution h(t), holding total input constant,
the two forcing functions u and u+h(t)(0,1,-1) give identical derivatives at
the same state, and identical trajectories by uniqueness, provided initial
state and normalization match. Nonnegative admissible redistributions are
enough for nonuniqueness. This is an analytical result within this model,
not a formal Lean proof and not a statement about all evidence in the paper.

The explicit alternative keeps marine input at 300 and transfers all
additional marine input to weathering. Peak marine input falls from 4500 to
300; peak weathering rises from 500 to 4300. Across 1801 model times the
max EF and MIF differences are 4.44e-16 and 1.39e-17 per mil.
The alternative is nonnegative but its geological plausibility is untested.
MDF distinguishes the sources because their signatures differ by 0.87 per mil;
its forcing matrix has rank 3 instead of 2. That alone does not establish
identifiability from sparse observed ocean outputs.

At the 35 archived observation ages, the unweighted MIF RMSE is 0.05063 per
mil for either history. MDF RMSE is 0.28266 for the published history and
0.37370 for full transfer. Fitting only the transfer fraction along this
one-dimensional family gives 0.18639 and RMSE 0.27674. This is an in-sample,
unweighted conditional fit, not a statistically significant improvement
or an estimated physical fraction. The EF RMSE is 0.76584.

## Sampled observation map

Fix initial source values, all transfer/fractionation constants, geological
age mapping, and the 12 forcing knot times. Permit the other 11 knots of
each of three fluxes to vary (33 free amplitudes). The ocean outputs
(EF, EF*MIF, EF*MDF) are linear-affine in these amplitudes since initial
normalization is fixed. Build the response matrix by adding 1000 tonnes/model
year to one amplitude at a time, keeping all others fixed. Use raw output
units, not inverse-variance or covariance weighting. At the 35 actual age
coordinates the MIF-only response is 70x33 with numerical rank 22; the
joint response is 105x33 with numerical rank 33. Relative singular-value
thresholds 1e-3, 1e-6, 1e-10 and 1e-12 give the same ranks. The raw-unit
joint condition number is approximately 535.55; it depends on scaling.
Full rank is positive evidence for conditional mathematical identifiability
of this restricted knot model, not statistical precision or identifiability
of arbitrary histories, free knot times, uncertain isotope end-members,
uncertain ages, or uncertain transport parameters. The 11 exact MIF null
directions correspond to marine/weathering transfers at individual knots.
No p-values or confidence intervals are justified by this diagnostic.

## Geological time sensitivity

The original age mapping is 100 geological years per model year
(180,000 model years -> 18 Ma). Hold the geological forcing knots, rate
constants and spin-up duration fixed and test scales 1, 10, 100, 1000.
Relative to scale 100, scale 1 changes EF by up to 2.054 and MDF by
0.328 per mil; scale 1000 changes EF by up to 9.070 and MDF by 0.463 per mil.
These are exploratory sensitivity choices, not estimates of physically
correct time scaling. Establish independent chronological constraints and
propagate source/measurement uncertainty before a geological inverse fit.

## Next evidence

Obtain the individual analytical uncertainties, age-model uncertainties,
independent weathering proxies and geologically plausible flux bounds.
Fit the joint observables under these constraints and compare competing
histories. Do not equate conditional mathematical identifiability with a
unique geological explanation. The separate Figshare endpoint returned
404 in the earlier check; 35 observations were available in the Zenodo archive.
