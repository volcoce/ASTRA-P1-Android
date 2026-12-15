#[macro_use]
mod support;

use astra_core::angular_distance;
use astra_core::contract::UtcInstant;
use astra_core::ephemeris_probe::{
    lunar_phase_angle, moon_longitude, solar_lunar_position, solar_lunar_position_known_utc,
    sun_longitude,
};
use std::error::Error;

const PARITY_DEG: f64 = 1e-7;
const POSITION_ARCSEC: f64 = 10.0;
const PHASE_ARCSEC: f64 = 60.0;

fn row<const N: usize>(line: &str) -> Result<[&str; N], Box<dyn Error>> {
    line.split(',')
        .collect::<Vec<_>>()
        .try_into()
        .map_err(|_| format!("expected {N} CSV fields: {line}").into())
}

#[test]
fn independent_de405_longitude_sample() -> Result<(), Box<dyn Error>> {
    let csv = include_str!("../../../tests/fixtures/de405-2026-positions.csv");
    let mut count = 0_usize;
    let mut max_solar: f64 = 0.0;
    let mut max_lunar: f64 = 0.0;
    for line in csv.lines().skip(1) {
        let [date, millis, _, _, _, _, solar, lunar] = row(line)?;
        let at = UtcInstant::new(millis.parse()?)?;
        let sun = sun_longitude(at)?.degrees();
        let moon = moon_longitude(at)?.degrees();
        let solar_error = angular_distance(sun, solar.parse()?) * 3600.0;
        let lunar_error = angular_distance(moon, lunar.parse()?) * 3600.0;
        max_solar = max_solar.max(solar_error);
        max_lunar = max_lunar.max(lunar_error);
        check!(solar_error <= POSITION_ARCSEC, "{date} solar error");
        check!(lunar_error <= POSITION_ARCSEC, "{date} lunar error");
        count = count.checked_add(1).ok_or("fixture count overflow")?;
    }
    assert_eq!(count, 8);
    println!("DE405 maxima: Sun {max_solar:.6} arcsec, Moon {max_lunar:.6} arcsec");
    Ok(())
}

#[test]
fn independent_phase_angle_sample() -> Result<(), Box<dyn Error>> {
    let csv = include_str!("../../../tests/fixtures/de405-2026-phases.csv");
    let mut count = 0_usize;
    let mut max_phase: f64 = 0.0;
    for line in csv.lines().skip(1) {
        let [date, millis, expected] = row(line)?;
        let at = UtcInstant::new(millis.parse()?)?;
        let phase = lunar_phase_angle(at)?.degrees();
        let error = angular_distance(phase, expected.parse()?) * 3600.0;
        max_phase = max_phase.max(error);
        check!(error <= PHASE_ARCSEC, "{date} phase error");
        count = count.checked_add(1).ok_or("fixture count overflow")?;
    }
    assert_eq!(count, 4);
    println!("DE405 maximum phase residual: {max_phase:.6} arcsec");
    Ok(())
}

#[test]
fn legacy_longitude_and_phase_parity() -> Result<(), Box<dyn Error>> {
    let csv = include_str!("../../../tests/fixtures/legacy-ephemeris-positions.csv");
    let mut count = 0_usize;
    for line in csv.lines().skip(1) {
        let [date, millis, solar, lunar, phase] = row(line)?;
        let at = UtcInstant::new(millis.parse()?)?;
        let calculated = [
            sun_longitude(at)?,
            moon_longitude(at)?,
            lunar_phase_angle(at)?,
        ];
        for (angle, expected) in calculated.into_iter().zip([solar, lunar, phase]) {
            check!((0.0..360.0).contains(&angle.degrees()));
            let error = angular_distance(angle.degrees(), expected.parse()?);
            check!(error <= PARITY_DEG, "{date}: error {error} degrees");
        }
        count = count.checked_add(1).ok_or("fixture count overflow")?;
    }
    assert_eq!(count, 12);
    Ok(())
}

#[test]
fn grouped_results_match_scalar_paths() -> Result<(), Box<dyn Error>> {
    let span = UtcInstant::MAX_MS
        .checked_sub(UtcInstant::MIN_MS)
        .ok_or("fixture span")?;
    for index in 0..=1024_i64 {
        let offset = span
            .checked_mul(index)
            .and_then(|n| n.checked_div(1024))
            .ok_or("fixture offset")?;
        let ms = UtcInstant::MIN_MS
            .checked_add(offset)
            .ok_or("fixture timestamp")?;
        let at = UtcInstant::new(ms)?;
        let grouped = solar_lunar_position(at)?;
        check_eq!(grouped.sun, sun_longitude(at)?);
        check_eq!(grouped.moon, moon_longitude(at)?);
        check_eq!(grouped.phase, lunar_phase_angle(at)?);
    }
    Ok(())
}

#[test]
fn known_utc_independent_sample() -> Result<(), Box<dyn Error>> {
    // Diagnostic comparison only: the published coordinates use an
    // approximate obliquity conversion and cannot certify absolute accuracy.
    let csv = include_str!("../../../tests/fixtures/de405-2026-positions.csv");
    let mut max_legacy = [0.0_f64; 2];
    let mut max_known = [0.0_f64; 2];
    let mut count = 0_usize;
    for line in csv.lines().skip(1) {
        let [date, millis, _, _, _, _, solar, lunar] = row(line)?;
        let at = UtcInstant::new(millis.parse()?)?;
        let legacy = solar_lunar_position(at)?;
        let known = solar_lunar_position_known_utc(at)?.ok_or("confirmed UTC fixture")?;
        let expected = [solar.parse()?, lunar.parse()?];
        for (index, (((old, new), reference), (legacy_max, known_max))) in
            [(legacy.sun, known.sun), (legacy.moon, known.moon)]
                .into_iter()
                .zip(expected)
                .zip(max_legacy.iter_mut().zip(max_known.iter_mut()))
                .enumerate()
        {
            let old_error = angular_distance(old.degrees(), reference) * 3600.0;
            let new_error = angular_distance(new.degrees(), reference) * 3600.0;
            *legacy_max = legacy_max.max(old_error);
            *known_max = known_max.max(new_error);
            check!(new_error <= POSITION_ARCSEC, "{date} body {index}");
        }
        count = count.checked_add(1).ok_or("fixture count overflow")?;
    }
    assert_eq!(count, 8);
    println!("UTC/TT sample maxima arcsec: legacy {max_legacy:?}, known UTC {max_known:?}");
    Ok(())
}

#[test]
fn known_utc_refuses_unknown_time_conversion() -> Result<(), Box<dyn Error>> {
    for ms in [UtcInstant::MIN_MS, UtcInstant::MAX_MS] {
        check_eq!(solar_lunar_position_known_utc(UtcInstant::new(ms)?)?, None);
    }
    Ok(())
}
