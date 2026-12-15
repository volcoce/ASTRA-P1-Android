//! Offline native comparison and timing probe; never shipped in the APK.

use astra_core::contract::{CoreError, UtcInstant};
use astra_core::ephemeris_probe::{
    lunar_phase_angle, moon_longitude, solar_lunar_position, sun_longitude,
};
use std::hint::black_box;
use std::time::Instant;

const INTERVALS: i64 = 1024;
const REPEATS: usize = 8;

fn scalar(at: UtcInstant) -> Result<(), CoreError> {
    black_box(sun_longitude(at)?);
    black_box(moon_longitude(at)?);
    black_box(lunar_phase_angle(at)?);
    Ok(())
}

fn grouped(at: UtcInstant) -> Result<(), CoreError> {
    black_box(solar_lunar_position(at)?);
    Ok(())
}

fn elapsed(
    instants: &[UtcInstant],
    calculate: fn(UtcInstant) -> Result<(), CoreError>,
) -> Result<f64, CoreError> {
    let start = Instant::now();
    for _ in 0..REPEATS {
        for &at in instants {
            calculate(black_box(at))?;
        }
    }
    Ok(start.elapsed().as_secs_f64())
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let span = UtcInstant::MAX_MS
        .checked_sub(UtcInstant::MIN_MS)
        .ok_or("sample span")?;
    let mut instants = Vec::new();
    for index in 0..=INTERVALS {
        let offset = span
            .checked_mul(index)
            .and_then(|n| n.checked_div(INTERVALS))
            .ok_or("sample offset")?;
        let ms = UtcInstant::MIN_MS
            .checked_add(offset)
            .ok_or("sample timestamp")?;
        instants.push(UtcInstant::new(ms)?);
    }
    for &at in &instants {
        let position = solar_lunar_position(at)?;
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
    elapsed(&instants, scalar)?;
    elapsed(&instants, grouped)?;
    let mut scalar_times = [0.0; 5];
    let mut grouped_times = [0.0; 5];
    for (run, (scalar_time, grouped_time)) in scalar_times
        .iter_mut()
        .zip(grouped_times.iter_mut())
        .enumerate()
    {
        if run % 2 == 0 {
            *scalar_time = elapsed(&instants, scalar)?;
            *grouped_time = elapsed(&instants, grouped)?;
        } else {
            *grouped_time = elapsed(&instants, grouped)?;
            *scalar_time = elapsed(&instants, scalar)?;
        }
    }
    scalar_times.sort_by(f64::total_cmp);
    grouped_times.sort_by(f64::total_cmp);
    let [_, _, scalar_median, _, _] = scalar_times;
    let [_, _, grouped_median, _, _] = grouped_times;
    eprintln!(
        "Ephemeris native grouped benchmark: {} evaluations per path; median scalar {:.3} ms, grouped {:.3} ms, ratio {:.3}x",
        instants.len().checked_mul(REPEATS).ok_or("evaluation count")?,
        scalar_median * 1000.0,
        grouped_median * 1000.0,
        scalar_median / grouped_median
    );
    Ok(())
}
