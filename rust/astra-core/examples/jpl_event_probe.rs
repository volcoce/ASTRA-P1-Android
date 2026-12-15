//! Emit explicitly bracketed research events, never an application API.
use astra_core::contract::UtcInstant;
use astra_core::jpl_apparent_probe::DynamicalEpoch;
use astra_core::jpl_events::{find_event, EventKind};
use astra_core::spk_probe::Kernel;
use std::error::Error;

fn main() -> Result<(), Box<dyn Error>> {
    let file = std::env::args().nth(1).ok_or("DE442s path required")?;
    let bytes = std::fs::read(file)?;
    let kernel = Kernel::parse(&bytes).map_err(|error| format!("{error:?}"))?;
    let csv = include_str!("../../../tests/fixtures/jpl-event-brackets.csv");
    for line in csv.lines().skip(1) {
        let [name, kind, first, second, degrees, millis, hours]: [&str; 7] = line
            .split(',')
            .collect::<Vec<_>>()
            .try_into()
            .map_err(|_| "invalid event fixture row")?;
        let first = first.parse()?;
        let event = match kind {
            "longitude" => EventKind::Longitude {
                target: first,
                degrees: degrees.parse()?,
            },
            "separation" => EventKind::Separation {
                first,
                second: second.parse()?,
                degrees: degrees.parse()?,
            },
            "station" => EventKind::Station { target: first },
            _ => return Err(format!("unknown event type {kind}").into()),
        };
        let at = UtcInstant::new(millis.parse()?)?;
        let center = DynamicalEpoch::from_known_utc(at)
            .map_err(|error| format!("{error:?}"))?
            .tt_seconds;
        let half_width = hours.parse::<f64>()? * 3600.0;
        let start = center - half_width;
        let end = center + half_width;
        let root =
            find_event(&kernel, event, start, end).map_err(|error| format!("{name}: {error:?}"))?;
        println!("{name},{kind},{first},{second},{degrees},{center:.9},{start:.9},{end:.9},{:.9},{:.9},{:.9},{:.12}",
            root.tt_seconds, root.bracket_start_tt, root.bracket_end_tt, root.residual);
    }
    Ok(())
}
