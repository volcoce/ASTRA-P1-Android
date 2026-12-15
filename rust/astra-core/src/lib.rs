//! Pure angular calculations, ported from astro/core.mjs.
//! Angles are degrees; timestamps are Unix milliseconds in UTC.
//! No production astronomical ephemeris provider or personal data lives here.

#[cfg(test)]
#[macro_use]
#[path = "../tests/support/mod.rs"]
mod test_support;

pub mod aspects;
pub mod contract;
pub mod ephemeris_probe;
pub mod geometry;
pub mod houses;
#[cfg(feature = "jpl-apparent-probe")]
pub mod jpl_apparent_probe;
#[cfg(feature = "jpl-apparent-probe")]
pub mod jpl_eop;
#[cfg(feature = "jpl-apparent-probe")]
pub mod jpl_events;
#[cfg(feature = "jpl-apparent-probe")]
pub mod jpl_geometry;
#[cfg(feature = "jpl-apparent-probe")]
pub mod jpl_subdaily;
#[cfg(feature = "jpl-apparent-probe")]
pub mod jpl_time;
#[cfg(feature = "jpl-apparent-probe")]
pub mod jpl_transits;
pub mod spk_probe;
pub mod time_scales;

const J2000_UNIX_MS: f64 = 946_728_000_000.0;
const MS_PER_DAY: f64 = 86_400_000.0;

/// Match the legacy JavaScript modulo for positive periods.
#[must_use]
pub fn modulo(value: f64, period: f64) -> f64 {
    ((value % period) + period) % period
}

/// Normalize an angle to [0, 360).
#[must_use]
pub fn normalize_angle(value: f64) -> f64 {
    modulo(value, 360.0)
}

/// Normalize an angle to [-180, 180). The antipode is -180.
#[must_use]
pub fn signed_angle(value: f64) -> f64 {
    normalize_angle(value + 180.0) - 180.0
}

/// Smallest unsigned angular separation.
#[must_use]
pub fn angular_distance(first: f64, second: f64) -> f64 {
    signed_angle(first - second).abs()
}

/// Legacy approximate Lahiri ayanamsa, not an independent ephemeris.
/// Preserve coefficients and arithmetic order until separately validated.
#[must_use]
#[expect(
    clippy::suboptimal_flops,
    reason = "Preserve the validated non-fused floating-point arithmetic order"
)]
pub fn lahiri_approx(unix_ms: f64) -> f64 {
    let years = (unix_ms - J2000_UNIX_MS) / (365.2425 * MS_PER_DAY);
    23.857_092_353_708_822 + 0.013_969_007_2 * years + 3.580_693_91e-8 * years * years
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Zodiac {
    Tropical,
    Sidereal,
}

#[must_use]
pub fn zodiac_longitude(tropical: f64, unix_ms: f64, mode: Zodiac) -> f64 {
    let shift = match mode {
        Zodiac::Tropical => 0.0,
        Zodiac::Sidereal => lahiri_approx(unix_ms),
    };
    normalize_angle(tropical - shift)
}

// Experimental scalar WASM ABI. No pointers, allocation or JS globals.
// An invalid mode returns NaN; production integration is not enabled.
#[expect(
    unsafe_code,
    reason = "Stable scalar WASM ABI requires an unmangled export"
)]
#[no_mangle]
pub const extern "C" fn astra_abi_version() -> u32 {
    1
}

#[expect(
    unsafe_code,
    reason = "Stable scalar WASM ABI requires an unmangled export"
)]
#[no_mangle]
pub extern "C" fn astra_mod(value: f64, period: f64) -> f64 {
    modulo(value, period)
}

#[expect(
    unsafe_code,
    reason = "Stable scalar WASM ABI requires an unmangled export"
)]
#[no_mangle]
pub extern "C" fn astra_signed(value: f64) -> f64 {
    signed_angle(value)
}

#[expect(
    unsafe_code,
    reason = "Stable scalar WASM ABI requires an unmangled export"
)]
#[no_mangle]
pub extern "C" fn astra_angular_distance(first: f64, second: f64) -> f64 {
    angular_distance(first, second)
}

#[expect(
    unsafe_code,
    reason = "Stable scalar WASM ABI requires an unmangled export"
)]
#[no_mangle]
pub extern "C" fn astra_lahiri_approx(unix_ms: f64) -> f64 {
    lahiri_approx(unix_ms)
}

#[expect(
    unsafe_code,
    reason = "Stable scalar WASM ABI requires an unmangled export"
)]
#[no_mangle]
pub extern "C" fn astra_zodiac_longitude(tropical: f64, unix_ms: f64, mode: u32) -> f64 {
    match mode {
        0 => zodiac_longitude(tropical, unix_ms, Zodiac::Tropical),
        1 => zodiac_longitude(tropical, unix_ms, Zodiac::Sidereal),
        _ => f64::NAN,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    #[expect(
        clippy::float_cmp,
        reason = "This test requires exact numerical equality"
    )]
    fn angle_boundaries() {
        assert_eq!(normalize_angle(-1.0), 359.0);
        assert_eq!(normalize_angle(360.0), 0.0);
        assert_eq!(signed_angle(180.0), -180.0);
        assert_eq!(signed_angle(-181.0), 179.0);
        assert_eq!(angular_distance(359.0, 1.0), 2.0);
        assert_eq!(angular_distance(1.0, 359.0), 2.0);
        assert_eq!(angular_distance(0.0, 180.0), 180.0);
    }

    #[test]
    #[expect(
        clippy::float_cmp,
        reason = "This test requires exact numerical equality"
    )]
    fn legacy_j2000_ayanamsa() {
        assert!((lahiri_approx(J2000_UNIX_MS) - 23.857_092_353_708_822).abs() < 1e-12);
        assert_eq!(
            zodiac_longitude(360.0, J2000_UNIX_MS, Zodiac::Tropical),
            0.0
        );
        let sidereal = zodiac_longitude(0.0, J2000_UNIX_MS, Zodiac::Sidereal);
        assert!((sidereal - 336.142_907_646_291_2).abs() < 1e-12);
    }

    #[test]
    fn invalid_numeric_inputs_and_modes() {
        assert!(normalize_angle(f64::INFINITY).is_nan());
        assert!(modulo(5.0, 0.0).is_nan());
        assert!(astra_zodiac_longitude(10.0, J2000_UNIX_MS, 2).is_nan());
        assert_eq!(astra_abi_version(), 1);
    }
}
