# Frozen position matrix comparison — #52

This research increment consumes immutable DE441 Horizons reference v1; see [reference and provenance](jpl-position-reference.md). It never refreshes that corpus and does not change production behavior. The matrix and scientific thresholds were recorded before evaluation.

## Method

The workflow checks the archive and both compact kernel SHA-256 digests, uses locked Astronomy Engine 2.1.19, Rust 1.85.1 with the existing experimental feature, and pinned NumPy 2.2.6, ERFA 2.0.1.5 and CSPICE via SpiceyPy 6.0.3. All 34,139 reference pairs are evaluated at their exact original TT label (seconds from J2000 noon). The reference uses Earth center 399, explicit TT and matched quantity 45 ecliptic-of-date transformation.

- JS: use AstroTime.FromTerrestrialTime, EclipticGeoMoon for Moon and Ecliptic(GeoVector(body,time,true)) otherwise. This mirrors production position formulas on a TT input, not historical civil-time handling. The JS convention includes model, frame, correction and body-center differences; diagnostic only. The 60 arcsec longitude screen is unchanged; latitude is reported without a new threshold.
- Rust DE440s and DE442s: existing apparent_position function and exact NAIF target IDs, including system barycenters 4–9. No unsupported physical-center substitution. DE440/DE441 model-family control retains the 0.1 arcsec maximum longitude and latitude limit per target. DE442/DE441 uses the same limit as a diagnostic, not model-matched acceptance; the earlier Uranus/Neptune failures remain recorded.
- Same-kernel numerical check: each Rust row is compared against CSPICE/ERFA under the existing correction convention. Preserve the 0.0001 arcsec direction and 2 microsecond dynamical/light-time gates. Shared-model agreement is not independent physical truth.

The command after locked toolchain setup and building the example is:

```sh
python scripts/compare-jpl-position-matrix.py /path/to/de440s.bsp /path/to/de442s.bsp /path/to/evidence
```

Per model, target, stratum and coordinate, report count, missing, median absolute residual, nearest-rank p95, maximum, signed worst residual and input, and number exceeding the declared threshold. Circular longitude differences are shortest signed differences. No dropped rows or outlier suppression. Save the original engine outputs, all per-row signed residuals and summary JSON, including failed gates. External diagnostics are not production tolerances. An unmet same-kernel or DE440 family-control gate fails the workflow.

## Full-matrix result — 2026-12-16

Baseline #104 merged as `f17d00e26716c0e73e38b1ed8a5ced8feb3eb600`; all nine post-merge jobs passed. Initial comparison [run 49853827351](https://github.com/volcoce/Astra/actions/runs/49853827351) completed all three engines but failed to serialize NumPy integer counts to JSON. The serialization-only fix [642c432](https://github.com/volcoce/Astra/commit/642c43268dbaa17c2106bc25f0376ed02d7bdc1d) produced the complete report in [run 49856287734](https://github.com/volcoce/Astra/actions/runs/49856287734). Its intentional failing exit status reflects the unchanged DE440/DE441 gate, not a missing comparison. Artifact [17028225428](https://github.com/volcoce/Astra/actions/runs/49856287734/artifacts/17028225428) contains the full signed residuals, raw engine results, TT inputs and summary.

- Artifact ZIP SHA-256: `df0b963417a80b0d8adee85cde1401621da87eadabb1b39bcb36f39e86fa898a`.
- summary.json SHA-256: `323424f7e7842fcaf89025b79e750b7cb057cee8f14b5bb270d85c2ebaaeb781`.
- Independent download verified the ZIP digest, CRC, reference identity, all 34,139 unique keys per model and external residual arithmetic. The rerun has byte-identical engine outputs, TT inputs, JS residuals and identical external numerical residuals; differences in same-kernel oracle residuals are at most 2.05e-10 arcsec longitude and 2.56e-11 arcsec latitude. Do not claim byte-identical complete residual files.
- 102,417 evaluated positions and 204,834 external angular residuals, with no missing candidate or duplicate pair. Global median/p95 below are descriptive, not absolute confidence intervals.

| Model | Median longitude (arcsec) | P95 longitude (arcsec) | Maximum longitude (arcsec) | Maximum latitude (arcsec) | Unique positions outside declared screen |
| --- | ---: | ---: | ---: | ---: | ---: |
| JS | 1.765551 | 10.131292 | 19.249054 | 21.679587 | 0 / 34,139 (longitude only, 60 arcsec diagnostic) |
| DE440s | 0.000000976 | 0.002347890 | 2.820348 | 1.789120 | 6 / 34,139 (0.1 arcsec, both coordinates) |
| DE442s | 0.000191157 | 0.306875347 | 2.820285 | 1.789118 | 3,065 / 34,139 (0.1 arcsec cross-model diagnostic) |

| Same-kernel maximum | DE440s | DE442s | Preserved limit |
| --- | ---: | ---: | ---: |
| Longitude (arcsec) | 3.22998e-6 | 3.21187e-6 | 1e-4 |
| Latitude (arcsec) | 6.59735e-7 | 6.60767e-7 | 1e-4 |
| TDB seconds | 3.91079e-13 | 3.91079e-13 | 2e-6 |
| Light-time seconds | 4.82834e-11 | 4.82185e-11 | 2e-6 |

Both same-kernel gates PASS; DE440/DE441 external gate FAILS; DE442 cross-model and JS results are diagnostics. DE440 exceeds longitude in five rows, latitude in five rows, six unique positions. All six have small apparent solar separations independently computed from frozen Sun/target coordinates at the same TT epoch; five are tagged minimum_solar_separation, one Jupiter case is not. This clustering motivates checking deflection limiter/occultation conventions and reference validity; it does not establish a cause, justify excluding rows or authorize a relaxed threshold.

| Target | TT epoch | Solar separation (deg) | DE440 signed longitude (arcsec) | DE440 signed latitude (arcsec) |
| --- | --- | ---: | ---: | ---: |
| 199 Mercury | 1897-11-08T12:00:00.000 | 0.176086 | 0.838334 | 0.031926 |
| 4 Mars | 1897-11-21T12:00:00.000 | 0.208864 | 0.014364 | -1.372255 |
| 7 Uranus | 1897-11-21T12:00:00.000 | 0.239418 | -1.230433 | 1.415555 |
| 7 Uranus | 1900-12-05T12:00:00.000 | 0.206418 | -2.178720 | 0.116555 |
| 299 Venus | 2000-06-11T12:00:00.000 | 0.105222 | 0.288255 | 1.789120 |
| 5 Jupiter | 2032-01-01T12:00:00.000 | 0.141382 | -2.820348 | 0.136038 |

DE442 longitude exceeds 0.1 arcsec for 2,726 Uranus and 335 Neptune samples; Uranus/Neptune prior model differences remain open. DE442 is not certified against a model-matched external source. No threshold or fixture changes. Next investigate and reproduce the six shared solar-proximity discrepancies using explicit correction conventions and source validity; separately resolve or restrict the DE442 model differences. Keep the failed gate visible; do not merge on a failed required check.

This increment does not certify DE442 physical accuracy, event completeness, UTC coverage, local geometry, physical centers or shipping readiness. Keep #52 and #23 open.


## Solar occultation ablation and correction

[IAU 2015 B3 nominal solar radius](https://doi.org/10.3847/0004-6256/152/2/41) is 695,700 km, also present in frozen Horizons Sun headers. The [Horizons manual](https://ssd.jpl.nasa.gov/horizons/manual.html) describes deflection but does not specify the exact rule for these occulted directions. The original Rust-minus-Horizons residuals are outward-radial to within 0.000011 arcsec tangential component (local ecliptic tangent-plane approximation). A physical-model hypothesis was tested without tuning radius, thresholds, or selecting dates: CSPICE CN target and solar center vectors, forward projection of the retarded solar center strictly between observer and target, impact distance to the finite ray at most the nominal radius. A foreground transit is not an occultation. Retain the converged light time, annual aberration and frame rotation; suppress solar deflection only for the geometrically occulted target.

Independent ablation [e579db1, run 49858044898](https://github.com/volcoce/Astra/actions/runs/49858044898), artifact 17025939608, ZIP SHA-256 `0fe1ab0d5dd11c153086e0dcbab4c37973b355decd0a135fc6155571fb4f364f`: exactly six occulted positions in each kernel; all 34,139 DE440s trial directions passed the unchanged 0.1 arcsec longitude and latitude screen. The unmodified Rust gate intentionally remained FAIL during this ablation.

| Target | TT epoch | DE440 impact (km) | Trial signed longitude (arcsec) | Trial signed latitude (arcsec) |
| --- | --- | ---: | ---: | ---: |
| 199 Mercury | 1897-11-08T12:00:00.000 | 455213.106 | 5.07805e-7 | 1.54969e-6 |
| 4 Mars | 1897-11-21T12:00:00.000 | 538463.351 | 6.83997e-7 | 1.02669e-6 |
| 7 Uranus | 1897-11-21T12:00:00.000 | 617234.183 | -1.47973e-6 | -1.47568e-6 |
| 7 Uranus | 1900-12-05T12:00:00.000 | 530933.224 | -6.48902e-7 | -9.74017e-7 |
| 299 Venus | 2000-06-11T12:00:00.000 | 278969.938 | 2.00503e-6 | -9.19436e-7 |
| 5 Jupiter | 2032-01-01T12:00:00.000 | 362962.551 | -4.46721e-7 | 4.18452e-7 |

The trial leaves DE442 model differences explicit: Uranus longitude max 0.373996612 arcsec (2,726 rows exceed 0.1 arcsec), Neptune longitude max 0.105633259 arcsec (335 rows). No exclusions. This establishes the reference convention on the sampled cases, not a general claim about the inaccessible Horizons implementation or a physically observable image inside the solar disk.

Rust research correction returns `solar_occulted` explicitly. Its finite-ray perpendicular distance implementation is checked against the separate CSPICE cross-product classifier on every row; the original convention remains in the diagnostic CSV and the original failures remain in the evidence above. Unit cases include behind, foreground, opposite direction, tangent, off-limb and invalid vectors. Existing CSPICE reference helpers share the corrected convention, without changing historical thresholds or fixtures. The numerical policy change and final full-matrix rerun must pass CI before acceptance; no production activation. No claim of sub-arcsecond physical accuracy for DE442.

## Final corrected matrix and kernel decision — 2026-12-16

Exact-head [run 49860711383](https://github.com/volcoce/Astra/actions/runs/49860711383) at `d94005dd34ebde1fa925ccdb086b8513d9e7614a` passed the unchanged DE440/DE441 external gate and both same-kernel gates. JS and DE442 cross-model screens remain diagnostics. Archive [17029895806](https://github.com/volcoce/Astra/actions/runs/49860711383/artifacts/17029895806), ZIP SHA-256 `f248b9a0a975c1dfcf379a3a3995485caa5d6cb99bc3212d18c558dddd43e326`, summary SHA-256 `2fafbff256f8387b558c58dd3e45e92c1e49631ee5bc30dd6ebff73d7f007f3a`; independent download rechecked CRC, both hashes and gate results. No reference refresh or threshold change.

**Primary experimental candidate: DE440s**, pinned SHA-256 `c1c7feeab882263fc493a9d5a5b2ddd71b54826cdf65d8d17a76126b260a49f2`. Use a single coherent planetary kernel for all supported targets and the Earth/Sun states. DE442s (SHA-256 `54d97562a5b094d298b1b8eafa5a2e17e3e010ce85e1a366d07f003ad159323c`) remains research-only. The TT position envelope remains 1897–2103; this does not extend UTC/EOP or event/house support, approve distribution, establish the resource budget or activate Rust in production. JS remains authoritative. Rollback is retaining the existing JS runtime; no production selection or packaged asset change is introduced.

| Corrected metric | DE440s | DE442s |
| --- | ---: | ---: |
| Positions evaluated | 34,139 | 34,139 |
| External longitude maximum (arcsec) | 0.006673287 | 0.373996612 |
| External latitude maximum (arcsec) | 0.000593469 | 0.0043 (approx.) |
| Unique positions outside 0.1 arcsec screen | 0 | 3,061 |
| Same-kernel gates | PASS | PASS |

The DE442 external column is a cross-model diagnostic, not model-matched acceptance. Direct paired subtraction at all 3,419 epochs per outer planet reproduces the DE442/Horizons residual within 5.704e-6 arcsec for Uranus and 2.518e-6 for Neptune. Median absolute model shifts are 0.306571478 and 0.036122760 arcsec, respectively; 2,726 Uranus and 335 Neptune longitude samples exceed 0.1 arcsec. The [DE440/441 paper](https://doi.org/10.3847/1538-3881/abd414) states both use the same fitted data, so agreement with DE441 is not independent physical truth. [JPL DE442 technical notes](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de442_tech-comments.txt) date integration to 2024-05-13 and describe updated Uranus occultation data and additional Mars/Juno ranging. Newer does not imply inferior or superior physical accuracy solely from DE441 residuals.

## Preregistered observational validation protocol for DE442s — v1

Status: PROTOCOL ONLY, acquisition NOT RUN. Freeze the observation manifest, reductions, kernels, covariances, exclusions, grouping and statistical rule before producing candidate residuals. Record a new corpus separately; do not overwrite the Horizons v1 archive. The objective is a paired out-of-sample comparison of DE440s and DE442s for NAIF system barycenters 7 and 8, not a fit to either kernel. No model-specific offset, retuning, clipping by residual, planetary kernel mixing or post-hoc threshold adjustment.

### Sources and independence audit

| Source | Intended use | Independence condition |
| --- | --- | --- |
| [NASA Uranus stellar occultation campaign](https://science.larc.nasa.gov/URANUS2025/) and [campaign report](https://ntrs.nasa.gov/citations/20250005645) | Observed 2024-11-12 and 2025-04-08 UT events; acquire timing/chords, site data, star solution, center and covariance or a published equivalent | Post-integration measurements; verify actual observations and reduction provenance, not predictions or offsets conditioned on DE442 |
| [New astrometric positions of Neptune and Triton in 2020–2024](https://www.sciencedirect.com/science/article/abs/pii/S0019103525001721) | Direct planetary and satellite astrometry; obtain machine-readable measured epochs and errors | Only observations strictly after 2024-05-13 UTC are automatic chronological holdout candidates; inspect exposure dates and independent reduction, not publication date |
| [Neptune refinement using Gaia FPR and occultations](https://doi.org/10.1051/0004-6361/202554869), [ESA Gaia natural-satellite documentation](https://gea.esac.esa.int/archive/documentation/GDR4/Data_analysis/chap_cu4sso/sec_cu4sso_dataproperties/SS3.html) and [FPR](https://gea.esac.esa.int/archive/documentation/FPR/) | Additional astrometry and satellite-orbit sensitivity; older observations are a diagnostic unless their absence from both fits is demonstrated | Obtain fit input inventories or author confirmation, audit spacecraft ephemeris, star catalogue, satellite orbit and reference priors; publication after integration alone is not independence |
| [Stellar occultation predictions 2023–2050](https://doi.org/10.3847/PSJ/aced50) | Identify campaigns and request measured data | Predictions are never scored as observations |

Maintain row-level independence status: confirmed holdout, reused, unknown, or predicted. Only confirmed holdout observations enter the primary comparison. Pre-2024-05-14 observations require documented non-use in both solutions and relevant reductions. Retain all other rows in a separate diagnostic/exclusion ledger. A post-cutoff measurement still needs provenance review for model-conditioned reductions. Do not equate catalogue re-reduction or an independent software implementation with new independent measurements. Verify access, redistribution rights and actual measurement availability; no source in this table is asserted to be already acquired.

### Measurement contract and reduction

- Freeze raw bytes and SHA-256, source DOI/URL/version, acquisition date, observation ID, target center/satellite, UTC/TAI/TT/TDB and timestamp uncertainty, observatory or spacecraft trajectory and EOP, frame, correction convention, coordinates, units, full covariance or along/across-scan uncertainty, quality flags, reduction inputs, fit-overlap evidence, and grouping (night/event, instrument, apparition). Keep duplicates and rejected records in a reason-coded ledger; freeze eligibility before model residuals.
- Compare each model in the *observed* coordinate space. Use ICRS astrometry or documented apparent frame as appropriate, actual reception time and topocentric/spacecraft observer, independently implemented light time, aberration, deflection, Earth orientation and parallax; no invented UTC offsets or geocentric comparison to topocentric data. Propagate Gaia star position/proper motion/parallax covariance and occultation timing, station, limb/ring/atmosphere and center-fit uncertainty. Do not treat each chord of the same event as an independent orbit constraint.
- Convert physical centers 799/899 or satellite positions to system-barycenter predictions using a documented, pinned, relative satellite-system solution with uncertainties. Hold the relative offsets, observer solution and nuisance corrections fixed between kernels when isolating barycenter shifts; check sensitivity to alternative independently constrained satellite solutions. Do not load an absolute satellite SPK that silently replaces either candidate barycenter. No direct comparison of a photocenter, moon or ring chord to NAIF 7/8. If conversion, covariance or frame is missing, classify as unavailable for the primary test, not zero uncertainty.
- For two-dimensional astrometry use tangent-plane signed residuals (delta RA times cos declination, delta declination); for Gaia use the measured along-scan projection and its covariance, with across-scan only when independently informative. For occultations score a joint center offset/covariance per event or forward-model the timings with documented limb and nuisance parameters. Retain signed residuals, raw prediction, and propagated observational/nuisance covariance for each model and each admitted row. Require finite values and exact common keys; no candidate-dependent selection.
- Report per target, independent group, source, epoch/apparition and measurement type: count/coverage, all exclusions, signed bias, unweighted angular RMS/median/p95/max/worst input, normalized residual and covariance-weighted loss. Do not treat hundreds of correlated exposures as hundreds of independent confirmations. Separate numerical, observation, satellite-orbit, frame/time and dynamical-model uncertainty; report unknown components explicitly.

### Fixed decision rule (before any holdout residuals)

Keep existing 0.1 arcsec matched-model maximum longitude/latitude, 0.0001 arcsec same-kernel angle and 2 microsecond time gates unchanged. Observational comparisons answer a separate question, using measurement covariance rather than interpreting noisy observations as exact coordinates. Do not apply a geocentric longitude maximum to raw topocentric astrometry.

For each body, calculate the group mean of whitened squared residuals divided by measurement dimension (1 or 2), using the same predeclared covariance for both models. Primary score is the equal-weight mean across independent groups; paired difference is DE442 minus DE440. Compute a two-sided 95% paired cluster bootstrap interval (10,000 resamples, NumPy PCG64 seed 442, resample entire independent night/event groups within body; when shared calibration creates dependence, merge those groups before resampling). Report sensitivity by source and leave-one-apparition-out. A minimum of 20 independent groups per body spanning at least two apparitions is a prospective minimum for a comparative decision, not a guarantee of statistical power. Single occultations can be valuable case studies but cannot replace the minimum. Flag uncertainty-dominated or inconsistent source results; do not discard them for improving the score.

Promote DE442 for further candidate review only if the upper 95% bound of the paired difference is strictly below zero for **both** Uranus and Neptune, results are not driven by one apparition or an unmodelled systematic, all existing implementation/regression gates pass, and the remaining eight targets are reviewed against matched-model and independent evidence without introducing unsupported accuracy claims. Inadequate sample, missing covariance, non-independent data or inconclusive/mixed results => INCONCLUSIVE, retain DE440s. If a body is significantly worse, retain DE440s and investigate. Do not tune the rule after evaluation; future changes require a new protocol and untouched validation data. No claim of certified absolute 0.1 arcsec accuracy over 1897–2103 from sparse modern observations: historical/future extrapolation and model uncertainty remain separate. No automatic production switch even after a favorable result.

Deliver a frozen observation archive and manifest, reproducible independent reduction and comparison scripts, all paired residuals, coverage/exclusion/independence report and a dated decision linked to #52. The existing Horizons matrix stays a regression control. #52 and #23 stay open.
