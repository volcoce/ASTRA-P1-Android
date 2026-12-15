//! DE442 research fixture emitter. TT is explicit outside confirmed UTC.
use astra_core::contract::UtcInstant;
use astra_core::jpl_apparent_probe::{apparent_position, DynamicalEpoch};
use astra_core::spk_probe::Kernel;

fn main() {
    let file = std::env::args().nth(1).expect("DE442s path required");
    let bytes = std::fs::read(file).expect("read kernel");
    let kernel = Kernel::parse(&bytes).expect("verified SPK");
    for i in 0..=256_i64 {
        // Explicit TT grid, not a claim about historical/future UTC.
        let tt = -3_155_716_800.0 + 6_342_451_199.999 * i as f64 / 256.0;
        emit(
            &kernel,
            "TT",
            i,
            DynamicalEpoch::from_tt_seconds(tt).unwrap(),
        );
    }
    for i in 0..=64_i64 {
        let ms = 63072000000 + (1798761599999 - 63072000000) * i / 64;
        let at = UtcInstant::new(ms).unwrap();
        emit(
            &kernel,
            "UTC",
            ms,
            DynamicalEpoch::from_known_utc(at).unwrap(),
        );
    }
}

fn emit(kernel: &Kernel<'_>, scale: &str, sample: i64, epoch: DynamicalEpoch) {
    for id in [10, 301, 199, 299, 4, 5, 6, 7, 8, 9] {
        let result = apparent_position(kernel, id, epoch).expect("apparent position");
        println!(
            "{scale},{sample},{:.12},{:.12},{id},{:.12},{:.12},{:.12}",
            epoch.tt_seconds,
            epoch.tdb_seconds,
            result.longitude_deg,
            result.latitude_deg,
            result.light_time_seconds
        );
    }
}
