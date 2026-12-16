//! Research-only DE442 apparent geocentric direction.
//! SOFA-derived algorithms via sofars; not an approved production provider.

use crate::contract::UtcInstant;
use crate::spk_probe::{Kernel, SpkError};
use crate::time_scales::known_tt_minus_utc_seconds;
use crate::J2000_UNIX_MS;
use sofars::astro::{ab, ld};
use sofars::pnp::{nut06a, obl06, pnm06a};
use sofars::ts::dtdb;

const JD_J2000: f64 = 2_451_545.0;
const DAY: f64 = 86400.0;
const C: f64 = 299_792.458;
const AU_KM: f64 = 149_597_870.7;
// IAU 2015 Resolution B3 nominal photospheric radius; also in Horizons metadata.
const SOLAR_RADIUS_KM: f64 = 695_700.0;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ApparentError {
    UnsupportedUtc,
    InvalidEpoch,
    InvalidVector,
    NoConvergence,
    Kernel(SpkError),
}

impl From<SpkError> for ApparentError {
    fn from(error: SpkError) -> Self {
        Self::Kernel(error)
    }
}

/// TT and TDB seconds relative to the respective J2000 noon epoch.
#[derive(Debug, Clone, Copy)]
pub struct DynamicalEpoch {
    pub tt_seconds: f64,
    pub tdb_seconds: f64,
}

impl DynamicalEpoch {
    /// Explicit TT input; no civil-time extrapolation.
    ///
    /// # Errors
    /// Returns `InvalidEpoch` for nonfinite input or TDB result.
    pub fn from_tt_seconds(tt_seconds: f64) -> Result<Self, ApparentError> {
        if !tt_seconds.is_finite() {
            return Err(ApparentError::InvalidEpoch);
        }
        let days = tt_seconds / DAY;
        // Full geocentric Fairhead-Bretagnon model. Zero topocentric terms.
        let offset = dtdb(JD_J2000, days, 0.0, 0.0, 0.0, 0.0);
        let tdb_seconds = tt_seconds + offset;
        if !tdb_seconds.is_finite() {
            return Err(ApparentError::InvalidEpoch);
        }
        Ok(Self {
            tt_seconds,
            tdb_seconds,
        })
    }

    /// Converts an ordinary confirmed UTC instant to TT and TDB.
    ///
    /// # Errors
    /// Returns `UnsupportedUtc` outside the confirmed interval or `InvalidEpoch`
    /// if the computed epoch is nonfinite.
    pub fn from_known_utc(at: UtcInstant) -> Result<Self, ApparentError> {
        let offset = known_tt_minus_utc_seconds(at).ok_or(ApparentError::UnsupportedUtc)?;
        Self::from_tt_seconds((at.unix_ms_f64() - J2000_UNIX_MS) / 1000.0 + offset)
    }
}

#[derive(Debug, Clone, Copy)]
pub struct ApparentPosition {
    pub longitude_deg: f64,
    pub latitude_deg: f64,
    pub light_time_seconds: f64,
    /// A conventional coordinate for an optically occulted target, not a visible ray.
    pub solar_occulted: bool,
}

fn sub([x, y, z]: [f64; 3], [other_x, other_y, other_z]: [f64; 3]) -> [f64; 3] {
    [x - other_x, y - other_y, z - other_z]
}

fn norm(v: [f64; 3]) -> f64 {
    v.iter().map(|x| x * x).sum::<f64>().sqrt()
}

fn unit(v: [f64; 3]) -> Result<[f64; 3], ApparentError> {
    let n = norm(v);
    if !n.is_finite() || n <= 0.0 {
        return Err(ApparentError::InvalidVector);
    }
    Ok(v.map(|x| x / n))
}

fn rotate(m: [[f64; 3]; 3], v: [f64; 3]) -> [f64; 3] {
    m.map(|row| row.iter().zip(v).map(|(a, b)| a * b).sum())
}

struct ReceptionSolution {
    body: [f64; 3],
    vector: [f64; 3],
    emission: f64,
    delay: f64,
}

fn reception_solution(
    kernel: &Kernel<'_>,
    target: i32,
    et: f64,
    observer: [f64; 3],
) -> Result<ReceptionSolution, ApparentError> {
    let mut delay = 0.0;
    for _ in 0..12 {
        let emission = et - delay;
        let body = kernel.state(target, 0, emission)?.position_km;
        let vector = sub(body, observer);
        let next = norm(vector) / C;
        if !next.is_finite() {
            return Err(ApparentError::InvalidVector);
        }
        if (next - delay).abs() <= 1e-8 {
            return Ok(ReceptionSolution {
                body,
                vector,
                emission,
                delay: next,
            });
        }
        delay = next;
    }
    Err(ApparentError::NoConvergence)
}

/// Test the finite reception ray against the retarded solar center.
/// The target must be beyond the projected center, not a foreground transit.
/// This is a declared nominal-sphere convention, not a relativistic ray trace.
fn intersects_solar_disk(
    solar_vector: [f64; 3],
    target_vector: [f64; 3],
) -> Result<bool, ApparentError> {
    let direction = unit(target_vector)?;
    let projection: f64 = solar_vector
        .iter()
        .zip(direction)
        .map(|(a, b)| a * b)
        .sum();
    let range = norm(target_vector);
    if !projection.is_finite() || !norm(solar_vector).is_finite() {
        return Err(ApparentError::InvalidVector);
    }
    if projection <= 0.0 || projection >= range {
        return Ok(false);
    }
    let impact = norm(sub(solar_vector, direction.map(|x| x * projection)));
    Ok(impact <= SOLAR_RADIUS_KM)
}

/// Geocentric reception direction with converged Newtonian light time.
///
/// Finite-distance solar light deflection (except the Sun itself and nominal
/// solar occultations), annual aberration and true ecliptic/equinox of date
/// (IAU 2006/2000A). An occulted coordinate retains light time and aberration
/// without solar deflection and is explicitly flagged as not directly visible.
/// No planetary deflection, Shapiro delay, atmospheric/topocentric correction
/// or planet-center substitution. This is a declared research convention.
///
/// # Errors
/// Returns a kernel error, `InvalidVector` for invalid geometry, or
/// `NoConvergence` if the light-time iteration does not converge.
#[expect(
    clippy::suboptimal_flops,
    reason = "Preserve the validated non-fused ecliptic rotation arithmetic order"
)]
pub fn apparent_position(
    kernel: &Kernel<'_>,
    target: i32,
    epoch: DynamicalEpoch,
) -> Result<ApparentPosition, ApparentError> {
    let et = epoch.tdb_seconds;
    let observer = kernel.state(399, 0, et)?;
    let sun = kernel.state(10, 0, et)?.position_km;
    let earth_from_sun = sub(observer.position_km, sun);
    let distance_au = norm(earth_from_sun) / AU_KM;
    let sun_direction = unit(earth_from_sun)?;
    let ReceptionSolution {
        body,
        vector,
        emission,
        delay,
    } = reception_solution(kernel, target, et, observer.position_km)?;
    let body_direction = unit(vector)?;
    let solar_occulted = if target == 10 {
        false
    } else {
        let solar_ray = reception_solution(kernel, 10, et, observer.position_km)?;
        intersects_solar_disk(solar_ray.vector, vector)?
    };
    let natural = if target == 10 || solar_occulted {
        body_direction
    } else {
        let sun_to_body = unit(sub(body, kernel.state(10, 0, emission)?.position_km))?;
        // Preserve the SOFA numerical limiter for non-occulted rays.
        ld(
            1.0,
            body_direction,
            sun_to_body,
            sun_direction,
            distance_au,
            1e-6 / distance_au.max(1.0).powi(2),
        )
    };
    let velocity = observer.velocity_km_s.map(|v| v / C);
    let bm1 = (1.0 - norm(velocity).powi(2)).sqrt();
    let proper = ab(&natural, &velocity, distance_au, bm1);
    let days = epoch.tt_seconds / DAY;
    let equator = rotate(pnm06a(JD_J2000, days), proper);
    let (_, deps) = nut06a(JD_J2000, days);
    let eps = obl06(JD_J2000, days) + deps;
    let (sin_eps, cos_eps) = eps.sin_cos();
    let [x, y, z] = equator;
    let ecliptic_y = cos_eps * y + sin_eps * z;
    let ecliptic_z = -sin_eps * y + cos_eps * z;
    let longitude_deg = ecliptic_y.atan2(x).to_degrees().rem_euclid(360.0);
    let latitude_deg = ecliptic_z.atan2(x.hypot(ecliptic_y)).to_degrees();
    if !longitude_deg.is_finite() || !latitude_deg.is_finite() {
        return Err(ApparentError::InvalidVector);
    }
    Ok(ApparentPosition {
        longitude_deg,
        latitude_deg,
        light_time_seconds: delay,
        solar_occulted,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nominal_solar_occultation_respects_finite_ray_and_limb(
    ) -> Result<(), ApparentError> {
        let solar = [AU_KM, 0.0, 0.0];
        let distant = [2.0 * AU_KM, 0.0, 0.0];
        check!(intersects_solar_disk(solar, distant)?);
        check!(!intersects_solar_disk(solar, [0.5 * AU_KM, 0.0, 0.0])?);
        check!(!intersects_solar_disk(solar, [-AU_KM, 0.0, 0.0])?);
        check!(intersects_solar_disk(
            [AU_KM, SOLAR_RADIUS_KM, 0.0],
            distant
        )?);
        check!(!intersects_solar_disk(
            [AU_KM, SOLAR_RADIUS_KM + 1.0, 0.0],
            distant
        )?);
        check!(intersects_solar_disk(solar, [0.0; 3]).is_err());
        Ok(())
    }

    #[test]
    fn known_utc_and_explicit_tt_are_distinct_from_unknown_civil_dates(
    ) -> Result<(), Box<dyn std::error::Error>> {
        let at = UtcInstant::new(946_728_000_000).map_err(|error| format!("{error:?}"))?;
        let epoch = DynamicalEpoch::from_known_utc(at).map_err(|error| format!("{error:?}"))?;
        check_eq!(epoch.tt_seconds, 64.184);
        check!((epoch.tdb_seconds - epoch.tt_seconds).abs() < 0.002);
        let early = UtcInstant::new(UtcInstant::MIN_MS).map_err(|error| format!("{error:?}"))?;
        check!(matches!(
            DynamicalEpoch::from_known_utc(early),
            Err(ApparentError::UnsupportedUtc)
        ));
        check!(DynamicalEpoch::from_tt_seconds(f64::NAN).is_err());
        Ok(())
    }
}
