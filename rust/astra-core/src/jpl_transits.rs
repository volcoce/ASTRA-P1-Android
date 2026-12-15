//! Experimental bounded search of tropical transits to a fixed natal longitude.
//! Results are in TT; a sampled search cannot prove global root completeness.

use crate::jpl_apparent_probe::{apparent_position, ApparentError, DynamicalEpoch};
use crate::spk_probe::Kernel;
use crate::{angular_distance, signed_angle};

const STEP_SECONDS: f64 = 3600.0;
const MAX_SPAN_SECONDS: f64 = 1460.0 * 86_400.0;
const TIME_LIMIT: f64 = 0.001;
const ANGLE_LIMIT: f64 = 1e-8;
const EXTREMUM_TIME_LIMIT: f64 = 0.000_01;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct TransitQuery {
    pub target: i32,
    pub natal_deg: f64,
    pub aspect_deg: f64,
    pub orb_deg: f64,
    pub start_tt: f64,
    pub end_tt: f64,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum TransitError {
    InvalidQuery,
    InvalidSample,
    NoConvergence,
    Apparent(ApparentError),
}

impl From<ApparentError> for TransitError {
    fn from(error: ApparentError) -> Self {
        Self::Apparent(error)
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct TransitWindow {
    pub start_tt: f64,
    pub end_tt: f64,
    pub start_clipped: bool,
    pub end_clipped: bool,
    /// A nearby orb-boundary extremum is within the numerical angle budget.
    pub uncertain: bool,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum ContactKind {
    Crossing,
    Endpoint,
    TangentCandidate,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Motion {
    Direct,
    Retrograde,
    Stationary,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum ContactLevel {
    LowerOrb,
    Exact,
    UpperOrb,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Contact {
    pub tt_seconds: f64,
    pub level: ContactLevel,
    pub kind: ContactKind,
    /// Signed distance from the requested level, in degrees.
    pub residual_deg: f64,
    pub motion: Option<Motion>,
}

#[derive(Debug, PartialEq)]
pub struct TransitSearch {
    pub windows: Vec<TransitWindow>,
    pub contacts: Vec<Contact>,
    /// Maximum sampling interval, not a proof of root isolation.
    pub sample_step_seconds: f64,
}

#[derive(Clone, Copy)]
struct Point {
    tt: f64,
    value: f64,
}

fn point(
    evaluate: &impl Fn(f64) -> Result<f64, TransitError>,
    tt: f64,
) -> Result<Point, TransitError> {
    let value = evaluate(tt)?;
    if !value.is_finite() {
        return Err(TransitError::InvalidSample);
    }
    Ok(Point { tt, value })
}

fn extremum(
    evaluate: &impl Fn(f64) -> Result<f64, TransitError>,
    mut lo: f64,
    mut hi: f64,
    minimum: bool,
) -> Result<Point, TransitError> {
    // Refine a sampled reversal, including the cusps at conjunction/opposition.
    for _ in 0..96 {
        if hi - lo <= EXTREMUM_TIME_LIMIT {
            return point(evaluate, f64::midpoint(lo, hi));
        }
        let third = (hi - lo) / 3.0;
        let a = point(evaluate, lo + third)?;
        let b = point(evaluate, hi - third)?;
        if a.tt <= lo || b.tt >= hi || a.tt >= b.tt {
            return Err(TransitError::NoConvergence);
        }
        if (a.value < b.value) == minimum {
            hi = b.tt;
        } else {
            lo = a.tt;
        }
    }
    Err(TransitError::NoConvergence)
}

fn crossing(
    evaluate: &impl Fn(f64) -> Result<f64, TransitError>,
    mut lo: Point,
    mut hi: Point,
    level: f64,
) -> Result<Point, TransitError> {
    for _ in 0..96 {
        let middle = point(evaluate, f64::midpoint(lo.tt, hi.tt))?;
        let residual = middle.value - level;
        if residual == 0.0 || (hi.tt - lo.tt <= TIME_LIMIT && residual.abs() <= ANGLE_LIMIT) {
            return Ok(middle);
        }
        if middle.tt <= lo.tt || middle.tt >= hi.tt {
            return Err(TransitError::NoConvergence);
        }
        if (lo.value < level) == (middle.value < level) {
            lo = middle;
        } else {
            hi = middle;
        }
    }
    Err(TransitError::NoConvergence)
}

fn validate(query: TransitQuery) -> Result<(), TransitError> {
    if !(0.0..360.0).contains(&query.natal_deg)
        || !(0.0..=180.0).contains(&query.aspect_deg)
        || !(0.0..=10.0).contains(&query.orb_deg)
        || query.orb_deg == 0.0
        || !query.start_tt.is_finite()
        || !query.end_tt.is_finite()
        || query.end_tt <= query.start_tt
        || query.end_tt - query.start_tt > MAX_SPAN_SECONDS
    {
        return Err(TransitError::InvalidQuery);
    }
    Ok(())
}

fn add_contact(
    contacts: &mut Vec<Contact>,
    sample: Point,
    level: f64,
    label: ContactLevel,
    kind: ContactKind,
) {
    contacts.push(Contact {
        tt_seconds: sample.tt,
        level: label,
        kind,
        residual_deg: sample.value - level,
        motion: None,
    });
}

fn sample_points(
    query: TransitQuery,
    evaluate: &impl Fn(f64) -> Result<f64, TransitError>,
) -> Result<(Vec<Point>, Vec<Point>), TransitError> {
    let mut samples = vec![point(evaluate, query.start_tt)?];
    let mut tt = query.start_tt;
    // Extra near-edge samples reduce the chance of missing a reversal close to a requested endpoint.
    let edge = (query.end_tt - query.start_tt).min(1.0) / 2.0;
    if query.start_tt + edge > query.start_tt {
        samples.push(point(evaluate, query.start_tt + edge)?);
    }
    for _ in 0..35_040 {
        if tt >= query.end_tt {
            break;
        }
        let next = (tt + STEP_SECONDS).min(query.end_tt);
        if next <= tt {
            return Err(TransitError::NoConvergence);
        }
        samples.push(point(evaluate, next)?);
        tt = next;
    }
    if tt < query.end_tt {
        return Err(TransitError::NoConvergence);
    }
    if query.end_tt - edge < query.end_tt {
        samples.push(point(evaluate, query.end_tt - edge)?);
    }
    samples.sort_by(|a, b| a.tt.total_cmp(&b.tt));
    samples.dedup_by(|a, b| a.tt.total_cmp(&b.tt).is_eq());
    let mut turns = Vec::new();
    for triple in samples.windows(3) {
        let [a, b, c] = triple else {
            return Err(TransitError::InvalidSample);
        };
        if (b.value - a.value).abs() > 90.0 || (c.value - b.value).abs() > 90.0 {
            continue;
        }
        let minimum =
            b.value <= a.value && b.value <= c.value && (b.value < a.value || b.value < c.value);
        let maximum =
            b.value >= a.value && b.value >= c.value && (b.value > a.value || b.value > c.value);
        if minimum || maximum {
            turns.push(extremum(evaluate, a.tt, c.tt, minimum)?);
        }
    }
    Ok((samples, turns))
}

fn build_windows(
    query: TransitQuery,
    evaluate: &impl Fn(f64) -> Result<f64, TransitError>,
    contacts: &[Contact],
    mut boundaries: Vec<f64>,
) -> Result<Vec<TransitWindow>, TransitError> {
    boundaries.sort_by(f64::total_cmp);
    boundaries.dedup_by(|a, b| a.total_cmp(b).is_eq());
    let uncertain = |start: f64, end: f64| {
        contacts.iter().any(|contact| {
            contact.kind == ContactKind::TangentCandidate
                && contact.level != ContactLevel::Exact
                && start - STEP_SECONDS <= contact.tt_seconds
                && contact.tt_seconds <= end + STEP_SECONDS
        })
    };
    let mut windows: Vec<TransitWindow> = Vec::new();
    for pair in boundaries.windows(2) {
        let [start, end] = pair else {
            return Err(TransitError::InvalidSample);
        };
        let middle = point(evaluate, f64::midpoint(*start, *end))?;
        if middle.value.abs() <= query.orb_deg {
            if let Some(last) = windows.last_mut() {
                if last.end_tt.total_cmp(start).is_eq() {
                    last.end_tt = *end;
                    last.end_clipped = end.total_cmp(&query.end_tt).is_eq();
                    last.uncertain |= uncertain(*start, *end);
                    continue;
                }
            }
            windows.push(TransitWindow {
                start_tt: *start,
                end_tt: *end,
                start_clipped: start.total_cmp(&query.start_tt).is_eq(),
                end_clipped: end.total_cmp(&query.end_tt).is_eq(),
                uncertain: uncertain(*start, *end),
            });
        }
    }
    Ok(windows)
}

fn scan(
    query: TransitQuery,
    evaluate: impl Fn(f64) -> Result<f64, TransitError>,
) -> Result<TransitSearch, TransitError> {
    validate(query)?;
    let (mut samples, turns) = sample_points(query, &evaluate)?;
    let mut contacts = Vec::new();
    let mut boundaries = vec![query.start_tt, query.end_tt];
    let levels = [
        (-query.orb_deg, ContactLevel::LowerOrb),
        (0.0, ContactLevel::Exact),
        (query.orb_deg, ContactLevel::UpperOrb),
    ];
    // A close extremum is explicitly a candidate, not a certified exact contact.
    for turn in &turns {
        boundaries.push(turn.tt);
        for (level, label) in levels {
            if (turn.value - level).abs() <= ANGLE_LIMIT {
                add_contact(
                    &mut contacts,
                    *turn,
                    level,
                    label,
                    ContactKind::TangentCandidate,
                );
            }
        }
    }
    samples.extend(turns);
    samples.sort_by(|a, b| a.tt.total_cmp(&b.tt));
    samples.dedup_by(|a, b| a.tt.total_cmp(&b.tt).is_eq());
    for (level, label) in levels {
        for pair in samples.windows(2) {
            let [a, b] = pair else {
                return Err(TransitError::InvalidSample);
            };
            if (b.value - a.value).abs() > 90.0 {
                // Antipodal discontinuity of signed conjunction/opposition residual.
                continue;
            }
            let left = a.value - level;
            let right = b.value - level;
            if left != 0.0 && right != 0.0 && left.is_sign_positive() != right.is_sign_positive() {
                let root = crossing(&evaluate, *a, *b, level)?;
                add_contact(&mut contacts, root, level, label, ContactKind::Crossing);
                if label != ContactLevel::Exact {
                    boundaries.push(root.tt);
                }
            }
        }
        // Handle exact sampled roots without duplicating interval endpoints.
        for triple in samples.windows(3) {
            let [a, b, c] = triple else {
                return Err(TransitError::InvalidSample);
            };
            if b.value - level == 0.0 {
                let kind = if (a.value < level && c.value > level)
                    || (a.value > level && c.value < level)
                {
                    ContactKind::Crossing
                } else {
                    ContactKind::TangentCandidate
                };
                add_contact(&mut contacts, *b, level, label, kind);
                if label != ContactLevel::Exact {
                    boundaries.push(b.tt);
                }
            }
        }
        for endpoint in [samples.first(), samples.last()].into_iter().flatten() {
            if (endpoint.value - level).abs() <= ANGLE_LIMIT {
                add_contact(
                    &mut contacts,
                    *endpoint,
                    level,
                    label,
                    ContactKind::Endpoint,
                );
            }
        }
    }
    contacts.sort_by(|a, b| a.tt_seconds.total_cmp(&b.tt_seconds));
    contacts.dedup_by(|a, b| {
        a.level == b.level && a.kind == b.kind && a.tt_seconds.total_cmp(&b.tt_seconds).is_eq()
    });
    let windows = build_windows(query, &evaluate, &contacts, boundaries)?;
    Ok(TransitSearch {
        windows,
        contacts,
        sample_step_seconds: STEP_SECONDS,
    })
}

/// Search tropical, geocentric transits to one fixed natal longitude.
///
/// Samples at most one hour apart, refines local extrema and both orb
/// boundaries, and reports exact crossings separately from tangent candidates.
/// Windows are clipped to the requested interval. Zero-duration or near-tangent
/// contacts are candidates, not fabricated positive-duration windows.
/// The sampling assumption does not certify absence of sub-grid reversals.
/// No sidereal, civil-time, or unknown-birth-time policy is implied.
///
/// # Errors
/// Invalid inputs, unavailable ephemeris states or nonconvergent refinement.
pub fn search_transits(
    kernel: &Kernel<'_>,
    query: TransitQuery,
) -> Result<TransitSearch, TransitError> {
    let longitude = |tt| -> Result<f64, TransitError> {
        let epoch = DynamicalEpoch::from_tt_seconds(tt)?;
        Ok(apparent_position(kernel, query.target, epoch)?.longitude_deg)
    };
    let mut result = scan(query, |tt| {
        let lon = longitude(tt)?;
        // At conjunction/opposition the unsigned distance has a cusp. Use its
        // smooth local signed form, but not the antipodal branch discontinuity.
        if query.aspect_deg == 0.0 || (query.aspect_deg - 180.0).abs() <= f64::EPSILON {
            let distance = signed_angle(lon - query.natal_deg - query.aspect_deg);
            Ok(distance)
        } else {
            Ok(angular_distance(lon, query.natal_deg) - query.aspect_deg)
        }
    })?;
    for contact in &mut result.contacts {
        let before = longitude(contact.tt_seconds - 60.0)?;
        let after = longitude(contact.tt_seconds + 60.0)?;
        let rate = signed_angle(after - before) * 720.0;
        contact.motion = Some(if rate.abs() <= 1e-6 {
            Motion::Stationary
        } else if rate > 0.0 {
            Motion::Direct
        } else {
            Motion::Retrograde
        });
    }
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;

    const fn query(orb: f64) -> TransitQuery {
        TransitQuery {
            target: 199,
            natal_deg: 0.0,
            aspect_deg: 90.0,
            orb_deg: orb,
            start_tt: 0.0,
            end_tt: 36_000.0,
        }
    }

    #[test]
    fn repeated_contacts_and_separate_windows() -> Result<(), Box<dyn std::error::Error>> {
        let result = scan(query(0.1), |tt| {
            let x = tt / 3600.0;
            Ok((x - 2.0) * (x - 5.0) * (x - 8.0) / 10.0)
        })
        .map_err(|error| format!("{error:?}"))?;
        check_eq!(result.windows.len(), 3);
        check_eq!(
            result
                .contacts
                .iter()
                .filter(|c| c.level == ContactLevel::Exact && c.kind == ContactKind::Crossing)
                .count(),
            3
        );
        Ok(())
    }

    #[test]
    fn three_exact_contacts_in_one_continuous_window() -> Result<(), Box<dyn std::error::Error>> {
        let result = scan(query(1.1), |tt| {
            let x = tt / 3600.0;
            Ok((x - 2.0) * (x - 5.0) * (x - 8.0) / 10.0)
        })
        .map_err(|error| format!("{error:?}"))?;
        let [window] = result.windows.as_slice() else {
            return Err("expected one continuous window".into());
        };
        check!(!window.start_clipped && !window.end_clipped && !window.uncertain);
        let exact: Vec<_> = result
            .contacts
            .iter()
            .filter(|c| c.level == ContactLevel::Exact)
            .collect();
        let [first, second, third] = exact.as_slice() else {
            return Err("expected three exact contacts in the same window".into());
        };
        for contact in [first, second, third] {
            check_eq!(contact.kind, ContactKind::Crossing);
            check!(window.start_tt < contact.tt_seconds && contact.tt_seconds < window.end_tt);
        }
        check!((first.tt_seconds - 7200.0).abs() <= TIME_LIMIT);
        check!((second.tt_seconds - 18_000.0).abs() <= TIME_LIMIT);
        check!((third.tt_seconds - 28_800.0).abs() <= TIME_LIMIT);
        Ok(())
    }

    #[test]
    fn tangent_and_subgrid_window() -> Result<(), Box<dyn std::error::Error>> {
        let tangent = scan(query(1.0), |tt| {
            let x = tt / 3600.0 - 4.25;
            Ok(x.mul_add(x, 1.0))
        })
        .map_err(|error| format!("{error:?}"))?;
        check!(tangent.windows.is_empty());
        check!(tangent
            .contacts
            .iter()
            .any(|c| c.level == ContactLevel::UpperOrb && c.kind == ContactKind::TangentCandidate));
        let narrow = scan(query(0.001), |tt| Ok((tt / 3600.0 - 4.25).powi(2)))
            .map_err(|error| format!("{error:?}"))?;
        check_eq!(narrow.windows.len(), 1);
        check!(narrow
            .contacts
            .iter()
            .any(|c| c.level == ContactLevel::Exact && c.kind == ContactKind::TangentCandidate));
        Ok(())
    }

    #[test]
    fn clipped_and_invalid() -> Result<(), Box<dyn std::error::Error>> {
        let result = scan(query(1.0), |_| Ok(0.5)).map_err(|error| format!("{error:?}"))?;
        check_eq!(
            result.windows,
            vec![TransitWindow {
                start_tt: 0.0,
                end_tt: 36_000.0,
                start_clipped: true,
                end_clipped: true,
                uncertain: false
            }]
        );
        check_eq!(
            scan(query(0.0), |_| Ok(0.0)),
            Err(TransitError::InvalidQuery)
        );
        check_eq!(
            scan(query(1.0), |_| Ok(f64::NAN)),
            Err(TransitError::InvalidSample)
        );
        Ok(())
    }
}
