//! Offline native comparison and timing probe; never shipped in the APK.

use astra_core::contract::UtcInstant;
use astra_core::ephemeris_probe::{
    lunar_phase_angle, moon_longitude, solar_lunar_position, sun_longitude,
};
use std::hint::black_box;
use std::time::Instant;

const INTERVALS: i64 = 1024;
const REPEATS: usize = 8;

fn scalar(at: UtcInstant) {
    black_box(sun_longitude(at).unwrap());
    black_box(moon_longitude(at).unwrap());
    black_box(lunar_phase_angle(at).unwrap());
}

fn grouped(at: UtcInstant) {
    black_box(solar_lunar_position(at).unwrap());
}

fn elapsed(instants: &[UtcInstant], calculate: fn(UtcInstant)) -> f64 {
    let start = Instant::now();
    for _ in 0..REPEATS {
        for &at in instants {
            calculate(black_box(at));
        }
    }
    start.elapsed().as_secs_f64()
}

fn main() {
    let instants: Vec<_> = (0..=INTERVALS)
        .map(|index| {
            let ms =
                UtcInstant::MIN_MS + (UtcInstant::MAX_MS - UtcInstant::MIN_MS) * index / INTERVALS;
            UtcInstant::new(ms).unwrap()
        })
        .collect();
    for &at in &instants {
        let position = solar_lunar_position(at).unwrap();
        println!(
            "{},{:.12},{:.12},{:.12}",
            at.unix_ms(),
            position.sun.degrees(),
            position.moon.degrees(),
            position.phase.degrees()
        );
    }

    // Warm up both paths. Alternate measurement order and report medians;
    // timings are diagnostic only and never decide CI success.
    elapsed(&instants, scalar);
    elapsed(&instants, grouped);
    let mut scalar_times = [0.0; 5];
    let mut grouped_times = [0.0; 5];
    for run in 0..5 {
        if run % 2 == 0 {
            scalar_times[run] = elapsed(&instants, scalar);
            grouped_times[run] = elapsed(&instants, grouped);
        } else {
            grouped_times[run] = elapsed(&instants, grouped);
            scalar_times[run] = elapsed(&instants, scalar);
        }
    }
    scalar_times.sort_by(f64::total_cmp);
    grouped_times.sort_by(f64::total_cmp);
    eprintln!(
        "Ephemeris native grouped benchmark: {} evaluations per path; median scalar {:.3} ms, grouped {:.3} ms, ratio {:.3}x",
        instants.len() * REPEATS,
        scalar_times[2] * 1000.0,
        grouped_times[2] * 1000.0,
        scalar_times[2] / grouped_times[2]
    );
}
