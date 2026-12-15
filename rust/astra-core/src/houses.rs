//! R2.2: house divisions from already-computed angles.
//! No astronomical horizon calculation or ephemeris provider here.

use crate::contract::{BirthTime, HouseSystem, Longitude};
use crate::normalize_angle;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum HouseError {
    UnsupportedSystem,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct HouseDivision {
    pub ascendant: Longitude,
    pub midheaven: Longitude,
    pub system: HouseSystem,
    cusps: [f64; 12],
}

impl HouseDivision {
    /// House cusps in degrees, house 1 first.
    #[must_use]
    pub const fn cusps(&self) -> &[f64; 12] {
        &self.cusps
    }

    /// The start cusp belongs to its house; the end cusp does not.
    #[must_use]
    pub fn house_of(&self, longitude: Longitude) -> Option<u8> {
        locate_house(longitude.degrees(), &self.cusps)
    }
}

#[expect(
    clippy::suboptimal_flops,
    reason = "Preserve the validated non-fused floating-point arithmetic order"
)]
fn divide(ascendant: f64, system: HouseSystem) -> Result<[f64; 12], HouseError> {
    let start = match system {
        HouseSystem::Equal => ascendant,
        HouseSystem::Whole => (normalize_angle(ascendant) / 30.0).floor() * 30.0,
        HouseSystem::Placidus => return Err(HouseError::UnsupportedSystem),
    };
    Ok([0_u8, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
        .map(|i| normalize_angle(start + 30.0 * f64::from(i))))
}

fn locate_house(longitude: f64, cusps: &[f64; 12]) -> Option<u8> {
    for ((cusp, next), house) in cusps
        .iter()
        .zip(cusps.iter().cycle().skip(1))
        .zip(1_u8..=12)
    {
        let start = normalize_angle(*cusp);
        let end = normalize_angle(*next);
        let distance = normalize_angle(longitude - start);
        let width = normalize_angle(end - start);
        // Keep the legacy first-match rule, including coincident cusps.
        if distance < width || (width == 0.0 && distance == 0.0) {
            return Some(house);
        }
    }
    None
}

/// The angles must refer to the same zodiac as the positions to be assigned.
///
/// Unknown birth time never enables houses. Placidus is a separate R2.3 lot.
///
/// # Errors
/// Returns `UnsupportedSystem` if Placidus is requested for a known birth time.
pub fn select_house_division(
    birth: BirthTime,
    ascendant: Longitude,
    midheaven: Longitude,
    system: HouseSystem,
) -> Result<Option<HouseDivision>, HouseError> {
    if !birth.allows_angles_and_houses() {
        return Ok(None);
    }
    let cusps = divide(ascendant.degrees(), system)?;
    Ok(Some(HouseDivision {
        ascendant,
        midheaven,
        system,
        cusps,
    }))
}

// Scalar test exports only. The caller supplies canonical ascendant degrees.
// Codes: 0 equal, 1 whole. Invalid cusp requests yield NaN; invalid or missing
// house membership yields 0. These codes are not the future R4 contract.
fn test_division(ascendant: f64, system: u32) -> Option<[f64; 12]> {
    if !(0.0..360.0).contains(&ascendant) {
        return None;
    }
    let system = match system {
        0 => HouseSystem::Equal,
        1 => HouseSystem::Whole,
        _ => return None,
    };
    divide(ascendant, system).ok()
}

#[expect(
    unsafe_code,
    reason = "Stable scalar WASM ABI requires an unmangled export"
)]
#[no_mangle]
pub extern "C" fn astra_house_cusp(ascendant: f64, system: u32, house: u32) -> f64 {
    let Some(cusps) = test_division(ascendant, system) else {
        return f64::NAN;
    };
    house
        .checked_sub(1)
        .and_then(|index| usize::try_from(index).ok())
        .and_then(|index| cusps.get(index).copied())
        .unwrap_or(f64::NAN)
}

#[expect(
    unsafe_code,
    reason = "Stable scalar WASM ABI requires an unmangled export"
)]
#[no_mangle]
pub extern "C" fn astra_house_of(ascendant: f64, system: u32, longitude: f64) -> u32 {
    if !longitude.is_finite() {
        return 0;
    }
    test_division(ascendant, system)
        .and_then(|cusps| locate_house(longitude, &cusps))
        .map_or(0, u32::from)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::contract::UtcInstant;

    fn lon(value: f64) -> Result<Longitude, String> {
        Longitude::new(value).map_err(|error| format!("{error:?}"))
    }

    #[test]
    #[expect(
        clippy::suboptimal_flops,
        reason = "Match the reference non-fused cusp formula"
    )]
    #[expect(
        clippy::float_cmp,
        reason = "This test requires exact numerical equality"
    )]
    fn equal_and_whole_preserve_angles() -> Result<(), String> {
        let birth = BirthTime::Known(UtcInstant::new(0).map_err(|error| format!("{error:?}"))?);
        for system in [HouseSystem::Equal, HouseSystem::Whole] {
            let houses = select_house_division(birth, lon(350.0)?, lon(260.0)?, system)
                .map_err(|error| format!("{error:?}"))?
                .ok_or("expected house division")?;
            assert_eq!(houses.ascendant, lon(350.0)?);
            assert_eq!(houses.midheaven, lon(260.0)?);
            assert_eq!(houses.system, system);
            let start = if system == HouseSystem::Equal {
                350.0
            } else {
                330.0
            };
            for ((i, house), cusp) in (0_u8..12).zip(1_u8..=12).zip(houses.cusps()) {
                assert_eq!(*cusp, normalize_angle(start + 30.0 * f64::from(i)));
                assert_eq!(houses.house_of(lon(*cusp)?), Some(house));
                assert_eq!(houses.house_of(lon(*cusp + 29.999)?), Some(house));
            }
        }
        Ok(())
    }

    #[test]
    fn wrap_and_unknown_time() -> Result<(), String> {
        assert_eq!(astra_house_of(350.0, 0, 0.0), 1);
        assert_eq!(astra_house_of(350.0, 0, 20.0), 2);
        assert_eq!(astra_house_of(350.0, 1, 0.0), 2);
        assert_eq!(astra_house_of(0.0, 1, 359.999), 12);
        let at = UtcInstant::new(0).map_err(|error| format!("{error:?}"))?;
        let birth = BirthTime::EstimatedLocalNoon(at);
        for system in [HouseSystem::Equal, HouseSystem::Whole] {
            assert_eq!(
                select_house_division(birth, lon(0.0)?, lon(90.0)?, system),
                Ok(None)
            );
        }
        assert_eq!(
            select_house_division(
                BirthTime::Known(at),
                lon(0.0)?,
                lon(90.0)?,
                HouseSystem::Placidus
            ),
            Err(HouseError::UnsupportedSystem)
        );
        Ok(())
    }

    #[test]
    fn invalid_scalar_inputs() {
        assert!(astra_house_cusp(360.0, 0, 1).is_nan());
        assert!(astra_house_cusp(f64::NAN, 0, 1).is_nan());
        assert!(astra_house_cusp(0.0, 2, 1).is_nan());
        assert!(astra_house_cusp(0.0, 0, 0).is_nan());
        assert!(astra_house_cusp(0.0, 0, 13).is_nan());
        assert_eq!(astra_house_of(0.0, 0, f64::INFINITY), 0);
        assert_eq!(astra_house_of(0.0, 2, 0.0), 0);
    }
}
