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

The initial result is pending CI. This increment does not certify DE442 physical accuracy, event completeness, UTC coverage, local geometry, physical centers or shipping readiness. Keep #52 and #23 open.
