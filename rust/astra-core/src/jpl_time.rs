//! Experimental time conversion; no inferred historical or future UTC.
//!
//! Uniform epochs are seconds from the respective J2000 noon.
//! Ordinary UTC labels are POSIX milliseconds, not a continuous SI-second count.
use crate::contract::UtcInstant;
use crate::jpl_apparent_probe::DynamicalEpoch;
use crate::time_scales::known_tt_minus_utc_seconds;
use crate::J2000_UNIX_MS;

const MAX_SECONDS: f64 = 20_000_000_000.0;
const UTC_START: i64 = -315_619_200_000;
const UTC_1972: i64 = 63_072_000_000;
const UTC_END: i64 = 1_798_761_600_000;
const TT_TAI: f64 = 32.184;

// Effective MJD, base TAI-UTC, reference MJD, drift seconds/day.
// USNO tai-utc.dat / IAU SOFA dat historical UTC realization.
#[rustfmt::skip]
const DRIFT: &[(i32, f64, f64, f64)] = &[
    (36_934, 1.417_818, 37_300.0, 0.001_296),
    (37_300, 1.422_818, 37_300.0, 0.001_296),
    (37_512, 1.372_818, 37_300.0, 0.001_296),
    (37_665, 1.845_858, 37_665.0, 0.001_123_2),
    (38_334, 1.945_858, 37_665.0, 0.001_123_2),
    (38_395, 3.24013, 38_761.0, 0.001_296),
    (38_486, 3.34013, 38_761.0, 0.001_296),
    (38_639, 3.44013, 38_761.0, 0.001_296),
    (38_761, 3.54013, 38_761.0, 0.001_296),
    (38_820, 3.64013, 38_761.0, 0.001_296),
    (38_942, 3.74013, 38_761.0, 0.001_296),
    (39_004, 3.84013, 38_761.0, 0.001_296),
    (39_126, 4.31317, 39_126.0, 0.002_592),
    (39_887, 4.21317, 39_126.0, 0.002_592),
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TimeError {
    InvalidValue,
    UnsupportedUtc,
    ScenarioRequired,
    UnexpectedScenario,
    NotOrdinaryUtcMillisecond,
    DeletedUtcLabel,
    NoConvergence,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Estimate {
    seconds: f64,
    uncertainty: Option<f64>,
}

impl Estimate {
    /// Source-reported uncertainty magnitude, not necessarily a hard bound.
    /// None means unknown, not zero.
    ///
    /// # Errors
    /// Invalid or out-of-domain values.
    pub fn new(seconds: f64, uncertainty: Option<f64>) -> Result<Self, TimeError> {
        if !(-MAX_SECONDS..=MAX_SECONDS).contains(&seconds)
            || uncertainty.is_some_and(|u| !(0.0..=1_000_000.0).contains(&u))
        {
            return Err(TimeError::InvalidValue);
        }
        Ok(Self {
            seconds,
            uncertainty,
        })
    }

    #[must_use]
    pub const fn seconds(self) -> f64 {
        self.seconds
    }

    #[must_use]
    pub const fn uncertainty(self) -> Option<f64> {
        self.uncertainty
    }

    fn shift(self, offset: Self, sign: f64) -> Result<Self, TimeError> {
        Self::new(
            sign.mul_add(offset.seconds, self.seconds),
            self.uncertainty.zip(offset.uncertainty).map(|(a, b)| a + b),
        )
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Evidence {
    Conventional,
    Observed,
    HistoricalEstimate,
    Prediction,
    Scenario,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Offset<'a> {
    pub value: Estimate,
    pub evidence: Evidence,
    pub source: &'a str,
}

impl Offset<'_> {
    fn validate(self) -> Result<(), TimeError> {
        if self.source.trim().is_empty() || self.value.seconds.abs() > 1_000_000.0 {
            return Err(TimeError::InvalidValue);
        }
        Ok(())
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Rotation<'a> {
    Unavailable,
    DeltaT(Offset<'a>),
    Dut1(Offset<'a>),
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Epoch<'a> {
    pub utc: Option<UtcInstant>,
    pub tt: Estimate,
    /// Propagated input uncertainty only; separate from model/rounding error.
    pub tdb: Estimate,
    /// SOFA documents the DE405 comparison over 1950–2050, not outside it.
    pub tdb_in_reference_interval: bool,
    pub ut1: Option<Estimate>,
    pub tai_minus_utc: Option<Offset<'a>>,
    pub delta_t: Option<Estimate>,
    pub dut1: Option<Estimate>,
    pub rotation: Rotation<'a>,
}

fn exact(seconds: f64) -> Result<Estimate, TimeError> {
    Estimate::new(seconds, Some(0.0))
}

/// Convert explicit TT with optional Delta T evidence at that epoch.
/// # Errors
/// Invalid input or derived epoch.
pub fn from_tt(tt: Estimate, delta: Option<Offset<'_>>) -> Result<Epoch<'_>, TimeError> {
    if let Some(d) = delta {
        d.validate()?;
    }
    let epoch = DynamicalEpoch::from_tt_seconds(tt.seconds).map_err(|_| TimeError::InvalidValue)?;
    let ut1 = delta.map(|d| tt.shift(d.value, -1.0)).transpose()?;
    Ok(Epoch {
        utc: None,
        tt,
        tdb: Estimate::new(epoch.tdb_seconds, tt.uncertainty)?,
        tdb_in_reference_interval: (-1_577_880_000.0..=1_577_880_000.0).contains(&tt.seconds),
        ut1,
        tai_minus_utc: None,
        delta_t: delta.map(|d| d.value),
        dut1: None,
        rotation: delta.map_or(Rotation::Unavailable, Rotation::DeltaT),
    })
}

/// Convert historical/predicted UT1 using explicit Delta T evidence.
/// # Errors
/// Invalid input or derived epoch.
pub fn from_ut1(ut1: Estimate, delta: Offset<'_>) -> Result<Epoch<'_>, TimeError> {
    delta.validate()?;
    let mut epoch = from_tt(ut1.shift(delta.value, 1.0)?, Some(delta))?;
    epoch.ut1 = Some(ut1);
    Ok(epoch)
}

/// Invert the same geocentric TDB model, not an external time ephemeris.
/// # Errors
/// Invalid epoch or nonconvergence.
pub fn from_tdb(tdb: Estimate, delta: Option<Offset<'_>>) -> Result<Epoch<'_>, TimeError> {
    let mut tt = tdb.seconds;
    for _ in 0..8 {
        let computed = DynamicalEpoch::from_tt_seconds(tt).map_err(|_| TimeError::InvalidValue)?;
        let residual = tdb.seconds - computed.tdb_seconds;
        if residual.abs() <= 0.000_004 {
            let mut epoch = from_tt(Estimate::new(tt, tdb.uncertainty)?, delta)?;
            epoch.tdb = tdb;
            return Ok(epoch);
        }
        tt += residual;
    }
    Err(TimeError::NoConvergence)
}

#[expect(
    clippy::suboptimal_flops,
    reason = "Declared historical UTC drift formula"
)]
fn historical_offset(at: UtcInstant) -> Result<f64, TimeError> {
    let mjd = at.unix_ms_f64() / 1000.0 / 86_400.0 + 40_587.0;
    let count = DRIFT.partition_point(|&(effective, _, _, _)| f64::from(effective) <= mjd);
    let &(_, base, reference, rate) = DRIFT
        .get(count.checked_sub(1).ok_or(TimeError::UnsupportedUtc)?)
        .ok_or(TimeError::UnsupportedUtc)?;
    // A negative mini-leap deletes the final ordinary labels of the day.
    // Compare both drift expressions at the same following midnight.
    if let Some(&(effective, next_base, next_reference, next_rate)) = DRIFT.get(count) {
        let next_day = mjd.floor() + 1.0;
        if f64::from(effective) <= next_day {
            let old_end = base + (next_day - reference) * rate;
            let new_start = next_base + (next_day - next_reference) * next_rate;
            let deleted_ms = ((old_end - new_start) * 1000.0).round();
            let remaining_ms = 86_400_000.0 - at.unix_ms_f64().rem_euclid(86_400_000.0);
            if deleted_ms > 0.0 && remaining_ms <= deleted_ms {
                return Err(TimeError::DeletedUtcLabel);
            }
        }
    }
    Ok(base + (mjd - reference) * rate)
}

fn utc_offset(at: UtcInstant, scenario: Option<Offset<'_>>) -> Result<Offset<'_>, TimeError> {
    if at.unix_ms() < UTC_START {
        return Err(TimeError::UnsupportedUtc);
    }
    if at.unix_ms() >= UTC_END {
        let s = scenario.ok_or(TimeError::ScenarioRequired)?;
        s.validate()?;
        if s.evidence != Evidence::Scenario || s.value.seconds.fract() != 0.0 {
            return Err(TimeError::InvalidValue);
        }
        return Ok(s);
    }
    if scenario.is_some() {
        return Err(TimeError::UnexpectedScenario);
    }
    let seconds = if at.unix_ms() < UTC_1972 {
        historical_offset(at)?
    } else {
        known_tt_minus_utc_seconds(at).ok_or(TimeError::UnsupportedUtc)? - TT_TAI
    };
    Ok(Offset {
        value: exact(seconds)?,
        evidence: Evidence::Conventional,
        source: if at.unix_ms() < -283_996_800_000 {
            "IAU SOFA DAT; Explanatory Supplement (1992), section 2.58.1"
        } else if at.unix_ms() < UTC_1972 {
            "USNO tai-utc.dat; IERS historical TAI-UTC table"
        } else {
            "USNO tai-utc.dat; IERS C72"
        },
    })
}

/// Ordinary UTC label; pre-1960 refused, post-confirmation scenario required.
/// Rotation evidence is independent of the future leap-second scenario.
/// # Errors
/// Unsupported date, deleted historical UTC label, invalid offset or missing/unexpected scenario.
pub fn from_utc<'a>(
    at: UtcInstant,
    scenario: Option<Offset<'a>>,
    rotation: Rotation<'a>,
) -> Result<Epoch<'a>, TimeError> {
    let tai = utc_offset(at, scenario)?;
    let utc = exact((at.unix_ms_f64() - J2000_UNIX_MS) / 1000.0)?;
    let tt_offset = exact(TT_TAI)?.shift(tai.value, 1.0)?;
    let tt = utc.shift(tt_offset, 1.0)?;
    let mut epoch = from_tt(tt, None)?;
    epoch.utc = Some(at);
    epoch.tai_minus_utc = Some(tai);
    epoch.rotation = rotation;
    match rotation {
        Rotation::DeltaT(d) => {
            d.validate()?;
            epoch.delta_t = Some(d.value);
            epoch.ut1 = Some(tt.shift(d.value, -1.0)?);
            epoch.dut1 = Some(tt_offset.shift(d.value, -1.0)?);
        }
        Rotation::Dut1(d) => {
            d.validate()?;
            epoch.dut1 = Some(d.value);
            epoch.ut1 = Some(utc.shift(d.value, 1.0)?);
            epoch.delta_t = Some(tt_offset.shift(d.value, -1.0)?);
        }
        Rotation::Unavailable => {}
    }
    Ok(epoch)
}

/// Inverse for confirmed post-1972 ordinary UTC milliseconds only.
/// Leap-second labels and sub-millisecond instants are refused.
/// # Errors
/// Invalid epoch or no ordinary UTC millisecond within 2 microseconds.
pub fn known_utc_from_tt(tt: f64) -> Result<UtcInstant, TimeError> {
    exact(tt)?;
    for tai in 10..=37 {
        let offset = TT_TAI + f64::from(tai);
        let millis = (tt - offset).mul_add(1000.0, J2000_UNIX_MS).round();
        let Ok(at) = UtcInstant::from_unix_ms_f64(millis) else {
            continue;
        };
        let Some(known_offset) = known_tt_minus_utc_seconds(at) else {
            continue;
        };
        let recovered = (at.unix_ms_f64() - J2000_UNIX_MS) / 1000.0 + known_offset;
        if (recovered - tt).abs() <= 0.000_002 {
            return Ok(at);
        }
    }
    Err(TimeError::NotOrdinaryUtcMillisecond)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn at(ms: i64) -> Result<UtcInstant, String> {
        UtcInstant::new(ms).map_err(|e| format!("{e:?}"))
    }

    fn offset(s: f64, u: Option<f64>, evidence: Evidence) -> Result<Offset<'static>, String> {
        Ok(Offset {
            value: Estimate::new(s, u).map_err(|e| format!("{e:?}"))?,
            evidence,
            source: "synthetic regression",
        })
    }

    #[test]
    fn refuses_implicit_future_and_pre_utc() -> Result<(), String> {
        check_eq!(
            from_utc(at(-315_619_200_001)?, None, Rotation::Unavailable),
            Err(TimeError::UnsupportedUtc)
        );
        check_eq!(
            from_utc(at(UTC_END)?, None, Rotation::Unavailable),
            Err(TimeError::ScenarioRequired)
        );
        let current = from_utc(at(946_728_000_000)?, None, Rotation::Unavailable)
            .map_err(|e| format!("{e:?}"))?;
        check_eq!(current.tt.seconds(), 64.184);
        check_eq!(current.ut1, None);
        check_eq!(
            known_utc_from_tt(current.tt.seconds()),
            Ok(at(946_728_000_000)?)
        );
        let s = offset(37.0, None, Evidence::Scenario)?;
        check_eq!(
            from_utc(at(946_728_000_000)?, Some(s), Rotation::Unavailable),
            Err(TimeError::UnexpectedScenario)
        );
        let future =
            from_utc(at(UTC_END)?, Some(s), Rotation::Unavailable).map_err(|e| format!("{e:?}"))?;
        check_eq!(future.tt.uncertainty(), None);
        check_eq!(future.tdb.uncertainty(), None);
        check!(known_utc_from_tt(future.tt.seconds()).is_err());
        Ok(())
    }

    #[test]
    fn rotation_uncertainty_and_inverse() -> Result<(), String> {
        let input = exact(-3_155_716_800.0).map_err(|e| format!("{e:?}"))?;
        let delta = offset(-2.70, Some(0.07), Evidence::HistoricalEstimate)?;
        let historical = from_ut1(input, delta).map_err(|e| format!("{e:?}"))?;
        check_eq!(historical.utc, None);
        check_eq!(historical.ut1, Some(input));
        check_eq!(historical.tt.uncertainty(), Some(0.07));
        check!(!historical.tdb_in_reference_interval);
        let back = from_tdb(historical.tdb, Some(delta)).map_err(|e| format!("{e:?}"))?;
        check!((back.tt.seconds() - historical.tt.seconds()).abs() <= 0.000_004);
        let prediction = offset(69.97, Some(0.768), Evidence::Prediction)?;
        let s = offset(38.0, Some(2.0), Evidence::Scenario)?;
        let future = from_utc(
            at(1_893_456_000_000)?,
            Some(s),
            Rotation::DeltaT(prediction),
        )
        .map_err(|e| format!("{e:?}"))?;
        check_eq!(future.tt.uncertainty(), Some(2.0));
        check_eq!(future.ut1.ok_or("UT1")?.uncertainty(), Some(2.768));
        let dut1 = offset(0.2, Some(0.1), Evidence::Prediction)?;
        let direct = from_utc(at(1_893_456_000_000)?, Some(s), Rotation::Dut1(dut1))
            .map_err(|e| format!("{e:?}"))?;
        check_eq!(direct.ut1.ok_or("UT1")?.uncertainty(), Some(0.1));
        check_eq!(direct.delta_t.ok_or("Delta T")?.uncertainty(), Some(2.1));
        check!(Estimate::new(f64::NAN, None).is_err());
        check!(Estimate::new(0.0, Some(-1.0)).is_err());
        Ok(())
    }

    #[test]
    fn leap_gap_and_drift() -> Result<(), String> {
        let before = from_utc(at(1_483_228_799_999)?, None, Rotation::Unavailable)
            .map_err(|e| format!("{e:?}"))?;
        let after = from_utc(at(1_483_228_800_000)?, None, Rotation::Unavailable)
            .map_err(|e| format!("{e:?}"))?;
        check!((after.tt.seconds() - before.tt.seconds() - 1.001).abs() < 0.000_001);
        check_eq!(
            known_utc_from_tt(before.tt.seconds()),
            Ok(at(1_483_228_799_999)?)
        );
        check_eq!(
            known_utc_from_tt(after.tt.seconds()),
            Ok(at(1_483_228_800_000)?)
        );
        check_eq!(
            known_utc_from_tt(after.tt.seconds() - 0.5),
            Err(TimeError::NotOrdinaryUtcMillisecond)
        );
        let early =
            from_utc(at(UTC_START)?, None, Rotation::Unavailable).map_err(|e| format!("{e:?}"))?;
        check!(early.tai_minus_utc.is_some());
        Ok(())
    }

    #[test]
    fn rejects_deleted_historical_utc_labels() -> Result<(), String> {
        for (midnight, deleted_ms) in [(-265_680_000_000_i64, 50_i64), (-60_480_000_000, 100)] {
            let first_deleted = midnight.checked_sub(deleted_ms).ok_or("boundary")?;
            let last_valid = first_deleted.checked_sub(1).ok_or("boundary")?;
            let before = from_utc(at(last_valid)?, None, Rotation::Unavailable)
                .map_err(|e| format!("{e:?}"))?;
            let after = from_utc(at(midnight)?, None, Rotation::Unavailable)
                .map_err(|e| format!("{e:?}"))?;
            check!((after.tt.seconds() - before.tt.seconds() - 0.001).abs() < 0.000_002);
            for ms in first_deleted..midnight {
                check_eq!(
                    from_utc(at(ms)?, None, Rotation::Unavailable),
                    Err(TimeError::DeletedUtcLabel)
                );
            }
        }
        Ok(())
    }

}
