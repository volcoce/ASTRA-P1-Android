//! Research CSV input and output; no production ABI.
use astra_core::jpl_transits::{search_transits, TransitQuery};
use astra_core::spk_probe::Kernel;
use std::error::Error;

fn main() -> Result<(), Box<dyn Error>> {
    let mut args = std::env::args().skip(1);
    let bytes = std::fs::read(args.next().ok_or("kernel path")?)?;
    let kernel = Kernel::parse(&bytes).map_err(|error| format!("{error:?}"))?;
    let input = std::fs::read_to_string(args.next().ok_or("case CSV path")?)?;
    for line in input.lines().skip(1) {
        let [name, target, natal, aspect, orb, start, end]: [&str; 7] = line
            .split(',')
            .collect::<Vec<_>>()
            .try_into()
            .map_err(|_| "invalid transit fixture row")?;
        let query = TransitQuery {
            target: target.parse()?,
            natal_deg: natal.parse()?,
            aspect_deg: aspect.parse()?,
            orb_deg: orb.parse()?,
            start_tt: start.parse()?,
            end_tt: end.parse()?,
        };
        let result =
            search_transits(&kernel, query).map_err(|error| format!("{name}: {error:?}"))?;
        println!(
            "{name},summary,{},{},{}",
            result.windows.len(),
            result.contacts.len(),
            result.sample_step_seconds
        );
        for window in result.windows {
            println!(
                "{name},window,{:.9},{:.9},{},{},{}",
                window.start_tt,
                window.end_tt,
                window.start_clipped,
                window.end_clipped,
                window.uncertain
            );
        }
        for contact in result.contacts {
            println!(
                "{name},contact,{:.9},{:?},{:?},{:.12},{:?}",
                contact.tt_seconds,
                contact.level,
                contact.kind,
                contact.residual_deg,
                contact.motion
            );
        }
    }
    Ok(())
}
