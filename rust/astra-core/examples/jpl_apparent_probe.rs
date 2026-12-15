//! DE442 research fixture emitter. TT is explicit outside confirmed UTC.
use astra_core::contract::UtcInstant;
use astra_core::jpl_apparent_probe::{apparent_position, DynamicalEpoch};
use astra_core::spk_probe::Kernel;

#[expect(
    clippy::suboptimal_flops,
    reason = "Keep the established non-fused TT sample grid"
)]
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let file = std::env::args().nth(1).ok_or("DE442s path required")?;
    let bytes = std::fs::read(file)?;
    let kernel = Kernel::parse(&bytes).map_err(|error| format!("{error:?}"))?;
    for i in 0..=256_i32 {
        // Explicit TT grid, not a claim about historical/future UTC.
        let tt = -3_155_716_800.0 + 6_342_451_199.999 * f64::from(i) / 256.0;
        emit(
            &kernel,
            "TT",
            i64::from(i),
            DynamicalEpoch::from_tt_seconds(tt).map_err(|error| format!("{error:?}"))?,
        )?;
    }
    let start = 63_072_000_000_i64;
    let span = 1_798_761_599_999_i64
        .checked_sub(start)
        .ok_or("sample span")?;
    for i in 0..=64_i64 {
        let offset = span
            .checked_mul(i)
            .and_then(|n| n.checked_div(64))
            .ok_or("sample offset")?;
        let ms = start.checked_add(offset).ok_or("sample timestamp")?;
        let at = UtcInstant::new(ms)?;
        emit(
            &kernel,
            "UTC",
            ms,
            DynamicalEpoch::from_known_utc(at).map_err(|error| format!("{error:?}"))?,
        )?;
    }
    Ok(())
}

fn emit(
    kernel: &Kernel<'_>,
    scale: &str,
    sample: i64,
    epoch: DynamicalEpoch,
) -> Result<(), Box<dyn std::error::Error>> {
    for id in [10, 301, 199, 299, 4, 5, 6, 7, 8, 9] {
        let result = apparent_position(kernel, id, epoch).map_err(|error| format!("{error:?}"))?;
        println!(
            "{scale},{sample},{:.12},{:.12},{id},{:.12},{:.12},{:.12}",
            epoch.tt_seconds,
            epoch.tdb_seconds,
            result.longitude_deg,
            result.latitude_deg,
            result.light_time_seconds
        );
    }
    Ok(())
}
