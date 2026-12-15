//! Experimental low-precision solar/lunar research probe, not the production engine.
//! Sources, approximations and independent fixture limitations are recorded in
//! docs/rust-r3-ephemeris.md. Do not use this module for user-facing calculations.

use crate::contract::{CoreError, Longitude, UtcInstant};
use crate::{normalize_angle, J2000_UNIX_MS, MS_PER_DAY};

fn j2000_days(at: UtcInstant) -> f64 {
    (at.unix_ms() as f64 - J2000_UNIX_MS) / MS_PER_DAY
}

fn sin_deg(value: f64) -> f64 {
    normalize_angle(value).to_radians().sin()
}

/// Approximate geocentric tropical solar longitude of date (degrees).
/// USNO's compact solar formula includes approximate aberration.
pub fn approximate_sun_longitude(at: UtcInstant) -> Result<Longitude, CoreError> {
    let days = j2000_days(at);
    let anomaly = 357.529 + 0.98560028 * days;
    let mean = 280.459 + 0.98564736 * days;
    Longitude::new(mean + 1.915 * sin_deg(anomaly) + 0.020 * sin_deg(2.0 * anomaly))
}

/// Approximate geocentric tropical lunar longitude of date (degrees).
/// Low-order Keplerian orbit plus major longitude perturbations; this is
/// not a full apparent-place model and does not resolve TT/UT or nutation.
pub fn approximate_moon_longitude(at: UtcInstant) -> Result<Longitude, CoreError> {
    // The orbital element epoch is 1999-12-31 00:00 UT, not J2000 noon.
    let days = j2000_days(at) + 1.5;
    let node = normalize_angle(125.1228 - 0.0529538083 * days);
    let periapsis = normalize_angle(318.0634 + 0.1643573223 * days);
    let lunar_anomaly = normalize_angle(115.3654 + 13.0649929509 * days);
    let solar_anomaly = normalize_angle(356.0470 + 0.9856002585 * days);
    let solar_periapsis = 282.9404 + 4.70935e-5 * days;
    let lunar_mean = node + periapsis + lunar_anomaly;
    let elongation = lunar_mean - solar_anomaly - solar_periapsis;
    let latitude_argument = lunar_mean - node;

    let eccentricity: f64 = 0.0549;
    let mean = lunar_anomaly.to_radians();
    let mut eccentric = mean;
    for _ in 0..6 {
        eccentric -= (eccentric - eccentricity * eccentric.sin() - mean)
            / (1.0 - eccentricity * eccentric.cos());
    }
    let true_anomaly = ((1.0 - eccentricity * eccentricity).sqrt() * eccentric.sin())
        .atan2(eccentric.cos() - eccentricity);
    let argument = true_anomaly + periapsis.to_radians();
    let inclination = 5.1454_f64.to_radians();
    let longitude = node
        + (argument.sin() * inclination.cos())
            .atan2(argument.cos())
            .to_degrees();

    let m = lunar_anomaly;
    let s = solar_anomaly;
    let d = elongation;
    let f = latitude_argument;
    let correction = -1.274 * sin_deg(m - 2.0 * d) + 0.658 * sin_deg(2.0 * d)
        - 0.186 * sin_deg(s)
        - 0.059 * sin_deg(2.0 * m - 2.0 * d)
        - 0.057 * sin_deg(m - 2.0 * d + s)
        + 0.053 * sin_deg(m + 2.0 * d)
        + 0.046 * sin_deg(2.0 * d - s)
        + 0.041 * sin_deg(m - s)
        - 0.035 * sin_deg(d)
        - 0.031 * sin_deg(m + s)
        - 0.015 * sin_deg(2.0 * f - 2.0 * d)
        + 0.011 * sin_deg(m - 4.0 * d);
    Longitude::new(longitude + correction)
}

/// Oriented Moon-minus-Sun longitude in [0, 360) degrees, not illumination.
pub fn approximate_lunar_phase_angle(at: UtcInstant) -> Result<Longitude, CoreError> {
    let moon = approximate_moon_longitude(at)?.degrees();
    let sun = approximate_sun_longitude(at)?.degrees();
    Longitude::new(moon - sun)
}
