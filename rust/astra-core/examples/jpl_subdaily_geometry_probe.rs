//! Emit restored-EOP frame and Placidus cases for the Fortran/ERFA oracle.
use astra_core::contract::{BirthTime, GeoPosition, UtcInstant};
use astra_core::jpl_eop::{Policy, Provider};
use astra_core::jpl_geometry::{combined_regularized_input_spread, BirthUncertainty, Orientation};

fn combined_csv(
    provider: &Provider<'_>,
    at: UtcInstant,
    site: GeoPosition,
    day: i64,
    ms: i64,
) -> Result<(), Box<dyn std::error::Error>> {
    let widths = BirthUncertainty {
        time_ms: Some(60_000),
        latitude_deg: Some(0.01),
        longitude_deg: Some(0.02),
    };
    let result = combined_regularized_input_spread(
        provider,
        Policy::AllowPrediction,
        BirthTime::Known(at),
        site,
        widths,
    )
    .map_err(|e| format!("{e:?}"))?
    .ok_or("missing restored combined spread")?;
    let flag = u8::from(result.interpolated_eop);
    let spread = result.spread;
    let cusps = spread.cusps_deg.map(|v| format!("{v:.12}")).join(",");
    println!(
        "combined,{day},{ms},{},{},{flag},{:.12},{:.12},{cusps}",
        site.latitude(),
        site.longitude(),
        spread.ascendant_deg,
        spread.midheaven_deg,
    );
    Ok(())
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let path = std::env::args().nth(1).ok_or("EOP snapshot required")?;
    let data = std::fs::read_to_string(path)?;
    let provider = Provider::parse(&data).map_err(|e| format!("{e:?}"))?;
    for day in [57_752_i64, 57_753, 57_754, 61_388, 61_389, 61_390] {
        for ms in [0_i64, 43_200_000] {
            let value = day
                .checked_sub(40_587)
                .and_then(|d| d.checked_mul(86_400_000))
                .and_then(|d| d.checked_add(ms))
                .ok_or("epoch")?;
            let at = UtcInstant::new(value)?;
            let sample = provider
                .sample(at, Policy::AllowPrediction)
                .map_err(|e| format!("{e:?}"))?;
            let orientation =
                Orientation::from_regularized_sample(sample).map_err(|e| format!("{e:?}"))?;
            let corrected = orientation
                .with_celestial_pole_offsets()
                .map_err(|e| format!("{e:?}"))?;
            let matrix = corrected
                .celestial_to_terrestrial()
                .into_iter()
                .flatten()
                .map(|v| format!("{v:.15}"))
                .collect::<Vec<_>>()
                .join(",");
            let nominal_matrix = orientation
                .celestial_to_terrestrial()
                .into_iter()
                .flatten()
                .map(|v| format!("{v:.15}"))
                .collect::<Vec<_>>()
                .join(",");
            let model = corrected.subdaily().ok_or("missing subdaily model")?;
            for (lat, lon) in [(0.0, 0.0), (48.0, 2.0), (-33.0, 151.0)] {
                let site = GeoPosition::new(lat, lon)?;
                let houses = corrected
                    .corrected_placidus(site)
                    .map_err(|e| format!("{e:?}"))?;
                let cusps = houses.cusps_deg.map(|v| format!("{v:.12}")).join(",");
                println!(
                    "{day},{ms},{lat},{lon},{:.12},{:.12},{:.12},{:.12},{:.12},{nominal_matrix},{matrix},{:.12},{:.12},{cusps}",
                    model.model_mjd(),
                    corrected.effective_ut1_seconds(),
                    corrected.era_deg(),
                    corrected.gmst_deg(),
                    corrected.gast_deg(),
                    houses.angles.ascendant_deg,
                    houses.angles.midheaven_deg,
                );
                if matches!((day, ms), (57_753 | 57_754, 0) | (61_390, 43_200_000)) {
                    combined_csv(&provider, at, site, day, ms)?;
                }
            }
        }
    }
    Ok(())
}
