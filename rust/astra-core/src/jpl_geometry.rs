//! Experimental IAU Earth rotation and local geometric directions.
//!
//! The nominal model is preserved; explicit dX/dY correction is available. No refraction, parallax, diurnal aberration or production ABI.
use crate::contract::{BirthTime, GeoPosition, UtcInstant};
use crate::jpl_eop::{EopError, Policy, Provider, Sample};
use crate::jpl_subdaily::{evaluate_for_sample, EpochSubdaily, SubdailyError};
use sofars::erst::{era00, gmst06, gst06a};
use sofars::pnp::{c2ixys, c2t06a, c2tcio, nut06a, obl06, pnm06a, pom00, sp00, xys06a};

const J2000: f64 = 2_451_545.0;
const DAY: f64 = 86_400.0;
const ERA_ARCSEC_PER_SECOND: f64 = 360.0 * 3600.0 * 1.002_737_811_911_354_6 / DAY;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GeometryError {
    Eop(EopError),
    Subdaily(SubdailyError),
    MissingUt1,
    MissingCelestialPoleOffsets,
    InvalidDirection,
    UndefinedAngles,
    CircumpolarPlacidus,
    NoPlacidusRoot,
    InvalidBirthUncertainty,
}

/// Epoch-bound orientation with read-only derived quantities.
///
/// ```compile_fail
/// use astra_core::jpl_geometry::Orientation;
/// fn corrupt(mut orientation: Orientation<'_>) {
///     orientation.true_obliquity_deg = f64::NAN;
/// }
/// ```
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Orientation<'a> {
    sample: Sample<'a>,
    subdaily: Option<EpochSubdaily<'a>>,
    effective_ut1_seconds: f64,
    matrix: [[f64; 3]; 3],
    corrected_pole_itrs: Option<[f64; 3]>,
    era_deg: f64,
    gmst_deg: f64,
    gast_deg: f64,
    true_obliquity_deg: f64,
    /// UT1 source-error contribution only; not total physical accuracy.
    era_source_error_arcsec: Option<f64>,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Horizontal {
    /// North through east, undefined at zenith and nadir.
    pub azimuth_deg: Option<f64>,
    pub altitude_deg: f64,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct NominalAngles {
    pub local_sidereal_deg: f64,
    pub ascendant_deg: f64,
    pub midheaven_deg: f64,
    pub equal_cusps_deg: [f64; 12],
}

/// Intersections with the nominal true ecliptic in the corrected local frame.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CorrectedAngles {
    pub ascendant_deg: f64,
    pub midheaven_deg: f64,
    /// Unit normal of the astronomical meridian, eastward in ITRS.
    pub meridian_normal_itrs: [f64; 3],
}

/// Corrected Placidus cusps in zodiac order, houses 1 through 12.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CorrectedPlacidus {
    pub angles: CorrectedAngles,
    pub cusps_deg: [f64; 12],
}

/// Largest circular shifts across the 32 published-error corner scenarios.
///
/// Degrees, not a certified uncertainty bound or confidence interval.
/// Excludes time-of-birth, site, ephemeris, model and interpolation errors.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct EopCornerSpread {
    pub ascendant_deg: f64,
    pub midheaven_deg: f64,
    pub cusps_deg: [f64; 12],
}

/// Explicit symmetric input half-widths; missing evidence is not zero.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BirthUncertainty {
    pub time_ms: Option<u32>,
    pub latitude_deg: Option<f64>,
    pub longitude_deg: Option<f64>,
}

/// Maximum sampled circular displacements, in degrees, not a bound.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BirthInputSpread {
    pub ascendant_deg: f64,
    pub midheaven_deg: f64,
    pub cusps_deg: [f64; 12],
}

/// Evaluate the 27 center/end-point combinations of birth input errors.
///
/// Resample the same EOP provider and policy at every trial epoch.
/// No estimate of unknown birth time, no geographic clipping, no
/// probabilistic or continuous-box bound. Time widths use ordinary
/// Unix UTC milliseconds, not a count of leap seconds. The source EOP
/// error sensitivity is separate; this is conditional on nominal EOP.
/// Returns None if birth time or any input half-width is unknown.
/// Research scope: time <= one hour, coordinate widths <= five degrees.
///
/// # Errors
/// Invalid input width, unsupported epoch or geometry, unavailable EOP.
pub fn birth_input_spread(
    provider: &Provider<'_>,
    policy: Policy,
    birth: BirthTime,
    site: GeoPosition,
    uncertainty: BirthUncertainty,
) -> Result<Option<BirthInputSpread>, GeometryError> {
    Ok(
        birth_grid_spread(provider, policy, birth, site, uncertainty, GridMode::Birth)?
            .map(|v| v.spread),
    )
}

/// Combined sampled sensitivity, not a total physical uncertainty bound.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CombinedInputSpread {
    pub spread: BirthInputSpread,
    /// At least one trial uses endpoint error envelopes; the physical
    /// interpolation error is unknown and excluded from this spread.
    pub interpolated_eop: bool,
}

/// Evaluate 27 birth-input grid points times 32 published EOP error corners.
///
/// The EOP source magnitudes are recomputed at each trial instant.
/// For interpolated samples use the existing maximum published endpoint
/// error envelope as a sensitivity input only, not as interpolation error.
/// Returns None for unknown birth inputs or any missing source magnitude.
/// Not a confidence interval, statistical combination or continuous bound.
///
/// # Errors
/// Invalid input width, unavailable EOP or invalid nominal/trial geometry.
pub fn combined_input_spread(
    provider: &Provider<'_>,
    policy: Policy,
    birth: BirthTime,
    site: GeoPosition,
    uncertainty: BirthUncertainty,
) -> Result<Option<CombinedInputSpread>, GeometryError> {
    birth_grid_spread(
        provider,
        policy,
        birth,
        site,
        uncertainty,
        GridMode::Combined,
    )
}

/// Combined birth and EOP sensitivity with explicit subdaily restoration.
///
/// The caller attests the daily source excludes the modeled subdaily terms.
/// Recompute corrections at every trial epoch before applying source-error
/// corners. Missing widths or source magnitudes return None, as for the
/// daily model. Physical subdaily residual and interpolation uncertainties
/// remain unknown; this sampled spread is not a confidence interval.
///
/// # Errors
/// Invalid input width, unavailable EOP or invalid nominal/trial geometry.
pub fn combined_regularized_input_spread(
    provider: &Provider<'_>,
    policy: Policy,
    birth: BirthTime,
    site: GeoPosition,
    uncertainty: BirthUncertainty,
) -> Result<Option<CombinedInputSpread>, GeometryError> {
    birth_grid_spread(
        provider,
        policy,
        birth,
        site,
        uncertainty,
        GridMode::RestoredCombined,
    )
}

#[derive(Clone, Copy)]
enum GridMode {
    Birth,
    Combined,
    RestoredCombined,
}

fn published_eop_errors(sample: Sample<'_>) -> Option<[f64; 5]> {
    let v = sample.values();
    Some([
        v.dut1.source_error?,
        v.x.source_error?,
        v.y.source_error?,
        v.dx?.source_error?,
        v.dy?.source_error?,
    ])
}

fn corner_shifts(errors: [f64; 5], mask: u8) -> [f64; 5] {
    let [dut1, xp, yp, dx, dy] = errors;
    [(1_u8, dut1), (2, xp), (4, yp), (8, dx), (16, dy)].map(|(bit, error)| {
        if mask & bit == 0 {
            -error
        } else {
            error
        }
    })
}

fn update_site_spread(
    rotation: &Orientation<'_>,
    site: GeoPosition,
    (lat, lon): (f64, f64),
    nominal: [f64; 12],
    maxima: &mut [f64; 12],
) -> Result<(), GeometryError> {
    for dlat in [-lat, 0.0, lat] {
        for dlon in [-lon, 0.0, lon] {
            let longitude = (site.longitude() + dlon + 180.0).rem_euclid(360.0) - 180.0;
            let location = GeoPosition::new(site.latitude() + dlat, longitude)
                .map_err(|_| GeometryError::InvalidBirthUncertainty)?;
            let houses = rotation.corrected_placidus(location)?;
            for ((maximum, base), trial) in maxima.iter_mut().zip(nominal).zip(houses.cusps_deg) {
                *maximum = maximum.max(crate::angular_distance(base, trial));
            }
        }
    }
    Ok(())
}

fn birth_grid_spread(
    provider: &Provider<'_>,
    policy: Policy,
    birth: BirthTime,
    site: GeoPosition,
    uncertainty: BirthUncertainty,
    mode: GridMode,
) -> Result<Option<CombinedInputSpread>, GeometryError> {
    let combined = !matches!(mode, GridMode::Birth);
    if !birth.allows_angles_and_houses() {
        return Ok(None);
    }
    let BirthUncertainty {
        time_ms,
        latitude_deg,
        longitude_deg,
    } = uncertainty;
    let (Some(time), Some(lat), Some(lon)) = (time_ms, latitude_deg, longitude_deg) else {
        return Ok(None);
    };
    if time > 3_600_000
        || !(0.0..=5.0).contains(&lat)
        || !(0.0..=5.0).contains(&lon)
        || site.latitude().abs() + lat >= 90.0
    {
        return Err(GeometryError::InvalidBirthUncertainty);
    }
    let at = birth.instant();
    let rotation_at = |instant| {
        provider
            .sample(instant, policy)
            .map_err(GeometryError::Eop)
            .and_then(|sample| match mode {
                GridMode::Birth | GridMode::Combined => Orientation::from_sample(sample),
                GridMode::RestoredCombined => Orientation::from_regularized_sample(sample),
            })
            .and_then(Orientation::with_celestial_pole_offsets)
    };
    let nominal = rotation_at(at)?.corrected_placidus(site)?;
    let mut maxima = [0.0_f64; 12];
    let mut interpolated_eop = false;
    let time = i64::from(time);
    let earlier = time
        .checked_neg()
        .ok_or(GeometryError::InvalidBirthUncertainty)?;
    for dt in [earlier, 0, time] {
        let shifted = at
            .unix_ms()
            .checked_add(dt)
            .ok_or(GeometryError::InvalidBirthUncertainty)?;
        let instant =
            UtcInstant::new(shifted).map_err(|_| GeometryError::InvalidBirthUncertainty)?;
        let rotation = rotation_at(instant)?;
        interpolated_eop |= rotation.sample().is_interpolated();
        let errors = if combined {
            let Some(errors) = published_eop_errors(rotation.sample()) else {
                return Ok(None);
            };
            errors
        } else {
            [0.0; 5]
        };
        let corners = if combined { 32 } else { 1 };
        for mask in 0_u8..corners {
            let mut trial = rotation;
            if combined {
                trial.apply_pole_offsets(corner_shifts(errors, mask))?;
            }
            update_site_spread(&trial, site, (lat, lon), nominal.cusps_deg, &mut maxima)?;
        }
    }
    let [ascendant_deg, _, _, _, _, _, _, _, _, midheaven_deg, _, _] = maxima;
    Ok(Some(CombinedInputSpread {
        spread: BirthInputSpread {
            ascendant_deg,
            midheaven_deg,
            cusps_deg: maxima,
        },
        interpolated_eop,
    }))
}

struct LocalFrame {
    pole: [f64; 3],
    zenith: [f64; 3],
    east: [f64; 3],
    upper: [f64; 3],
    axes: [[f64; 3]; 2],
}

impl LocalFrame {
    fn angles(&self) -> Result<CorrectedAngles, GeometryError> {
        Ok(CorrectedAngles {
            ascendant_deg: intersection(self.zenith, self.east, self.axes)?,
            midheaven_deg: intersection(self.east, self.upper, self.axes)?,
            meridian_normal_itrs: self.east,
        })
    }

    fn direction(&self, longitude: f64) -> [f64; 3] {
        let (sin, cos) = longitude.sin_cos();
        let [[x, y, z], [other_x, other_y, other_z]] = self.axes;
        [
            cos.mul_add(x, sin * other_x),
            cos.mul_add(y, sin * other_y),
            cos.mul_add(z, sin * other_z),
        ]
    }

    // Hour angle eastward from the upper meridian, in radians.
    // The target divides the diurnal or nocturnal semi-arc into thirds.
    fn residual(&self, longitude: f64, fraction: f64, below: bool) -> Result<f64, GeometryError> {
        let v = self.direction(longitude);
        let eastward = dot(v, self.east);
        let meridian = dot(v, self.upper);
        let sin_decl = dot(v, self.pole);
        let cos_decl = eastward.hypot(meridian);
        let tan_lat = dot(self.zenith, self.pole) / dot(self.zenith, self.upper);
        let ratio = -tan_lat * sin_decl / cos_decl;
        if !(-1.0..1.0).contains(&ratio) || ratio <= -1.0 {
            return Err(GeometryError::CircumpolarPlacidus);
        }
        let semi = ratio.acos();
        let target = if below {
            (std::f64::consts::PI - semi).mul_add(fraction, semi)
        } else {
            semi * fraction
        };
        // At the two meridian endpoints, numerical noise must not wrap
        // the intended 0 or pi branch to a different revolution.
        let ra = eastward.atan2(meridian);
        let ra = if ra < -std::f64::consts::FRAC_PI_2 {
            ra + std::f64::consts::TAU
        } else {
            ra
        };
        Ok(ra - target)
    }

    fn cusp(
        &self,
        mc: f64,
        bounds: (f64, f64),
        fraction: f64,
        below: bool,
    ) -> Result<f64, GeometryError> {
        let (mut lo, mut hi) = bounds;
        if self.residual(mc + lo, fraction, below)? >= 0.0
            || self.residual(mc + hi, fraction, below)? <= 0.0
        {
            return Err(GeometryError::NoPlacidusRoot);
        }
        for _ in 0..60 {
            let mid = (lo + hi) / 2.0;
            if self.residual(mc + mid, fraction, below)? < 0.0 {
                lo = mid;
            } else {
                hi = mid;
            }
        }
        let root = mc + (lo + hi) / 2.0;
        let residual = self.residual(root, fraction, below)?;
        if !residual.is_finite() || residual.abs() > 1e-10 {
            return Err(GeometryError::NoPlacidusRoot);
        }
        Ok(degrees(root))
    }

    fn placidus(&self) -> Result<CorrectedPlacidus, GeometryError> {
        // Require rising and setting for the entire model ecliptic. This
        // rejects circumpolar or grazing cases, rather than inventing cusps.
        let [axis_x, axis_y] = self.axes;
        let max_sin_decl = dot(axis_x, self.pole).hypot(dot(axis_y, self.pole));
        let sin_lat = dot(self.zenith, self.pole);
        if !sin_lat.is_finite() || !max_sin_decl.is_finite() {
            return Err(GeometryError::UndefinedAngles);
        }
        if sin_lat.hypot(max_sin_decl) >= 1.0 - 1e-12 {
            return Err(GeometryError::CircumpolarPlacidus);
        }
        let angles = self.angles()?;
        let asc = angles.ascendant_deg;
        let mc = angles.midheaven_deg;
        let span = (asc - mc).rem_euclid(360.0).to_radians();
        let pi = std::f64::consts::PI;
        if span <= 0.0 || span >= pi {
            return Err(GeometryError::NoPlacidusRoot);
        }
        let meridian = mc.to_radians();
        let h11 = self.cusp(meridian, (0.0, span), 1.0 / 3.0, false)?;
        let h12 = self.cusp(meridian, (0.0, span), 2.0 / 3.0, false)?;
        let h2 = self.cusp(meridian, (span, pi), 1.0 / 3.0, true)?;
        let h3 = self.cusp(meridian, (span, pi), 2.0 / 3.0, true)?;
        let opposite = |v: f64| (v + 180.0).rem_euclid(360.0);
        let cusps_deg = [
            asc,
            h2,
            h3,
            opposite(mc),
            opposite(h11),
            opposite(h12),
            opposite(asc),
            opposite(h2),
            opposite(h3),
            mc,
            h11,
            h12,
        ];
        let offsets = cusps_deg.map(|v| (v - asc).rem_euclid(360.0));
        if !offsets
            .windows(2)
            .all(|pair| matches!(pair, [a, b] if a < b))
        {
            return Err(GeometryError::NoPlacidusRoot);
        }
        Ok(CorrectedPlacidus { angles, cusps_deg })
    }
}

fn dot(a: [f64; 3], b: [f64; 3]) -> f64 {
    a.into_iter().zip(b).map(|(x, y)| x * y).sum()
}

fn cross([x, y, z]: [f64; 3], [other_x, other_y, other_z]: [f64; 3]) -> [f64; 3] {
    [
        y.mul_add(other_z, -z * other_y),
        z.mul_add(other_x, -x * other_z),
        x.mul_add(other_y, -y * other_x),
    ]
}

fn intersection(
    normal: [f64; 3],
    positive: [f64; 3],
    [axis_x, axis_y]: [[f64; 3]; 2],
) -> Result<f64, GeometryError> {
    let a = dot(normal, axis_x);
    let b = dot(normal, axis_y);
    if !a.is_finite() || !b.is_finite() || a.hypot(b) <= 1e-12 {
        return Err(GeometryError::UndefinedAngles);
    }
    let mut angle = (-a).atan2(b);
    let (sin, cos) = angle.sin_cos();
    let side = dot(positive, axis_x).mul_add(cos, dot(positive, axis_y) * sin);
    if !side.is_finite() || side.abs() <= 1e-12 {
        return Err(GeometryError::UndefinedAngles);
    }
    if side < 0.0 {
        angle += std::f64::consts::PI;
    }
    Ok(degrees(angle))
}

fn degrees(angle: f64) -> f64 {
    angle.to_degrees().rem_euclid(360.0)
}

impl<'a> Orientation<'a> {
    /// Construct from epoch-bound EOP. TT and UT1 are never conflated.
    ///
    /// # Errors
    /// Invalid time evidence or missing UT1.
    pub fn from_sample(sample: Sample<'a>) -> Result<Self, GeometryError> {
        Self::from_model(sample, None)
    }

    /// Restore subdaily tides and librations to regularized daily EOP.
    ///
    /// The caller attests the source excludes these terms, as in daily
    /// IERS Bulletin A. Never use already restored or instantaneous EOP.
    /// The original sample is retained; construction is not cumulative.
    /// LOD is not used for orientation and ocean LOD is not modeled.
    ///
    /// # Errors
    /// Invalid source time or model domain, or missing UT1.
    pub fn from_regularized_sample(sample: Sample<'a>) -> Result<Self, GeometryError> {
        let correction = evaluate_for_sample(sample).map_err(GeometryError::Subdaily)?;
        Self::from_model(sample, Some(&correction))
    }

    fn from_model(
        sample: Sample<'a>,
        subdaily: Option<&EpochSubdaily<'a>>,
    ) -> Result<Self, GeometryError> {
        let epoch = sample.epoch().map_err(GeometryError::Eop)?;
        let ut1 = epoch.ut1.ok_or(GeometryError::MissingUt1)?;
        let tt_days = epoch.tt.seconds() / DAY;
        let [rotation, polar_x, polar_y] = Self::model_shifts(subdaily);
        let effective_ut1_seconds = ut1.seconds() + rotation;
        let ut_days = effective_ut1_seconds / DAY;
        let values = sample.values();
        let (_, deps) = nut06a(J2000, tt_days);
        let matrix = c2t06a(
            J2000,
            tt_days,
            J2000,
            ut_days,
            ((values.x.value + polar_x) / 3600.0).to_radians(),
            ((values.y.value + polar_y) / 3600.0).to_radians(),
        );
        Ok(Self {
            sample,
            subdaily: subdaily.copied(),
            effective_ut1_seconds,
            matrix,
            corrected_pole_itrs: None,
            era_deg: degrees(era00(J2000, ut_days)),
            gmst_deg: degrees(gmst06(J2000, ut_days, J2000, tt_days)),
            gast_deg: degrees(gst06a(J2000, ut_days, J2000, tt_days)),
            true_obliquity_deg: (obl06(J2000, tt_days) + deps).to_degrees(),
            era_source_error_arcsec: ut1.uncertainty().map(|u| u * ERA_ARCSEC_PER_SECOND),
        })
    }

    fn model_shifts(subdaily: Option<&EpochSubdaily<'_>>) -> [f64; 3] {
        subdaily.map_or([0.0; 3], |model| {
            let d = model.deltas();
            let [ocean_x, ocean_y] = d.ocean_polar_uas;
            let [libration_x, libration_y] = d.libration_polar_uas;
            [
                (d.ocean_ut1_us + d.libration_ut1_us) / 1_000_000.0,
                (ocean_x + libration_x) / 1_000_000.0,
                (ocean_y + libration_y) / 1_000_000.0,
            ]
        })
    }

    /// Explicit epoch-bound deterministic correction, if requested.
    #[must_use]
    pub const fn subdaily(&self) -> Option<EpochSubdaily<'a>> {
        self.subdaily
    }

    /// Effective UT1 seconds from J2000 noon; not a new source estimate.
    #[must_use]
    pub const fn effective_ut1_seconds(&self) -> f64 {
        self.effective_ut1_seconds
    }

    /// Apply both celestial pole offsets to the nominal IAU model.
    /// Bulletin A dX/dY are milliarcseconds; the CIO locator remains the
    /// model value (IERS Conventions 2010, section 5.10, CIO method).
    /// ERA, GMST, GAST and nominal ecliptic angles are unchanged.
    ///
    /// # Errors
    /// Missing either pole offset, invalid time evidence or missing UT1.
    pub fn with_celestial_pole_offsets(mut self) -> Result<Self, GeometryError> {
        self.apply_pole_offsets([0.0; 5])?;
        Ok(self)
    }

    // Private numerical scenario, never returned as epoch-bound evidence.
    fn apply_pole_offsets(&mut self, shifts: [f64; 5]) -> Result<(), GeometryError> {
        let [rotation, polar_x, polar_y, offset_x, offset_y] = shifts;
        let [_, model_x, model_y] = Self::model_shifts(self.subdaily.as_ref());
        let values = self.sample.values();
        let dx = values
            .dx
            .ok_or(GeometryError::MissingCelestialPoleOffsets)?;
        let dy = values
            .dy
            .ok_or(GeometryError::MissingCelestialPoleOffsets)?;
        let epoch = self.sample.epoch().map_err(GeometryError::Eop)?;
        let tt_days = epoch.tt.seconds() / DAY;
        let ut_days = (self.effective_ut1_seconds + rotation) / DAY;
        let (x, y, s) = xys06a(J2000, tt_days);
        let rc2i = c2ixys(
            x + ((dx.value + offset_x) / 3_600_000.0).to_radians(),
            y + ((dy.value + offset_y) / 3_600_000.0).to_radians(),
            s,
        );
        let rpom = pom00(
            ((values.x.value + model_x + polar_x) / 3600.0).to_radians(),
            ((values.y.value + model_y + polar_y) / 3600.0).to_radians(),
            sp00(J2000, tt_days),
        );
        self.matrix = c2tcio(&rc2i, era00(J2000, ut_days), &rpom);
        self.corrected_pole_itrs = Some(rpom.map(|[_, _, z]| z));
        Ok(())
    }

    /// Earth rotation angle using effective UT1, in degrees.
    #[must_use]
    pub const fn era_deg(&self) -> f64 {
        self.era_deg
    }

    /// Greenwich mean sidereal time using effective UT1, in degrees.
    #[must_use]
    pub const fn gmst_deg(&self) -> f64 {
        self.gmst_deg
    }

    /// Greenwich apparent sidereal time using effective UT1, in degrees.
    #[must_use]
    pub const fn gast_deg(&self) -> f64 {
        self.gast_deg
    }

    /// Model true obliquity, in degrees.
    #[must_use]
    pub const fn true_obliquity_deg(&self) -> f64 {
        self.true_obliquity_deg
    }

    /// UT1 source-error contribution only, in arcseconds.
    #[must_use]
    pub const fn era_source_error_arcsec(&self) -> Option<f64> {
        self.era_source_error_arcsec
    }

    /// Whether both measured or predicted celestial pole offsets were used.
    #[must_use]
    pub const fn celestial_pole_offsets_applied(&self) -> bool {
        self.corrected_pole_itrs.is_some()
    }

    /// Retain the original version, epoch, quality and all source errors.
    #[must_use]
    pub const fn sample(&self) -> Sample<'a> {
        self.sample
    }

    /// GCRS to ITRS rotation, including pole offsets only if explicitly applied.
    #[must_use]
    pub const fn celestial_to_terrestrial(&self) -> [[f64; 3]; 3] {
        self.matrix
    }

    /// Rotate a GCRS direction into the local geodetic horizon.
    /// No observer displacement, aberration or refraction.
    ///
    /// # Errors
    /// Zero, nonfinite or unrepresentably large vector.
    pub fn horizontal(
        &self,
        direction: [f64; 3],
        location: GeoPosition,
    ) -> Result<Horizontal, GeometryError> {
        let [x, y, z] = direction;
        let length = x.hypot(y).hypot(z);
        if !length.is_finite() || length <= 0.0 {
            return Err(GeometryError::InvalidDirection);
        }
        let unit = direction.map(|v| v / length);
        let [x, y, z] = self
            .matrix
            .map(|row| row.iter().zip(unit).map(|(a, b)| a * b).sum::<f64>());
        let (sin_lon, cos_lon) = location.longitude().to_radians().sin_cos();
        let (sin_lat, cos_lat) = location.latitude().to_radians().sin_cos();
        let meridian = x.mul_add(cos_lon, y * sin_lon);
        let east = (-x).mul_add(sin_lon, y * cos_lon);
        let north = (-meridian).mul_add(sin_lat, z * cos_lat);
        let up = meridian.mul_add(cos_lat, z * sin_lat);
        let planar = east.hypot(north);
        Ok(Horizontal {
            azimuth_deg: (planar > 1e-12).then(|| degrees(east.atan2(north))),
            altitude_deg: up.atan2(planar).to_degrees(),
        })
    }

    /// Intersect the IAU model true ecliptic with the corrected local
    /// horizon and astronomical meridian (plane through CIP and zenith).
    /// The eastern horizon crossing is ASC; MC is on the half-meridian
    /// toward the projected zenith on the corrected celestial equator.
    /// Geodetic zenith, not a measured plumb-line direction.
    ///
    /// # Errors
    /// Missing applied pole offsets, polar site or degenerate intersection.
    pub fn corrected_angles(
        &self,
        location: GeoPosition,
    ) -> Result<CorrectedAngles, GeometryError> {
        self.corrected_frame(location)?.angles()
    }

    /// Divide diurnal and nocturnal semi-arcs in the corrected local frame.
    /// No fallback to a different house system. Callers must supply a known
    /// epoch and enforce birth-time precision policy separately.
    ///
    /// # Errors
    /// Missing pole corrections, polar or circumpolar geometry, or no root.
    pub fn corrected_placidus(
        &self,
        location: GeoPosition,
    ) -> Result<CorrectedPlacidus, GeometryError> {
        self.corrected_frame(location)?.placidus()
    }

    /// Evaluate all 32 simultaneous +/- published EOP error corners.
    ///
    /// No independence assumption or probabilistic interpretation. Returns
    /// None for interpolated epochs or any missing source error, never zero
    /// for unknown uncertainty. The maximum sampled displacement is not
    /// a bound over the continuous input box or on physical accuracy.
    ///
    /// # Errors
    /// Missing applied offsets, invalid nominal or perturbed geometry.
    pub fn placidus_eop_spread(
        &self,
        location: GeoPosition,
    ) -> Result<Option<EopCornerSpread>, GeometryError> {
        let nominal = self.corrected_placidus(location)?;
        if self.sample.is_interpolated() {
            return Ok(None);
        }
        let Some(errors) = published_eop_errors(self.sample) else {
            return Ok(None);
        };
        let mut maxima = [0.0_f64; 12];
        for mask in 0_u8..32 {
            let shifts = corner_shifts(errors, mask);
            let mut trial = *self;
            trial.apply_pole_offsets(shifts)?;
            let houses = trial.corrected_placidus(location)?;
            for ((maximum, base), perturbed) in maxima
                .iter_mut()
                .zip(nominal.cusps_deg)
                .zip(houses.cusps_deg)
            {
                *maximum = maximum.max(crate::angular_distance(base, perturbed));
            }
        }
        let [ascendant_deg, _, _, _, _, _, _, _, _, midheaven_deg, _, _] = maxima;
        Ok(Some(EopCornerSpread {
            ascendant_deg,
            midheaven_deg,
            cusps_deg: maxima,
        }))
    }

    fn corrected_frame(&self, location: GeoPosition) -> Result<LocalFrame, GeometryError> {
        let pole = self
            .corrected_pole_itrs
            .ok_or(GeometryError::MissingCelestialPoleOffsets)?;
        if location.latitude().abs() >= 89.999 {
            return Err(GeometryError::UndefinedAngles);
        }
        let (sin_lon, cos_lon) = location.longitude().to_radians().sin_cos();
        let (sin_lat, cos_lat) = location.latitude().to_radians().sin_cos();
        let zenith = [cos_lat * cos_lon, cos_lat * sin_lon, sin_lat];
        let normal = cross(pole, zenith);
        let [x, y, z] = normal;
        let length = x.hypot(y).hypot(z);
        if !length.is_finite() || length <= 1e-12 {
            return Err(GeometryError::UndefinedAngles);
        }
        let east = normal.map(|v| v / length);
        let upper = cross(east, pole);
        let epoch = self.sample.epoch().map_err(GeometryError::Eop)?;
        // Transpose the model GCRS-to-true-equator matrix, then
        // rotate the ecliptic basis into ITRS using the corrected matrix.
        let [equinox, eq_y, eq_z] = pnm06a(J2000, epoch.tt.seconds() / DAY);
        let (sin_eps, cos_eps) = self.true_obliquity_deg.to_radians().sin_cos();
        let [x, y, z] = eq_y;
        let [other_x, other_y, other_z] = eq_z;
        let ecliptic_y = [
            cos_eps.mul_add(x, sin_eps * other_x),
            cos_eps.mul_add(y, sin_eps * other_y),
            cos_eps.mul_add(z, sin_eps * other_z),
        ];
        let axes = [equinox, ecliptic_y].map(|v| self.matrix.map(|row| dot(row, v)));
        Ok(LocalFrame {
            pole,
            zenith,
            east,
            upper,
            axes,
        })
    }

    /// Conventional true-ecliptic angles using GAST + east longitude.
    /// Unlike `horizontal()`, this nominal convention omits polar-motion
    /// and celestial-pole corrections to the local meridian. Equal houses only, no Placidus.
    ///
    /// # Errors
    /// Geographic poles or degenerate ecliptic/horizon intersection.
    pub fn nominal_angles(&self, location: GeoPosition) -> Result<NominalAngles, GeometryError> {
        if location.latitude().abs() >= 89.999 {
            return Err(GeometryError::UndefinedAngles);
        }
        let local_sidereal_deg = (self.gast_deg + location.longitude()).rem_euclid(360.0);
        let (sin_t, cos_t) = local_sidereal_deg.to_radians().sin_cos();
        let (sin_phi, cos_phi) = location.latitude().to_radians().sin_cos();
        let (sin_eps, cos_eps) = self.true_obliquity_deg.to_radians().sin_cos();
        let a = cos_phi * cos_t;
        let b = (cos_phi * sin_t).mul_add(cos_eps, sin_phi * sin_eps);
        if !a.is_finite() || !b.is_finite() || a.hypot(b) <= 1e-12 {
            return Err(GeometryError::UndefinedAngles);
        }
        let mut asc = (-a).atan2(b);
        let (sin_asc, cos_asc) = asc.sin_cos();
        let east = (-sin_t).mul_add(cos_asc, cos_t * cos_eps * sin_asc);
        if !east.is_finite() || east.abs() <= 1e-12 {
            return Err(GeometryError::UndefinedAngles);
        }
        if east < 0.0 {
            asc += std::f64::consts::PI;
        }
        let ascendant_deg = degrees(asc);
        Ok(NominalAngles {
            local_sidereal_deg,
            ascendant_deg,
            midheaven_deg: degrees(sin_t.atan2(cos_t * cos_eps)),
            equal_cusps_deg: [0_u8, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
                .map(|i| (f64::from(i).mul_add(30.0, ascendant_deg)).rem_euclid(360.0)),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const DATA: &str = include_str!("../../../tests/fixtures/jpl-eop-selected.csv");

    #[test]
    fn subdaily_restoration_is_explicit_and_idempotent() -> Result<(), String> {
        let provider = Provider::parse(DATA).map_err(|e| format!("{e:?}"))?;
        let at = UtcInstant::new(1_483_228_800_000).map_err(|e| format!("{e:?}"))?;
        let sample = provider
            .sample(at, Policy::ObservedOnly)
            .map_err(|e| format!("{e:?}"))?;
        let nominal = Orientation::from_sample(sample).map_err(|e| format!("{e:?}"))?;
        let restored =
            Orientation::from_regularized_sample(sample).map_err(|e| format!("{e:?}"))?;
        check!(nominal.subdaily().is_none());
        check_eq!(restored.sample(), sample);
        check_eq!(
            restored.era_source_error_arcsec(),
            nominal.era_source_error_arcsec()
        );
        check!(restored.subdaily().is_some());
        check!(restored.celestial_to_terrestrial() != nominal.celestial_to_terrestrial());
        let corrected = restored
            .with_celestial_pole_offsets()
            .map_err(|e| format!("{e:?}"))?;
        let repeated = corrected
            .with_celestial_pole_offsets()
            .map_err(|e| format!("{e:?}"))?;
        check_eq!(corrected, repeated);
        let site = GeoPosition::new(48.0, 2.0).map_err(|e| format!("{e:?}"))?;
        check!(corrected.corrected_placidus(site).is_ok());
        check!(corrected.placidus_eop_spread(site).is_ok());
        Ok(())
    }

    #[test]
    fn nonfinite_orientation_is_refused() -> Result<(), String> {
        let p = Provider::parse(DATA).map_err(|e| format!("{e:?}"))?;
        let at = UtcInstant::new(1_483_228_800_000).map_err(|e| format!("{e:?}"))?;
        let sample = p
            .sample(at, Policy::ObservedOnly)
            .map_err(|e| format!("{e:?}"))?;
        let mut orientation = Orientation::from_sample(sample)
            .and_then(Orientation::with_celestial_pole_offsets)
            .map_err(|e| format!("{e:?}"))?;
        let site = GeoPosition::new(48.0, 2.0).map_err(|e| format!("{e:?}"))?;
        check!(orientation.era_deg().is_finite());
        check!(orientation.gmst_deg().is_finite());
        check!(orientation.gast_deg().is_finite());
        check!(orientation.true_obliquity_deg().is_finite());
        check!(orientation.era_source_error_arcsec().is_some());
        // Deliberate internal corruption, impossible through the public API.
        orientation.true_obliquity_deg = f64::NAN;
        check_eq!(
            orientation.corrected_angles(site),
            Err(GeometryError::UndefinedAngles)
        );
        check_eq!(
            orientation.corrected_placidus(site),
            Err(GeometryError::UndefinedAngles)
        );
        check_eq!(
            orientation.nominal_angles(site),
            Err(GeometryError::UndefinedAngles)
        );
        Ok(())
    }

    #[test]
    fn exact_grazing_geometry_is_refused() -> Result<(), String> {
        let eps = 23.44_f64.to_radians();
        let (sin, cos) = eps.sin_cos();
        for sign in [-1.0, 1.0] {
            let frame = LocalFrame {
                pole: [0.0, 0.0, 1.0],
                zenith: [sin, 0.0, sign * cos],
                east: [0.0, 1.0, 0.0],
                upper: [1.0, 0.0, 0.0],
                axes: [[1.0, 0.0, 0.0], [0.0, cos, sin]],
            };
            check_eq!(frame.placidus(), Err(GeometryError::CircumpolarPlacidus));
        }
        Ok(())
    }

    #[test]
    fn explicit_pole_offset_policy() -> Result<(), String> {
        let at = UtcInstant::new(1_483_228_800_000).map_err(|e| format!("{e:?}"))?;
        let p = Provider::parse(DATA).map_err(|e| format!("{e:?}"))?;
        let sample = p
            .sample(at, Policy::ObservedOnly)
            .map_err(|e| format!("{e:?}"))?;
        let nominal = Orientation::from_sample(sample).map_err(|e| format!("{e:?}"))?;
        let corrected = nominal
            .with_celestial_pole_offsets()
            .map_err(|e| format!("{e:?}"))?;
        check!(!nominal.celestial_pole_offsets_applied());
        check!(corrected.celestial_pole_offsets_applied());
        check_eq!(corrected.sample(), nominal.sample());
        let site = GeoPosition::new(48.0, 2.0).map_err(|e| format!("{e:?}"))?;
        check_eq!(
            nominal.corrected_angles(site),
            Err(GeometryError::MissingCelestialPoleOffsets)
        );
        let angles = corrected
            .corrected_angles(site)
            .map_err(|e| format!("{e:?}"))?;
        let reference = nominal.nominal_angles(site).map_err(|e| format!("{e:?}"))?;
        check!(crate::angular_distance(angles.ascendant_deg, reference.ascendant_deg) < 0.01);
        check!(crate::angular_distance(angles.midheaven_deg, reference.midheaven_deg) < 0.01);
        let polar = GeoPosition::new(90.0, 0.0).map_err(|e| format!("{e:?}"))?;
        check!(corrected.corrected_angles(polar).is_err());
        let houses = corrected
            .corrected_placidus(site)
            .map_err(|e| format!("{e:?}"))?;
        check_eq!(houses.angles, angles);
        for (first, opposite) in houses.cusps_deg.iter().zip(houses.cusps_deg.iter().skip(6)) {
            check!((crate::angular_distance(*first, *opposite) - 180.0).abs() < 1e-10);
        }
        for latitude in [-70.0, 70.0] {
            let high = GeoPosition::new(latitude, 0.0).map_err(|e| format!("{e:?}"))?;
            check_eq!(
                corrected.corrected_placidus(high),
                Err(GeometryError::CircumpolarPlacidus)
            );
        }
        check_eq!(
            nominal.corrected_placidus(site),
            Err(GeometryError::MissingCelestialPoleOffsets)
        );
        let delta = nominal
            .celestial_to_terrestrial()
            .into_iter()
            .flatten()
            .zip(corrected.celestial_to_terrestrial().into_iter().flatten())
            .map(|(a, b)| (a - b).abs())
            .fold(0.0, f64::max);
        check!(delta > 1e-10 && delta < 1e-8);
        let missing = "astra-eop-v1,synthetic\n57754,I,I,,0.08,0.001,0.26,0.001,0.59,0.001,,,,,,\n";
        let p = Provider::parse(missing).map_err(|e| format!("{e:?}"))?;
        let sample = p
            .sample(at, Policy::ObservedOnly)
            .map_err(|e| format!("{e:?}"))?;
        let nominal = Orientation::from_sample(sample).map_err(|e| format!("{e:?}"))?;
        check_eq!(
            nominal.with_celestial_pole_offsets(),
            Err(GeometryError::MissingCelestialPoleOffsets)
        );
        Ok(())
    }

    #[test]
    fn birth_spread_preserves_unknown_and_coverage() -> Result<(), String> {
        let p = Provider::parse(DATA).map_err(|e| format!("{e:?}"))?;
        let at = UtcInstant::new(1_483_228_800_000).map_err(|e| format!("{e:?}"))?;
        let site = GeoPosition::new(48.0, 179.99).map_err(|e| format!("{e:?}"))?;
        let mut widths = BirthUncertainty {
            time_ms: Some(0),
            latitude_deg: Some(0.0),
            longitude_deg: Some(0.0),
        };
        let calculate = |birth, uncertainty| {
            birth_input_spread(&p, Policy::ObservedOnly, birth, site, uncertainty)
        };
        let known = BirthTime::Known(at);
        let zero = calculate(known, widths).map_err(|e| format!("{e:?}"))?;
        check!(zero.is_some_and(|s| s.cusps_deg.into_iter().all(|v| v < 1e-12)));
        check_eq!(
            calculate(BirthTime::EstimatedLocalNoon(at), widths),
            Ok(None)
        );
        widths.time_ms = None;
        check_eq!(calculate(known, widths), Ok(None));
        widths.time_ms = Some(60_000);
        widths.latitude_deg = Some(0.01);
        widths.longitude_deg = Some(0.02);
        let spread = calculate(known, widths).map_err(|e| format!("{e:?}"))?;
        check!(spread.is_some_and(|s| s.ascendant_deg > 0.0 && s.midheaven_deg > 0.0));
        let first = UtcInstant::new(1_483_056_000_000).map_err(|e| format!("{e:?}"))?;
        check_eq!(
            calculate(BirthTime::Known(first), widths),
            Err(GeometryError::Eop(EopError::Coverage))
        );
        widths.latitude_deg = Some(f64::NAN);
        check_eq!(
            calculate(known, widths),
            Err(GeometryError::InvalidBirthUncertainty)
        );
        Ok(())
    }

    #[test]
    fn combined_missing_source_error() -> Result<(), String> {
        let data = "astra-eop-v1,synthetic\n57754,I,I,I,0.08,,0.26,0,0.59,0,0.012,0,-0.168,0,,\n";
        let provider = Provider::parse(data).map_err(|e| format!("{e:?}"))?;
        let at = UtcInstant::new(1_483_228_800_000).map_err(|e| format!("{e:?}"))?;
        let site = GeoPosition::new(48.0, 2.0).map_err(|e| format!("{e:?}"))?;
        let widths = BirthUncertainty {
            time_ms: Some(0),
            latitude_deg: Some(0.0),
            longitude_deg: Some(0.0),
        };
        for birth in [BirthTime::Known(at), BirthTime::EstimatedLocalNoon(at)] {
            check_eq!(
                combined_input_spread(&provider, Policy::ObservedOnly, birth, site, widths),
                Ok(None)
            );
            check_eq!(
                combined_regularized_input_spread(
                    &provider,
                    Policy::ObservedOnly,
                    birth,
                    site,
                    widths
                ),
                Ok(None)
            );
        }
        Ok(())
    }

    #[test]
    fn restored_combined_matches_fixed_epoch_corners() -> Result<(), String> {
        let p = Provider::parse(DATA).map_err(|e| format!("{e:?}"))?;
        let at = UtcInstant::new(1_483_228_800_000).map_err(|e| format!("{e:?}"))?;
        let site = GeoPosition::new(48.0, 2.0).map_err(|e| format!("{e:?}"))?;
        let widths = BirthUncertainty {
            time_ms: Some(0),
            latitude_deg: Some(0.0),
            longitude_deg: Some(0.0),
        };
        let sample = p
            .sample(at, Policy::ObservedOnly)
            .map_err(|e| format!("{e:?}"))?;
        let orientation = Orientation::from_regularized_sample(sample)
            .and_then(Orientation::with_celestial_pole_offsets)
            .map_err(|e| format!("{e:?}"))?;
        let fixed = orientation
            .placidus_eop_spread(site)
            .map_err(|e| format!("{e:?}"))?
            .ok_or("missing daily errors")?;
        let grid = combined_regularized_input_spread(
            &p,
            Policy::ObservedOnly,
            BirthTime::Known(at),
            site,
            widths,
        )
        .map_err(|e| format!("{e:?}"))?
        .ok_or("missing combined spread")?;
        check!(!grid.interpolated_eop);
        for (a, b) in grid.spread.cusps_deg.into_iter().zip(fixed.cusps_deg) {
            check!((a - b).abs() <= 1e-12);
        }
        let unknown = BirthUncertainty {
            time_ms: None,
            ..widths
        };
        check_eq!(
            combined_regularized_input_spread(
                &p,
                Policy::ObservedOnly,
                BirthTime::Known(at),
                site,
                unknown
            ),
            Ok(None)
        );
        Ok(())
    }

    #[test]
    fn published_error_zero_and_missing() -> Result<(), String> {
        let zero = "astra-eop-v1,synthetic\n57754,I,I,I,0.08,0,0.26,0,0.59,0,0.012,0,-0.168,0,,\n";
        let missing = zero.replace("0.08,0,", "0.08,,");
        let at = UtcInstant::new(1_483_228_800_000).map_err(|e| format!("{e:?}"))?;
        let site = GeoPosition::new(48.0, 2.0).map_err(|e| format!("{e:?}"))?;
        for (data, known) in [(zero, true), (missing.as_str(), false)] {
            let p = Provider::parse(data).map_err(|e| format!("{e:?}"))?;
            let sample = p
                .sample(at, Policy::ObservedOnly)
                .map_err(|e| format!("{e:?}"))?;
            let rotation = Orientation::from_sample(sample)
                .and_then(Orientation::with_celestial_pole_offsets)
                .map_err(|e| format!("{e:?}"))?;
            let spread = rotation
                .placidus_eop_spread(site)
                .map_err(|e| format!("{e:?}"))?;
            check_eq!(spread.is_some(), known);
            if let Some(spread) = spread {
                check!(spread.cusps_deg.into_iter().all(|v| v < 1e-12));
            }
        }
        Ok(())
    }

    #[test]
    fn exact_and_interpolated_evidence() -> Result<(), String> {
        let p = Provider::parse(DATA).map_err(|e| format!("{e:?}"))?;
        let location = GeoPosition::new(45.0, 0.0).map_err(|e| format!("{e:?}"))?;
        for ms in [1_483_228_800_000_i64, 1_483_272_000_000] {
            let at = UtcInstant::new(ms).map_err(|e| format!("{e:?}"))?;
            let s = p
                .sample(at, Policy::ObservedOnly)
                .map_err(|e| format!("{e:?}"))?;
            let rotation = Orientation::from_sample(s).map_err(|e| format!("{e:?}"))?;
            check_eq!(rotation.sample(), s);
            check_eq!(
                rotation.era_source_error_arcsec.is_none(),
                s.is_interpolated()
            );
            let corrected = rotation
                .with_celestial_pole_offsets()
                .map_err(|e| format!("{e:?}"))?;
            let spread = corrected
                .placidus_eop_spread(location)
                .map_err(|e| format!("{e:?}"))?;
            check_eq!(spread.is_none(), s.is_interpolated());
            if let Some(spread) = spread {
                check!(spread.ascendant_deg > 0.0);
                check!(spread.midheaven_deg > 0.0);
            }
            check!(rotation.horizontal([0.0; 3], location).is_err());
            check!(rotation.horizontal([f64::NAN, 1.0, 0.0], location).is_err());
            let angles = rotation
                .nominal_angles(location)
                .map_err(|e| format!("{e:?}"))?;
            check!((0.0..360.0).contains(&angles.ascendant_deg));
            let polar = GeoPosition::new(90.0, 0.0).map_err(|e| format!("{e:?}"))?;
            check!(rotation.nominal_angles(polar).is_err());
        }
        Ok(())
    }
}
