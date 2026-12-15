//! Research-only emitter for the independent original Fortran oracle.
use astra_core::jpl_subdaily::evaluate_model_mjd;
use std::io::{self, BufRead};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    for line in io::stdin().lock().lines() {
        let mjd: f64 = line?.parse()?;
        let delta = evaluate_model_mjd(mjd).map_err(|e| format!("{e:?}"))?;
        let [polar_x, polar_y] = delta.ocean_polar_uas;
        let [libration_x, libration_y] = delta.libration_polar_uas;
        println!(
            "{mjd:.9},{polar_x:.12},{polar_y:.12},{:.12},{libration_x:.12},{libration_y:.12},{:.12},{:.12}",
            delta.ocean_ut1_us, delta.libration_ut1_us, delta.libration_lod_us_per_day
        );
    }
    Ok(())
}
