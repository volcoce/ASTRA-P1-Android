//! Offline research provider for daily IERS Bulletin A EOP.
//!
//! No network, extrapolation or production integration.
use crate::contract::UtcInstant;
use crate::jpl_time::{from_utc, Epoch, Estimate, Evidence, Offset, Rotation};
use crate::time_scales::known_tt_minus_utc_seconds;

const DAY_MS: i64 = 86_400_000;
const UNIX_MJD: i64 = 40_587;
const MAX_BYTES: usize = 8_000_000;
const MAX_ROWS: usize = 100_000;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum EopError {
    Format,
    Coverage,
    Gap,
    UnknownUtcOffset,
    PredictionForbidden,
    Time,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Quality {
    Observed,
    Predicted,
}

impl Quality {
    fn parse(value: &str) -> Result<Self, EopError> {
        match value {
            "I" => Ok(Self::Observed),
            "P" => Ok(Self::Predicted),
            _ => Err(EopError::Format),
        }
    }

    fn combine(self, other: Self) -> Self {
        if self == Self::Predicted || other == Self::Predicted {
            Self::Predicted
        } else {
            Self::Observed
        }
    }
}

/// A source value and its published error magnitude, in the same units.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Parameter {
    pub value: f64,
    pub source_error: Option<f64>,
    pub quality: Quality,
}

impl Parameter {
    fn parse(
        value: &str,
        error: &str,
        quality: Quality,
        limit: f64,
    ) -> Result<Option<Self>, EopError> {
        if value.is_empty() {
            return if error.is_empty() {
                Ok(None)
            } else {
                Err(EopError::Format)
            };
        }
        let value = number(value)?;
        let source_error = if error.is_empty() {
            None
        } else {
            Some(number(error)?)
        };
        if value.abs() > limit || source_error.is_some_and(|e| e < 0.0 || e > limit) {
            return Err(EopError::Format);
        }
        Ok(Some(Self {
            value,
            source_error,
            quality,
        }))
    }

    fn interpolate(self, other: Self, fraction: f64) -> Self {
        Self {
            value: blend(self.value, other.value, fraction),
            // Envelope of published endpoint error magnitudes, not a bound
            // on true subdaily behavior. Unknown endpoint errors stay unknown.
            source_error: self
                .source_error
                .zip(other.source_error)
                .map(|(a, b)| a.max(b)),
            quality: self.quality.combine(other.quality),
        }
    }
}

fn number(value: &str) -> Result<f64, EopError> {
    let n: f64 = value.parse().map_err(|_| EopError::Format)?;
    if n.is_finite() {
        Ok(n)
    } else {
        Err(EopError::Format)
    }
}

fn blend(a: f64, b: f64, f: f64) -> f64 {
    (b - a).mul_add(f, a)
}

fn optional(a: Option<Parameter>, b: Option<Parameter>, f: f64) -> Option<Parameter> {
    a.zip(b).map(|(x, y)| x.interpolate(y, f))
}

fn midnight(mjd: i64) -> Result<UtcInstant, EopError> {
    let ms = mjd
        .checked_sub(UNIX_MJD)
        .and_then(|d| d.checked_mul(DAY_MS))
        .ok_or(EopError::Format)?;
    UtcInstant::new(ms).map_err(|_| EopError::Format)
}

fn tai(at: UtcInstant) -> Result<f64, EopError> {
    known_tt_minus_utc_seconds(at)
        .map(|v| v - 32.184)
        .ok_or(EopError::UnknownUtcOffset)
}

/// Bulletin A parameters: arcsec x/y, seconds DUT1, mas dX/dY, ms LOD.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Values {
    pub x: Parameter,
    pub y: Parameter,
    pub dut1: Parameter,
    pub dx: Option<Parameter>,
    pub dy: Option<Parameter>,
    pub lod: Option<Parameter>,
}

#[derive(Clone, Copy, Debug)]
struct Row {
    mjd: i64,
    at: UtcInstant,
    values: Values,
}

impl Row {
    #[expect(
        clippy::similar_names,
        reason = "Fixed IERS field names distinguish dX/dY and their errors"
    )]
    fn parse(line: &str) -> Result<Self, EopError> {
        let fields: Vec<_> = line.split(',').collect();
        let [mjd, pm, ut, nut, x, xe, y, ye, d, de, dx, dxe, dy, dye, lod, lode] =
            fields.as_slice()
        else {
            return Err(EopError::Format);
        };
        let mjd = mjd.parse().map_err(|_| EopError::Format)?;
        let at = midnight(mjd)?;
        let pm = Quality::parse(pm)?;
        let ut = Quality::parse(ut)?;
        let nut = if nut.is_empty() && dx.is_empty() && dy.is_empty() {
            None
        } else {
            Some(Quality::parse(nut)?)
        };
        let pair = |v, e, limit| match nut {
            Some(q) => Parameter::parse(v, e, q, limit),
            None if v.is_empty() && e.is_empty() => Ok(None),
            None => Err(EopError::Format),
        };
        let values = Values {
            x: Parameter::parse(x, xe, pm, 10.0)?.ok_or(EopError::Format)?,
            y: Parameter::parse(y, ye, pm, 10.0)?.ok_or(EopError::Format)?,
            dut1: Parameter::parse(d, de, ut, 10.0)?.ok_or(EopError::Format)?,
            dx: pair(*dx, *dxe, 1000.0)?,
            dy: pair(*dy, *dye, 1000.0)?,
            lod: Parameter::parse(lod, lode, ut, 1000.0)?,
        };
        Ok(Self { mjd, at, values })
    }
}

/// Explicit policy for predicted values, including mixed observed/predicted intervals.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Policy {
    ObservedOnly,
    AllowPrediction,
}

/// Explicit experimental interpolation selection. The default stays linear.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Interpolation {
    Linear,
    /// Four consecutive nodes for x, y, UT1 and LOD; dX/dY stay linear.
    MixedLagrange4,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Sample<'a> {
    at: UtcInstant,
    version: &'a str,
    left_mjd: i64,
    right_mjd: i64,
    interpolation: Interpolation,
    values: Values,
}

impl<'a> Sample<'a> {
    #[must_use]
    pub const fn at(self) -> UtcInstant {
        self.at
    }

    #[must_use]
    pub const fn version(self) -> &'a str {
        self.version
    }

    #[must_use]
    pub const fn left_mjd(self) -> i64 {
        self.left_mjd
    }

    #[must_use]
    pub const fn right_mjd(self) -> i64 {
        self.right_mjd
    }

    /// Actual method; exact daily rows use the original linear-path evidence.
    /// For mixed interpolation the outer source dates are one day before
    /// `left_mjd` and one day after `right_mjd`. No gap or fallback is allowed.
    #[must_use]
    pub const fn interpolation(self) -> Interpolation {
        self.interpolation
    }

    #[must_use]
    pub const fn values(self) -> Values {
        self.values
    }

    #[must_use]
    pub const fn is_interpolated(self) -> bool {
        self.left_mjd != self.right_mjd
    }

    /// Convert using this sample at its own epoch. Interpolation error is
    /// unknown, so total UT1 uncertainty is unknown for interpolated rows.
    /// The separate published-error envelope remains available in values.
    ///
    /// # Errors
    /// Invalid derived time or unsupported UTC.
    pub fn epoch(self) -> Result<Epoch<'a>, EopError> {
        let d = self.values.dut1;
        let uncertainty = if self.is_interpolated() {
            None
        } else {
            d.source_error
        };
        let evidence = match d.quality {
            Quality::Observed => Evidence::Observed,
            Quality::Predicted => Evidence::Prediction,
        };
        let offset = Offset {
            value: Estimate::new(d.value, uncertainty).map_err(|_| EopError::Time)?,
            evidence,
            source: self.version,
        };
        from_utc(self.at, None, Rotation::Dut1(offset)).map_err(|_| EopError::Time)
    }
}

/// Versioned normalized daily snapshot. Missing dates are allowed but never bridged.
pub struct Provider<'a> {
    version: &'a str,
    rows: Vec<Row>,
}

impl<'a> Provider<'a> {
    /// Parse the normalized v1 format; no implicit refresh or sorting.
    ///
    /// # Errors
    /// Invalid schema, version, values, order or resource bounds.
    pub fn parse(data: &'a str) -> Result<Self, EopError> {
        if data.len() > MAX_BYTES {
            return Err(EopError::Format);
        }
        let mut lines = data.lines();
        let (schema, version) = lines
            .next()
            .and_then(|l| l.split_once(','))
            .ok_or(EopError::Format)?;
        if schema != "astra-eop-v1"
            || version.is_empty()
            || version.len() > 160
            || !version
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.'))
        {
            return Err(EopError::Format);
        }
        let mut rows: Vec<Row> = Vec::new();
        for line in lines {
            if rows.len() >= MAX_ROWS {
                return Err(EopError::Format);
            }
            let row = Row::parse(line)?;
            if rows.last().is_some_and(|r| r.mjd >= row.mjd) {
                return Err(EopError::Format);
            }
            rows.push(row);
        }
        if rows.is_empty() {
            return Err(EopError::Format);
        }
        Ok(Self { version, rows })
    }

    #[must_use]
    pub const fn version(&self) -> &str {
        self.version
    }

    /// Sample an ordinary UTC instant. Interpolate UT1-TAI on a continuous
    /// SI-second axis, then restore the applicable UTC offset.
    ///
    /// # Errors
    /// Coverage, missing day, unconfirmed leap offset or forbidden prediction.
    pub fn sample(&self, at: UtcInstant, policy: Policy) -> Result<Sample<'_>, EopError> {
        self.sample_with_interpolation(at, policy, Interpolation::Linear)
    }

    /// Explicit interpolation; mixed mode requires both outer days even
    /// when the central interval is valid. Exact rows are unchanged.
    ///
    /// For cubic fields, published error magnitudes are the maximum of
    /// all four source magnitudes (unknown if any missing), not a weighted
    /// bound or physical uncertainty. Negative weights can amplify errors.
    /// Missing optional cubic LOD remains absent. dX/dY use the two
    /// central rows only, with their original quality and error rules.
    ///
    /// # Errors
    /// Coverage, gap, unconfirmed UTC, invalid interpolant or forbidden prediction.
    pub fn sample_with_interpolation(
        &self,
        at: UtcInstant,
        policy: Policy,
        interpolation: Interpolation,
    ) -> Result<Sample<'_>, EopError> {
        let count = self.rows.partition_point(|r| r.at <= at);
        let left = self
            .rows
            .get(count.checked_sub(1).ok_or(EopError::Coverage)?)
            .ok_or(EopError::Coverage)?;
        let (right, values, actual) = if left.at == at {
            tai(at)?;
            (left, left.values, Interpolation::Linear)
        } else {
            let right = self.rows.get(count).ok_or(EopError::Coverage)?;
            if left.mjd.checked_add(1) != Some(right.mjd) {
                return Err(EopError::Gap);
            }
            let values = match interpolation {
                Interpolation::Linear => interpolate(*left, *right, at)?,
                Interpolation::MixedLagrange4 => {
                    let before = self
                        .rows
                        .get(count.checked_sub(2).ok_or(EopError::Coverage)?)
                        .ok_or(EopError::Coverage)?;
                    let after = self
                        .rows
                        .get(count.checked_add(1).ok_or(EopError::Coverage)?)
                        .ok_or(EopError::Coverage)?;
                    if before.mjd.checked_add(1) != Some(left.mjd)
                        || right.mjd.checked_add(1) != Some(after.mjd)
                    {
                        return Err(EopError::Gap);
                    }
                    interpolate_mixed([before, left, right, after], at)?
                }
            };
            (right, values, interpolation)
        };
        if policy == Policy::ObservedOnly
            && [
                Some(values.x),
                Some(values.y),
                Some(values.dut1),
                values.dx,
                values.dy,
                values.lod,
            ]
            .into_iter()
            .flatten()
            .any(|v| v.quality == Quality::Predicted)
        {
            return Err(EopError::PredictionForbidden);
        }
        Ok(Sample {
            at,
            version: self.version,
            left_mjd: left.mjd,
            right_mjd: right.mjd,
            interpolation: actual,
            values,
        })
    }
}

fn interpolate(left: Row, right: Row, at: UtcInstant) -> Result<Values, EopError> {
    let tai_left = tai(left.at)?;
    let tai_right = tai(right.at)?;
    let current = tai(at)?;
    let elapsed = (at.unix_ms_f64() - left.at.unix_ms_f64()) / 1000.0 + current - tai_left;
    let span = (right.at.unix_ms_f64() - left.at.unix_ms_f64()) / 1000.0 + tai_right - tai_left;
    let f = elapsed / span;
    if !(0.0..=1.0).contains(&f) || span <= 0.0 {
        return Err(EopError::Time);
    }
    let first = left.values;
    let last = right.values;
    let mut dut1 = first.dut1.interpolate(last.dut1, f);
    dut1.value = blend(first.dut1.value - tai_left, last.dut1.value - tai_right, f) + current;
    Ok(Values {
        x: first.x.interpolate(last.x, f),
        y: first.y.interpolate(last.y, f),
        dut1,
        dx: optional(first.dx, last.dx, f),
        dy: optional(first.dy, last.dy, f),
        lod: optional(first.lod, last.lod, f),
    })
}

fn cubic_parameter(
    parameters: [Parameter; 4],
    weights: [f64; 4],
    offsets: [f64; 4],
    restore: f64,
    limit: f64,
) -> Result<Parameter, EopError> {
    let value = parameters
        .into_iter()
        .zip(weights)
        .zip(offsets)
        .map(|((p, w), offset)| (p.value - offset) * w)
        .sum::<f64>()
        + restore;
    if !value.is_finite() || value.abs() > limit {
        return Err(EopError::Time);
    }
    Ok(Parameter {
        value,
        source_error: parameters
            .into_iter()
            .try_fold(0.0_f64, |maximum, p| Some(maximum.max(p.source_error?))),
        quality: parameters
            .into_iter()
            .fold(Quality::Observed, |quality, p| quality.combine(p.quality)),
    })
}

fn cubic_weights([a, b, c, d]: [f64; 4]) -> Result<[f64; 4], EopError> {
    if !(a < b && b < 0.0 && 0.0 < c && c < d) {
        return Err(EopError::Time);
    }
    // Coordinates are SI seconds relative to the target, at zero.
    let weight = |node: f64, others: [f64; 3]| {
        others
            .into_iter()
            .map(|other| -other / (node - other))
            .product::<f64>()
    };
    Ok([
        weight(a, [b, c, d]),
        weight(b, [a, c, d]),
        weight(c, [a, b, d]),
        weight(d, [a, b, c]),
    ])
}

fn interpolate_mixed(rows: [&Row; 4], at: UtcInstant) -> Result<Values, EopError> {
    let [first, left, right, last] = rows;
    let [a, b, c, d] = rows.map(|row| tai(row.at));
    let offsets = [a?, b?, c?, d?];
    let [a, b, c, d] = offsets;
    let current = tai(at)?;
    let seconds =
        |row: &Row, offset| (row.at.unix_ms_f64() - at.unix_ms_f64()) / 1000.0 + offset - current;
    let weights = cubic_weights([
        seconds(first, a),
        seconds(left, b),
        seconds(right, c),
        seconds(last, d),
    ])?;
    let mut result = interpolate(*left, *right, at)?;
    let cubic = |parameters, limit| cubic_parameter(parameters, weights, [0.0; 4], 0.0, limit);
    result.x = cubic(rows.map(|row| row.values.x), 10.0)?;
    result.y = cubic(rows.map(|row| row.values.y), 10.0)?;
    result.dut1 = cubic_parameter(
        rows.map(|row| row.values.dut1),
        weights,
        offsets,
        current,
        10.0,
    )?;
    result.lod = match rows.map(|row| row.values.lod) {
        [Some(a), Some(b), Some(c), Some(d)] => Some(cubic([a, b, c, d], 1000.0)?),
        _ => None,
    };
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;
    const DATA: &str = include_str!("../../../tests/fixtures/jpl-eop-selected.csv");

    fn provider() -> Result<Provider<'static>, String> {
        Provider::parse(DATA).map_err(|e| format!("{e:?}"))
    }

    fn at(mjd: i64, offset: i64) -> Result<UtcInstant, String> {
        let start = midnight(mjd).map_err(|e| format!("{e:?}"))?;
        UtcInstant::new(start.unix_ms().checked_add(offset).ok_or("time")?)
            .map_err(|e| format!("{e:?}"))
    }

    #[test]
    fn leap_interpolation_and_exact_evidence() -> Result<(), String> {
        let p = provider()?;
        let start = p
            .sample(at(57_753, 0)?, Policy::ObservedOnly)
            .map_err(|e| format!("{e:?}"))?;
        let middle = p
            .sample(at(57_753, 43_200_000)?, Policy::ObservedOnly)
            .map_err(|e| format!("{e:?}"))?;
        let end = p
            .sample(at(57_754, 0)?, Policy::ObservedOnly)
            .map_err(|e| format!("{e:?}"))?;
        check_eq!(start.values.dut1.value, -0.407_760_1);
        check_eq!(end.values.dut1.value, 0.591_282_1);
        check!((middle.values.dut1.value + 0.408_239).abs() < 0.000_001);
        check_eq!(middle.values.dut1.source_error, Some(0.000_007_8));
        check!(middle.is_interpolated());
        check_eq!(
            middle
                .epoch()
                .map_err(|e| format!("{e:?}"))?
                .ut1
                .ok_or("UT1")?
                .uncertainty(),
            None
        );
        check_eq!(
            start
                .epoch()
                .map_err(|e| format!("{e:?}"))?
                .ut1
                .ok_or("UT1")?
                .uncertainty(),
            Some(0.000_007_8)
        );
        Ok(())
    }

    #[test]
    fn prediction_missing_fields_and_coverage() -> Result<(), String> {
        let p = provider()?;
        let sample = p
            .sample(at(61_389, 43_200_000)?, Policy::AllowPrediction)
            .map_err(|e| format!("{e:?}"))?;
        check_eq!(sample.values.dut1.quality, Quality::Predicted);
        check_eq!(sample.values.lod, None);
        check_eq!(
            p.sample(at(61_389, 43_200_000)?, Policy::ObservedOnly),
            Err(EopError::PredictionForbidden)
        );
        check_eq!(
            p.sample(at(57_756, 0)?, Policy::AllowPrediction),
            Err(EopError::Gap)
        );
        check_eq!(
            p.sample(at(57_751, 0)?, Policy::AllowPrediction),
            Err(EopError::Coverage)
        );
        check_eq!(
            p.sample(at(61_406, 0)?, Policy::AllowPrediction),
            Err(EopError::UnknownUtcOffset)
        );
        check_eq!(
            p.sample(at(61_405, 1)?, Policy::AllowPrediction),
            Err(EopError::UnknownUtcOffset)
        );
        check_eq!(
            p.sample(at(61_407, 0)?, Policy::AllowPrediction),
            Err(EopError::Coverage)
        );
        Ok(())
    }

    #[test]
    fn mixed_stencil_and_exact_rows() -> Result<(), String> {
        let p = provider()?;
        let method = Interpolation::MixedLagrange4;
        let epoch = at(57_753, 0)?;
        check_eq!(
            p.sample(epoch, Policy::ObservedOnly),
            p.sample_with_interpolation(epoch, Policy::ObservedOnly, method)
        );
        let middle = p
            .sample_with_interpolation(at(57_753, 43_200_000)?, Policy::ObservedOnly, method)
            .map_err(|e| format!("{e:?}"))?;
        check_eq!(middle.interpolation(), method);
        check_eq!(middle.left_mjd(), 57_753);
        check_eq!(middle.right_mjd(), 57_754);
        check_eq!(middle.values().x.source_error, Some(0.000_052));
        check!((middle.values().dut1.value + 0.408_239).abs() < 0.000_1);
        let linear = p
            .sample(at(57_753, 43_200_000)?, Policy::ObservedOnly)
            .map_err(|e| format!("{e:?}"))?;
        check_eq!(middle.values().dx, linear.values().dx);
        check_eq!(middle.values().dy, linear.values().dy);
        check_eq!(
            middle
                .epoch()
                .map_err(|e| format!("{e:?}"))?
                .ut1
                .ok_or("UT1")?
                .uncertainty(),
            None
        );
        check_eq!(
            p.sample_with_interpolation(at(57_752, 1)?, Policy::ObservedOnly, method),
            Err(EopError::Coverage)
        );
        check_eq!(
            p.sample_with_interpolation(at(57_754, 1)?, Policy::ObservedOnly, method),
            Err(EopError::Gap)
        );
        Ok(())
    }

    #[test]
    fn mixed_outer_quality_and_missing_fields() -> Result<(), String> {
        let data = "astra-eop-v1,synthetic\n57752,P,I,I,0.08,,0.26,0.2,-0.4,0.1,0.01,0.1,-0.1,0.1,,\n57753,I,I,I,0.08,0.1,0.26,0.1,-0.4,0.1,0.01,0.1,-0.1,0.1,0.8,0.1\n57754,I,I,I,0.08,0.1,0.26,0.1,0.6,0.1,0.01,0.1,-0.1,0.1,0.8,0.1\n57755,I,I,I,0.08,0.1,0.26,0.1,0.6,0.1,0.01,0.1,-0.1,0.1,0.8,0.1\n";
        let p = Provider::parse(data).map_err(|e| format!("{e:?}"))?;
        let epoch = at(57_753, 43_200_000)?;
        let method = Interpolation::MixedLagrange4;
        check!(p.sample(epoch, Policy::ObservedOnly).is_ok());
        check_eq!(
            p.sample_with_interpolation(epoch, Policy::ObservedOnly, method),
            Err(EopError::PredictionForbidden)
        );
        let sample = p
            .sample_with_interpolation(epoch, Policy::AllowPrediction, method)
            .map_err(|e| format!("{e:?}"))?;
        check_eq!(sample.values().x.quality, Quality::Predicted);
        check_eq!(sample.values().x.source_error, None);
        check_eq!(sample.values().lod, None);
        check!((sample.values().dut1.value + 0.4).abs() < 1e-12);
        Ok(())
    }

    #[test]
    fn malformed_snapshot_fails_closed() -> Result<(), String> {
        for data in [
            "",
            "astra-eop-v2,x",
            "astra-eop-v1,",
            "astra-eop-v1,x",
            "astra-eop-v1,x\n57753,I,I,I,NaN,0.1,0.2,0.1,0.3,0.1,,,,,,",
            "astra-eop-v1,x\n57753,I,I,I,0.1,-0.1,0.2,0.1,0.3,0.1,,,,,,",
        ] {
            check!(Provider::parse(data).is_err());
        }
        let mut duplicate = DATA.to_owned();
        duplicate.push_str(DATA.lines().last().ok_or("last row")?);
        check!(Provider::parse(&duplicate).is_err());
        Ok(())
    }
}
