//! R2.1: natal aspect conventions, independent of ephemeris calculation.
use crate::angular_distance;
use crate::contract::{BirthTime, Body, Longitude};

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Aspect {
    Conjunction,
    Sextile,
    Square,
    Trine,
    Opposition,
}

impl Aspect {
    const ALL: [Self; 5] = [
        Self::Conjunction,
        Self::Sextile,
        Self::Square,
        Self::Trine,
        Self::Opposition,
    ];

    #[must_use]
    pub const fn angle(self) -> f64 {
        match self {
            Self::Conjunction => 0.0,
            Self::Sextile => 60.0,
            Self::Square => 90.0,
            Self::Trine => 120.0,
            Self::Opposition => 180.0,
        }
    }

    const fn code(self) -> i32 {
        match self {
            Self::Conjunction => 0,
            Self::Sextile => 1,
            Self::Square => 2,
            Self::Trine => 3,
            Self::Opposition => 4,
        }
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum AspectError {
    InvalidOrb,
    DuplicateBody,
    InvalidAngle,
}

/// A finite, nonnegative maximum orb, measured in degrees.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct OrbLimit(f64);

impl OrbLimit {
    /// Constructs a maximum orb.
    ///
    /// # Errors
    /// Returns `InvalidOrb` for negative or nonfinite values.
    pub fn new(degrees: f64) -> Result<Self, AspectError> {
        if !degrees.is_finite() || degrees < 0.0 {
            return Err(AspectError::InvalidOrb);
        }
        Ok(Self(degrees))
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct AspectMatch {
    pub aspect: Aspect,
    /// Legacy display rounding, hundredths of a degree.
    pub orb_hundredths: u16,
}

fn match_raw(first: f64, second: f64, limit: OrbLimit) -> Result<Option<AspectMatch>, AspectError> {
    let separation = angular_distance(first, second);
    if !separation.is_finite() {
        return Err(AspectError::InvalidAngle);
    }
    let mut aspect = Aspect::Conjunction;
    let mut delta = separation;
    for candidate in Aspect::ALL.into_iter().skip(1) {
        let candidate_delta = (separation - candidate.angle()).abs();
        // Strict comparison retains the earlier legacy aspect on a tie.
        if candidate_delta < delta {
            aspect = candidate;
            delta = candidate_delta;
        }
    }
    // Compare the unrounded orb, then round the positive value for display.
    if delta > limit.0 {
        return Ok(None);
    }
    let rounded = (100.0 * delta).round();
    if !(0.0..=18_000.0).contains(&rounded) {
        return Err(AspectError::InvalidAngle);
    }
    #[expect(
        clippy::as_conversions,
        clippy::cast_possible_truncation,
        clippy::cast_sign_loss,
        reason = "Rounded integral orb checked in 0..=18000 before conversion"
    )]
    let orb_hundredths = rounded as u16;
    Ok(Some(AspectMatch {
        aspect,
        orb_hundredths,
    }))
}

#[must_use]
pub fn match_aspect(first: Longitude, second: Longitude, limit: OrbLimit) -> Option<AspectMatch> {
    // Validated longitudes are finite and bounded.
    match_raw(first.degrees(), second.degrees(), limit)
        .ok()
        .flatten()
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct NatalAspect {
    pub first: Body,
    pub second: Body,
    pub matched: AspectMatch,
}

/// Input order defines pair order, as in the legacy object iteration.
///
/// Missing bodies are omitted by the caller. Unknown birth time excludes Moon.
///
/// # Errors
/// Returns `DuplicateBody` if a body appears more than once.
pub fn natal_aspects(
    positions: &[(Body, Longitude)],
    birth: BirthTime,
    limit: OrbLimit,
) -> Result<Vec<NatalAspect>, AspectError> {
    for (i, (body, _)) in positions.iter().enumerate() {
        if positions.iter().take(i).any(|(other, _)| other == body) {
            return Err(AspectError::DuplicateBody);
        }
    }
    let mut result = Vec::new();
    for (i, &(first, x)) in positions.iter().enumerate() {
        if !birth.allows_natal_contact(first) {
            continue;
        }
        for &(second, y) in positions.iter().skip(i).skip(1) {
            if !birth.allows_natal_contact(second) {
                continue;
            }
            if let Some(matched) = match_aspect(x, y, limit) {
                result.push(NatalAspect {
                    first,
                    second,
                    matched,
                });
            }
        }
    }
    // Stable sort preserves original pair order for equal rounded orbs.
    result.sort_by_key(|entry| entry.matched.orb_hundredths);
    Ok(result)
}

/// Experimental scalar test ABI, not a production interface.
///
/// -2 invalid input; -1 no match; otherwise aspect code * 10000 + orb hundredths.
/// Raw angles follow legacy arithmetic before normalization; typed API uses Longitude.
#[expect(
    unsafe_code,
    reason = "Stable scalar WASM ABI requires an unmangled export"
)]
#[no_mangle]
pub extern "C" fn astra_natal_aspect(first: f64, second: f64, max_orb: f64) -> i32 {
    let Ok(limit) = OrbLimit::new(max_orb) else {
        return -2;
    };
    if !first.is_finite() || !second.is_finite() {
        return -2;
    }
    match match_raw(first, second, limit) {
        Ok(Some(matched)) => matched
            .aspect
            .code()
            .checked_mul(10_000)
            .and_then(|code| code.checked_add(i32::from(matched.orb_hundredths)))
            .unwrap_or(-2),
        Ok(None) => -1,
        Err(_) => -2,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::contract::UtcInstant;

    fn lon(value: f64) -> Result<Longitude, String> {
        Longitude::new(value).map_err(|error| format!("{error:?}"))
    }

    #[test]
    fn exact_boundaries_and_ties() {
        assert_eq!(astra_natal_aspect(359.0, 1.0, 2.0), 200);
        assert_eq!(astra_natal_aspect(359.0, 1.0, 1.99), -1);
        assert_eq!(astra_natal_aspect(0.0, 75.0, 15.0), 11_500);
        assert_eq!(astra_natal_aspect(0.0, 150.0, 30.0), 33_000);
        assert_eq!(astra_natal_aspect(0.0, 180.0, 0.0), 40_000);
        assert_eq!(astra_natal_aspect(0.0, 0.004, 0.003), -1);
        assert_eq!(astra_natal_aspect(0.0, 0.004, 0.005), 0);
        assert_eq!(astra_natal_aspect(f64::NAN, 0.0, 5.0), -2);
        assert_eq!(astra_natal_aspect(0.0, 0.0, -1.0), -2);
        assert_eq!(astra_natal_aspect(0.0, 0.0, f64::INFINITY), -2);
    }

    #[test]
    fn stable_pair_order_and_unknown_birth_time() -> Result<(), Box<dyn std::error::Error>> {
        let positions = [
            (Body::Sun, lon(0.0)?),
            (Body::Moon, lon(60.0)?),
            (Body::Mars, lon(120.0)?),
            (Body::Venus, lon(1.0)?),
        ];
        let limit = OrbLimit::new(5.0).map_err(|error| format!("{error:?}"))?;
        let instant = UtcInstant::new(0).map_err(|error| format!("{error:?}"))?;
        let known = natal_aspects(&positions, BirthTime::Known(instant), limit)
            .map_err(|error| format!("{error:?}"))?;
        let pairs: Vec<_> = known.iter().map(|a| (a.first, a.second)).collect();
        check_eq!(
            pairs,
            vec![
                (Body::Sun, Body::Moon),
                (Body::Sun, Body::Mars),
                (Body::Moon, Body::Mars),
                (Body::Sun, Body::Venus),
                (Body::Moon, Body::Venus),
                (Body::Mars, Body::Venus),
            ]
        );
        let unknown = natal_aspects(&positions, BirthTime::EstimatedLocalNoon(instant), limit)
            .map_err(|error| format!("{error:?}"))?;
        check_eq!(unknown.len(), 3);
        check!(unknown
            .iter()
            .all(|a| a.first != Body::Moon && a.second != Body::Moon));
        check_eq!(
            natal_aspects(
                &[(Body::Sun, lon(0.0)?), (Body::Sun, lon(0.0)?)],
                BirthTime::Known(instant),
                limit
            ),
            Err(AspectError::DuplicateBody)
        );
        Ok(())
    }
}
