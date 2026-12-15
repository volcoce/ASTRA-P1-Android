//! Experimental UTC/TT conversion, independent of the legacy Delta T polynomial.
//!
//! Source: USNO tai-utc.dat and IERS Bulletin C 72 (2026-07-06).
//! Only the confirmed post-1972 UTC interval is covered. No extrapolation.

use crate::contract::UtcInstant;

const DAY_MS: i64 = 86_400_000;
const UNIX_EPOCH_MJD: i64 = 40_587;
const FIRST_MJD: i64 = 41_317; // 1972-01-01
const END_MJD: i64 = 61_406; // 2027-01-01, exclusive
const TT_MINUS_TAI_SECONDS: f64 = 32.184;

// Effective UTC midnight MJD and TAI-minus-UTC seconds. The USNO table
// supplies the effective dates (not the preceding leap insertion dates).
#[rustfmt::skip]
const TAI_UTC: &[(i64, i32)] = &[
    (41_317, 10),
    (41_499, 11),
    (41_683, 12),
    (42_048, 13),
    (42_413, 14),
    (42_778, 15),
    (43_144, 16),
    (43_509, 17),
    (43_874, 18),
    (44_239, 19),
    (44_786, 20),
    (45_151, 21),
    (45_516, 22),
    (46_247, 23),
    (47_161, 24),
    (47_892, 25),
    (48_257, 26),
    (48_804, 27),
    (49_169, 28),
    (49_534, 29),
    (50_083, 30),
    (50_630, 31),
    (51_179, 32),
    (53_736, 33),
    (54_832, 34),
    (56_109, 35),
    (57_204, 36),
    (57_754, 37),
];

/// Conventional TT - UTC in seconds, for ordinary POSIX milliseconds.
///
/// The inserted 23:59:60 itself is not representable by `UtcInstant`.
/// Outside the confirmed interval return None, never assume future offsets.
#[must_use]
pub fn known_tt_minus_utc_seconds(at: UtcInstant) -> Option<f64> {
    let mjd = at
        .unix_ms()
        .div_euclid(DAY_MS)
        .checked_add(UNIX_EPOCH_MJD)?;
    if !(FIRST_MJD..END_MJD).contains(&mjd) {
        return None;
    }
    let count = TAI_UTC.partition_point(|&(effective, _)| effective <= mjd);
    let &(_, offset) = TAI_UTC.get(count.checked_sub(1)?)?;
    Some(TT_MINUS_TAI_SECONDS + f64::from(offset))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn at_mjd(mjd: i64) -> Result<UtcInstant, String> {
        let millis = mjd
            .checked_sub(UNIX_EPOCH_MJD)
            .and_then(|days| days.checked_mul(DAY_MS))
            .ok_or("MJD fixture overflow")?;
        UtcInstant::new(millis).map_err(|error| format!("{error:?}"))
    }

    #[test]
    fn known_offsets_and_leap_boundaries() -> Result<(), Box<dyn std::error::Error>> {
        for (index, &(mjd, seconds)) in TAI_UTC.iter().enumerate() {
            let at = at_mjd(mjd)?;
            let before =
                UtcInstant::new(at.unix_ms().checked_sub(1).ok_or("UTC fixture overflow")?)
                    .map_err(|error| format!("{error:?}"))?;
            check_eq!(
                known_tt_minus_utc_seconds(at),
                Some(32.184 + f64::from(seconds))
            );
            let expected = if index == 0 {
                None
            } else {
                Some(32.184 + f64::from(seconds.checked_sub(1).ok_or("offset fixture overflow")?))
            };
            check_eq!(known_tt_minus_utc_seconds(before), expected);
        }
        // USNO: 1985-07-01 = JD 2446247.5, not 2446248.5.
        check_eq!(known_tt_minus_utc_seconds(at_mjd(46_246)?), Some(54.184));
        check_eq!(known_tt_minus_utc_seconds(at_mjd(46_247)?), Some(55.184));
        check_eq!(known_tt_minus_utc_seconds(at_mjd(51_544)?), Some(64.184));
        check_eq!(known_tt_minus_utc_seconds(at_mjd(61_119)?), Some(69.184));
        Ok(())
    }

    #[test]
    fn refuses_unconfirmed_or_pre_1972_utc() -> Result<(), Box<dyn std::error::Error>> {
        check_eq!(known_tt_minus_utc_seconds(at_mjd(FIRST_MJD - 1)?), None);
        let last = UtcInstant::new(
            at_mjd(END_MJD)?
                .unix_ms()
                .checked_sub(1)
                .ok_or("UTC fixture overflow")?,
        )
        .map_err(|error| format!("{error:?}"))?;
        check_eq!(known_tt_minus_utc_seconds(last), Some(69.184));
        check_eq!(known_tt_minus_utc_seconds(at_mjd(END_MJD)?), None);
        check_eq!(
            known_tt_minus_utc_seconds(
                UtcInstant::new(UtcInstant::MAX_MS).map_err(|error| format!("{error:?}"))?
            ),
            None
        );
        Ok(())
    }
}
