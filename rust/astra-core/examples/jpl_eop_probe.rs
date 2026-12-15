//! Research EOP oracle emitter.
use astra_core::contract::UtcInstant;
use astra_core::jpl_eop::{Parameter, Policy, Provider};

fn param(p: Option<Parameter>) -> String {
    p.map_or_else(
        || "-,-,-".to_owned(),
        |v| {
            let err = v
                .source_error
                .map_or_else(|| "-".to_owned(), |x| format!("{x:.12}"));
            format!("{:.12},{err},{:?}", v.value, v.quality)
        },
    )
}

fn emit(
    p: &Provider<'_>,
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
        match p.sample(at, Policy::AllowPrediction) {
            Ok(s) => {
                let e = s.epoch().map_err(|e| format!("{e:?}"))?;
                let ut = e.ut1.ok_or("UT1")?;
                let err = ut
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
                    "{day},{ms},{},{},{params},{:.12},{err}",
                    s.left_mjd(),
                    s.right_mjd(),
                    ut.seconds()
                );
            }
            Err(e) => println!("{day},{ms},{e:?}"),
        }
    }
    Ok(())
}


fn main() -> Result<(), Box<dyn std::error::Error>> {
    let file = std::env::args().nth(1).ok_or("EOP snapshot required")?;
    let text = std::fs::read_to_string(file)?;
    let p = Provider::parse(&text).map_err(|e| format!("{e:?}"))?;
    if std::env::args().nth(2).as_deref() == Some("--full") {
        for line in text.lines().skip(1) {
            let day = line.split(',').next().ok_or("MJD")?.parse::<i64>()?;
            emit(&p, day, &[0, 43_200_000])?;
        }
    } else {
        for day in [
            57_752_i64, 57_753, 57_754, 57_755, 61_388, 61_389, 61_390, 61_391, 61_392, 61_393, 61_394,
        ] {
            emit(&p, day, &[0, 1, 21_600_000, 43_200_000, 86_399_999])?;
        }
    }
    Ok(())
}
