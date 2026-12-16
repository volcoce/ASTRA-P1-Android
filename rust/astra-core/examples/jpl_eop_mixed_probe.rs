//! Independent-oracle emitter for the explicit experimental mixed mode.
use astra_core::contract::UtcInstant;
use astra_core::jpl_eop::{Interpolation, Parameter, Policy, Provider};

fn param(p: Option<Parameter>) -> String {
    p.map_or_else(
        || "-,-,-".to_owned(),
        |v| {
            let error = v
                .source_error
                .map_or_else(|| "-".to_owned(), |x| format!("{x:.12}"));
            format!("{:.12},{error},{:?}", v.value, v.quality)
        },
    )
}

fn emit(
    provider: &Provider<'_>,
    day: i64,
    times: &[i64],
) -> Result<(), Box<dyn std::error::Error>> {
    for &ms in times {
        let value = day
            .checked_sub(40_587)
            .and_then(|d| d.checked_mul(86_400_000))
            .and_then(|d| d.checked_add(ms))
            .ok_or("epoch")?;
        let at = UtcInstant::new(value)?;
        for policy in [Policy::ObservedOnly, Policy::AllowPrediction] {
            match provider.sample_with_interpolation(at, policy, Interpolation::MixedLagrange4) {
                Ok(s) => {
                    let epoch = s.epoch().map_err(|e| format!("{e:?}"))?;
                    let ut1 = epoch.ut1.ok_or("UT1")?;
                    let error = ut1
                        .uncertainty()
                        .map_or_else(|| "-".to_owned(), |v| format!("{v:.12}"));
                    let values = s.values();
                    let params = [
                        Some(values.x),
                        Some(values.y),
                        Some(values.dut1),
                        values.dx,
                        values.dy,
                        values.lod,
                    ]
                    .map(param)
                    .join(",");
                    println!(
                        "{day},{ms},{policy:?},{:?},{},{},{params},{:.12},{error}",
                        s.interpolation(),
                        s.left_mjd(),
                        s.right_mjd(),
                        ut1.seconds()
                    );
                }
                Err(error) => println!("{day},{ms},{policy:?},{error:?}"),
            }
        }
    }
    Ok(())
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let path = std::env::args().nth(1).ok_or("EOP snapshot required")?;
    let data = std::fs::read_to_string(path)?;
    let provider = Provider::parse(&data).map_err(|e| format!("{e:?}"))?;
    if std::env::args().nth(2).as_deref() == Some("--full") {
        for line in data.lines().skip(1) {
            let day = line.split(',').next().ok_or("MJD")?.parse::<i64>()?;
            emit(&provider, day, &[0, 43_200_000])?;
        }
    } else {
        for day in [
            57_751_i64, 57_752, 57_753, 57_754, 57_755, 57_756, 61_388, 61_389, 61_390, 61_391,
            61_392, 61_393, 61_394, 61_405, 61_406, 61_407,
        ] {
            emit(&provider, day, &[0, 1, 21_600_000, 43_200_000, 86_399_999])?;
        }
    }
    Ok(())
}
