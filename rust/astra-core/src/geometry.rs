//! R2.3 tropical horizon geometry, preserving the legacy numerical algorithm.
use crate::contract::{BirthTime, GeoPosition, HouseSystem};
use crate::normalize_angle as norm;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct TropicalHouses {
    pub ascendant: f64,
    pub midheaven: f64,
    pub cusps: [f64; 12],
    pub system: HouseSystem,
    pub polar_fallback: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GeometryError {
    InvalidSiderealTime,
    GeographicPole,
}

fn equatorial(lon: f64, eps: f64) -> (f64, f64) {
    let l = lon.to_radians();
    let e = eps.to_radians();
    (
        norm((l.sin() * e.cos()).atan2(l.cos()).to_degrees()),
        (e.sin() * l.sin()).asin().to_degrees(),
    )
}

fn bisect(fn_value: impl Fn(f64) -> f64, first: f64, last: f64) -> Option<f64> {
    let mut a = first + 0.000001;
    let mut b = last - 0.000001;
    let mut fa = fn_value(a);
    let fb = fn_value(b);
    if !fa.is_finite() || !fb.is_finite() || fa * fb > 0.0 {
        return None;
    }
    for _ in 0..55 {
        let m = (a + b) / 2.0;
        let fm = fn_value(m);
        if !fm.is_finite() {
            return None;
        }
        if fm * fa <= 0.0 {
            b = m;
        } else {
            a = m;
            fa = fm;
        }
    }
    Some(norm((a + b) / 2.0))
}

/// GAST is supplied by the existing ephemeris provider, in hours.
pub fn tropical_houses(
    birth: BirthTime,
    location: GeoPosition,
    gast: f64,
) -> Result<Option<TropicalHouses>, GeometryError> {
    if !birth.allows_angles_and_houses() {
        return Ok(None);
    }
    if !gast.is_finite() || !(gast * 15.0).is_finite() {
        return Err(GeometryError::InvalidSiderealTime);
    }
    let lat = location.latitude();
    if lat.abs() > 89.999 {
        return Err(GeometryError::GeographicPole);
    }
    let jd = birth.instant().unix_ms() as f64 / 86400000.0 + 2440587.5;
    let centuries = (jd - 2451545.0) / 36525.0;
    let eps = (84381.448 - 46.8150 * centuries - 0.00059 * centuries * centuries
        + 0.001813 * centuries * centuries * centuries)
        / 3600.0;
    let t = norm(gast * 15.0 + location.longitude()).to_radians();
    let phi = lat.to_radians();
    let e = eps.to_radians();
    let mc = norm(t.sin().atan2(t.cos() * e.cos()).to_degrees());
    let a = phi.cos() * t.cos();
    let b = phi.cos() * t.sin() * e.cos() + phi.sin() * e.sin();
    let mut asc = norm((-a).atan2(b).to_degrees());
    let east = -t.sin() * asc.to_radians().cos()
        + t.cos() * e.cos() * asc.to_radians().sin();
    if east < 0.0 {
        asc = norm(asc + 180.0);
    }
    let fallback = || TropicalHouses {
        ascendant: asc,
        midheaven: mc,
        cusps: std::array::from_fn(|i| norm(asc + 30.0 * i as f64)),
        system: HouseSystem::Equal,
        polar_fallback: true,
    };
    let first = if asc < mc { asc + 360.0 } else { asc };
    let ic = mc + 180.0;
    let desc = first + 180.0;
    if lat.abs() >= 66.56 || !(mc < first && first < ic && ic < desc && desc < mc + 360.0) {
        return Ok(Some(fallback()));
    }
    let ra0 = equatorial(mc, eps).0;
    let mut cusps = [0.0; 12];
    cusps[0] = asc;
    cusps[3] = norm(ic);
    cusps[6] = norm(desc);
    cusps[9] = mc;
    for (house, start, finish) in [
        (11, mc, first),
        (12, mc, first),
        (2, first, ic),
        (3, first, ic),
        (5, ic, desc),
        (6, ic, desc),
        (8, desc, mc + 360.0),
        (9, desc, mc + 360.0),
    ] {
        let equation = |l| {
            let (ra, dec) = equatorial(l, eps);
            let cos_arc = -phi.tan() * dec.to_radians().tan();
            let semi = cos_arc.acos().to_degrees();
            let target = match house {
                11 => -semi / 3.0,
                12 => -2.0 * semi / 3.0,
                2 => -semi - (180.0 - semi) / 3.0,
                3 => -semi - 2.0 * (180.0 - semi) / 3.0,
                5 => -180.0 - (180.0 - semi) / 3.0,
                6 => -180.0 - 2.0 * (180.0 - semi) / 3.0,
                8 => -360.0 + 2.0 * semi / 3.0,
                9 => -360.0 + semi / 3.0,
                _ => unreachable!(),
            };
            -norm(ra - ra0) - target
        };
        let Some(cusp) = bisect(equation, start, finish) else {
            return Ok(Some(fallback()));
        };
        cusps[house - 1] = cusp;
    }
    Ok(Some(TropicalHouses {
        ascendant: asc,
        midheaven: mc,
        cusps,
        system: HouseSystem::Placidus,
        polar_fallback: false,
    }))
}
