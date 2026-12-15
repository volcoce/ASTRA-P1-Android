//! Experimental longitude-only port of Astronomy Engine 2.1.19.
//! Derived from the MIT-licensed JavaScript model (Don Cross).
//! See docs/rust-r3-ephemeris.md for provenance, limits and validation.
//! This is not a production provider or a complete ephemeris.

/*
Astronomy Engine 2.1.19
https://github.com/cosinekitty/astronomy

MIT License

Copyright (c) 2019-2025 Don Cross <cosinekitty@gmail.com>

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
*/

use crate::contract::{CoreError, Longitude, UtcInstant};
use crate::{J2000_UNIX_MS, MS_PER_DAY};
use std::f64::consts::{PI, TAU};

const ARCSEC: f64 = PI / (180.0 * 3600.0);
const LIGHT_AU_PER_DAY: f64 = 173.1446326846693;

#[rustfmt::skip]
const EARTH_L: &[&[[f64; 3]]] = &[
    &[
        [1.75347045673, 0.0, 0.0],
        [0.03341656453, 4.66925680415, 6283.0758499914],
        [0.00034894275, 4.62610242189, 12566.1516999828],
        [0.00003417572, 2.82886579754, 3.523118349],
        [0.00003497056, 2.74411783405, 5753.3848848968],
        [0.00003135899, 3.62767041756, 77713.7714681205],
        [0.00002676218, 4.41808345438, 7860.4193924392],
        [0.00002342691, 6.13516214446, 3930.2096962196],
        [0.00001273165, 2.03709657878, 529.6909650946],
        [0.00001324294, 0.74246341673, 11506.7697697936],
        [0.00000901854, 2.04505446477, 26.2983197998],
        [0.00001199167, 1.10962946234, 1577.3435424478],
        [0.00000857223, 3.50849152283, 398.1490034082],
        [0.00000779786, 1.17882681962, 5223.6939198022],
        [0.0000099025, 5.23268072088, 5884.9268465832],
        [0.00000753141, 2.53339052847, 5507.5532386674],
        [0.00000505267, 4.58292599973, 18849.2275499742],
        [0.00000492392, 4.20505711826, 775.522611324],
        [0.00000356672, 2.91954114478, 0.0673103028],
        [0.00000284125, 1.89869240932, 796.2980068164],
        [0.00000242879, 0.34481445893, 5486.777843175],
        [0.00000317087, 5.84901948512, 11790.6290886588],
        [0.00000271112, 0.31486255375, 10977.078804699],
        [0.00000206217, 4.80646631478, 2544.3144198834],
        [0.00000205478, 1.86953770281, 5573.1428014331],
        [0.00000202318, 2.45767790232, 6069.7767545534],
        [0.00000126225, 1.08295459501, 20.7753954924],
        [0.00000155516, 0.83306084617, 213.299095438],
    ],
    &[
        [6283.0758499914, 0.0, 0.0],
        [0.00206058863, 2.67823455808, 6283.0758499914],
        [0.00004303419, 2.63512233481, 12566.1516999828],
    ],
    &[
        [0.00008721859, 1.07253635559, 6283.0758499914],
    ],
];

#[rustfmt::skip]
const EARTH_B: &[&[[f64; 3]]] = &[
    &[

    ],
    &[
        [0.00227777722, 3.4137662053, 6283.0758499914],
        [0.00003805678, 3.37063423795, 12566.1516999828],
    ],
];

#[rustfmt::skip]
const EARTH_R: &[&[[f64; 3]]] = &[
    &[
        [1.00013988784, 0.0, 0.0],
        [0.01670699632, 3.09846350258, 6283.0758499914],
        [0.00013956024, 3.05524609456, 12566.1516999828],
        [0.0000308372, 5.19846674381, 77713.7714681205],
        [0.00001628463, 1.17387558054, 5753.3848848968],
        [0.00001575572, 2.84685214877, 7860.4193924392],
        [0.00000924799, 5.45292236722, 11506.7697697936],
        [0.00000542439, 4.56409151453, 3930.2096962196],
        [0.0000047211, 3.66100022149, 5884.9268465832],
        [8.5831e-7, 1.27079125277, 161000.6857376741],
        [5.7056e-7, 2.01374292245, 83996.84731811189],
        [5.5736e-7, 5.2415979917, 71430.69561812909],
        [0.00000174844, 3.01193636733, 18849.2275499742],
        [0.00000243181, 4.2734953079, 11790.6290886588],
    ],
    &[
        [0.00103018607, 1.10748968172, 6283.0758499914],
        [0.00001721238, 1.06442300386, 12566.1516999828],
    ],
    &[
        [0.00004359385, 5.78455133808, 6283.0758499914],
    ],
];

#[rustfmt::skip]
const LUNAR_TERMS: &[(f64, [i32; 4])] = &[
    (13.902, [0, 0, 0, 4]),
    (0.403, [0, 0, 0, 3]),
    (2369.912, [0, 0, 0, 2]),
    (-125.154, [0, 0, 0, 1]),
    (1.979, [1, 0, 0, 4]),
    (191.953, [1, 0, 0, 2]),
    (-8.466, [1, 0, 0, 1]),
    (22639.5, [1, 0, 0, 0]),
    (18.609, [1, 0, 0, -1]),
    (-4586.465, [1, 0, 0, -2]),
    (3.215, [1, 0, 0, -3]),
    (-38.428, [1, 0, 0, -4]),
    (-0.393, [1, 0, 0, -6]),
    (-0.289, [0, 1, 0, 4]),
    (-24.42, [0, 1, 0, 2]),
    (18.023, [0, 1, 0, 1]),
    (-668.146, [0, 1, 0, 0]),
    (0.56, [0, 1, 0, -1]),
    (-165.145, [0, 1, 0, -2]),
    (-1.877, [0, 1, 0, -4]),
    (0.213, [2, 0, 0, 4]),
    (14.387, [2, 0, 0, 2]),
    (-0.586, [2, 0, 0, 1]),
    (769.016, [2, 0, 0, 0]),
    (1.75, [2, 0, 0, -1]),
    (-211.656, [2, 0, 0, -2]),
    (1.225, [2, 0, 0, -3]),
    (-30.773, [2, 0, 0, -4]),
    (-0.57, [2, 0, 0, -6]),
    (-2.921, [1, 1, 0, 2]),
    (1.267, [1, 1, 0, 1]),
    (-109.673, [1, 1, 0, 0]),
    (-205.962, [1, 1, 0, -2]),
    (0.233, [1, 1, 0, -3]),
    (-4.391, [1, 1, 0, -4]),
    (0.283, [1, -1, 0, 4]),
    (14.577, [1, -1, 0, 2]),
    (147.687, [1, -1, 0, 0]),
    (-1.089, [1, -1, 0, -1]),
    (28.475, [1, -1, 0, -2]),
    (-0.276, [1, -1, 0, -3]),
    (0.636, [1, -1, 0, -4]),
    (-0.189, [0, 2, 0, 2]),
    (-7.486, [0, 2, 0, 0]),
    (-8.096, [0, 2, 0, -2]),
    (-5.741, [0, 0, 2, 2]),
    (0.255, [0, 0, 2, 1]),
    (-411.608, [0, 0, 2, 0]),
    (0.584, [0, 0, 2, -1]),
    (-55.173, [0, 0, 2, -2]),
    (0.254, [0, 0, 2, -3]),
    (0.025, [0, 0, 2, -4]),
    (1.06, [3, 0, 0, 2]),
    (36.124, [3, 0, 0, 0]),
    (-13.193, [3, 0, 0, -2]),
    (-1.187, [3, 0, 0, -4]),
    (-0.293, [3, 0, 0, -6]),
    (-0.29, [2, 1, 0, 2]),
    (-7.649, [2, 1, 0, 0]),
    (-8.627, [2, 1, 0, -2]),
    (-2.74, [2, 1, 0, -4]),
    (1.181, [2, -1, 0, 2]),
    (9.703, [2, -1, 0, 0]),
    (-0.352, [2, -1, 0, -1]),
    (-2.494, [2, -1, 0, -2]),
    (0.36, [2, -1, 0, -4]),
    (-1.167, [1, 2, 0, 0]),
    (-7.412, [1, 2, 0, -2]),
    (-0.311, [1, 2, 0, -4]),
    (0.757, [1, -2, 0, 2]),
    (2.58, [1, -2, 0, 0]),
    (2.533, [1, -2, 0, -2]),
    (-0.344, [0, 3, 0, -2]),
    (-0.992, [1, 0, 2, 2]),
    (-45.099, [1, 0, 2, 0]),
    (-0.179, [1, 0, 2, -2]),
    (-0.301, [1, 0, 2, -4]),
    (-6.382, [1, 0, -2, 2]),
    (39.528, [1, 0, -2, 0]),
    (9.366, [1, 0, -2, -2]),
    (0.202, [1, 0, -2, -4]),
    (0.415, [0, 1, 2, 0]),
    (-2.152, [0, 1, 2, -2]),
    (-1.44, [0, 1, -2, 2]),
    (0.384, [0, 1, -2, -2]),
    (1.938, [4, 0, 0, 0]),
    (-0.952, [4, 0, 0, -2]),
    (-0.551, [3, 1, 0, 0]),
    (-0.482, [3, 1, 0, -2]),
    (0.681, [3, -1, 0, 0]),
    (-0.297, [2, 2, 0, -2]),
    (0.254, [2, -2, 0, -2]),
    (-0.25, [1, 3, 0, -2]),
    (-3.996, [2, 0, 2, 0]),
    (0.557, [2, 0, 2, -2]),
    (-0.459, [2, 0, -2, 2]),
    (-1.298, [2, 0, -2, 0]),
    (0.538, [2, 0, -2, -2]),
    (0.263, [1, 1, 2, 0]),
    (0.426, [1, 1, -2, -2]),
    (-0.304, [1, -1, 2, 0]),
    (-0.372, [1, -1, -2, 2]),
    (0.418, [0, 0, 4, 0]),
    (-0.33, [3, 0, 2, 0]),
];

// Match the legacy engine's Delta T approximation, including the margin
// around 1900 and its extrapolated future values. UT is days from J2000.
fn terrestrial_days(ut: f64) -> f64 {
    let year = 2000.0 + (ut - 14.0) / 365.24217;
    let delta = if year < 1900.0 {
        let t = year - 1860.0;
        7.62 + 0.5737 * t - 0.251754 * t.powi(2) + 0.01680668 * t.powi(3) - 0.0004473624 * t.powi(4)
            + t.powi(5) / 233174.0
    } else if year < 1920.0 {
        let t = year - 1900.0;
        -2.79 + 1.494119 * t - 0.0598939 * t.powi(2) + 0.0061966 * t.powi(3) - 0.000197 * t.powi(4)
    } else if year < 1941.0 {
        let t = year - 1920.0;
        21.2 + 0.84493 * t - 0.0761 * t.powi(2) + 0.0020936 * t.powi(3)
    } else if year < 1961.0 {
        let t = year - 1950.0;
        29.07 + 0.407 * t - t.powi(2) / 233.0 + t.powi(3) / 2547.0
    } else if year < 1986.0 {
        let t = year - 1975.0;
        45.45 + 1.067 * t - t.powi(2) / 260.0 - t.powi(3) / 718.0
    } else if year < 2005.0 {
        let t = year - 2000.0;
        63.86 + 0.3345 * t - 0.060374 * t.powi(2)
            + 0.0017275 * t.powi(3)
            + 0.000651814 * t.powi(4)
            + 0.00002373599 * t.powi(5)
    } else if year < 2050.0 {
        let t = year - 2000.0;
        62.92 + 0.32217 * t + 0.005589 * t * t
    } else {
        let t = (year - 1820.0) / 100.0;
        -20.0 + 32.0 * t * t - 0.5628 * (2150.0 - year)
    };
    ut + delta / 86400.0
}

fn utc_days(at: UtcInstant) -> f64 {
    (at.unix_ms() as f64 - J2000_UNIX_MS) / MS_PER_DAY
}

fn mean_obliquity(t: f64) -> f64 {
    (((((-434e-10 * t - 576e-9) * t + 0.0020034) * t - 0.0001831) * t - 46.836769) * t + 84381.406)
        * ARCSEC
}

fn nutation_longitude(t: f64) -> f64 {
    let angle = |v: f64| (v % 1296000.0) * ARCSEC;
    let solar_anomaly = angle(1287104.79305 + t * 129596581.0481);
    let latitude = angle(335779.526232 + t * 1739527262.8478);
    let elongation = angle(1072260.70369 + t * 1602961601.209);
    let node = angle(450160.398036 - t * 6962890.5431);
    let terms = [
        (node, -172064161.0 - 174666.0 * t, 33386.0),
        (
            2.0 * (latitude - elongation + node),
            -13170906.0 - 1675.0 * t,
            -13696.0,
        ),
        (2.0 * (latitude + node), -2276413.0 - 234.0 * t, 2796.0),
        (2.0 * node, 2074554.0 + 207.0 * t, -698.0),
        (solar_anomaly, 1475877.0 - 3633.0 * t, 11817.0),
    ];
    let sum: f64 = terms
        .into_iter()
        .map(|(a, s, c)| s * a.sin() + c * a.cos())
        .sum();
    (-0.000135 + sum * 1e-7) * ARCSEC
}

fn lunar_longitude(t: f64, nutation: f64) -> f64 {
    let t2 = t * t;
    let sin_turn = |x: f64| (TAU * x).sin();
    let r0 = sin_turn(0.19833 + 0.05611 * t);
    let ot = sin_turn(0.27869 + 0.04508 * t);
    let rt = sin_turn(0.16827 - 0.36903 * t);
    let st = sin_turn(0.34734 - 5.37261 * t);
    let it = sin_turn(0.10498 - 5.37899 * t);
    let l0 = sin_turn(0.42681 - 0.41855 * t);
    let ue = sin_turn(0.14943 - 5.37511 * t);
    let v = 0.84 * r0 + 0.31 * ot + 14.27 * rt + 7.26 * st + 0.28 * it + 0.24 * l0;
    let b = 2.94 * r0 + 0.31 * ot + 14.27 * rt + 9.34 * st + 1.12 * it + 0.83 * l0;
    let o = -6.4 * r0 - 1.89 * l0;
    let r = 0.21 * r0 + 0.31 * ot + 14.27 * rt - 88.7 * st - 15.3 * it + 0.24 * l0 - 1.86 * ue;
    let m = -3332e-9 * sin_turn(0.59734 - 5.37261 * t)
        - 539e-9 * sin_turn(0.35498 - 5.37899 * t)
        - 64e-9 * sin_turn(0.39943 - 5.37511 * t);
    let argument = |turns: f64, correction: f64| TAU * turns.rem_euclid(1.0) + correction * ARCSEC;
    let mean = argument(0.60643382 + 1336.85522467 * t - 313e-8 * t2, v);
    let args = [
        argument(0.37489701 + 1325.55240982 * t + 2565e-8 * t2, b),
        argument(0.99312619 + 99.99735956 * t - 44e-8 * t2, o),
        argument(0.25909118 + 1342.2278298 * t - 892e-8 * t2, r),
        argument(0.82736186 + 1236.85308708 * t - 397e-8 * t2, v - o),
    ];
    let scales = [
        1.000002208,
        0.997504612 - 0.002495388 * t,
        1.000002708 + 139.978 * m,
        1.0,
    ];
    // Every harmonic order is in -6..=6. Reuse powers of the four
    // amplitude factors instead of exponentiating for each periodic term.
    let powers = scales.map(|factor| {
        let mut values = [1.0; 7];
        for n in 1..values.len() {
            values[n] = values[n - 1] * factor;
        }
        values
    });
    let mut correction = 0.0;
    for &(amplitude, orders) in LUNAR_TERMS {
        let mut angle = 0.0;
        let mut scale = 1.0;
        for ((arg, values), order) in args.iter().zip(powers.iter()).zip(orders) {
            angle += arg * f64::from(order);
            scale *= values[order.unsigned_abs() as usize];
        }
        correction += amplitude * scale * angle.sin();
    }
    for (amplitude, phase, frequency) in [
        (0.82, 0.7736, -62.5512),
        (0.31, 0.0466, -125.1025),
        (0.35, 0.5785, -25.1042),
        (0.66, 0.4591, 1335.8075),
        (0.64, 0.313, -91.568),
        (1.14, 0.148, 1331.2898),
        (0.21, 0.5918, 1056.5859),
        (0.44, 0.5784, 1322.8595),
        (0.24, 0.2275, -5.7374),
        (0.28, 0.2965, 2.6929),
        (0.33, 0.3132, 6.3368),
    ] {
        correction += amplitude * sin_turn(phase + frequency * t);
    }
    // In ecliptic-of-date longitude the nutation/obliquity rotation
    // reduces to adding nutation in longitude; latitude and distance
    // terms are not required for this restricted output.
    (mean + correction * ARCSEC + nutation).to_degrees()
}

fn vsop(series: &[&[[f64; 3]]], t: f64) -> f64 {
    let mut sum = 0.0;
    let mut power = 1.0;
    for group in series {
        let subtotal: f64 = group.iter().map(|[a, p, f]| a * (p + t * f).cos()).sum();
        sum += power * subtotal;
        power *= t;
    }
    sum
}

fn earth_j2000(ut: f64) -> [f64; 3] {
    earth_j2000_tt(terrestrial_days(ut))
}

fn earth_j2000_tt(tt: f64) -> [f64; 3] {
    let t = tt / 365250.0;
    let l = vsop(EARTH_L, t);
    let b = vsop(EARTH_B, t);
    let radius = vsop(EARTH_R, t);
    let x = radius * b.cos() * l.cos();
    let y = radius * b.cos() * l.sin();
    let z = radius * b.sin();
    [
        x + 44036e-11 * y - 190919e-12 * z,
        -479966e-12 * x + 0.917482137087 * y - 0.397776982902 * z,
        0.397776982902 * y + 0.917482137087 * z,
    ]
}

// Precess the J2000 equatorial vector to mean equator of date, then
// rotate to mean ecliptic. Nutation in longitude is applied separately.
fn ecliptic_of_date([x, y, z]: [f64; 3], t: f64, nutation: f64) -> f64 {
    let o = 84381.406 * ARCSEC;
    let psi = ((((-951e-10 * t + 132851e-9) * t - 0.00114045) * t - 1.0790069) * t + 5038.481507)
        * t
        * ARCSEC;
    let omega = (((((3337e-10 * t - 467e-9) * t - 0.00772503) * t + 0.0512623) * t - 0.025754) * t
        + 84381.406)
        * ARCSEC;
    let chi = ((((-56e-9 * t + 170663e-9) * t - 0.00121197) * t - 2.3814292) * t + 10.556403)
        * t
        * ARCSEC;
    let (c, a) = o.sin_cos();
    let (u, l) = (-psi).sin_cos();
    let (h, d) = (-omega).sin_cos();
    let (m, p) = chi.sin_cos();
    let px = (p * l - u * m * d) * x
        + (p * u * a + m * d * l * a - c * m * h) * y
        + (p * u * c + m * d * l * c + a * m * h) * z;
    let py = (-m * l - u * p * d) * x
        + (-m * u * a + p * d * l * a - c * p * h) * y
        + (-m * u * c + p * d * l * c + a * p * h) * z;
    let pz = u * h * x + (-h * l * a - c * d) * y + (-h * l * c + d * a) * z;
    let eps = mean_obliquity(t);
    ((py * eps.cos() + pz * eps.sin()).atan2(px) + nutation).to_degrees()
}

// Reuse the initial geometric Earth vector in the light-time iteration.
fn apparent_earth(ut: f64, earth: [f64; 3]) -> [f64; 3] {
    apparent_earth_with_time(ut, earth, terrestrial_days)
}

fn apparent_earth_with_time(
    epoch: f64,
    mut earth: [f64; 3],
    to_tt: impl Fn(f64) -> f64,
) -> [f64; 3] {
    let mut sample = epoch;
    for iteration in 0..10 {
        let distance = earth.iter().map(|v| v * v).sum::<f64>().sqrt();
        let next = epoch - distance / LIGHT_AU_PER_DAY;
        if iteration == 9 || (to_tt(next) - to_tt(sample)).abs() < 1e-9 {
            break;
        }
        sample = next;
        earth = earth_j2000_tt(to_tt(sample));
    }
    earth
}

fn solar_from_earth(earth: [f64; 3], t: f64, nutation: f64) -> f64 {
    ecliptic_of_date(earth.map(|v| -v), t, nutation)
}

/// Geocentric apparent tropical solar longitude, matching the legacy Sun path.
pub fn sun_longitude(at: UtcInstant) -> Result<Longitude, CoreError> {
    let ut = utc_days(at);
    let t = terrestrial_days(ut) / 36525.0;
    let earth = apparent_earth(ut, earth_j2000(ut));
    Longitude::new(solar_from_earth(earth, t, nutation_longitude(t)))
}

/// Geocentric ecliptic-of-date lunar longitude, matching EclipticGeoMoon.
pub fn moon_longitude(at: UtcInstant) -> Result<Longitude, CoreError> {
    let t = terrestrial_days(utc_days(at)) / 36525.0;
    Longitude::new(lunar_longitude(t, nutation_longitude(t)))
}

/// Oriented lunar phase angle, matching the legacy non-aberrated Sun convention.
pub fn lunar_phase_angle(at: UtcInstant) -> Result<Longitude, CoreError> {
    let ut = utc_days(at);
    let t = terrestrial_days(ut) / 36525.0;
    let nutation = nutation_longitude(t);
    let moon = lunar_longitude(t, nutation);
    let sun = solar_from_earth(earth_j2000(ut), t, nutation);
    Longitude::new(moon - sun)
}

/// Experimental grouped result; no production ABI or persistence contract.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct SolarLunarPosition {
    pub sun: Longitude,
    pub moon: Longitude,
    pub phase: Longitude,
}

/// Compute the three daily-sky outputs together, sharing the lunar series,
/// geometric Earth vector, time conversion and nutation.
pub fn solar_lunar_position(at: UtcInstant) -> Result<SolarLunarPosition, CoreError> {
    solar_lunar_position_with_time(utc_days(at), terrestrial_days)
}

/// Experimental alternative for confirmed ordinary UTC instants only.
/// The calculation uses TT directly, including the continuous light-time
/// iteration; it does not treat the emission epoch as a civil UTC label.
/// No fallback to a polynomial is implicit.
pub fn solar_lunar_position_known_utc(
    at: UtcInstant,
) -> Result<Option<SolarLunarPosition>, CoreError> {
    let Some(offset) = crate::time_scales::known_tt_minus_utc_seconds(at) else {
        return Ok(None);
    };
    let tt = utc_days(at) + offset / 86400.0;
    solar_lunar_position_with_time(tt, |days| days).map(Some)
}

fn solar_lunar_position_with_time(
    epoch: f64,
    to_tt: impl Fn(f64) -> f64,
) -> Result<SolarLunarPosition, CoreError> {
    let tt = to_tt(epoch);
    let t = tt / 36525.0;
    let nutation = nutation_longitude(t);
    let moon = lunar_longitude(t, nutation);
    let earth = earth_j2000_tt(tt);
    let geometric_sun = solar_from_earth(earth, t, nutation);
    let apparent_earth = apparent_earth_with_time(epoch, earth, to_tt);
    let apparent_sun = solar_from_earth(apparent_earth, t, nutation);
    Ok(SolarLunarPosition {
        sun: Longitude::new(apparent_sun)?,
        moon: Longitude::new(moon)?,
        phase: Longitude::new(moon - geometric_sun)?,
    })
}

/// Diagnostic geometric comparison at the legacy model's dynamical epoch.
/// TDB is approximated by TT here (millisecond-level periodic difference).
/// Not a production time-scale or apparent-place API.
pub fn spk_comparison_epoch(at: UtcInstant) -> f64 {
    terrestrial_days(utc_days(at)) * 86400.0
}

/// Shared legacy ecliptic-of-date rotation for a geometric J2000 vector.
/// This does not add light time, stellar aberration or gravitational deflection.
pub fn geometric_spk_longitude(vector: [f64; 3], et: f64) -> Result<Longitude, CoreError> {
    let t = et / (86400.0 * 36525.0);
    Longitude::new(ecliptic_of_date(vector, t, nutation_longitude(t)))
}
