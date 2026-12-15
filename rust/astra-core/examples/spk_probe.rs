//! Native research harness. Never packaged in the application.
use astra_core::contract::UtcInstant;
use astra_core::ephemeris_probe::{geometric_spk_longitude, spk_comparison_epoch};
use astra_core::spk_probe::Kernel;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let file = std::env::args().nth(1).ok_or("SPK file path required")?;
    let bytes = std::fs::read(file)?;
    let kernel = Kernel::parse(&bytes).map_err(|error| format!("{error:?}"))?;
    eprintln!("SPK segments: {}", kernel.segment_count());
    let span = UtcInstant::MAX_MS
        .checked_sub(UtcInstant::MIN_MS)
        .ok_or("sample span")?;
    for i in 0..=256_i64 {
        let offset = span
            .checked_mul(i)
            .and_then(|n| n.checked_div(256))
            .ok_or("sample offset")?;
        let ms = UtcInstant::MIN_MS
            .checked_add(offset)
            .ok_or("sample timestamp")?;
        let at = UtcInstant::new(ms)?;
        let et = spk_comparison_epoch(at);
        for id in [10, 301, 199, 299, 4, 5, 6, 7, 8, 9] {
            let state = kernel
                .state(id, 399, et)
                .map_err(|error| format!("{error:?}"))?;
            let lon = geometric_spk_longitude(state.position_km, et)?;
            let [x, y, z] = state.position_km;
            let [vx, vy, vz] = state.velocity_km_s;
            println!(
                "{ms},{et:.12},{id},{x:.12},{y:.12},{z:.12},{vx:.15},{vy:.15},{vz:.15},{:.12}",
                lon.degrees()
            );
        }
    }
    Ok(())
}
