//! Experimental longitude-only port of Astronomy Engine 2.1.19.
//!
//! Derived from the MIT-licensed JavaScript model (Don Cross).
//! See docs/jpl-ephemeris.md for provenance, limits and validation.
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
const LIGHT_AU_PER_DAY: f64 = 173.144_632_684_669_3;

#[rustfmt::skip]
const EARTH_L: &[&[[f64; 3]]] = &[
    &[
        [1.753_470_456_73, 0.0, 0.0],
        [0.033_416_564_53, 4.669_256_804_15, 6_283.075_849_991_4],
        [0.000_348_942_75, 4.626_102_421_89, 12_566.151_699_982_8],
        [0.000_034_175_72, 2.828_865_797_54, 3.523_118_349],
        [0.000_034_970_56, 2.744_117_834_05, 5_753.384_884_896_8],
        [0.000_031_358_99, 3.627_670_417_56, 77_713.771_468_120_5],
        [0.000_026_762_18, 4.418_083_454_38, 7_860.419_392_439_2],
        [0.000_023_426_91, 6.135_162_144_46, 3_930.209_696_219_6],
        [0.000_012_731_65, 2.037_096_578_78, 529.690_965_094_6],
        [0.000_013_242_94, 0.742_463_416_73, 11_506.769_769_793_6],
        [0.000_009_018_54, 2.045_054_464_77, 26.298_319_799_8],
        [0.000_011_991_67, 1.109_629_462_34, 1_577.343_542_447_8],
        [0.000_008_572_23, 3.508_491_522_83, 398.149_003_408_2],
        [0.000_007_797_86, 1.178_826_819_62, 5_223.693_919_802_2],
        [0.000_009_902_5, 5.232_680_720_88, 5_884.926_846_583_2],
        [0.000_007_531_41, 2.533_390_528_47, 5_507.553_238_667_4],
        [0.000_005_052_67, 4.582_925_999_73, 18_849.227_549_974_2],
        [0.000_004_923_92, 4.205_057_118_26, 775.522_611_324],
        [0.000_003_566_72, 2.919_541_144_78, 0.067_310_302_8],
        [0.000_002_841_25, 1.898_692_409_32, 796.298_006_816_4],
        [0.000_002_428_79, 0.344_814_458_93, 5_486.777_843_175],
        [0.000_003_170_87, 5.849_019_485_12, 11_790.629_088_658_8],
        [0.000_002_711_12, 0.314_862_553_75, 10_977.078_804_699],
        [0.000_002_062_17, 4.806_466_314_78, 2_544.314_419_883_4],
        [0.000_002_054_78, 1.869_537_702_81, 5_573.142_801_433_1],
        [0.000_002_023_18, 2.457_677_902_32, 6_069.776_754_553_4],
        [0.000_001_262_25, 1.082_954_595_01, 20.775_395_492_4],
        [0.000_001_555_16, 0.833_060_846_17, 213.299_095_438],
    ],
    &[
        [6_283.075_849_991_4, 0.0, 0.0],
        [0.002_060_588_63, 2.678_234_558_08, 6_283.075_849_991_4],
        [0.000_043_034_19, 2.635_122_334_81, 12_566.151_699_982_8],
    ],
    &[
        [0.000_087_218_59, 1.072_536_355_59, 6_283.075_849_991_4],
    ],
];

#[rustfmt::skip]
const EARTH_B: &[&[[f64; 3]]] = &[
    &[

    ],
    &[
        [0.002_277_777_22, 3.413_766_205_3, 6_283.075_849_991_4],
        [0.000_038_056_78, 3.370_634_237_95, 12_566.151_699_982_8],
    ],
];

#[rustfmt::skip]
const EARTH_R: &[&[[f64; 3]]] = &[
    &[
        [1.000_139_887_84, 0.0, 0.0],
        [0.016_706_996_32, 3.098_463_502_58, 6_283.075_849_991_4],
        [0.000_139_560_24, 3.055_246_094_56, 12_566.151_699_982_8],
        [0.000_030_837_2, 5.198_466_743_81, 77_713.771_468_120_5],
        [0.000_016_284_63, 1.173_875_580_54, 5_753.384_884_896_8],
        [0.000_015_755_72, 2.846_852_148_77, 7_860.419_392_439_2],
        [0.000_009_247_99, 5.452_922_367_22, 11_506.769_769_793_6],
        [0.000_005_424_39, 4.564_091_514_53, 3_930.209_696_219_6],
        [0.000_004_721_1, 3.661_000_221_49, 5_884.926_846_583_2],
        [8.5831e-7, 1.270_791_252_77, 161_000.685_737_674_1],
        [5.7056e-7, 2.013_742_922_45, 83_996.847_318_111_89],
        [5.5736e-7, 5.241_597_991_7, 71_430.695_618_129_09],
        [0.000_001_748_44, 3.011_936_367_33, 18_849.227_549_974_2],
        [0.000_002_431_81, 4.273_495_307_9, 11_790.629_088_658_8],
    ],
    &[
        [0.001_030_186_07, 1.107_489_681_72, 6_283.075_849_991_4],
        [0.000_017_212_38, 1.064_423_003_86, 12_566.151_699_982_8],
    ],
    &[
        [0.000_043_593_85, 5.784_551_338_08, 6_283.075_849_991_4],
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
#[expect(
    clippy::suboptimal_flops,
    reason = "Preserve the validated non-fused floating-point arithmetic order"
)]
fn terrestrial_days(ut: f64) -> f64 {
    let year = 2000.0 + (ut - 14.0) / 365.24217;
    let delta = if year < 1900.0 {
        let t = year - 1860.0;
        7.62 + 0.5737 * t - 0.251_754 * t.powi(2) + 0.016_806_68 * t.powi(3)
            - 0.000_447_362_4 * t.powi(4)
            + t.powi(5) / 233_174.0
    } else if year < 1920.0 {
        let t = year - 1900.0;
        -2.79 + 1.494_119 * t - 0.059_893_9 * t.powi(2) + 0.006_196_6 * t.powi(3)
            - 0.000_197 * t.powi(4)
    } else if year < 1941.0 {
        let t = year - 1920.0;
        21.2 + 0.84493 * t - 0.0761 * t.powi(2) + 0.002_093_6 * t.powi(3)
    } else if year < 1961.0 {
        let t = year - 1950.0;
        29.07 + 0.407 * t - t.powi(2) / 233.0 + t.powi(3) / 2547.0
    } else if year < 1986.0 {
        let t = year - 1975.0;
        45.45 + 1.067 * t - t.powi(2) / 260.0 - t.powi(3) / 718.0
    } else if year < 2005.0 {
        let t = year - 2000.0;
        63.86 + 0.3345 * t - 0.060_374 * t.powi(2)
            + 0.001_727_5 * t.powi(3)
            + 0.000_651_814 * t.powi(4)
            + 0.000_023_735_99 * t.powi(5)
    } else if year < 2050.0 {
        let t = year - 2000.0;
        62.92 + 0.32217 * t + 0.005_589 * t * t
    } else {
        let t = (year - 1820.0) / 100.0;
        -20.0 + 32.0 * t * t - 0.5628 * (2150.0 - year)
    };
    ut + delta / 86400.0
}

fn utc_days(at: UtcInstant) -> f64 {
    (at.unix_ms_f64() - J2000_UNIX_MS) / MS_PER_DAY
}

#[expect(
    clippy::suboptimal_flops,
    reason = "Preserve the validated non-fused floating-point arithmetic order"
)]
fn mean_obliquity(t: f64) -> f64 {
    (((((-434e-10 * t - 576e-9) * t + 0.002_003_4) * t - 0.000_183_1) * t - 46.836_769) * t
        + 84381.406)
        * ARCSEC
}

#[expect(
    clippy::suboptimal_flops,
    reason = "Preserve the validated non-fused floating-point arithmetic order"
)]
fn nutation_longitude(t: f64) -> f64 {
    let angle = |v: f64| (v % 1_296_000.0) * ARCSEC;
    let solar_anomaly = angle(1_287_104.793_05 + t * 129_596_581.048_1);
    let latitude = angle(335_779.526_232 + t * 1_739_527_262.847_8);
    let elongation = angle(1_072_260.703_69 + t * 1_602_961_601.209);
    let node = angle(450_160.398_036 - t * 6_962_890.543_1);
    let terms = [
        (node, -172_064_161.0 - 174_666.0 * t, 33386.0),
        (
            2.0 * (latitude - elongation + node),
            -13_170_906.0 - 1675.0 * t,
            -13696.0,
        ),
        (2.0 * (latitude + node), -2_276_413.0 - 234.0 * t, 2796.0),
        (2.0 * node, 2_074_554.0 + 207.0 * t, -698.0),
        (solar_anomaly, 1_475_877.0 - 3633.0 * t, 11817.0),
    ];
    let sum: f64 = terms
        .into_iter()
        .map(|(a, s, c)| s * a.sin() + c * a.cos())
        .sum();
    (-0.000_135 + sum * 1e-7) * ARCSEC
}

#[expect(
    clippy::suboptimal_flops,
    reason = "Preserve the validated non-fused floating-point arithmetic order"
)]
#[expect(
    clippy::many_single_char_names,
    reason = "Mathematical symbols follow the reference formula for auditability"
)]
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
    let mean = argument(0.606_433_82 + 1_336.855_224_67 * t - 313e-8 * t2, v);
    let args = [
        argument(0.374_897_01 + 1_325.552_409_82 * t + 2565e-8 * t2, b),
        argument(0.993_126_19 + 99.997_359_56 * t - 44e-8 * t2, o),
        argument(0.259_091_18 + 1_342.227_829_8 * t - 892e-8 * t2, r),
        argument(0.827_361_86 + 1_236.853_087_08 * t - 397e-8 * t2, v - o),
    ];
    let scales = [
        1.000_002_208,
        0.997_504_612 - 0.002_495_388 * t,
        1.000_002_708 + 139.978 * m,
        1.0,
    ];
    // Every harmonic order is in -6..=6. Reuse powers of the four
    // amplitude factors instead of exponentiating for each periodic term.
    let powers = scales.map(|factor| {
        let mut values = [1.0; 7];
        let mut previous = 1.0;
        for value in values.iter_mut().skip(1) {
            previous *= factor;
            *value = previous;
        }
        values
    });
    let mut correction = 0.0;
    for &(amplitude, orders) in LUNAR_TERMS {
        let mut angle = 0.0;
        let mut scale = 1.0;
        for ((arg, values), order) in args.iter().zip(powers.iter()).zip(orders) {
            angle += arg * f64::from(order);
            let Some(value) = usize::try_from(order.unsigned_abs())
                .ok()
                .and_then(|index| values.get(index))
            else {
                return f64::NAN;
            };
            scale *= value;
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

#[expect(
    clippy::suboptimal_flops,
    reason = "Preserve the validated non-fused floating-point arithmetic order"
)]
#[expect(
    clippy::many_single_char_names,
    reason = "Mathematical symbols follow the reference formula for auditability"
)]
fn earth_j2000_tt(tt: f64) -> [f64; 3] {
    let t = tt / 365_250.0;
    let l = vsop(EARTH_L, t);
    let b = vsop(EARTH_B, t);
    let radius = vsop(EARTH_R, t);
    let x = radius * b.cos() * l.cos();
    let y = radius * b.cos() * l.sin();
    let z = radius * b.sin();
    [
        x + 44036e-11 * y - 190_919e-12 * z,
        -479_966e-12 * x + 0.917_482_137_087 * y - 0.397_776_982_902 * z,
        0.397_776_982_902 * y + 0.917_482_137_087 * z,
    ]
}

// Precess the J2000 equatorial vector to mean equator of date, then
// rotate to mean ecliptic. Nutation in longitude is applied separately.
#[expect(
    clippy::suboptimal_flops,
    reason = "Preserve the validated non-fused floating-point arithmetic order"
)]
#[expect(
    clippy::many_single_char_names,
    reason = "Mathematical symbols follow the reference formula for auditability"
)]
fn ecliptic_of_date([x, y, z]: [f64; 3], t: f64, nutation: f64) -> f64 {
    let o = 84381.406 * ARCSEC;
    let psi = ((((-951e-10 * t + 132_851e-9) * t - 0.001_140_45) * t - 1.079_006_9) * t
        + 5_038.481_507)
        * t
        * ARCSEC;
    let omega =
        (((((3337e-10 * t - 467e-9) * t - 0.007_725_03) * t + 0.051_262_3) * t - 0.025_754) * t
            + 84381.406)
            * ARCSEC;
    let chi = ((((-56e-9 * t + 170_663e-9) * t - 0.001_211_97) * t - 2.381_429_2) * t + 10.556_403)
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
///
/// # Errors
/// Returns `NonFiniteAngle` if the computed longitude is nonfinite.
pub fn sun_longitude(at: UtcInstant) -> Result<Longitude, CoreError> {
    let ut = utc_days(at);
    let t = terrestrial_days(ut) / 36525.0;
    let earth = apparent_earth(ut, earth_j2000(ut));
    Longitude::new(solar_from_earth(earth, t, nutation_longitude(t)))
}

/// Geocentric ecliptic-of-date lunar longitude, matching `EclipticGeoMoon`.
///
/// # Errors
/// Returns `NonFiniteAngle` if the computed longitude is nonfinite.
pub fn moon_longitude(at: UtcInstant) -> Result<Longitude, CoreError> {
    let t = terrestrial_days(utc_days(at)) / 36525.0;
    Longitude::new(lunar_longitude(t, nutation_longitude(t)))
}

/// Oriented lunar phase angle, matching the legacy non-aberrated Sun convention.
///
/// # Errors
/// Returns `NonFiniteAngle` if the computed longitude is nonfinite.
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
///
/// # Errors
/// Returns `NonFiniteAngle` if the computed longitude is nonfinite.
pub fn solar_lunar_position(at: UtcInstant) -> Result<SolarLunarPosition, CoreError> {
    solar_lunar_position_with_time(utc_days(at), terrestrial_days)
}

/// Experimental alternative for confirmed ordinary UTC instants only.
///
/// The calculation uses TT directly, including the continuous light-time
/// iteration; it does not treat the emission epoch as a civil UTC label.
/// No fallback to a polynomial is implicit.
///
/// # Errors
/// Returns `NonFiniteAngle` if the computed longitude is nonfinite.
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
#[must_use]
pub fn spk_comparison_epoch(at: UtcInstant) -> f64 {
    terrestrial_days(utc_days(at)) * 86400.0
}

/// Shared legacy ecliptic-of-date rotation for a geometric J2000 vector.
/// This does not add light time, stellar aberration or gravitational deflection.
///
/// # Errors
/// Returns `NonFiniteAngle` if the computed longitude is nonfinite.
pub fn geometric_spk_longitude(vector: [f64; 3], et: f64) -> Result<Longitude, CoreError> {
    let t = et / (86400.0 * 36525.0);
    Longitude::new(ecliptic_of_date(vector, t, nutation_longitude(t)))
}
