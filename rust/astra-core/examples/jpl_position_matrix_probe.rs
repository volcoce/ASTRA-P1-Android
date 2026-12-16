//! Research-only position emitter for the frozen reference matrix.
use astra_core::jpl_apparent_probe::{apparent_position, DynamicalEpoch};
use astra_core::spk_probe::Kernel;
use std::io::{BufRead, BufReader};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args().skip(1);
    let bytes = std::fs::read(args.next().ok_or("kernel path required")?)?;
    let kernel = Kernel::parse(&bytes).map_err(|error| format!("{error:?}"))?;
    let input = std::fs::File::open(args.next().ok_or("TT matrix input required")?)?;
    if args.next().is_some() {
        return Err("unexpected argument".into());
    }
    for (index, line) in BufReader::new(input).lines().enumerate() {
        let line = line?;
        let (target, tt) = line.split_once(',').ok_or("expected target,TT seconds")?;
        let target: i32 = target.parse()?;
        if ![10, 301, 199, 299, 4, 5, 6, 7, 8, 9].contains(&target) {
            return Err("unsupported target".into());
        }
        let epoch =
            DynamicalEpoch::from_tt_seconds(tt.parse()?).map_err(|error| format!("{error:?}"))?;
        let result =
            apparent_position(&kernel, target, epoch).map_err(|error| format!("{error:?}"))?;
        println!(
            "{index},{target},{:.12},{:.12},{:.12},{:.12},{:.12},{}",
            epoch.tt_seconds,
            epoch.tdb_seconds,
            result.longitude_deg,
            result.latitude_deg,
            result.light_time_seconds,
            result.solar_occulted
        );
    }
    Ok(())
}
