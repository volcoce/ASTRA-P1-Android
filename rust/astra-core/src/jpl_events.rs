//! Research-only, explicitly bracketed geocentric events on the TT axis.
//! This is not a complete calendar search or a civil-time conversion.

use crate::jpl_apparent_probe::{apparent_position, ApparentError, DynamicalEpoch};
use crate::signed_angle;
use crate::spk_probe::Kernel;

const TIME_TOLERANCE_SECONDS: f64 = 0.001;
const RESIDUAL_TOLERANCE: f64 = 1e-6;
const MAX_BRACKET_SECONDS: f64 = 14.0 * 86_400.0;
const STATION_HALF_STEP_SECONDS: f64 = 60.0;

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum EventKind {
    Longitude {
        target: i32,
        degrees: f64,
    },
    Separation {
        first: i32,
        second: i32,
        degrees: f64,
    },
    Station {
        target: i32,
    },
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum EventError {
    InvalidBracket,
    InvalidAngle,
    DiscontinuousResidual,
    NotBracketed,
    NoConvergence,
    Apparent(ApparentError),
}

impl From<ApparentError> for EventError {
    fn from(error: ApparentError) -> Self {
        Self::Apparent(error)
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct EventRoot {
    pub tt_seconds: f64,
    pub bracket_start_tt: f64,
    pub bracket_end_tt: f64,
    /// Degrees, or degrees/day for a station.
    pub residual: f64,
}

fn longitude(kernel: &Kernel<'_>, target: i32, tt: f64) -> Result<f64, EventError> {
    let epoch = DynamicalEpoch::from_tt_seconds(tt)?;
    Ok(apparent_position(kernel, target, epoch)?.longitude_deg)
}

fn residual(kernel: &Kernel<'_>, kind: EventKind, tt: f64) -> Result<f64, EventError> {
    let angle = |value: f64, expected: f64| {
        if !(0.0..360.0).contains(&expected) {
            return Err(EventError::InvalidAngle);
        }
        Ok(signed_angle(value - expected))
    };
    match kind {
        EventKind::Longitude { target, degrees } => angle(longitude(kernel, target, tt)?, degrees),
        EventKind::Separation {
            first,
            second,
            degrees,
        } => {
            if first == second {
                return Err(EventError::InvalidAngle);
            }
            angle(
                longitude(kernel, first, tt)? - longitude(kernel, second, tt)?,
                degrees,
            )
        }
        EventKind::Station { target } => {
            let before = longitude(kernel, target, tt - STATION_HALF_STEP_SECONDS)?;
            let after = longitude(kernel, target, tt + STATION_HALF_STEP_SECONDS)?;
            Ok(signed_angle(after - before) / (2.0 * STATION_HALF_STEP_SECONDS) * 86_400.0)
        }
    }
}

fn checked_residual(value: f64) -> Result<f64, EventError> {
    // Stay on the local branch of the wrapped angle, away from the antipode.
    // Station residuals are in deg/day and also satisfy this conservative bound.
    if value.is_finite() && value.abs() < 90.0 {
        Ok(value)
    } else {
        Err(EventError::DiscontinuousResidual)
    }
}

fn solve(
    mut start: f64,
    mut end: f64,
    evaluate: impl Fn(f64) -> Result<f64, EventError>,
) -> Result<EventRoot, EventError> {
    let width = end - start;
    if !start.is_finite()
        || !end.is_finite()
        || !(0.0..=MAX_BRACKET_SECONDS).contains(&width)
        || width == 0.0
    {
        return Err(EventError::InvalidBracket);
    }
    let mut left = checked_residual(evaluate(start)?)?;
    let right = checked_residual(evaluate(end)?)?;
    if left == 0.0 {
        return Ok(EventRoot {
            tt_seconds: start,
            bracket_start_tt: start,
            bracket_end_tt: start,
            residual: left,
        });
    }
    if right == 0.0 {
        return Ok(EventRoot {
            tt_seconds: end,
            bracket_start_tt: end,
            bracket_end_tt: end,
            residual: right,
        });
    }
    if left.is_sign_positive() == right.is_sign_positive() {
        return Err(EventError::NotBracketed);
    }
    for _ in 0..80 {
        let middle = f64::midpoint(start, end);
        let value = checked_residual(evaluate(middle)?)?;
        if value == 0.0 {
            return Ok(EventRoot {
                tt_seconds: middle,
                bracket_start_tt: middle,
                bracket_end_tt: middle,
                residual: value,
            });
        }
        if end - start <= TIME_TOLERANCE_SECONDS && value.abs() <= RESIDUAL_TOLERANCE {
            return Ok(EventRoot {
                tt_seconds: middle,
                bracket_start_tt: start,
                bracket_end_tt: end,
                residual: value,
            });
        }
        if middle <= start || middle >= end {
            return Err(EventError::NoConvergence);
        }
        if value.is_sign_positive() == left.is_sign_positive() {
            start = middle;
            left = value;
        } else {
            end = middle;
        }
    }
    Err(EventError::NoConvergence)
}

/// Refines one caller-supplied, locally continuous, sign-changing TT bracket.
///
/// Longitude and oriented separation support ingresses, phases, contacts and
/// orb boundaries. Stations use a symmetric 120-second numerical derivative.
/// The caller must establish isolation of a single crossing. This routine
/// does not discover all roots, prove uniqueness, or detect grazing contacts.
///
/// # Errors
/// Returns an error for invalid inputs, unavailable states, an unbracketed
/// root, an angular discontinuity or failure to meet both numerical limits.
pub fn find_event(
    kernel: &Kernel<'_>,
    kind: EventKind,
    start_tt: f64,
    end_tt: f64,
) -> Result<EventRoot, EventError> {
    solve(start_tt, end_tt, |tt| residual(kernel, kind, tt))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn refines_both_directions_and_wraparound() -> Result<(), Box<dyn std::error::Error>> {
        for direction in [-1.0, 1.0] {
            let root = solve(-10.0, 10.0, |tt| Ok(direction * (tt - 0.1234)))
                .map_err(|error| format!("{error:?}"))?;
            check!((root.tt_seconds - 0.1234).abs() <= 0.001);
            check!(root.bracket_end_tt - root.bracket_start_tt <= TIME_TOLERANCE_SECONDS);
            check!(root.residual.abs() <= RESIDUAL_TOLERANCE);
        }
        let root = solve(-1.0, 1.0, |tt| Ok(signed_angle(360.0 + tt)))
            .map_err(|error| format!("{error:?}"))?;
        check_eq!(root.tt_seconds, 0.0);
        Ok(())
    }

    #[test]
    fn rejects_invalid_and_unbracketed_inputs() {
        assert_eq!(solve(1.0, 0.0, Ok), Err(EventError::InvalidBracket));
        assert_eq!(solve(0.0, f64::NAN, Ok), Err(EventError::InvalidBracket));
        assert_eq!(
            solve(0.0, 2.0, |tt| Ok(tt + 1.0)),
            Err(EventError::NotBracketed)
        );
        assert_eq!(
            solve(-1.0, 1.0, |tt| Ok(signed_angle(180.0 + tt))),
            Err(EventError::DiscontinuousResidual)
        );
        assert_eq!(
            solve(-1.0, 1.0, |_| Ok(f64::NAN)),
            Err(EventError::DiscontinuousResidual)
        );
    }
}
