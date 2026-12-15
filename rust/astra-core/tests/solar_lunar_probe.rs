use astra_core::angular_distance;
use astra_core::contract::UtcInstant;
use astra_core::ephemeris_probe::{
    lunar_phase_angle, moon_longitude, solar_lunar_position, solar_lunar_position_known_utc,
    sun_longitude,
};

const PARITY_DEG: f64 = 1e-7;
const POSITION_ARCSEC: f64 = 10.0;
const PHASE_ARCSEC: f64 = 60.0;

#[test]
fn independent_de405_longitude_sample() {
    let csv = include_str!("../../../tests/fixtures/r3-de405-2026-positions.csv");
    let mut count = 0;
    let mut max_solar: f64 = 0.0;
    let mut max_lunar: f64 = 0.0;
    for line in csv.lines().skip(1) {
        let row: Vec<&str> = line.split(',').collect();
        assert_eq!(row.len(), 8);
        let at = UtcInstant::new(row[1].parse().unwrap()).unwrap();
        let sun = sun_longitude(at).unwrap().degrees();
        let moon = moon_longitude(at).unwrap().degrees();
        let solar_error = angular_distance(sun, row[6].parse().unwrap()) * 3600.0;
        let lunar_error = angular_distance(moon, row[7].parse().unwrap()) * 3600.0;
        max_solar = max_solar.max(solar_error);
        max_lunar = max_lunar.max(lunar_error);
        assert!(solar_error <= POSITION_ARCSEC, "{} solar error", row[0]);
        assert!(lunar_error <= POSITION_ARCSEC, "{} lunar error", row[0]);
        count += 1;
    }
    assert_eq!(count, 8);
    println!("DE405 maxima: Sun {max_solar:.6} arcsec, Moon {max_lunar:.6} arcsec");
}

#[test]
fn independent_phase_angle_sample() {
    let csv = include_str!("../../../tests/fixtures/r3-de405-2026-phases.csv");
    let mut count = 0;
    let mut max_phase: f64 = 0.0;
    for line in csv.lines().skip(1) {
        let row: Vec<&str> = line.split(',').collect();
        assert_eq!(row.len(), 3);
        let at = UtcInstant::new(row[1].parse().unwrap()).unwrap();
        let phase = lunar_phase_angle(at).unwrap().degrees();
        let error = angular_distance(phase, row[2].parse().unwrap()) * 3600.0;
        max_phase = max_phase.max(error);
        assert!(error <= PHASE_ARCSEC, "{} phase error", row[0]);
        count += 1;
    }
    assert_eq!(count, 4);
    println!("DE405 maximum phase residual: {max_phase:.6} arcsec");
}

#[test]
fn legacy_longitude_and_phase_parity() {
    let csv = include_str!("../../../tests/fixtures/r3-legacy-positions.csv");
    let mut count = 0;
    for line in csv.lines().skip(1) {
        let row: Vec<&str> = line.split(',').collect();
        assert_eq!(row.len(), 5);
        let at = UtcInstant::new(row[1].parse().unwrap()).unwrap();
        let calculated = [
            sun_longitude(at).unwrap(),
            moon_longitude(at).unwrap(),
            lunar_phase_angle(at).unwrap(),
        ];
        for (angle, expected) in calculated.into_iter().zip(&row[2..]) {
            assert!((0.0..360.0).contains(&angle.degrees()));
            let error = angular_distance(angle.degrees(), expected.parse().unwrap());
            assert!(error <= PARITY_DEG, "{}: error {error} degrees", row[0]);
        }
        count += 1;
    }
    assert_eq!(count, 12);
}

#[test]
fn grouped_results_match_scalar_paths() {
    for index in 0..=1024_i64 {
        let ms = UtcInstant::MIN_MS + (UtcInstant::MAX_MS - UtcInstant::MIN_MS) * index / 1024;
        let at = UtcInstant::new(ms).unwrap();
        let grouped = solar_lunar_position(at).unwrap();
        assert_eq!(grouped.sun, sun_longitude(at).unwrap());
        assert_eq!(grouped.moon, moon_longitude(at).unwrap());
        assert_eq!(grouped.phase, lunar_phase_angle(at).unwrap());
    }
}

#[test]
fn known_utc_independent_sample() {
    // Diagnostic comparison only: the published coordinates use an
    // approximate obliquity conversion and cannot certify absolute accuracy.
    let csv = include_str!("../../../tests/fixtures/r3-de405-2026-positions.csv");
    let mut max_legacy = [0.0_f64; 2];
    let mut max_known = [0.0_f64; 2];
    let mut count = 0;
    for line in csv.lines().skip(1) {
        let row: Vec<&str> = line.split(',').collect();
        let at = UtcInstant::new(row[1].parse().unwrap()).unwrap();
        let legacy = solar_lunar_position(at).unwrap();
        let known = solar_lunar_position_known_utc(at).unwrap().unwrap();
        let expected = [row[6].parse().unwrap(), row[7].parse().unwrap()];
        for (index, (old, new)) in [(legacy.sun, known.sun), (legacy.moon, known.moon)]
            .into_iter()
            .enumerate()
        {
            let old_error = angular_distance(old.degrees(), expected[index]) * 3600.0;
            let new_error = angular_distance(new.degrees(), expected[index]) * 3600.0;
            max_legacy[index] = max_legacy[index].max(old_error);
            max_known[index] = max_known[index].max(new_error);
            assert!(new_error <= POSITION_ARCSEC, "{} body {index}", row[0]);
        }
        count += 1;
    }
    assert_eq!(count, 8);
    println!("UTC/TT sample maxima arcsec: legacy {max_legacy:?}, known UTC {max_known:?}");
}

#[test]
fn known_utc_refuses_unknown_time_conversion() {
    for ms in [UtcInstant::MIN_MS, UtcInstant::MAX_MS] {
        assert_eq!(
            solar_lunar_position_known_utc(UtcInstant::new(ms).unwrap()).unwrap(),
            None
        );
    }
}
