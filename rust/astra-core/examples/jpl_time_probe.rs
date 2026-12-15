//! Independent-oracle CSV emitter, no production ABI.
use astra_core::contract::UtcInstant;
use astra_core::jpl_time::{
    from_tdb, from_tt, from_ut1, from_utc, Estimate, Evidence, Offset, Rotation, TimeError,
};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let file = std::env::args().nth(1).ok_or("time cases required")?;
    let data = std::fs::read_to_string(file)?;
    for line in data.lines().skip(1) {
        let fields = line.split(',').collect::<Vec<_>>();
        let [id, scale, epoch, delta, error, kind, scenario, scenario_error] = fields.as_slice()
        else {
            return Err("invalid time fixture row".into());
        };
        let value = epoch.parse::<f64>()?;
        if *scale == "UTC_DELETED" {
            let at = UtcInstant::from_unix_ms_f64(value)?;
            if !matches!(
                from_utc(at, None, Rotation::Unavailable),
                Err(TimeError::DeletedUtcLabel)
            ) {
                return Err(format!("{id}: expected deleted UTC label").into());
            }
            println!("{id},DELETED");
            continue;
        }
        let uncertainty = if error.is_empty() {
            None
        } else {
            Some(error.parse::<f64>()?)
        };
        let evidence = match *kind {
            "historical" => Evidence::HistoricalEstimate,
            "observed" => Evidence::Observed,
            "prediction" => Evidence::Prediction,
            "scenario" => Evidence::Scenario,
            _ => return Err("invalid evidence".into()),
        };
        let rotation = if delta.is_empty() {
            None
        } else {
            Some(Offset {
                value: Estimate::new(delta.parse()?, uncertainty).map_err(|e| format!("{e:?}"))?,
                evidence,
                source: "frozen oracle case",
            })
        };
        let result = match *scale {
            "UTC" | "UTC_DUT1" => {
                let at = UtcInstant::from_unix_ms_f64(value)?;
                let assumed = if scenario.is_empty() {
                    None
                } else {
                    let u = if scenario_error.is_empty() {
                        None
                    } else {
                        Some(scenario_error.parse::<f64>()?)
                    };
                    Some(Offset {
                        value: Estimate::new(scenario.parse()?, u).map_err(|e| format!("{e:?}"))?,
                        evidence: Evidence::Scenario,
                        source: "synthetic future UTC scenario",
                    })
                };
                let rot = rotation.map_or(Rotation::Unavailable, |v| {
                    if *scale == "UTC" {
                        Rotation::DeltaT(v)
                    } else {
                        Rotation::Dut1(v)
                    }
                });
                from_utc(at, assumed, rot)
            }
            "UT1" => from_ut1(
                Estimate::new(value, Some(0.0)).map_err(|e| format!("{e:?}"))?,
                rotation.ok_or("UT1 needs Delta T")?,
            ),
            "TT" => from_tt(
                Estimate::new(value, Some(0.0)).map_err(|e| format!("{e:?}"))?,
                rotation,
            ),
            "TDB" => from_tdb(
                Estimate::new(value, Some(0.0)).map_err(|e| format!("{e:?}"))?,
                rotation,
            ),
            _ => return Err("invalid time scale".into()),
        }
        .map_err(|e| format!("{e:?}"))?;
        let print = |value: Option<Estimate>| {
            value.map_or_else(|| "-".to_owned(), |v| format!("{:.12}", v.seconds()))
        };
        let err = |value: Option<Estimate>| {
            value
                .and_then(Estimate::uncertainty)
                .map_or_else(|| "-".to_owned(), |v| format!("{v:.12}"))
        };
        let tai = result.tai_minus_utc.map(|v| v.value);
        println!(
            "{id},{},{},{},{},{},{},{},{},{},{},{},{}",
            print(Some(result.tt)),
            print(Some(result.tdb)),
            print(result.ut1),
            print(result.delta_t),
            print(result.dut1),
            print(tai),
            err(Some(result.tt)),
            err(result.ut1),
            err(result.delta_t),
            err(result.dut1),
            err(Some(result.tdb)),
            result.tdb_in_reference_interval
        );
    }
    Ok(())
}
