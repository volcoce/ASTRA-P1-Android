# R3 — Ephemeris provider evaluation

Status: initial research and validation plan (2026-12-15). Tracks [#52](https://github.com/volcoce/Astra/issues/52). No provider is approved for production. No runtime, ABI, dependency or license changes.

## Existing behavior to preserve

The active engine is Astronomy Engine 2.1.19 (JavaScript, MIT). Rust currently implements pure geometry, houses and aspects. In `astro/runtime.mjs`, the Moon uses `EclipticGeoMoon(date).lon`; other bodies use `Ecliptic(GeoVector(body,date,true)).elon`. Do not substitute heliocentric coordinates or assume that the Moon and other bodies use identical corrections. Preserve all ten bodies, tropical longitude, the separate existing sidereal approximation, retrograde classification, lunar phase angle and quarters, solar/lunar sign changes, transit snapshots, monthly exact contacts, stations, and approximate transit windows. Preserve the JS host's IANA time-zone handling, unknown birth-time semantics, error behavior, date rounding and local date attribution. House calculations still need sidereal time from the provider. No new astrological features in this lot.

The existing UTC type accepts 1900–2100; the calendar samples two days outside month boundaries, natal motion samples ±1 hour and transit-window searches may extend 730 days. Establish the full required computation range, including extreme civil offsets and progressions, before selecting provider bounds. Never clamp a date silently.

## Candidate screen

| Candidate | Documented capabilities and license | R3 disposition |
| --- | --- | --- |
| [Astronomy Engine upstream](https://github.com/cosinekitty/astronomy) | MIT, compact analytic models, all ten bodies and event searches; upstream states ±1 arcminute design accuracy; no official Rust implementation listed | Preferred reference for an incremental native Rust port; preserve notices and verify exact pinned source revision, coefficients and test provenance. |
| [Independent Rust port of Astronomy Engine](https://github.com/lmxp2001/Astronomy-Engine-Rust-port) | MIT claimed; same model family, no unsafe code claimed, lunar events and geocentric vectors; project reports 84.21% value matches at 1e-7 across its mixed comparison harness | Evaluate only as a candidate/reference, not an accepted dependency. Inspect source and notices, maturity, precise functions, coverage, date bounds and Rust 1.85.1/WASM compilation. Its reported metrics are not ASTRA's accuracy tests. |
| [OxiEphemeris](https://github.com/cool-japan/oxiephemeris) | Apache-2.0 claimed; DE/SPK kernel reader and apparent-place pipeline; analytic fallback explicitly lacks Pluto | Evaluate as a secondary candidate if compact offline kernel coverage and license/data provenance can be established. Do not silently substitute fallback or omit Pluto. |
| [ANISE](https://docs.rs/anise/latest/anise/) | MPL-2.0; Rust SPICE-oriented kernel and time/frame transforms | Consider as a kernel-based alternative or research cross-check, not an automatic drop-in. Requires data, apparent ecliptic transforms and target compatibility evidence. |
| [Swiss Ephemeris](https://www.astro.com/swisseph/sweph_e.htm) | AGPL or paid professional licensing | Do not embed without explicit compatible licensing decision. A wrapper alone does not remove underlying license obligations. |

First experiment: a bounded port/probe of the MIT Astronomy Engine path, beginning with Sun and Moon and adding the remaining bodies incrementally only after independent checks. The research choice is conditional, not a dependency approval. Record build size, WASM compatibility, transitive licenses, coefficient/data provenance, maintenance costs, offline requirements, native/Android performance and measured numerical accuracy before the final choice. Reject any provider that requires a live service in production. Do not add a crate or vendor large tables until the experiment's scope and source provenance are documented.

## Independent accuracy protocol

- Use [JPL Horizons](https://ssd.jpl.nasa.gov/horizons/manual.html) and its [API](https://ssd-api.jpl.nasa.gov/doc/horizons.html) to generate synthetic, offline fixtures. Observer at Earth center (`CENTER='500@399'`), observer ephemerides, airless, quantity 31 for apparent ecliptic-of-date longitude/latitude. Verify frame, light-time, aberration, deflection, target center versus barycenter, units and UTC/UT treatment before comparing. Horizons includes corrections that may differ from the legacy Moon path; quantify and document convention differences rather than treating every discrepancy as a code bug.
- Explicit target IDs: Sun 10, Moon 301, Mercury 199, Venus 299, Mars 499, Jupiter 599, Saturn 699, Uranus 799, Neptune 899, Pluto 999. Verify availability over the chosen epochs; do not silently substitute barycenters.
- Save raw responses, complete request parameters, retrieval date, ephemeris model/time metadata and SHA-256 with generated fixtures. Tests use committed offline data, not a live API. Keep fixtures synthetic, independent from the JS engine. Reference queries use public dates only.
- Sample the boundaries of supported dates, regular dates throughout the range, solstices/equinoxes, wraparound, stations, fast lunar motion and close aspect crossings. Include intervals whose root may be missed by coarse sign-change sampling, including grazing contacts and repeated retrograde crossings.
- Measure shortest circular angular error in degrees/arcseconds per body (median, P95, maximum and worst input); keep independent accuracy separate from JS compatibility. Start by measuring existing JS against the same oracle. The upstream one-arcminute claim is a candidate screening target, not a verified ASTRA tolerance. Predeclare body-specific acceptance tolerances before testing the Rust implementation and justify any convention offsets or outliers. Do not round coordinates before comparison.
- For events, compare independently bracketed root times and residuals, not just displayed date strings. Account for slow slopes near stations, discontinuities, root uniqueness, sampling limitations and legacy minute rounding. Report unresolved roots as explicit uncertainty/errors, not fabricated exact times. Test UTC and civil-day attribution separately.
- Measure both the candidate's and the legacy engine's resource costs using the same representative calendar workloads. Compile with pinned Rust 1.85.1 for native and wasm32-unknown-unknown; no production WASM activation in R3. Actual Galaxy A15 benchmarks belong to R5.

## Delivery sequence

1. Capture the existing provider behavior and independent reference fixture set; record baseline errors and a justified acceptance budget.
2. Run a small native and WASM compatibility probe with pinned source/provenance; compare candidate, legacy JS and independent results.
3. Choose or reject the provider based on evidence, then implement scoped positions, phases, sidereal time, events and transit windows in reversible lots. Maintain the existing JavaScript production path until R6.
4. Pass locked Rust tests, formatting, Clippy, numeric differential checks and required Android CI; document remaining limitations. R4 follows R3 acceptance.

The provider comparison above is preliminary. No measured provider accuracy, build cost, offline kernel size or WASM compatibility is claimed yet. Final physical validation remains a release/activation gate, not a prerequisite for research.
