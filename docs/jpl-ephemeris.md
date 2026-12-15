# Ephemeris provider evaluation

Status: initial research and validation plan (2026-12-15). Tracks [#52](https://github.com/volcoce/Astra/issues/52). No provider is approved for production. No production runtime, existing ABI, dependency or license changes.

## Existing behavior to preserve

The active engine is Astronomy Engine 2.1.19 (JavaScript, MIT). Rust currently implements pure geometry, houses and aspects. In `astro/runtime.mjs`, the Moon uses `EclipticGeoMoon(date).lon`; other bodies use `Ecliptic(GeoVector(body,date,true)).elon`. Do not substitute heliocentric coordinates or assume that the Moon and other bodies use identical corrections. Preserve all ten bodies, tropical longitude, the separate existing sidereal approximation, retrograde classification, lunar phase angle and quarters, solar/lunar sign changes, transit snapshots, monthly exact contacts, stations, and approximate transit windows. Preserve the JS host's IANA time-zone handling, unknown birth-time semantics, error behavior, date rounding and local date attribution. House calculations still need sidereal time from the provider. No new astrological features in this lot.

The existing UTC type accepts 1900–2100; the calendar samples two days outside month boundaries, natal motion samples ±1 hour and transit-window searches may extend 730 days. Establish the full required computation range, including extreme civil offsets and progressions, before selecting provider bounds. Never clamp a date silently.

## Candidate screen

| Candidate | Documented capabilities and license | Evaluation disposition |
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
- Measure both the candidate's and the legacy engine's resource costs using the same representative calendar workloads. Compile with pinned Rust 1.85.1 for native and wasm32-unknown-unknown; no production WASM activation in this evaluation. Actual Galaxy A15 benchmarks belong to #54.

## Delivery sequence

1. Capture the existing provider behavior and independent reference fixture set; record baseline errors and a justified acceptance budget.
2. Run a small native and WASM compatibility probe with pinned source/provenance; compare candidate, legacy JS and independent results.
3. Choose or reject the provider based on evidence, then implement scoped positions, phases, sidereal time, events and transit windows in reversible lots. Maintain the existing JavaScript production path until #55.
4. Pass locked Rust tests, formatting, Clippy, numeric differential checks and required Android CI; document remaining limitations. Issue #53 follows acceptance of #52.

The provider comparison above is preliminary. No measured provider accuracy, build cost, offline kernel size or WASM compatibility is claimed yet. Final physical validation remains a release/activation gate, not a prerequisite for research.

## Initial independent sample and exploratory calculation — 2026-12-15

The Horizons API requests were attempted but unavailable from the research environment. Do not label these fixtures as raw Horizons output. As a limited substitute, transcribe eight published 00:00 UTC equatorial coordinate pairs and four phase instants from Fred Espenak's tables:
- [2026 Sun geocentric ephemeris](https://www.astropixels.com/ephemeris/sun/sun2026.html).
- [2026 Moon geocentric ephemeris](https://www.astropixels.com/ephemeris/moon/moon2026.html).

Both sources identify JPL DE405. Required acknowledgement: "Geocentric Ephemeris for the Sun, Moon and Planets Courtesy of Fred Espenak, www.Astropixels.com". The tables grant reproduction with attribution and link. The sampled sexagesimal values and dates are preserved in [the position CSV](../tests/fixtures/de405-2026-positions.csv); [the phase CSV](../tests/fixtures/de405-2026-phases.csv) preserves the published minute-level event times. Retrieved 2026-12-15. These are computed reference ephemerides, not telescope observations. December 21 is a prediction, not a recorded observation.

Convert apparent RA (hours times 15) and declination to longitude using atan2(sin(RA) cos(epsilon) + tan(Dec) sin(epsilon), cos(RA)), normalized to degrees. For this preliminary conversion, epsilon = 23.439 - 0.00000036 times days since J2000 (mean obliquity, [USNO solar formula](https://aa.usno.navy.mil/faq/sun_approx)). The reference is approximate because apparent coordinates and mean obliquity are mixed; do not infer sub-arcsecond absolute accuracy. The JS test independently recomputes the conversion from the raw transcribed values and checks the rounded nine-decimal CSV values. Phase events use the [USNO definition](https://aa.usno.navy.mil/faq/moon_phases), Moon minus Sun longitude at 0, 90, 180 and 270 degrees. Published minute rounding and the frame/time model limit the comparison.

### Experimental Rust functions

The dependency-free `ephemeris_probe` module uses the USNO short apparent solar formula and the low-order lunar orbital elements and 12 longitude corrections described by [Paul Schlyter, Computing planetary positions](https://www.stjarnhimlen.se/comp/ppcomp.html) (based on van Flandern and Pulkkinen, 1980). The lunar epoch is 1999-12-31 00:00 UT, 1.5 days before J2000. It uses six Newton iterations for eccentric anomaly and includes the projection of the inclined orbit. The lunar model neglects TT/UT differences, nutation and higher-order terms. Phase angle is oriented longitude difference, not illuminated fraction or an event finder. This is a small transparent research baseline, **not an Astronomy Engine port, not a provider selection, and not a production substitute**. No new WASM exports are added. Existing dates are accepted as typed UtcInstant; finite boundary tests do not establish accuracy across 1900–2100.

Before evaluating the model, coarse screen limits were set at 0.05 degrees solar, 0.1 degrees lunar and 0.15 degrees phase angle; passing is insufficient for replacing the current engine. Preserve the independent legacy sample with a separate 10-arcsecond positional and 60-arcsecond phase-angle regression limit (the latter reflects minute-rounded source events). These fixed-sample limits are not universal accuracy guarantees.

A local Python transcription of the mathematical probe produced preliminary maximum errors of 33.32 arcsec (Sun), 127.36 arcsec (Moon), and 77.43 arcsec (phase angle). This is not a Rust execution result. The current JS browser engine extracted from the signed baseline APK `77801ad` was evaluated directly on the same fixtures, yielding maxima of 1.712 arcsec solar, 3.365 arcsec lunar and 29.221 arcsec phase angle. These preliminary results are clear evidence **against** promoting the low-order lunar probe: it is less accurate than the active engine and misses the one-arcminute screening target on this sample. The correct next step is a higher-accuracy MIT model evaluation/port, not adjusting production tolerances. Rust native test execution and CI must verify the committed probe.

Remaining work: obtain raw Horizons quantity 31 fixtures over the full date range including margins, reconcile true obliquity, time scales and apparent-place conventions; verify legacy baseline and choose final numerical tolerances; evaluate the higher-accuracy candidate and actual native/WASM performance; implement actual event roots, remaining bodies and transit windows. The initial fixture set is not a full independent accuracy certification.

## Higher-accuracy longitude port — supersedes the low-order probe

The earlier approximation was rejected; its formulae and results are retained in commit `23eef109cdb638cb00713c1e61f9a73e0349724e`. The current `ephemeris_probe` instead ports the relevant Astronomy Engine 2.1.19 longitude calculations. Source provenance: runtime bundle in the signed baseline APK `77801ad` (APK SHA-256 `d2de5afad66e4ef5684eb89ed5420607910b44694da71616b3c3e91438f9563c`, runtime.bundle.js SHA-256 `1c8f03d501a4f9fa101fc9cbdb273d3e76d6a5487cab82b603c7036510f9cadd`), MIT license, Don Cross, [upstream](https://github.com/cosinekitty/astronomy). The exact shipped model is the compatibility source; no third-party Rust dependency or license change. License notice is included in the derived Rust source.

The port retains Earth VSOP terms (longitude, latitude, radius), the 104 lunar longitude periodic terms, 11 additional terms, the legacy Delta T approximation, precession, mean obliquity, nutation in longitude and the solar light-time/aberration convention. For lunar longitude only, the mean-ecliptic to true-ecliptic transformation reduces to adding nutation in longitude; the phase calculation uses the non-aberrated Sun, matching the legacy MoonPhase function. No latitude, distance, event finder, planet model or production ABI is implemented here.

A local Python transcription of the higher-accuracy equations was compared with the actual JavaScript functions instrumented from the identified APK on 267 instants (including both contract endpoints and the independent position sample). Maximum absolute circular differences were below 4e-8 arcseconds for each of the three outputs. This verifies the numerical approach, not the compiled Rust implementation. The [12-point compatibility fixture](../tests/fixtures/legacy-ephemeris-positions.csv) is produced from that same JavaScript baseline and covers the contract endpoints, several Delta T regimes, and the 360-degree wrap. The current JS engine independently rechecks it in npm tests, and native Rust tests require all 36 values to agree to 1e-7 degrees. The compatibility fixture is deliberately not called an independent astronomical reference.

The separate DE405 position and phase fixtures are unchanged. Rust must now meet the existing JS fixed-sample limits: 10 arcseconds per position and 60 arcseconds per minute-rounded phase event, not the former coarse 0.05/0.1/0.15 degree screens. The reference itself remains limited by the mean-obliquity conversion; broad direct Horizons validation remains mandatory before activation. Exact compiled Rust results and complete CI are pending at authoring. No runtime switch, event-timing claim or production accuracy certification.

## Repeated-calculation optimization and expanded validation

The high-accuracy port's first compiled CI (`a4c9d6613ae013e84e0b0cac82451054308c47c8`, [Rust run 49565477077](https://github.com/volcoce/Astra/actions/runs/49565477077)) passed fmt, Clippy, 18 existing unit tests, three R3 integration tests, the existing WASM build and parity. It did not expose the exact passing-test residual maxima.

The next revision keeps all ephemeris coefficients, time/frame conventions and sample tolerances unchanged. It precomputes the four lunar amplitude-factor powers once, reuses the initial geometric Earth vector in light-time iteration, and exposes a grouped native result for daily-sky longitude/phase calculations. The grouped path shares the lunar calculation, time conversion, nutation and initial Earth vector without adding a global cache or changing the production ABI. A 1,025-instant test requires exact grouped/scalar equality.

The native release-mode example `analytical_ephemeris_probe` emits 1,025 equally spaced UTC instants over the inclusive contract range; the Node parity test independently reconstructs the timestamps and compares the three outputs against the locked active JavaScript engine (3,075 comparisons, unchanged 1e-7-degree tolerance). It prints median, P95, maximum and RMS residuals in arcseconds. The Rust test stage prints the independent DE405 sample maxima. The benchmark reports medians of five alternating scalar/grouped runs after warmup, with eight repetitions of the same sample set per measurement. It measures grouping on the current optimized implementation, not a before/after speedup for every optimization or a phone/WASM performance claim. No timing-based CI threshold. No new dependency, no runtime activation. A separate direct Horizons request was retried and remains inaccessible; do not claim improved physical accuracy from JS parity alone.

## Time-scale separation — experimental confirmed UTC path

The legacy polynomial is an approximation to Delta T = TT - UT1, not TT - UTC. The existing JS/POSIX path applies it to civil timestamps as if they were UT1. Do not silently change that compatibility path. The earlier Moshier diagnostic (PR #82) suggests the far-future difference is dominated by time-model divergence, but Moshier is not measured future truth.

For ordinary UTC instants in the post-1972 system, TT = UTC + (TAI - UTC) + 32.184 seconds. Sources: [USNO TAI-UTC table](https://maia.usno.navy.mil/ser7/tai-utc.dat), [USNO time-scale relation](https://www.cnmoc.usff.navy.mil/Our-Commands/United-States-Naval-Observatory/Precise-Time-Department/Global-Positioning-System/USNO-GPS-Time-Transfer/Leap-Seconds/), [IERS Bulletin C 72, 2026-07-06](https://datacenter.iers.org/data/16/bulletinc-072.txt). Bulletin C 72 confirms TAI-UTC = 37 s from 2017-01-01 and no leap second at the end of December 2026. Source table checked 2026-12-15. The compiled table in `time_scales` preserves all 28 effective MJD/offset pairs from 1972 onward. The supported confirmed interval is [1972-01-01, 2027-01-01), with explicit None otherwise. No POSIX representation for 23:59:60; leap boundary tests compare the previous representable millisecond and effective midnight. UTC before 1972 has a different adjustment history and is deliberately not yet supported by this alternative. No future leap-second policy is invented.

The new experimental `solar_lunar_position_known_utc` returns the grouped longitude/phase result at the conventional TT instant; its solar light-time iteration uses a continuous TT axis rather than subtracting seconds across UTC leap labels. The original APIs and scalar/JS parity remain unchanged. No production ABI or UI change, no network dependency. The independent DE405 sample now reports legacy and confirmed-UTC maxima separately under the existing positional limit; a lower maximum is not assumed, because the reference's apparent-coordinate conversion itself is approximate. Future work: direct Horizons TT/UTC reference queries, historical USNO/IERS Delta T and DUT1 data, UT1 for sidereal time/houses, provenance and uncertainty for future models, versioned data update policy. For example, NIST's [2026-03-20 weekly UT1-UTC](https://www.nist.gov/pml/time-and-frequency-division/time-services/leap-second-and-ut1-utc-information) is +0.0575 s, so Delta T at that instant is 69.1265 s while TT-UTC is 69.184 s. These quantities must not be interchanged. No improvement in absolute astronomical accuracy is claimed before independent tests.


## Numerical JPL kernel evaluation — 2026-12-15

Owner direction: study an offline Rust numerical ephemeris rather than indefinitely refining the analytical approximation. Keep the validated analytical port and current JS engine as compatibility controls; no production provider selection or activation yet.

### Kernel candidates and provenance

The [NAIF planetary kernel directory](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/) lists both compact files at about 31 MiB. The [official summaries](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/aa_summaries.txt) give DE440s coverage 1849-12-26 through 2150-01-22 ET, comfortably surrounding the existing 1900–2100 contract and typical event-search margins. Confirm actual required margins and coverage at runtime, never clamp. DE442 was released in 2025 and incorporates additional Uranus occultation, Mars orbiter and Juno ranging measurements (see [technical comments](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de442_tech-comments.txt)); compare the compact DE442s candidate before deciding which to distribute. Newer does not automatically mean lower error for every epoch/body.

| File | Publisher MD5 (transfer check only) | Role |
| --- | --- | --- |
| de440s.bsp | 3917ee56769db332790c751e2168843d | Initial compatibility and reference candidate |
| de442s.bsp | cc49327e06088124c0e39d8dde9f0b58 | Updated candidate, compare before selection |

Source: [NAIF checksums](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/aa_checksums.txt). Obtain bytes directly over HTTPS, compare published checksum, record exact size, SHA-256, retrieval date, internal comments, segment inventory, coverage and tool versions. MD5 alone is not a security guarantee. Local DNS lookup/download attempt failed, so no actual kernel bytes, SHA-256, parser benchmark or numerical kernel result was obtained. Do not invent any. NAIF [redistribution rules](https://naif.jpl.nasa.gov/naif/rules.html) permit redistribution of unmodified distributed kernels; retain attribution and inspect all applicable notices before distribution. Keep the original kernel unchanged for the first experiment.

### Reader choices

| Candidate | Preliminary disposition |
| --- | --- |
| [ANISE](https://docs.rs/anise/latest/anise/) | Preferred existing Rust comparison/prototype library; MPL-2.0, SPK state evaluation and frame support. Pin a specific release only after checking Rust 1.85.1, transitive licenses, default features and native/WASM build. Disable networking and optional download/embed features for an offline experiment. Actual compatibility and memory footprint not tested. |
| Minimal bounded Rust DAF/SPK type-2 reader | Candidate if existing library cannot satisfy the build/size constraints. [NAIF SPK specification](https://naif.jpl.nasa.gov/pub/naif/toolkit_docs/C/req/spk.html) defines Chebyshev position records and derivative velocities. Validate file layout, endian tag, summaries, offsets, record counts, finite values, epoch bounds and center-chain cycles before evaluation; reject unsupported frames/types, truncated data and missing bodies. No general SPICE toolkit reimplementation. Cross-check with CSPICE and ANISE before considering adoption. |
| OxiEphemeris | Prior research entry needs qualification: [publisher license announcement](https://cooljapan.tech/bsl/oxiephemeris/) indicates transition to BUSL-1.1 and conversion in 2030; recent package releases may be placeholders. Do not add without verifying exact historical version, original license, available code and distribution rights. |
| CSPICE | Independent implementation oracle and native benchmark; not the default WASM runtime dependency. |

For apparent-place calculations, evaluate IAU SOFA/ERFA-derived routines such as [sofars](https://docs.rs/crate/sofars/0.5.1) or [rfa](https://docs.rs/crate/rfa/0.5.9). Inspect exact version and upstream license notices (SOFA-derived code can have additional conditions); no crate approved here.

### Computation and validation boundary

1. Read geometric Cartesian states in km and km/s, ICRF/J2000, with epoch explicitly in TDB seconds from J2000. Resolve the Earth center (399), not Earth-Moon barycenter (3), and Moon (301) relative to their common center. Construct target minus observer state at matching epochs. Distinguish the Sun (10), Mercury (199), Venus (299), and Mars through Pluto *system barycenters* (4–9). For subarcsecond center accuracy, additional satellite kernels may be required: do not label a barycenter as a physical planet center without explicit convention and quantified difference.
2. Validate geometric positions and velocities against CSPICE with the same kernel and exact epochs, including segment and record boundaries and failure cases. Start with a synthetic type-2 interpolation fixture, then real verified kernel samples. Require numerical agreement based on documented double-precision tolerances, not astronomical observational claims. Include 1900–2100, search margins and randomized epochs.
3. Separately implement TT/TDB and historical/future UTC/UT1 policy, light time, stellar aberration, gravitational deflection as required, IAU 2006/2000A frame transforms and true ecliptic of date. State which corrections are used for each body, phase and event. Do not equate geometric longitude with apparent longitude.
4. Compare apparent longitude and event times to independently obtained Horizons fixtures using matched time scale, target center, corrections, frame and model. Report absolute circular residual distribution, worst input, timing residuals and uncertainty; target below 0.1 arcsecond where evidence and conventions support it. A 0.001 arcsecond goal requires a separately justified error budget. Same-kernel CSPICE agreement validates implementation, not independent physical truth. No promise of zero astronomical error.
5. Measure native and WASM cold load, memory, evaluation and calendar workloads, actual APK/installed size and physical A15 performance. Keep the data as an explicit versioned asset, not a JS bundle or embedded duplicate; evaluate a single packaged unmodified kernel or verified offline import. If missing/corrupt, surface an explicit error or documented user-selected compatibility mode, never silently change providers. No runtime network requirement. Before a distribution decision review third-party notices, exact asset manifest and signed package verification from #80.

Decision: first attempt a bounded DE440s native state probe, compare against CSPICE; evaluate DE442s with identical methodology. Preserve the existing analytically derived fallback in research until accuracy, resource cost, distribution and integration evidence support the change. Issue #52 remains open, no new dependency or binary committed by this study.

### Restricted type-2 implementation and acquisition experiment

Added a dependency-free borrowed-byte DAF/SPK reader in `spk_probe.rs` with IEEE endian handling, segment summaries, bounds and finite-value checks, type-2 Chebyshev position and derivative velocity evaluation, center-chain resolution and synthetic polynomial/failure tests. This is deliberately not a general SPICE reader or an approved production parser. No file data is embedded. The explicit network-enabled research command `bash scripts/probe-jpl-kernels.sh` downloads both original kernels into a temporary directory, verifies the published MD5, prints SHA-256 and exact length, runs 257 epochs × ten targets per kernel and deletes temporary data. On the R3 research branch only, CI runs the same command after the standard offline Rust gates. CSPICE via pinned research-only Python packages checks the same geometric states within 1 m and 1e-8 km/s; this is a numerical reader check, not physical accuracy. The command separately reports geometric longitude differences between the kernels and against the current Sun/Moon convention using a shared legacy time/frame transform (TDB approximated by TT). No apparent-place certification, no other-planet center equivalence, no production dependency or activation. Real kernel downloads and results are pending execution.

### Experimental apparent-place and dynamical time pipeline

Owner requested IAU corrections and TT/TDB for DE442. The previous kernel run passed 5,140 same-kernel geometric comparisons against CSPICE (see #82 evidence comment 7739423143); this does not certify physical accuracy.

An opt-in research feature `jpl-apparent-probe` evaluates [sofars 0.6.1](https://docs.rs/crate/sofars/0.6.1), an MIT-declared pure Rust SOFA-derived library, no normal transitive dependencies according to published metadata. The SOFA terms and acknowledgment also apply; inspect the actual downloaded license before redistribution. Pin exact version/checksum in Cargo.lock; no default feature or Android package change. Use full geocentric Fairhead–Bretagnon TDB−TT via dtdb, confirmed UTC−TAI−TT table where applicable, explicit TT grid otherwise. This is not a historical/future UTC prediction or numerical time ephemeris.

The research path evaluates DE442 target and geocenter barycentric positions at emission/reception, converges Newtonian light time, applies finite-distance solar deflection (SOFA ld, no solar self-deflection, documented limiter), annual aberration using kernel Earth velocity (SOFA ab), IAU 2006/2000A bias-precession-nutation and true obliquity to true ecliptic/equinox of date. Solar deflection uses Sun at reception and target emission as an explicit approximation; no planetary deflection, Shapiro delay, observer topocentric/refraction, occultation handling or additional physical planet centers yet. Targets 4–9 are system barycenters. This is a geocentric research convention, not a claim of exact Horizons equivalence.

The research CI compares 257 explicit TT instants and 65 confirmed UTC instants × ten targets (3,220 positions) with CSPICE converged Newtonian light time and Python ERFA's separately implemented SOFA routines. The 0.0001 arcsec longitude/latitude and 2 microsecond dynamical/light-time tolerances are implementation-comparison targets, not observational error. Both implementations share DE442, IAU models and declared correction choices. Independent Horizons apparent reference, historical/future UT1, sidereal time, full uncertainty and event roots remain open. No result claimed before CI. Do not select or distribute the dependency/kernel until reviewed.

## Validation continuation — 2026-12-15

DE442s remains the preferred **research** candidate. PR #87 revalidated 5,140
geometric states and 3,220 apparent positions at identical reported residual
maxima to #82. No production selection or activation follows from this.
Both kernel byte identities are now pinned by SHA-256 as well as publisher MD5.

The branch-specific research step is superseded by JPL Research Validation
(path-triggered PR workflow and explicit dispatch); the required offline Rust
gate remains unchanged. This workflow is additional research evidence, not a
new branch protection rule. Raw Horizons responses and request metadata are
retained as CI artifacts, not included in the application.

Horizons quantity 31 uses IAU 1976/1980 according to the official manual; it
cannot directly certify the IAU 2006/2000A output. Quantity 45 supplies apparent
inertial ICRF RA/Dec, independently rotated with ERFA to the research frame.
Nine explicit TT samples for each of the ten **same target IDs** (including
outer-planet barycenters) are requested serially. Report both raw 31 and
matched 45 errors; predeclared matched-frame screening target 0.1 arcsec,
not a physical error guarantee. Inspect kernel/model and correction differences
if the screen fails. No network fallback or fabricated fixtures.

The experimental event API refines one explicitly isolated sign-changing TT
bracket, with <= 1 ms bracket width and <= 1e-6 degree residual (degree/day
for stations). The station convention is a centered 120 s finite difference.
Eight synthetic brackets cover four lunar phases (existing published DE405
minute-rounded references, retained as historical diagnostics), an ingress, two oriented
orb boundaries, and a Mercury station. Independent CSPICE/ERFA bisection
uses 0.01 s comparison tolerance (0.1 s for station); sampling the bracket
does not prove uniqueness. This is not exhaustive discovery of contacts,
grazing roots, stations or transit windows, and TT is not civil UTC.
Host resource evidence is diagnostic only: kernel and WASM sizes, native
elapsed time and peak RSS for the 3,220-position probe. Galaxy A15 benchmarks
remain #54; APK distribution and SOFA license review remain open.

### Current independent lunar-phase reference

The initial 90 s historical phase screen failed on the last quarter on
2026-01-10. This was not a same-kernel root solver failure. The current
[USNO 2026 phase table](https://aa.usno.navy.mil/calculated/moon/phases?year=2026)
(retrieved 2026-12-15) gives Jan 3 10:03, Jan 10 15:48, Mar 19 01:23,
Jun 21 21:55 UTC, differing by one or two minutes from the older fixture.
Preserve the older fixture unchanged and report both residuals. The separate
USNO fixture uses the same predeclared 90 s threshold for the current
minute-rounded source, with no change to the original analytical regression
tests or the same-kernel millisecond tolerances. The old screen failure
remains recorded; no claim that the old reference agrees within 90 s.

The WASM file size describes the existing exported ABI build, which may
eliminate unexported JPL functions; it is not the final provider WASM size.
NAIF permits redistribution of its unmodified kernels
([rules](https://naif.jpl.nasa.gov/naif/rules.html)). SOFA-derived software
requires acknowledgment and preservation of applicable terms
([IAU terms](https://www.iausofa.org/terms-and-conditions)); verify the exact
sofars 0.6.1 source/license before redistribution.

### Independent Horizons acquisition and model attribution

Run [49605827453](https://github.com/volcoce/Astra/actions/runs/49605827453)
retrieved all 90 positions. The archived response headers identify DE441
for every target and the Earth center. Raw matched-frame DE442 versus DE441
**failed** the 0.1 arcsec screen: maxima 0.318442 arcsec longitude for Uranus
barycenter and 0.101962 arcsec for Neptune barycenter. This result is retained,
not silently rounded or marked pass. Raw 31 also differs by frame convention.
JPL's [DE440/DE441 paper](https://ssd.jpl.nasa.gov/doc/de440_de441.html)
describes the common fit and different lunar core damping, while
[DE442 technical comments](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de442_tech-comments.txt)
identify the Uranus barycenter update and additional ranging observations.

Freeze the actual quantity 31/45 rows and request metadata in
`tests/fixtures/jpl-horizons-de441.csv` and its provenance JSON (raw
responses in the original Actions artifact). The reproducible offline
comparison retains the original 0.1 arcsec gate on the DE440/DE441
model-family control, reports the unadjusted DE442/DE441 failure and the
DE442–DE440 model shift separately, and reruns the same-kernel numerical
oracle for both kernels. This is a new control to distinguish model
differences from implementation error, **not** a new, looser DE442
absolute-accuracy tolerance. A DE442-specific independent external
reference or quantified model uncertainty remains a separate acceptance item.
The live acquisition command is opt-in via ASTRA_JPL_REFRESH_HORIZONS=1
with an evidence directory; it retains the original cross-model screen.

All eight bracketed roots passed CSPICE/ERFA on the first successful
event run (max 0.000392318 s); current USNO phase residuals were −5.479,
+23.562, +28.727, +24.516 s. Historical residuals remain reported,
including −96.438 and −91.273 s. Native host probe 3,220 positions:
0.17 s elapsed, 34,680 KiB peak RSS, single measurement; DE442s
32,701,440 bytes. Exported baseline ABI WASM size 24,506 bytes is
not the size of a reachable JPL provider. No physical device claim.

Exact [sofars 0.6.1 LICENSE](https://docs.rs/crate/sofars/0.6.1/source/LICENSE)
reviewed: MIT (Astro XAO 2025) plus IAU SOFA terms (2023), not MIT alone.
Any distribution incorporating it must preserve the applicable license
and notices, acknowledge the derived routines and avoid implying SOFA
endorsement. No new license or kernel distributed in this PR.

## Experimental transit-window search

The new opt-in `jpl_transits` API evaluates tropical geocentric longitude
against one fixed synthetic natal longitude, an aspect in [0,180] degrees
and an orb in (0,10] degrees. It enumerates windows clipped to an explicit
TT range of at most 1,460 days, consistent with the legacy ±730-day search
budget. It does not convert civil times, construct natal charts, decide the
unknown-birth-time policy, implement sidereal motion, or activate production.
It checks both orb boundaries and exact contacts; conjunction and opposition
use signed local angular residuals, not an unsigned cusp. Antipodal wraps
are outside the orb and are not roots. Hourly sampling and refined local
extrema (including an endpoint margin sample) recover narrow windows and
repeated direct/retrograde crossings without merging distinct windows.
A centered 120-second longitude difference classifies contact motion; rates
within 1e-6 degree/day are stationary for this experiment.

Crossing numerical limits: 1 ms bracket and 1e-8 degree residual; extrema
refinement targets 10 microseconds, but the location of a shallow extremum
can be much less well conditioned. A tangent candidate is an extremum within
1e-8 degree of a level, not a mathematically certified exact contact; nearby
orb windows are flagged uncertain. Isolated tangencies are not fabricated
as positive-duration windows. This is a bounded numerical search, not a
proof that arbitrarily close extrema or grazing events below the sampling
resolution cannot be missed. Do not equate root tolerance with physical
accuracy.

The independent same-convention CSPICE/ERFA oracle uses a 15-minute grid and
golden-section refinement. Nine cases include Mercury's three crossings,
Moon wrap/conjunction, opposition and square, clipped solar window, exact
and orb tangency near Mercury's station, a near miss, and a sub-hour window.
The tangent target is generated by the independent oracle, not the Rust
implementation. Compare complete window/root cardinality, time and residual,
motion, clipping and uncertainty. Predeclared timing comparison: 20 ms
normally, 2 s for the ill-conditioned sub-hour station window, 30 s
location tolerance for a stationary tangent candidate. No production
activation or additional dependency. CI evidence pending.

Additional topology regression: compare the same three Mercury conjunctions
with a 10-degree orb, requiring one continuous window containing all three
exact contacts in direct/retrograde/direct order. A separate analytical cubic
unit fixture verifies that splitting the search at extrema does not split a
continuous in-orb interval. The 1-degree three-window fixture is unchanged.

## Malformed-kernel robustness

The restricted DAF/SPK reader checks finite directory coverage and rejects
overlap among the file/comment area, summary/name record pairs and segment
word ranges. Summary-record and center-chain cycle detection uses ordered
sets rather than repeated linear membership scans. State combination and
final target-minus-observer subtraction reject overflow to nonfinite
positions or velocities. The validated non-fused arithmetic order is
unchanged for valid finite states.

Deterministic tests cover corrupt headers, directory values, overlapping
arrays, linked-summary loops, unsupported types, center cycles, nonfinite
coefficients and arithmetic overflow. The 4,096-byte synthetic kernel is
tested with every one-bit mutation (32,768 cases) and every strict prefix
(4,096 truncations). Successful evaluations must remain finite; mutations of
unused padding or finite coefficients need not be rejected. This is bounded
regression coverage, not exhaustive fuzzing, authentication, or a proof of
arbitrary-input safety. Production use still requires pinned kernel identity,
resource limits and a reachable provider validation. Existing DE440s/DE442s
geometric, apparent, event and transit reference gates remain unchanged.

## Explicit civil and dynamical time evidence

The optional research API jpl_time distinguishes uniform TT/TDB/UT1 epochs
from ordinary UTC millisecond labels. Before 1960 it refuses UTC rather
than inventing historical civil time. From 1960 to 1971 it applies the
historical UTC(TAI) drift segments from SOFA DAT (1960, based on the 1992
Explanatory Supplement) and the USNO/IERS table (1961–1971). Confirmed
post-1972 offsets reuse the existing table through 2026-12-31 (IERS C72).
Negative historical mini-leaps delete the final 50 ms of 1961-07-31 and
100 ms of 1968-01-31; reject these nonexistent ordinary UTC labels. Positive
mini-leap inserted labels are not representable by ordinary milliseconds.
The ERFA oracle also checks DTF2D label validity and UTC-to-TAI-to-TT
conversion, not only DAT offsets. All 150 deleted millisecond labels are
explicitly tested in Rust.
Starting 2027-01-01, UTC requires a caller-supplied integer TAI-UTC scenario
with provenance and uncertainty; no automatic continuation of 37 seconds.
The ordinary UTC inverse is deliberately restricted to confirmed post-1972
millisecond labels; leap-second instants, pre-1972 inverse ambiguity, future
inverse and submillisecond instants are not supported. The 2 microsecond
matching tolerance reflects f64 rounding, not physical accuracy.

UT1 uses caller-supplied epoch-specific Delta T or DUT1 evidence. No implicit
historical interpolation or future polynomial. TT = TAI + 32.184 s;
Delta T = TT - UT1; DUT1 = UT1 - UTC. Preserve the original evidence kind
and source. Uncertainty magnitudes are added without assuming independence;
unknown uncertainty propagates as unknown. These magnitudes are not guaranteed
confidence intervals. Original UT1 and DUT1 inputs are not counted twice.
Source selection, epoch matching and calendar/timezone interpretation remain
caller responsibilities. Clock accuracy and birth-time uncertainty are not
included in exact ordinary UTC label conversion.

Geocentric TT/TDB conversion reuses the existing SOFA-derived model; inverse
iteration stops at 4 microseconds. The 1950–2050 DE405 comparison interval is
flagged separately from input uncertainty. Model accuracy outside that interval
is unquantified; f64 epoch rounding and physical model error are separate.
No claim of nanosecond epoch accuracy or kernel coverage from conversion alone.

Frozen oracle cases include USNO historical Delta T 1900.0 = -2.70 s
(error 0.07 s), monthly 2000-01-01 = 63.8285 s (error not supplied), and
published forecast 2030.0 = 69.97 s (error 0.768 s), retrieved 2026-12-15.
The forecast is a frozen published sample, not a claim of the latest prediction
or a guaranteed error bound. Future UTC offsets are synthetic scenarios, not
forecasts of leap seconds.
Sources: https://maia.usno.navy.mil/ser7/historic_deltat.data,
https://maia.usno.navy.mil/ser7/deltat.data,
https://maia.usno.navy.mil/ser7/deltat.preds,
https://maia.usno.navy.mil/ser7/tai-utc.dat and
https://maia.usno.navy.mil/products/leap-second.
The independent ERFA oracle compares historical drift transitions, confirmed
UTC labels, explicit uniform scales and scenario uncertainty with an 8 us
numerical tolerance. No automatic EOP dataset ingestion, production activation,
new dependency or ABI export. Real-time geocentric positions can use confirmed
UTC without UT1; Earth rotation/house calculations require separate UT1 evidence.

Source verification (2026-12-15): the three frozen Delta T rows were checked
against the USNO products; the 1961–1971 drift coefficients were checked against
https://hpiers.obspm.fr/eop-pc/index.php?index=TAI-UTC_tab because the direct
USNO tai-utc.dat download was unavailable during review. SOFA DAT provenance:
https://docs.rs/sofars/0.6.1/sofars/ts/fn.dat.html; mini-leap convention:
https://docs.rs/sofars/0.6.1/sofars/ts/fn.dtf2d.html. Bulletin C72:
https://datacenter.iers.org/data/html/bulletinc-072.html. The 1960 segment
must not be attributed to the USNO table alone.

## Offline EOP research provider

The optional jpl_eop module parses a versioned normalized daily snapshot of
IERS/USNO Bulletin A (IAU 2000A), with bounded input size and row count,
strict date ordering, finite values and nonnegative source-error magnitudes.
Retain separate I/P flags for polar motion, UT1-UTC and celestial pole offsets;
LOD is optional and uses the UT1 flag (no distinct LOD flag in this format).
Bulletin B columns are not substituted for A values or their uncertainties.
Units: x/y arcseconds, DUT1 seconds, dX/dY milliarcseconds, LOD milliseconds.
The offline importer accepts an explicitly acquired local finals2000A file,
produces the normalized v1 snapshot and a raw/normalized SHA-256 manifest.
Source identity and approval remain packaging responsibilities, not a runtime
cryptographic authentication claim.

The committed selected fixture (iers-usno-2026-12-15-selected-v1) is a transcription of
13 official rows retrieved on 2026-12-15: MJD 57752–57755 from finals2000A.all,
61388–61394 and 61405–61406 from finals2000A.daily. The full raw-file download
was unavailable during development; this is deliberately not a complete
historical or forecast dataset. Raw selected lines, normalized rows and
provenance are preserved. Obtain the full file separately before release.
Sources: https://maia.usno.navy.mil/ser7/finals2000A.all,
https://maia.usno.navy.mil/ser7/finals2000A.daily and fixed-column specification
https://maia.usno.navy.mil/ser7/readme.finals2000A.

Exact UTC midnights preserve source values. Between adjacent days only,
interpolate UT1-TAI on elapsed SI seconds (including known leap seconds),
then restore TAI-UTC. Other fields use the same time fraction; missing optional
endpoints remain missing. Reject gaps, extrapolation, unsupported UTC offsets
(including the post-C72 horizon) and predictions under observed-only policy.
Predicted endpoints taint the interpolated parameter; observed-only policy
rejects a sample if any available field is predicted. This is intentionally
conservative, including celestial pole prediction when DUT1 is observed.
Published error magnitude uses max of the two endpoints, not a certified
confidence bound. The subdaily interpolation error is unknown; interpolated
UT1/Delta T total uncertainty is therefore None, not zero. Exact daily
samples propagate their published error magnitude. No subdaily tidal
corrections or production house/horizon integration in this increment.

The independent ERFA check validates UTC-to-UT1 against the selected rows,
including the 2016 positive leap, I/P transitions, optional missing LOD,
exact boundaries and deliberate coverage gaps. Unit tests also enforce
unknown future UTC offsets and malformed input rejection. Numerical agreement
is not an independent measurement of Earth rotation or a physical error bound.
The 13-row snapshot is research evidence only; no APK, new dependency or ABI.

### Import reproducibility and format validation

The selected raw lines and importer were independently reconstructed and
matched against their Git blob identities. Two separate local imports
produced identical 1,344-byte normalized CSVs, matching the committed blob,
and identical manifests. The SHA-256 of the 1,959-byte selected raw input is
`a7fe054726fce6fb74858b24787210c6c75cdae3d855f10e645b098c9112c244`;
normalized CSV SHA-256 is
`80a479df29dd8b87387da68656cae0654b05eff816c70429c95ef38dacfbf693`.
The generated manifest is now committed and compared byte-for-byte in CI;
the CI artifact preserves it alongside normalized results. This pins the
selected transcription, not the complete upstream file. Review rechecked
all 13 selected rows against the USNO published .all/.daily products and
the fixed-column specification on 2026-12-15.

The review also found that the first importer silently skipped arbitrary
short lines and rows with optional data but no primary parameters, and
accepted mismatched calendar/MJD fields. The corrected importer verifies
the civil date against MJD, orders all date records (including placeholders),
rejects malformed or partial rows and values outside the provider limits,
and skips only genuinely empty/date-only records. Eleven malformed-input
regressions plus a legitimate date-only gap and two byte-identical imports
are checked offline. The normalized fixture and scientific thresholds are
unchanged. Full upstream snapshot acquisition and validation remain open.

## Experimental Earth orientation and local geometry

The optional `jpl_geometry` module binds TT and UT1 to one versioned EOP
sample, exposes ERA (IAU 2000), GMST (IAU 2006), GAST and true obliquity
(IAU 2006/2000A), and uses SOFA-derived `c2t06a` to rotate GCRS directions
into ITRS with polar motion x/y. It projects onto a geodetic local
north/east/up frame; azimuth is north through east and undefined at zenith
or nadir. Directions are geometric, not observed positions; no atmospheric
refraction, observer displacement, diurnal aberration or parallax.

Nominal ASC/MC and equal cusps use true obliquity and GAST plus east
longitude, not the polar-motion-corrected local meridian. Geographic poles
and degenerate intersections are refused. Observed celestial-pole offsets
dX/dY are retained as source metadata, not applied in this increment.
Full corrected meridian, Placidus and other house systems, independent
physical uncertainty of local angles, complete EOP data, and production
integration remain open. No legacy geometry or ABI change.

The ERA source-error contribution is the UT1 uncertainty times the IAU
rotation rate (arcsec/s); interpolated total UT1 uncertainty remains unknown.
This is not a full angular uncertainty bound. The original EOP sample
preserves provenance, quality and separate errors.

The ERFA oracle recomputes 36 exact/interpolated EOP/site cases (including
the 2016 leap transition and predicted samples), independently projects
vectors and intersects planes. Predeclared numerical gates: 1e-7 degree
for angles and 2e-10 for matrix entries, with exact case cardinality and
uncertainty checks. These are implementation agreement thresholds, not
physical accuracy or certification. Results pending CI.

### Explicit celestial pole offsets

On research head 73b65d2 the nominal geometry oracle passed 36/36 cases
(maximum angular difference 1.05205799628e-9 degree; matrix entry difference
8.74664229933e-12). Both Rust and JPL gates passed. The new explicit
`with_celestial_pole_offsets` operation retains the nominal model separately,
requires both dX and dY, adds the Bulletin A milliarcsecond corrections to
model CIP X/Y in radians, and retains model CIO locator s, following the CIO
method in IERS Conventions (2010), section 5.10
(https://iers-conventions.obspm.fr/content/tn36.pdf). The corrected rotation
is assembled using c2ixys, era00, sp00, pom00 and c2tcio. Missing offsets are
not zero-filled. Corrected horizontal directions are geometric only; nominal
GAST, true obliquity, ASC/MC and equal cusps are deliberately unchanged.
The original sample preserves prediction flags and source errors; no total
physical uncertainty bound is asserted. The oracle checks all 36 corrected
matrices and horizontal directions separately, including nonzero correction,
with the unchanged numerical thresholds. Results pending CI. A fully
corrected local meridian/ecliptic intersection and Placidus remain open.

### Corrected astronomical meridian and ecliptic intersections

Research head 874983d passed JPL: 47 all-feature tests and both 36-case
nominal/corrected oracles; corrected angle difference 2.95557356367e-10 degree,
matrix entry difference 8.74621208791e-12. Its separate Rust gate failed
rustfmt only; 30a416e applies the reported formatting diff. This is not a
claim that the new head has passed.

The corrected local meridian is the plane containing the corrected CIP
(expressed in ITRS via the polar-motion matrix) and the local geodetic
zenith. Its eastward unit normal is CIP cross zenith. The upper meridian
branch is selected by the equatorial direction normal cross CIP (toward
projected zenith), not simply positive altitude. The true-ecliptic basis
remains the IAU 2006/2000A model equinox and obliquity, transformed through
the corrected celestial-to-terrestrial matrix; dX/dY are not used to invent
a new ecliptic or equinox. ASC is the eastern horizon intersection, MC the
upper-meridian ecliptic intersection. Nominal GAST-based angles remain
available unchanged. Missing applied offsets, polar sites and degenerate
intersections are refused. No local vertical-deflection or refraction model,
no corrected Placidus, no claim of total physical angular uncertainty.

The same 36 ERFA cases now also check corrected ASC/MC, meridian normals,
plane residuals and branch selection with the existing angular and matrix
comparison thresholds. The new comparison is pending CI.

### Corrected Placidus semi-arc research

Head b13542d passed JPL (47 all-feature tests and 36/36 corrected
meridian cases; maximum angle difference 1.05251274363e-9 degree,
normal difference 5.55111512313e-16). Rust Core Parity failed only the
format of the corrected_angles signature; this increment applies that
exact formatting fix.

The corrected local frame is shared by ASC/MC and Placidus: the CIP,
geodetic zenith, eastward meridian normal, upper equatorial direction,
and model true-ecliptic axes. For each ecliptic longitude compute
its declination and eastward hour angle from the upper meridian. The
diurnal semi-arc is acos(-tan(latitude)*tan(declination)), with latitude
relative to the corrected CIP. Divide that arc into thirds for houses
11/12, and the nocturnal semi-arc into thirds for houses 2/3. Solve in
the MC–ASC and ASC–IC intervals by bracketed bisection; opposite cusps
follow by 180 degrees. Require ordered cusps, finite bracketed roots
and residual <= 1e-10 radian. Refuse circumpolar/grazing geometry for
any point on the ecliptic, geographic poles, missing applied pole
offsets and failed roots; never silently substitute equal houses.
The known-epoch research API leaves birth-time policy to its caller.

The independent ERFA/NumPy oracle computes 36 corrected Placidus cases
using dense sign-crossing grids and iterative grid refinement, checking
all 12 cusps, opposition, order, and temporal semi-arc residuals.
Predeclared angle agreement <= 1e-7 degree (unchanged); semi-arc
residual <= 1e-6 degree. Both hemispheres and the equator are included;
Rust tests additionally refuse high latitudes and missing corrections.
These are numerical conventions, not total physical accuracy bounds.
No external house-system dependency, no production changes; scientific
and strict Rust CI are pending on the new head.

### Published EOP error sensitivity of corrected angles and cusps

Head c71178c passed JPL: 47 all-feature tests and 36/36 corrected
Placidus cases (432 cusp comparisons), maximum angular difference
1.05262643046e-9 degree and semi-arc residual 5.03575847688e-10 degree.
Rust Core Parity failed only two rustfmt differences; this increment
applies the exact formatting fixes without changing existing equations.

`placidus_eop_spread` recomputes the complete corrected orientation and
Placidus geometry at all 32 corners of the five-dimensional box defined
by published daily error magnitudes for DUT1 (seconds), xp/yp (arcsec),
and dX/dY (mas). TT, the model ecliptic, and the geodetic site remain
fixed. For each ASC, MC and cusp, return the largest circular angular
shift from the central solution. The original source sample is not
mutated or reclassified. A missing error or an interpolated epoch
returns unknown (None), not zero; a failed nominal or corner geometry
is an explicit error. Exact zero errors remain distinguishable from
missing evidence. The 32-corner maximum is a sampled sensitivity,
not a rigorous bound over the continuous box, a covariance estimate,
a confidence interval, or total physical accuracy. Birth-time/site
uncertainty, subdaily interpolation error, model and ephemeris error,
vertical deflection and other physical effects remain separate work.
No independence assumption and no production activation.

The independent ERFA/NumPy oracle reconstructs 18 exact daily/site
cases x 32 corner scenarios and checks all 14 returned angular shifts
against its independent frame and grid-refined cusps (2e-8 degree
absolute difference in spread). The 18 interpolated cases must report
unknown; Rust tests additionally cover exactly zero versus missing
source error. Existing angle, matrix, semi-arc and other scientific
gates are unchanged. Results pending exact-head CI.

### Birth time and geographic input sensitivity

Head dc7dd98 passed JPL: 48 all-feature tests, 18 daily cases x 32 EOP
corners and 18 unknown interpolation cases; maximum spread discrepancy
1.37496206423e-9 degree. Rust Core Parity failed only rustfmt; this
increment applies the exact formatting diff.

The experimental birth_input_spread API requires a known BirthTime and
explicit optional symmetric half-widths for UTC Unix milliseconds and
geodetic latitude/longitude degrees. Missing widths or estimated local
noon return None; explicit zero is distinct. Research limits are one
hour and five degrees per coordinate; no clipping or extrapolation.
Evaluate the 27 center/end-point combinations, resampling the same EOP
provider and prediction policy at each epoch, recomputing TT/UT1 and
corrected Placidus, and taking maximum circular displacement for all
12 cusps and ASC/MC. Longitude wraps at the antimeridian; invalid polar,
circumpolar, unsupported or gap samples are errors. Time intervals are
ordinary Unix UTC milliseconds, not SI-second intervals across a leap
second. The API does not assert a continuous interval bound or probability.
This is sensitivity conditional on nominal EOP, separate from the published
EOP error-corner calculation; no combined physical uncertainty is claimed.

The ERFA/NumPy oracle compares all 14 output shifts in 36 scenarios x 27
sampled grid points, including day-boundary crossing and the 2016 leap
transition, with predeclared spread tolerance 2e-8 degree. Boundary tests
cover unknown birth time, missing and zero widths, invalid widths,
antimeridian wrapping and missing coverage. Existing gates unchanged;
exact-head CI pending. No new dependency or production activation.

### Combined EOP and birth-input sensitivity

Head 08a21b5 passed Rust Core Parity and JPL Research Validation:
49 all-feature tests, 36 x 27 birth-input grid scenarios, maximum
birth spread difference 1.32316579915e-9 degree; previous gates pass.

The combined_input_spread API reuses the birth grid and EOP corner
construction: 27 center/end-point combinations of time and coordinates
by 32 corners of the five published EOP error magnitudes (864 sampled
configurations, plus central reference). Each instant resamples EOP
under the original prediction policy. At interpolated epochs the
provider's maximum endpoint published-error magnitudes are used solely
as sensitivity inputs; the returned interpolated_eop flag identifies
this case. The physical interpolation error remains unknown; this does
not change placidus_eop_spread's refusal to report uncertainty at
interpolated epochs. Missing source magnitudes or unknown birth inputs
return None, not zero. Invalid geometry or coverage remains an error
when encountered; no probability, covariance or independence assumption,
continuous-box bound, or total physical accuracy claim. The combined
result measures maximum circular displacement of ASC/MC and all cusps
from the central nominal solution. Duplicate grid points for zero widths
are counted as evaluations, not distinct physical states.

Independent ERFA/NumPy oracle compares all 14 returned angular shifts in
9 cases x 864 evaluations (7,776 sampled combinations), covering both
hemispheres, the equator, exact daily data, leap transition and predicted
interpolated data; flags checked and existing 2e-8 degree spread gate
retained. The remaining 27 cases explicitly omit this extra comparison.
Tests cover unknown source magnitudes and estimated birth time. No new
dependency or production activation; exact-head CI pending.
