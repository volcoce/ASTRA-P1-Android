# Astronomical engine validity envelope — #52

Status: research scope decision, 2026-12-16. Audit baseline
[32a053d](https://github.com/volcoce/Astra/commit/32a053d4108303daba0adca62a5b6cc03edb9650),
nine applicable post-merge checks passed. The [engine readiness gates](https://github.com/volcoce/Astra/issues/52)
remain open. This record defines what can be evaluated, what is already
tested, and what must be refused by a future bounded adapter; it does not
implement that adapter or certify an engine for distribution.

## 1. Decision and model identity

Keep Astronomy Engine 2.1.19 (JS, MIT) authoritative for the application.
Keep the derived analytical Rust Sun/Moon/phase probe as a legacy
compatibility control, not a fallback for JPL failures. Select pinned DE442s
as the numerical **research candidate** for geometric/apparent states,
isolated TT roots and bounded tropical transit queries. Use DE440s as an
explicit separate model-family control against the frozen DE441 Horizons
reference. Do not mix the two kernels within one result or use DE440s
silently for the two failed DE442/DE441 targets. No production go decision.

| Layer | Convention / version | Boundary |
| --- | --- | --- |
| SPK | Borrowed-byte DAF/SPK type 2, J2000, Chebyshev position and derivative velocity | km, km/s, TDB seconds relative to J2000 noon; supported frame/type/center chain only |
| Apparent | DE442s, geocentric reception, IAU 2006/2000A via sofars 0.6.1 | TT determines frame, TDB determines state; output true ecliptic/equinox of date, degrees |
| Time | Geocentric Fairhead–Bretagnon dtdb; USNO/IAU historical offsets; IERS C72 | TT, TDB, UT1 and ordinary UTC are distinct; evidence required |
| Earth orientation | Frozen USNO Bulletin A (2026-12-10); IERS C04 20u24 comparison only | Linear default, explicit mixed four-node xp/yp/UT1/LOD and linear dX/dY; no automatic selection |
| Local geometry | IAU 2006/2000A, ERA/GMST/GAST, ITRS polar motion, optional dX/dY | Known epoch and site; daily model or explicit TN36 restoration, not inferred automatically |
| Zodiac | Tropical true ecliptic; legacy polynomial Lahiri approximation | Sidereal compatibility only; no authoritative sidereal ephemeris |
| Events | Same numerical model as positions, TT | No implicit civil-time conversion, complete calendar enumeration or physical timing precision claim |

Pinned inputs, checked by the existing research workflow:
- DE442s SHA-256 `54d97562a5b094d298b1b8eafa5a2e17e3e010ce85e1a366d07f003ad159323c`, 32,701,440 bytes.
- DE440s SHA-256 `c1c7feeab882263fc493a9d5a5b2ddd71b54826cdf65d8d17a76126b260a49f2`.
- USNO raw SHA-256 `74671baa82f08f085e122d98692ffd94e716f3329aef1d7187bb755d9ed77a7d`; normalized and source manifest pins in [ephemeris evaluation](jpl-ephemeris.md).
- C04 0h/12h exact archive and source metadata in `tests/fixtures/jpl-c04/2026-12-16/source.json`.
- Original IERS routines and hashes in `tests/fixtures/jpl-iers-subdaily/reference/`.
- Locked Rust 1.85.1, sofars =0.6.1, research oracle spiceypy 6.0.3,
  pyerfa 2.0.1.5, numpy 2.2.6. No new dependency or asset here.

[NAIF coverage summaries](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/aa_summaries.txt)
for both compact kernels give 1849-12-26 00:00:00 through
2150-01-22 00:00:00 ET/TDB; 14 segments in each tested file.
Coverage is not an accuracy guarantee. Require all target, observer and
Sun state evaluations (including emission times) to be in actual kernel
coverage. Do not approximate the exact SPK boundary by civil UTC dates.
The kernel parser is not an unrestricted SPICE implementation.

## 2. Bodies, centers and independent position evidence

Keep the exact JS body order (see `astro/core.mjs`). Observer Earth 399,
not Earth-Moon barycenter 3; SSB 0 is the intermediate origin.
NAIF's [kernel-selection guide](https://naif.jpl.nasa.gov/naif/kernel_selection.html)
explains why additional satellite SPKs can be needed to obtain physical
planet centers. Do not relabel a system barycenter as a planet center.

| Body ID | Actual target | Requested physical center | DE442s vs DE441 max longitude / latitude (arcsec) |
| --- | --- | --- | --- |
| Sun | 10 | 10 | 0.000020664 / 0.000013736 |
| Moon | 301 | 301 | 0.005920114 / 0.000382562 |
| Mercury | 199 | 199 | 0.000031043 / 0.000014370 |
| Venus | 299 | 299 | 0.000034261 / 0.000019158 |
| Mars | 4 (system barycenter) | 499 | 0.002173823 / 0.000101204 |
| Jupiter | 5 (system barycenter) | 599 | 0.000654775 / 0.003310462 |
| Saturn | 6 (system barycenter) | 699 | 0.000141455 / 0.000033833 |
| Uranus | 7 (system barycenter) | 799 | 0.318441672 / 0.006589404 — fails screen |
| Neptune | 8 (system barycenter) | 899 | 0.101962114 / 0.002462621 — fails screen |
| Pluto | 9 (system barycenter) | 999 | 0.000861868 / 0.000817062 |

Numbers: nine matched-frame TT samples per target from the frozen
Horizons DE441 quantity 45 fixture, [exact-head #102 JPL run](https://github.com/volcoce/Astra/actions/runs/49752348629).
DE440s/DE441 family control global max 0.005960891 arcsec longitude,
0.000364634 arcsec latitude (90 positions); passes original 0.1 arcsec
screen. This is not a DE442 acceptance pass. Same-kernel CSPICE/ERFA
implementation agreement is separate: 257 states per ten targets per
kernel, and 257 TT + 65 confirmed UTC epochs per ten targets per kernel
for apparent coordinates. Existing gates 1 m position, 1e-8 km/s velocity,
1e-4 arcsec apparent coordinates and 2 microseconds dynamical/light-time
agreement. These gates are numerical, not observation errors.

All ten actual targets may be investigated under their explicit semantics.
For a physical-center request, 499/599/699/799/899/999 are unavailable in
the pinned compact kernels; no substitute. Uranus/Neptune barycenter
positions remain available as research results with the failed external
screen disclosed, not as 0.1-arcsec-certified results. No other asteroid,
minor planet, comet, node, apogee, artificial satellite, or arbitrary
target capability is claimed. The raw integer-target function is not a
validated public body catalog. An interface must enforce the supported
IDs and center semantics rather than expose unrestricted target integers.

### Frames and corrections

Geometric states in J2000 use target minus Earth at the same TDB epoch.
Apparent position uses converged Newtonian light time (up to 12 iterations,
1e-8 s convergence), solar finite-distance deflection with the declared
SOFA limiter (not solar self-deflection), annual aberration using Earth
velocity, bias/precession/nutation and true obliquity. Solar deflection
uses Sun at reception and target at emission. No planetary deflection,
Shapiro delay, occultation treatment, topocentric parallax, atmosphere,
refraction or observer elevation. Ecliptic longitude is [0,360), latitude
signed, and light time in seconds. Do not equate this longitude with the
legacy Moon phase convention (legacy phase uses a non-aberrated Sun).
Horizons quantity 31 uses a different ecliptic convention; the matching
comparison rotates apparent ICRF RA/Dec (45) with ERFA. No astrological
meaning or event certainty follows from numerical accuracy.

## 3. Time domain: five distinct boundaries

All date labels below are Gregorian. Intervals described as inclusive
midnights do not include the entire final day unless an interpolant exists.

| Capability | Current implemented domain / evidence |
| --- | --- |
| Application civil-year inputs | 1900-01-01 to 2100-12-31 (birth profile, monthly calendar, transit-day UI); not a global bound on every exported JS function |
| Rust UtcInstant | -2208988800000 to 4133980799999 Unix ms inclusive (1900-01-01 00:00 through 2100-12-31 23:59:59.999 UTC); too narrow for civil offsets and search margins |
| Explicit dynamical position | TT grid 1900-01-01 00:00 through 2100-12-31 23:59:59.999 TT, 257 points, not continuous external accuracy proof; underlying SPK has wider ET coverage; DynamicalEpoch checks finiteness, not a product date contract |
| jpl_time uniform estimates | Finite +/-20,000,000,000 s relative to respective J2000 noon is a software guard, not kernel or accuracy coverage. from_tt/from_tdb take optional explicit Delta T, from_ut1 requires it. Geocentric TDB model comparison flag is +/-1,577,880,000 TT s (1950–2050 convention); outside this flag no reference-interval accuracy claim |
| jpl_time UTC | 1960-01-01 through 2026-12-31 ordinary labels with historical drift 1960–1971; before 1960 UnsupportedUtc; from 2027-01-01 requires explicit integral TAI-UTC Scenario evidence, within UtcInstant bounds; no implied UT1 |
| Apparent known UTC / UTC inverse | 1972-01-01 inclusive to 2027-01-01 exclusive (C72); inverse only ordinary millisecond labels within 2 microseconds, not arbitrary event-root instants |
| Earth orientation, frozen Bulletin A | populated 1973-01-02 to 2027-12-17; 50 date-only rows thereafter. Actual confirmed sample support narrower, see below |
| TN36 model evaluator | TT-model MJD [15020,88069], a finite software guard, not validated accuracy interval; sample-based restoration inherits EOP/time support |

Historical UTC negative mini-leaps delete the last 50 ms of 1961-07-31
and 100 ms of 1968-01-31; reject these labels. Inserted positive leap
labels (23:59:60 etc.) are not represented by ordinary Unix milliseconds.
The 115-case ERFA time study verifies conventions, not a historical Delta T
reconstruction or future leap schedule. For pre-1960 civil birth, a host
cannot rename its POSIX date to UTC and call it authoritative. Explicit TT
or UT1 plus sourced Delta T can be used as separate research inputs;
historical civil-time interpretation and uncertainty remain to be designed.
Future UTC scenario is not available automatically in the daily EOP
provider, which deliberately requires confirmed post-1972 UTC.

### EOP and local orientation support

Frozen Bulletin A archive contains 20,073 populated daily rows MJD
41684–61756; source error and I/P quality are field-specific, not
a global cutoff. For AllowPrediction, exact daily values are available
1973-01-02 through 2026-12-31 at 00:00; linear interior samples require
adjacent confirmed rows (until, not including, final midnight).
Mixed interior samples require four consecutive confirmed nodes
d-1,d,d+1,d+2, hence from 1973-01-03 after midnight until
2026-12-30 00:00 exclusive for this archive; exact daily rows remain
unchanged even at boundaries. ObservedOnly adds per-returned-field
prediction refusal; missing optional fields may remain absent.
A valid row does not establish a valid corrected geometry: dX/dY must
both exist for corrected CIP, and trial epochs/sites must each pass.
No gap bridging, extrapolation or automatic fallback. A 2027 Bulletin A
prediction does not authorize an unconfirmed UTC conversion.
Published error maximum is sensitivity metadata only; missing magnitude
or interpolation uncertainty is unknown, not zero. Mixed negative weights
can amplify source error. C04 is a retrospective reference only, not a
second implicit provider: 0h 1962-01-01–2026-11-15, 12h
1984-01-01–2026-11-15. Shared observations and smoothing limit inference.
#102 found 424,032 residuals; improvement is conditional, no automatic
selection or forecast accuracy claim.

## 4. Actual app search margins and proposed fixture envelope

Audit source: `astro/core.mjs` (validateProfile/localToUtc),
`astro/runtime.mjs` (natalChart, transitSnapshot, dailySky,
sunSignIngress, moonSignChanges, upcomingMoonPhases,
transitContactWindow, compositeMidpoints, secondaryProgressions,
calculateMonth), and `app/src/main/assets/app.js` (civil input bounds,
solarVisiblePeriods, solarVisibleMajorPhases). The host resolves IANA
zones/folds. Its current resolver samples wall times at +/-36 h and
operates at minute resolution; this is a timezone lookup margin, not
an ephemeris margin. Historical non-minute offsets, gaps, ambiguous
folds, date-line transitions and future tzdb changes must be tested
with pinned host timezone data. No claim that all IANA histories are
already verified.

| Operation | Actual query / search margin |
| --- | --- |
| Birth and transit day | local date/time converted to instant; +/-1 h for retrograde and contact trend samples |
| Daily sky and ingresses | noon or two local midnights; local day may differ from 24 h; lunar sign scan 2 h, boundary refinement; minute rounding may cross the civil day |
| Monthly calendar | first UTC midnight minus 2 days, next month midnight plus 2 days; 6 h scan; station speed adds +/-1 h. Earliest 1899-12-29 23:00, latest 2101-01-03 01:00 for the month grid alone |
| Visible calendar | 35/42-day display, including outside-month dates; conservatively 6 days before and up to 14 after, plus next midnight for ingresses, even at civil-year boundaries |
| Moon quarter discovery | [pinned upstream 2.1.19](https://raw.githubusercontent.com/cosinekitty/astronomy/v2.1.19/source/js/astronomy.js): SearchMoonQuarter uses a 10-day forward limit and predicted bracket may start up to 1.5 days earlier; NextMoonQuarter starts 6 days after last root. Monthly loop obtains the next quarter even after the last in-range result (allow 16 days beyond a root). upcomingMoonPhases returns four, but computes a fifth; conservative latest search evaluation +74 days from its start (10 + 4*16). UI ribbon makes up to four batches, advancing one minute past the fourth returned root when needed; conservative +248 days and 3 min from first cursor (3*58 + 74). Also account for the initial two-day lead and early bracket |
| Transit window | legacy scan +/-730 days, body-dependent step 2–48 h, minute-rounded results; Rust accepts explicit span <=1460 TT days with <=1 h grid and +/-60 s contact motion samples |
| Explicit events | caller-isolated TT bracket <=14 days; station derivative +/-60 s; not a global search |
| Secondary progressions | birth + (target-birth)/365.2422; target must not precede birth. If both instants in bounded UI horizon, progressed lies between them; no additional outer margin. Public export only requires a finite target and has no explicit upper year bound |
| Composite | two natal calculations (each with its own +/-1 h); short-arc constructed longitude, not physical sky at a single date |

Worked edge arithmetic (inclusive last millisecond as conservative input,
although the birth form is minute-resolved):
- UTC+14: 1900-01-01 00:00 local -> 1899-12-31 10:00 UTC; minus one hour -> 09:00.
- UTC-12: 2100-12-31 23:59:59.999 local -> 2101-01-01 11:59:59.999 UTC; plus one hour -> 12:59:59.999.
- +/-730 day contact windows: these extreme UTC instants extend to
  1897-12-31 10:00 and 2103-01-01 11:59:59.999 UTC respectively.
- For a conservative *design* offset guard of +/-24 h (not a measured
  historical tzdb maximum), add 730 days and one hour to the outer
  civil-range edges: [1897-12-30 23:00:00.000,
  2103-01-02 00:59:59.999] in POSIX-style calendar arithmetic.
  Formula: Date.UTC(1900,0,1) - 731*86400000 - 3600000;
  Date.UTC(2101,0,1) - 1 + 731*86400000 + 3600000.
  This contains the bounded UI calendar/quarter/search margins above.
  The final adapter must validate the actual offset and all derived
  queries, not assume future tzdb correctness. Public exports accepting
  unrestricted Date values need an explicit request boundary.
- Proposed dynamical **fixture** envelope: full TT years 1897–2103
  inclusive (extra guard around nominal calendar calculations), plus
  dedicated actual kernel entry/exit and emission boundary tests.
  This is a validation target, not a UTC conversion or a change to the
  current UtcInstant contract. Verify every converted TT/TDB and retarded
  epoch separately, with explicit time evidence. Do not assume TT=UTC
  or a fixed Delta T for these examples.

Full required civil support cannot be declared yet: current UtcInstant
and EOP bounds refuse legitimate UI requests. A bounded experimental
interface should return typed unavailability for those requests rather
than clamp, shorten a requested complete search, or silently use JS.

## 5. Capability and exclusions

| Capability | Research status / restriction |
| --- | --- |
| Geometric and apparent positions | Numerically checked for all ten actual IDs; sparse external reference, no full physical error budget, no arbitrary body/center requests |
| Solar/lunar phases and sign ingresses | Isolated longitude/separation TT roots; four phase and other synthetic brackets pass; not complete daily/monthly discovery, MoonPhase convention equivalence unresolved |
| Stations | Isolated TT root, symmetric 120 s finite difference, not legacy +/-1 h sidereal derivative |
| Fixed natal longitude transits | Tropical only, aspect [0,180], orb (0,10], natal longitude [0,360), <=1460-day TT range. Crossing/endpoint/tangent candidates, clipped/uncertain windows. Hourly sampling and extrema refinement do not prove all roots or no sub-grid reversals |
| ASC / MC | Experimental nominal angles use GAST and omit polar motion in local intersection; nominal rejects abs(latitude)>=89.999 deg or degenerate branch. Corrected intersections require CIP offsets, valid site and geometry |
| Horizontal transform | Supplied celestial direction transformed to ITRS and local axes; geometric azimuth/altitude, no target parallax or refraction; azimuth absent at zenith/nadir |
| Placidus | Corrected semi-arc geometry, no fallback on polar/circumpolar/grazing or missing root. Legacy Rust/JS approximate Placidus uses flagged equal fallback at abs(lat)>=66.56 or failure; do not silently reuse as corrected Placidus |
| Equal / whole-sign houses | Existing typed/scalar geometry for supplied valid angles, preserve true ASC/MC; whole-sign partition after sidereal shift. No integrated corrected three-system provider/adapter validated yet |
| Aspects | Existing major-aspect geometry and stable-order differential tests; transit orb and trend policy belongs to integration; not independent astronomical evidence |
| Unknown birth time | host local noon is indicative only, no ASC/MC/houses or natal Moon contacts; suppress exact personalized instants. Low-level numerical APIs do not enforce this policy automatically |
| Sidereal events/houses | Legacy approximate Lahiri compatibility formula only; no integrated independently validated sidereal search |
| Composite/progressions | JS constructs positions; not implemented as full JPL/Rust application APIs, no physical composite sky or progressed houses |
| Calendar/UI/persistence | JS still authoritative; localization, geocoding, IANA conversion, persistence, presentation are host concerns. Full runtime parity, month discovery and civil attribution not implemented |
| Other astronomy | No eclipses, occultations, rise/set, heliacal phenomena, minor bodies, arbitrary frames, physical centers 499–999, full topocentric observer model, planetary deflection or Shapiro delay |

Source uncertainty and birth-site/time widths are separate. EOP corner
spread is 32 samples at a daily epoch; interpolated standalone corner
spread returns None. Birth grid 27 trials, combined 864 per center;
known birth only, time half-width <=3600000 ms, geographic half-widths
0–5 deg with no polar clipping. Restored trials recalculate deterministic
ocean/libration terms at each trial; 7776 scenario comparison is of
reduced maxima, not a proof over continuous input boxes. TN36 restoration
requires explicit caller attestation that the product excludes these
subdaily terms. No ocean LOD term, no added long-period/secular/zonal
terms; restoration does not change original EOP values/errors.
Unknown uncertainties stay unknown; neither C04 residual quantiles nor
kernel numerical precision is a physical confidence interval.

### Refusal semantics for the future interface

Existing lower layers return typed errors:
`CoreError`, `SpkError`, `ApparentError`, `TimeError`, `EopError`,
`EventError`, `TransitError`, `GeometryError` (see corresponding
Rust source). Preserve the reason through the eventual #53 adapter.
Require explicit capability unavailable for unsupported body/center,
model/frame, outside request or kernel coverage (including search and
light-time support), unknown time conversion, missing EOP/pole data,
prediction forbidden, unknown birth, undefined local geometry,
unbracketed/nonconvergent root, or insufficient search completeness.
These are required interface semantics, not names of new implemented
error variants. No implicit provider swap, rounding of invalid input,
zero-error default, silent equal-house substitution or invented event.
Unknown individual uncertainty need not invalidate an otherwise
supported result; attach reason and provenance.

## 6. Evidence, resource and release gates

Latest full research evidence: [#102](https://github.com/volcoce/Astra/pull/102),
[run 49752348629](https://github.com/volcoce/Astra/actions/runs/49752348629),
head b7fcc7bd9238cd4d7d48aaee1634e5a78f0f6da5. 115 time cases,
40,146 full linear EOP outcomes, 80,452 mixed outcomes, 250,528 C04
within-product residuals, 424,032 Bulletin A/C04 residuals, 36 corrected
and 36 restored geometry sites/epochs, 7,776 restored grid evaluations,
10 independent transit cases. Independent CSPICE/ERFA numeric oracle
is separate from external physical/model comparison and JS compatibility.
No absolute uncertainty assigned here. Prior screen failures retained.
References: [#100 decision](https://github.com/volcoce/Astra/pull/100#issuecomment-7753732210),
[#101 numerical results](https://github.com/volcoce/Astra/pull/101#issuecomment-7763739384),
[#102 review](https://github.com/volcoce/Astra/pull/102#issuecomment-7764366441).

Pinned kernel asset ~31.2 MiB (DE442s exact byte length above). Historical
native 3220-position single diagnostic 0.17 s / 34,680 KiB peak RSS,
not a phone or sustained calendar benchmark; #102 max RSS 34,728 KiB
for the timed probe. Existing scalar ABI WASM 24,506 bytes is not the
reachable JPL provider build. Require native/WASM workload with actual
reachable provider functions, asset cold load, memory, full calendar,
signed package and Galaxy A15 measurement before shipping. Prefer a
single verified unmodified offline kernel; no generated assets committed.
NAIF [redistribution rules](https://naif.jpl.nasa.gov/naif/rules.html),
exact [sofars license](https://docs.rs/crate/sofars/0.6.1/source/LICENSE)
(MIT plus applicable IAU SOFA notices/acknowledgment), original IERS
routine notices, and USNO/C04 source terms must be included in the
distribution decision; C04 public redistribution permission not
established by online access. No automatic production dependency approval.

**Decision:** go for bounded, explicitly labeled research and #53 design
preparation; no-go for general-purpose replacement, physical-center
equivalence, DE442 0.1-arcsec certification, or production activation.
Next freeze the independent position reference matrix before verification:
all ten actual IDs, exact model/center/frame/correction/time metadata,
regular and boundary TT dates including 1897–2103 fixture envelope,
wrap, stations, rapid Moon and close geometry. Compare JS and Rust
separately against the same reference with per-body median/P95/max/worst
input; keep the existing matched-model 0.1 arcsec screen and record
the Uranus/Neptune cross-model failures, never loosen them post hoc.
If an independent DE442-specific reference or physical center is
unavailable, restrict the capability and mark the gap. Then validate
complete event discovery/house and civil policy, uncertainty/provenance
and measured delivery cost. Thresholds not established yet must be
predeclared before runs based on reference resolution and intended use.
Keep #52 and #23 open; no production code, ruleset, or backlog closure.
