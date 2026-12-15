//! Emit current Earth-rotation and geometry cases for the ERFA oracle.
use astra_core::contract::{BirthTime, GeoPosition, UtcInstant};
use astra_core::jpl_eop::{Policy, Provider};
use astra_core::jpl_geometry::{
    birth_input_spread, combined_input_spread, BirthUncertainty, GeometryError, Orientation,
};

fn birth_spread_csv(
    provider: &Provider<'_>,
    at: UtcInstant,
    location: GeoPosition,
    time_ms: u32,
    combined: bool,
) -> Result<String, Box<dyn std::error::Error>> {
    let widths = BirthUncertainty {
        time_ms: Some(time_ms),
        latitude_deg: Some(0.01),
        longitude_deg: Some(0.02),
    };
    let spread = birth_input_spread(
        provider,
        Policy::AllowPrediction,
        BirthTime::Known(at),
        location,
        widths,
    )
    .map_err(|e| format!("{e:?}"))?
    .ok_or("missing birth input spread")?;
    let cusps = spread.cusps_deg.map(|v| format!("{v:.12}")).join(",");
    let birth_csv = format!(
        "{:.12},{:.12},{cusps}",
        spread.ascendant_deg, spread.midheaven_deg
    );
    let combined_csv = if combined {
        let result = combined_input_spread(
            provider,
            Policy::AllowPrediction,
            BirthTime::Known(at),
            location,
            widths,
        )
        .map_err(|e| format!("{e:?}"))?
        .ok_or("missing combined input spread")?;
        let spread = result.spread;
        let flag = u8::from(result.interpolated_eop);
        let cusps = spread.cusps_deg.map(|v| format!("{v:.12}")).join(",");
        format!(
            "{flag},{:.12},{:.12},{cusps}",
            spread.ascendant_deg, spread.midheaven_deg
        )
    } else {
        ["-"; 15].join(",")
    };
    Ok(format!("{birth_csv},{combined_csv}"))
}

// Separate tagged records keep the original 36-case oracle unchanged.
fn polar_boundary_csv(
    day: i64,
    ms: i64,
    orientation: &Orientation<'_>,
) -> Result<(), Box<dyn std::error::Error>> {
    let circle = 90.0 - orientation.true_obliquity_deg();
    for sign in [-1.0, 1.0] {
        for lon in [0.0, 90.0] {
            for offset in [-0.001, -0.0002, 0.0002, 0.001] {
                let lat = sign * (circle + offset);
                let site = GeoPosition::new(lat, lon)?;
                let result = match orientation.corrected_placidus(site) {
                    Ok(houses) => houses.cusps_deg.map(|v| format!("{v:.12}")).join(","),
                    Err(GeometryError::CircumpolarPlacidus) => ["-"; 12].join(","),
                    Err(error) => {
                        return Err(format!("polar boundary {lat},{lon}: {error:?}").into())
                    }
                };
                println!("polar,{day},{ms},{lat:.12},{lon},{offset},{result}");
            }
        }
    }
    Ok(())
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let path = std::env::args().nth(1).ok_or("EOP snapshot required")?;
    let text = std::fs::read_to_string(path)?;
    let provider = Provider::parse(&text).map_err(|e| format!("{e:?}"))?;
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
            let orientation = Orientation::from_sample(sample).map_err(|e| format!("{e:?}"))?;
            let corrected = orientation
                .with_celestial_pole_offsets()
                .map_err(|e| format!("{e:?}"))?;
            if !corrected.celestial_pole_offsets_applied() {
                return Err("pole offsets not applied".into());
            }
            if matches!((day, ms), (57_754, 0) | (61_390, 43_200_000)) {
                polar_boundary_csv(day, ms, &corrected)?;
            }
            for (lat, lon) in [(0.0, 0.0), (48.0, 2.0), (-33.0, 151.0)] {
                let location = GeoPosition::new(lat, lon)?;
                let horizontal = orientation
                    .horizontal([0.3, -0.5, 0.8], location)
                    .map_err(|e| format!("{e:?}"))?;
                let corrected_horizontal = corrected
                    .horizontal([0.3, -0.5, 0.8], location)
                    .map_err(|e| format!("{e:?}"))?;
                let corrected_azimuth = corrected_horizontal
                    .azimuth_deg
                    .ok_or("undefined corrected azimuth")?;
                let corrected_matrix = corrected
                    .celestial_to_terrestrial()
                    .into_iter()
                    .flatten()
                    .map(|v| format!("{v:.15}"))
                    .collect::<Vec<_>>()
                    .join(",");
                let corrected_angles = corrected
                    .corrected_angles(location)
                    .map_err(|e| format!("{e:?}"))?;
                let [nx, ny, nz] = corrected_angles.meridian_normal_itrs;
                let placidus = corrected
                    .corrected_placidus(location)
                    .map_err(|e| format!("{e:?}"))?;
                let placidus_cusps = placidus.cusps_deg.map(|v| format!("{v:.12}")).join(",");
                let spread = corrected
                    .placidus_eop_spread(location)
                    .map_err(|e| format!("{e:?}"))?;
                let spread = spread.map_or_else(
                    || ["-"; 14].join(","),
                    |v| {
                        let cusps = v.cusps_deg.map(|x| format!("{x:.12}")).join(",");
                        format!("{:.12},{:.12},{cusps}", v.ascendant_deg, v.midheaven_deg)
                    },
                );
                let time_ms = if ms == 0 && matches!(day, 57_752 | 61_388) {
                    0
                } else {
                    60_000
                };
                let combined = matches!((day, ms), (57_752 | 57_754, 0) | (61_390, 43_200_000));
                let birth_spread = birth_spread_csv(&provider, at, location, time_ms, combined)?;
                let angles = orientation
                    .nominal_angles(location)
                    .map_err(|e| format!("{e:?}"))?;
                let matrix = orientation
                    .celestial_to_terrestrial()
                    .into_iter()
                    .flatten()
                    .map(|v| format!("{v:.15}"))
                    .collect::<Vec<_>>()
                    .join(",");
                let uncertainty = orientation
                    .era_source_error_arcsec()
                    .map_or_else(|| "-".to_owned(), |v| format!("{v:.15}"));
                let azimuth = horizontal.azimuth_deg.ok_or("undefined azimuth")?;
                let cusps = angles.equal_cusps_deg.map(|v| format!("{v:.12}")).join(",");
                println!(
                    "{day},{ms},{lat},{lon},{:.12},{:.12},{:.12},{:.12},{uncertainty},{matrix},{azimuth:.12},{:.12},{:.12},{:.12},{:.12},{cusps},{corrected_matrix},{corrected_azimuth:.12},{:.12},{:.12},{:.12},{nx:.15},{ny:.15},{nz:.15},{placidus_cusps},{spread},{birth_spread}",
                    orientation.era_deg(),
                    orientation.gmst_deg(),
                    orientation.gast_deg(),
                    orientation.true_obliquity_deg(),
                    horizontal.altitude_deg,
                    angles.local_sidereal_deg,
                    angles.ascendant_deg,
                    angles.midheaven_deg,
                    corrected_horizontal.altitude_deg,
                    corrected_angles.ascendant_deg,
                    corrected_angles.midheaven_deg
                );
            }
        }
    }
    Ok(())
}
