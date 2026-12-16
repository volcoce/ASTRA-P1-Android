# R1 — ASTRA Core engine contract

**Status:** experimental Rust API, not integrated into the application runtime. R0 retains its scalar ABI version 1 and numerical rules. R1 adds validated types without changing the ABI, stored data or current JavaScript exports. No new Cargo dependency is introduced.

The [astronomical engine validity envelope](rust-astronomical-envelope.md) distinguishes this prototype UTC domain from JPL dynamical coverage, actual UI/search margins and unavailable capabilities; it does not widen R1.

## Domain contracts

| Type | Contract |
| --- | --- |
| Longitude | Finite degrees normalized to [0, 360); radians are never implicit. |
| UtcInstant | Integer Unix milliseconds in UTC, inclusive range 1900-01-01 to 2100-12-31 (prototype bounds). |
| GeoPosition | Latitude [-90, 90], longitude [-180, 180]; north and east are positive. |
| Body | The ten existing exact English body identifiers. |
| Zodiac | Tropical or sidereal; the Lahiri approximation remains approximate. |
| HouseSystem | `placidus`, `equal`, `whole`. |
| BirthTime | A known instant or an explicitly estimated local noon; these are distinct states. |
| NatalRequest | Instant and time quality, location, zodiac, and house system. |
| CoreError | Typed errors with stable, nonlocalized error codes. |

The JavaScript host resolves IANA civil times, ambiguous folds and estimated local noon before converting to UTC. The R1 bounds apply to UTC instants and are stricter than the equivalent civil-year boundaries at extreme time zones. A future adapter must handle timezone offsets and sampling margins explicitly; it must never silently truncate them. Do not apply this contract to transit dates until these boundaries are validated.

Polar coordinates are valid inputs, not a guarantee that Placidus houses are available. An unknown birth time forbids ASC, MC, houses and natal lunar contacts. Estimated noon is **not** an inferred actual birth time. Computation outputs and their provenance must be specified alongside the relevant implementation; see [historical house and aspect work](rust-migration.md) and [ephemeris and event calculation evaluation (#52)](https://github.com/volcoce/Astra/issues/52).

## Existing JavaScript API inventory

- `astro/core.mjs`: `mod`, `signed`, `angularDistance`, `BODY_IDS`, `ASPECTS`, `TARGETS`, `lahiriApprox`, `zodiacLongitude`, `signNames`, `locationLabel`, `formatSign`, `wallFields`, `localToUtc`, `isoDay`, `validateProfile`.
- `astro/runtime.mjs`: `BODIES`, `BODY_FR`, `TRANSIT_ORB_POLICY`, `automaticTransitOrb`, `tropicalLongitude`, `longitude`, `natalChart`, `transitSnapshot`, `moonPhase`, `dailySky`, `sunSignIngress`, `moonSignChanges`, `upcomingMoonPhases`, `transitContactWindow`, `compositeMidpoints`, `secondaryProgressions`, `calculateMonth`. It also re-exports the presentation and domain functions described below.
- `astro/natal.mjs`: `tropicalHouses`, `houseOf`, `natalAspects`, `HOUSE_SYSTEMS`, `selectHouseSystem`.
- `astro/chart-layout.mjs`: `MIN_LABEL_SPACING_DEGREES`, `layoutPlanetLabels`, `groupWheelPlanets`.
- `astro/natal-learning.mjs`: `NATAL_ASPECT_FILTERS`, `describeNatalPillar`, `natalDistribution`, `natalDignities`, `formatSignExact`, `formatOrbExact`, `filterNatalAspects`, `describeNatalPlanet`, `describeNatalHouse`, `describeNatalAspect`.
- `astro/places.mjs`: `GEOCODING_PROVIDER`, `GEOCODING_ENDPOINT`, `normalizePlace`, `searchCities`.
- `astro/interpretations.mjs`: `PLANET_THEMES`, `ASPECT_THEMES`, `DISCLAIMER`, `describeEvent`.
- `astro/aspect-readings.mjs`: `ASPECT_BODIES`, `ASPECT_NAMES`, `PLANET_ROLES`, `ASPECT_MODES`, `describeAspectPair`.

The JavaScript core owns the frozen `BODY_IDS` order and the five major `ASPECTS`. The runtime keeps a separate mutable `BODIES` copy for compatibility. Contact angles use the undirected 0–180° range. Only exact event searches use additional mirrored targets on the 360° circle. [Catalog tests](../tests/engine-catalog.test.mjs) pin body order, labels, glyphs and angles independently.

The browser interface `window.ASTRA_ENGINE` is defined at the end of `astro/runtime.mjs`. Its contract, including `astra-public-v1` persistence and French UI strings, remains unchanged. This inventory does not authorize removal of any JavaScript export.

## Target division of responsibilities

- **Rust core:** validated numerical calculations, houses and aspects, ephemerides, events and numerical precision rules.
- **JavaScript/TypeScript host:** network geocoding, IANA timezone resolution, UI, localized formatting, editorial interpretation and persistent storage.
- **UI presentation:** display geometry without changing the placement of physical planetary markers.

Astrological orbs and editorial conventions are not astronomical constants. The present module ownership and application integration boundary are defined in [ARCHITECTURE.md](../ARCHITECTURE.md).

## Validation and release boundary

R1 requires Rust tests for bounds, nonfinite values, identifiers, unknown birth times and parity with R0. Retain the R0 workflow and its 76,685 numerical comparisons. Historical B6 remains unchanged. R1 was originally a stacked PR targeting R0, to be retargeted to `main` and revalidated after the R0 merge; this is historical workflow context, **not an instruction to reopen a merged branch**. No accuracy or performance certification is implied by these prototype tests.
