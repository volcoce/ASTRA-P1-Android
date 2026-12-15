//! Native research harness. Never packaged in the application.
use astra_core::contract::UtcInstant;
use astra_core::ephemeris_probe::{geometric_spk_longitude, spk_comparison_epoch};
use astra_core::spk_probe::Kernel;

fn main() {
    let file = std::env::args().nth(1).expect("SPK file path required");
    let bytes = std::fs::read(file).expect("read kernel");
    let kernel = Kernel::parse(&bytes).expect("supported JPL kernel");
    eprintln!("SPK segments: {}", kernel.segment_count());
    for i in 0..=256_i64 {
        let ms = UtcInstant::MIN_MS + (UtcInstant::MAX_MS - UtcInstant::MIN_MS) * i / 256;
        let at = UtcInstant::new(ms).unwrap();
        let et = spk_comparison_epoch(at);
        for id in [10, 301, 199, 299, 4, 5, 6, 7, 8, 9] {
            let state = kernel.state(id, 399, et).expect("state coverage");
            let lon = geometric_spk_longitude(state.position_km, et).unwrap();
            let [x, y, z] = state.position_km;
            let [vx, vy, vz] = state.velocity_km_s;
            println!(
                "{ms},{et:.12},{id},{x:.12},{y:.12},{z:.12},{vx:.15},{vy:.15},{vz:.15},{:.12}",
                lon.degrees()
            );
        }
    }
}
