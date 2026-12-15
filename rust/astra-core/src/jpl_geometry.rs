//! Experimental IAU Earth rotation and local geometric directions.
//!
//! The nominal model is preserved; explicit dX/dY correction is available. No refraction, parallax, diurnal aberration or production ABI.
use crate::contract::GeoPosition;
use crate::jpl_eop::{EopError, Sample};
use sofars::erst::{era00, gmst06, gst06a};
use sofars::pnp::{c2ixys, c2t06a, c2tcio, nut06a, obl06, pom00, sp00, xys06a};

const J2000: f64 = 2_451_545.0;
const DAY: f64 = 86_400.0;
const ERA_ARCSEC_PER_SECOND: f64 = 360.0 * 3600.0 * 1.002_737_811_911_354_6 / DAY;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GeometryError {
    Eop(EopError),
    MissingUt1,
    MissingCelestialPoleOffsets,
    InvalidDirection,
    UndefinedAngles,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Orientation<'a> {
    sample: Sample<'a>,
    matrix: [[f64; 3]; 3],
    celestial_pole_offsets_applied: bool,
    pub era_deg: f64,
    pub gmst_deg: f64,
    pub gast_deg: f64,
    pub true_obliquity_deg: f64,
    /// UT1 source-error contribution only; not total physical accuracy.
    pub era_source_error_arcsec: Option<f64>,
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

fn degrees(angle: f64) -> f64 {
    angle.to_degrees().rem_euclid(360.0)
}

impl<'a> Orientation<'a> {
    /// Construct from epoch-bound EOP. TT and UT1 are never conflated.
    ///
    /// # Errors
    /// Invalid time evidence or missing UT1.
    pub fn from_sample(sample: Sample<'a>) -> Result<Self, GeometryError> {
        let epoch = sample.epoch().map_err(GeometryError::Eop)?;
        let ut1 = epoch.ut1.ok_or(GeometryError::MissingUt1)?;
        let tt_days = epoch.tt.seconds() / DAY;
        let ut_days = ut1.seconds() / DAY;
        let values = sample.values();
        let (_, deps) = nut06a(J2000, tt_days);
        let matrix = c2t06a(
            J2000,
            tt_days,
            J2000,
            ut_days,
            (values.x.value / 3600.0).to_radians(),
            (values.y.value / 3600.0).to_radians(),
        );
        Ok(Self {
            sample,
            matrix,
            celestial_pole_offsets_applied: false,
            era_deg: degrees(era00(J2000, ut_days)),
            gmst_deg: degrees(gmst06(J2000, ut_days, J2000, tt_days)),
            gast_deg: degrees(gst06a(J2000, ut_days, J2000, tt_days)),
            true_obliquity_deg: (obl06(J2000, tt_days) + deps).to_degrees(),
            era_source_error_arcsec: ut1.uncertainty().map(|u| u * ERA_ARCSEC_PER_SECOND),
        })
    }

    /// Apply both celestial pole offsets to the nominal IAU model.
    /// Bulletin A dX/dY are milliarcseconds; the CIO locator remains the
    /// model value (IERS Conventions 2010, section 5.10, CIO method).
    /// ERA, GMST, GAST and nominal ecliptic angles are unchanged.
    ///
    /// # Errors
    /// Missing either pole offset, invalid time evidence or missing UT1.
    pub fn with_celestial_pole_offsets(mut self) -> Result<Self, GeometryError> {
        let values = self.sample.values();
        let dx = values
            .dx
            .ok_or(GeometryError::MissingCelestialPoleOffsets)?;
        let dy = values
            .dy
            .ok_or(GeometryError::MissingCelestialPoleOffsets)?;
        let epoch = self.sample.epoch().map_err(GeometryError::Eop)?;
        let ut1 = epoch.ut1.ok_or(GeometryError::MissingUt1)?;
        let tt_days = epoch.tt.seconds() / DAY;
        let ut_days = ut1.seconds() / DAY;
        let (x, y, s) = xys06a(J2000, tt_days);
        let rc2i = c2ixys(
            x + (dx.value / 3_600_000.0).to_radians(),
            y + (dy.value / 3_600_000.0).to_radians(),
            s,
        );
        let rpom = pom00(
            (values.x.value / 3600.0).to_radians(),
            (values.y.value / 3600.0).to_radians(),
            sp00(J2000, tt_days),
        );
        self.matrix = c2tcio(&rc2i, era00(J2000, ut_days), &rpom);
        self.celestial_pole_offsets_applied = true;
        Ok(self)
    }

    /// Whether both measured or predicted celestial pole offsets were used.
    #[must_use]
    pub const fn celestial_pole_offsets_applied(&self) -> bool {
        self.celestial_pole_offsets_applied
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
        if a.hypot(b) <= 1e-12 {
            return Err(GeometryError::UndefinedAngles);
        }
        let mut asc = (-a).atan2(b);
        let (sin_asc, cos_asc) = asc.sin_cos();
        let east = (-sin_t).mul_add(cos_asc, cos_t * cos_eps * sin_asc);
        if east.abs() <= 1e-12 {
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
    use crate::contract::UtcInstant;
    use crate::jpl_eop::{Policy, Provider};

    const DATA: &str = include_str!("../../../tests/fixtures/jpl-eop-selected.csv");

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
