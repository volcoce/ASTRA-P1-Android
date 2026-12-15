//! Validated domain types for the future engine API.
//! R0 scalar exports remain unchanged for legacy parity.

use crate::{normalize_angle, zodiac_longitude, Zodiac};
use std::fmt;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum CoreError {
    NonFiniteAngle,
    DateOutOfRange,
    InvalidLatitude,
    InvalidLongitude,
    UnknownBody,
    UnknownZodiac,
    UnknownHouseSystem,
}

impl fmt::Display for CoreError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            Self::NonFiniteAngle => "non_finite_angle",
            Self::DateOutOfRange => "date_out_of_range",
            Self::InvalidLatitude => "invalid_latitude",
            Self::InvalidLongitude => "invalid_longitude",
            Self::UnknownBody => "unknown_body",
            Self::UnknownZodiac => "unknown_zodiac",
            Self::UnknownHouseSystem => "unknown_house_system",
        })
    }
}

impl std::error::Error for CoreError {}

/// Finite angle normalized to [0, 360) degrees.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Longitude(f64);

impl Longitude {
    /// Constructs a normalized finite longitude.
    ///
    /// # Errors
    /// Returns `NonFiniteAngle` for NaN or infinity.
    pub fn new(degrees: f64) -> Result<Self, CoreError> {
        if !degrees.is_finite() {
            return Err(CoreError::NonFiniteAngle);
        }
        Ok(Self(normalize_angle(degrees)))
    }

    #[must_use]
    pub const fn degrees(self) -> f64 {
        self.0
    }

    #[must_use]
    pub fn in_zodiac(self, at: UtcInstant, mode: Zodiac) -> Self {
        Self(zodiac_longitude(self.0, at.unix_ms_f64(), mode))
    }
}

/// Supported UTC computation instant, Unix milliseconds, years 1900–2100.
#[derive(Clone, Copy, Debug, Eq, PartialEq, Ord, PartialOrd)]
pub struct UtcInstant(i64);

impl UtcInstant {
    pub const MIN_MS: i64 = -2_208_988_800_000;
    pub const MAX_MS: i64 = 4_133_980_799_999;

    /// Constructs a supported UTC instant.
    ///
    /// # Errors
    /// Returns `DateOutOfRange` outside the supported interval.
    pub fn new(unix_ms: i64) -> Result<Self, CoreError> {
        if !(Self::MIN_MS..=Self::MAX_MS).contains(&unix_ms) {
            return Err(CoreError::DateOutOfRange);
        }
        Ok(Self(unix_ms))
    }

    #[must_use]
    pub const fn unix_ms(self) -> i64 {
        self.0
    }

    /// UTC milliseconds, exactly representable throughout the supported interval.
    #[must_use]
    #[expect(
        clippy::as_conversions,
        clippy::cast_precision_loss,
        reason = "Validated UTC milliseconds have magnitude below 2^53"
    )]
    pub const fn unix_ms_f64(self) -> f64 {
        self.0 as f64
    }

    /// Constructs a supported UTC instant from an exact floating-point integer.
    ///
    /// # Errors
    /// Returns `DateOutOfRange` for fractional, nonfinite or out-of-range values.
    pub fn from_unix_ms_f64(value: f64) -> Result<Self, CoreError> {
        if !(-2_208_988_800_000.0..=4_133_980_799_999.0).contains(&value) || value.fract() != 0.0 {
            return Err(CoreError::DateOutOfRange);
        }
        #[expect(
            clippy::as_conversions,
            clippy::cast_possible_truncation,
            reason = "Finite integral value checked against the exact supported UTC interval"
        )]
        let millis = value as i64;
        Self::new(millis)
    }
}

/// Geographic position in degrees; east/north positive.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GeoPosition {
    latitude: f64,
    longitude: f64,
}

impl GeoPosition {
    /// Constructs a geographic position.
    ///
    /// # Errors
    /// Returns `InvalidLatitude` or `InvalidLongitude` outside the valid ranges.
    pub fn new(latitude: f64, longitude: f64) -> Result<Self, CoreError> {
        if !(-90.0..=90.0).contains(&latitude) {
            return Err(CoreError::InvalidLatitude);
        }
        if !(-180.0..=180.0).contains(&longitude) {
            return Err(CoreError::InvalidLongitude);
        }
        Ok(Self {
            latitude,
            longitude,
        })
    }

    #[must_use]
    pub const fn latitude(self) -> f64 {
        self.latitude
    }

    #[must_use]
    pub const fn longitude(self) -> f64 {
        self.longitude
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Body {
    Sun,
    Moon,
    Mercury,
    Venus,
    Mars,
    Jupiter,
    Saturn,
    Uranus,
    Neptune,
    Pluto,
}

impl TryFrom<&str> for Body {
    type Error = CoreError;

    fn try_from(value: &str) -> Result<Self, Self::Error> {
        match value {
            "Sun" => Ok(Self::Sun),
            "Moon" => Ok(Self::Moon),
            "Mercury" => Ok(Self::Mercury),
            "Venus" => Ok(Self::Venus),
            "Mars" => Ok(Self::Mars),
            "Jupiter" => Ok(Self::Jupiter),
            "Saturn" => Ok(Self::Saturn),
            "Uranus" => Ok(Self::Uranus),
            "Neptune" => Ok(Self::Neptune),
            "Pluto" => Ok(Self::Pluto),
            _ => Err(CoreError::UnknownBody),
        }
    }
}

impl TryFrom<&str> for Zodiac {
    type Error = CoreError;

    fn try_from(value: &str) -> Result<Self, Self::Error> {
        match value {
            "tropical" => Ok(Self::Tropical),
            "sidereal" => Ok(Self::Sidereal),
            _ => Err(CoreError::UnknownZodiac),
        }
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum HouseSystem {
    Placidus,
    Equal,
    Whole,
}

impl TryFrom<&str> for HouseSystem {
    type Error = CoreError;

    fn try_from(value: &str) -> Result<Self, Self::Error> {
        match value {
            "placidus" => Ok(Self::Placidus),
            "equal" => Ok(Self::Equal),
            "whole" => Ok(Self::Whole),
            _ => Err(CoreError::UnknownHouseSystem),
        }
    }
}

/// The estimated instant must be local noon resolved by the host.
/// It never represents a known birth time.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum BirthTime {
    Known(UtcInstant),
    EstimatedLocalNoon(UtcInstant),
}

impl BirthTime {
    #[must_use]
    pub const fn instant(self) -> UtcInstant {
        match self {
            Self::Known(at) | Self::EstimatedLocalNoon(at) => at,
        }
    }

    #[must_use]
    pub const fn allows_angles_and_houses(self) -> bool {
        matches!(self, Self::Known(_))
    }

    #[must_use]
    pub fn allows_natal_contact(self, body: Body) -> bool {
        self.allows_angles_and_houses() || body != Body::Moon
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct NatalRequest {
    pub birth: BirthTime,
    pub location: GeoPosition,
    pub zodiac: Zodiac,
    pub house_system: HouseSystem,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    #[expect(
        clippy::float_cmp,
        reason = "This test requires exact numerical equality"
    )]
    fn rejects_invalid_angles() -> Result<(), CoreError> {
        assert_eq!(Longitude::new(f64::NAN), Err(CoreError::NonFiniteAngle));
        assert_eq!(
            Longitude::new(f64::INFINITY),
            Err(CoreError::NonFiniteAngle)
        );
        assert_eq!(Longitude::new(-1.0)?.degrees(), 359.0);
        Ok(())
    }

    #[test]
    fn date_bounds_are_inclusive() -> Result<(), CoreError> {
        assert_eq!(
            UtcInstant::new(UtcInstant::MIN_MS - 1),
            Err(CoreError::DateOutOfRange)
        );
        assert_eq!(
            UtcInstant::new(UtcInstant::MAX_MS + 1),
            Err(CoreError::DateOutOfRange)
        );
        assert_eq!(
            UtcInstant::new(UtcInstant::MIN_MS)?.unix_ms(),
            UtcInstant::MIN_MS
        );
        assert!(UtcInstant::new(UtcInstant::MAX_MS).is_ok());
        Ok(())
    }

    #[test]
    fn geographic_limits() {
        assert!(GeoPosition::new(-90.0, 180.0).is_ok());
        assert_eq!(GeoPosition::new(90.1, 0.0), Err(CoreError::InvalidLatitude));
        assert_eq!(
            GeoPosition::new(0.0, -180.1),
            Err(CoreError::InvalidLongitude)
        );
        assert_eq!(
            GeoPosition::new(0.0, f64::NAN),
            Err(CoreError::InvalidLongitude)
        );
    }

    #[test]
    fn legacy_identifiers_are_strict() {
        assert_eq!(Body::try_from("Moon"), Ok(Body::Moon));
        assert_eq!(Body::try_from("moon"), Err(CoreError::UnknownBody));
        assert_eq!(Zodiac::try_from("sidereal"), Ok(Zodiac::Sidereal));
        assert_eq!(Zodiac::try_from("other"), Err(CoreError::UnknownZodiac));
        assert_eq!(HouseSystem::try_from("whole"), Ok(HouseSystem::Whole));
        assert_eq!(
            HouseSystem::try_from("unknown"),
            Err(CoreError::UnknownHouseSystem)
        );
    }

    #[test]
    fn unknown_birth_hour_never_enables_angles_or_moon_contacts() -> Result<(), CoreError> {
        let at = UtcInstant::new(0)?;
        let birth = BirthTime::EstimatedLocalNoon(at);
        assert_eq!(birth.instant(), at);
        assert!(!birth.allows_angles_and_houses());
        assert!(!birth.allows_natal_contact(Body::Moon));
        assert!(birth.allows_natal_contact(Body::Sun));
        assert!(BirthTime::Known(at).allows_natal_contact(Body::Moon));
        assert!(BirthTime::Known(at).allows_angles_and_houses());
        Ok(())
    }

    #[test]
    #[expect(
        clippy::float_cmp,
        reason = "This test requires exact numerical equality"
    )]
    fn typed_zodiac_conversion_matches_r0() -> Result<(), CoreError> {
        let at = UtcInstant::new(946_728_000_000)?;
        let angle = Longitude::new(12.0)?;
        assert_eq!(angle.in_zodiac(at, Zodiac::Tropical), angle);
        assert_eq!(
            angle.in_zodiac(at, Zodiac::Sidereal).degrees(),
            zodiac_longitude(12.0, at.unix_ms_f64(), Zodiac::Sidereal)
        );
        Ok(())
    }
}
