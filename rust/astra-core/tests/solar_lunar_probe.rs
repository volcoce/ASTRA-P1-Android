use astra_core::angular_distance;
use astra_core::contract::UtcInstant;
use astra_core::ephemeris_probe::{
    approximate_lunar_phase_angle, approximate_moon_longitude, approximate_sun_longitude,
};

// These are coarse research screening limits, not the production accuracy
// budget. Preserve the much more accurate legacy baseline separately.
const SOLAR_SCREEN_DEG: f64 = 0.05;
const LUNAR_SCREEN_DEG: f64 = 0.1;
const PHASE_SCREEN_DEG: f64 = 0.15;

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
        let sun = approximate_sun_longitude(at).unwrap().degrees();
        let moon = approximate_moon_longitude(at).unwrap().degrees();
        let solar_error = angular_distance(sun, row[6].parse().unwrap());
        let lunar_error = angular_distance(moon, row[7].parse().unwrap());
        max_solar = max_solar.max(solar_error);
        max_lunar = max_lunar.max(lunar_error);
        assert!(solar_error <= SOLAR_SCREEN_DEG, "{} solar error", row[0]);
        assert!(lunar_error <= LUNAR_SCREEN_DEG, "{} lunar error", row[0]);
        count += 1;
    }
    assert_eq!(count, 8);
    println!(
        "Probe maximum errors: Sun {:.3} arcsec, Moon {:.3} arcsec",
        max_solar * 3600.0,
        max_lunar * 3600.0
    );
}

#[test]
fn independent_phase_angle_sample() {
    let csv = include_str!("../../../tests/fixtures/r3-de405-2026-phases.csv");
    let mut count = 0;
    for line in csv.lines().skip(1) {
        let row: Vec<&str> = line.split(',').collect();
        assert_eq!(row.len(), 3);
        let at = UtcInstant::new(row[1].parse().unwrap()).unwrap();
        let phase = approximate_lunar_phase_angle(at).unwrap().degrees();
        assert!(angular_distance(phase, row[2].parse().unwrap()) <= PHASE_SCREEN_DEG);
        count += 1;
    }
    assert_eq!(count, 4);
}

#[test]
fn normalized_finite_at_contract_boundaries() {
    for ms in [UtcInstant::MIN_MS, 0, UtcInstant::MAX_MS] {
        let at = UtcInstant::new(ms).unwrap();
        for angle in [
            approximate_sun_longitude(at).unwrap(),
            approximate_moon_longitude(at).unwrap(),
            approximate_lunar_phase_angle(at).unwrap(),
        ] {
            assert!((0.0..360.0).contains(&angle.degrees()));
        }
    }
}
