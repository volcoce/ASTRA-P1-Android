//! ASTRA research port of the IERS Conventions subdaily models.
//!
//! Derived from `ORTHO_EOP`, `CNMTX`, `PMSDNUT2`, `UTLIBR` and `FUNDARG`, published
//! software accompanying IERS Technical Note 36 (Petit and Luzum, 2010).
//! Copyright (C) 2008 IERS Conventions Center. Original sources and intact
//! license notices: tests/fixtures/jpl-iers-subdaily/reference/.
//! Renamed Rust functions, typed outputs, finite domain and iterator-based
//! arithmetic; same published coefficients, default quasi-diurnal band,
//! and single-MJD argument convention. Not IERS software or endorsed by IERS.
//! Deterministic corrections only; no automatic restoration or uncertainty bound.

use crate::jpl_eop::{EopError, Sample};
use std::f64::consts::{FRAC_PI_2, PI, TAU};

pub const MODEL_ID: &str = "iers-tn36-subdaily-published-2011";
const MIN_MODEL_MJD: f64 = 15_020.0;
const MAX_MODEL_MJD: f64 = 88_069.0;
const ARCSEC_TO_RAD: f64 = PI / 648_000.0;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum SubdailyError {
    InvalidModelEpoch,
    Eop(EopError),
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct SubdailyDeltas {
    /// Ocean tide [xp, yp] in microarcseconds.
    pub ocean_polar_uas: [f64; 2],
    /// Ocean tide UT1 in microseconds.
    pub ocean_ut1_us: f64,
    /// Quasi-diurnal libration [xp, yp] in microarcseconds.
    pub libration_polar_uas: [f64; 2],
    /// Semidiurnal axial libration UT1 in microseconds.
    pub libration_ut1_us: f64,
    /// Axial libration LOD in microseconds per day (IERS routine convention).
    pub libration_lod_us_per_day: f64,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct EpochSubdaily<'a> {
    sample: Sample<'a>,
    model_mjd: f64,
    deltas: SubdailyDeltas,
}

impl<'a> EpochSubdaily<'a> {
    #[must_use]
    pub const fn sample(self) -> Sample<'a> {
        self.sample
    }

    #[must_use]
    pub const fn model_mjd(self) -> f64 {
        self.model_mjd
    }

    #[must_use]
    pub const fn deltas(self) -> SubdailyDeltas {
        self.deltas
    }
}

// CNMTX degree-two spectrum, separated by order (41 + 30 lines).
// Columns: amplitude, phase, frequency in the original routine's units.
#[rustfmt::skip]
const DIURNAL: [[f64; 3]; 41] = [
    [-1.94, 9.089_983_1, 5.186_880_5],
    [-1.25, 8.823_420_8, 5.383_466_57],
    [-6.64, 12.118_959_8, 5.384_390_79],
    [-1.51, 1.442_57, 5.413_983_43],
    [-8.02, 4.738_109, 5.414_907_65],
    [-9.47, 4.471_546_6, 5.611_493_72],
    [-50.2, 7.767_085_7, 5.612_417_94],
    [-1.8, -2.909_304_2, 5.642_010_57],
    [-9.54, 0.386_234_9, 5.642_934_79],
    [1.52, -3.175_866_6, 5.838_596_64],
    [-49.45, 0.119_672_5, 5.839_520_86],
    [-262.21, 3.415_211_6, 5.840_445_08],
    [1.7, 12.894_619_4, 5.844_333_81],
    [3.43, 5.513_768_6, 5.874_850_66],
    [1.94, 6.444_188_3, 6.037_955_37],
    [1.37, -4.232_201_6, 6.067_548_01],
    [7.41, -0.936_662_5, 6.068_472_23],
    [20.62, 8.542_745_3, 6.072_360_95],
    [4.14, 11.838_284_3, 6.073_285_17],
    [3.94, 1.161_894_5, 6.102_877_81],
    [-7.14, 5.969_387_8, 6.248_780_55],
    [1.37, -1.203_224_9, 6.265_058_3],
    [-122.03, 2.092_314_1, 6.265_982_52],
    [1.02, -1.784_759_6, 6.283_184_49],
    [2.89, 8.067_944_9, 6.283_186_13],
    [-7.3, 0.895_332_1, 6.299_463_88],
    [368.78, 4.190_871_2, 6.300_388_1],
    [50.01, 7.486_410_2, 6.301_312_32],
    [-1.08, 10.781_949_3, 6.302_236_54],
    [2.93, 0.313_797_5, 6.317_590_07],
    [5.25, 6.289_428_2, 6.334_793_68],
    [3.95, 7.219_847_8, 6.497_898_39],
    [20.62, -0.161_003, 6.528_415_24],
    [4.09, 3.134_536_1, 6.529_339_46],
    [3.42, 2.867_973_7, 6.725_925_53],
    [1.69, -4.512_877_1, 6.756_442_39],
    [11.29, 4.966_530_7, 6.760_331_11],
    [7.23, 8.262_069_8, 6.761_255_33],
    [1.51, 11.557_608_9, 6.762_179_55],
    [2.16, 0.614_656_6, 6.988_358_26],
    [1.38, 3.910_195_7, 6.989_282_48],
];
// The published 6.2831853 phase is rounded; do not replace it by TAU.
#[expect(
    clippy::approx_constant,
    reason = "Preserve the exact published CNMTX phase coefficient"
)]
#[rustfmt::skip]
const SEMIDIURNAL: [[f64; 3]; 30] = [
    [1.8, 20.661_705_1, 11.456_751_74],
    [4.67, 13.280_854_3, 11.487_268_6],
    [16.01, 16.309_831, 11.684_778_89],
    [19.32, 8.928_980_2, 11.715_295_75],
    [1.3, 5.051_906_5, 11.732_497_71],
    [-1.02, 15.835_030_6, 11.895_604_06],
    [-4.51, 8.662_417_8, 11.911_881_81],
    [120.99, 11.957_956_9, 11.912_806_03],
    [1.13, 8.080_883_2, 11.930_008],
    [22.98, 4.577_106_1, 11.943_322_89],
    [1.06, 0.700_032_4, 11.960_524_86],
    [-1.9, 14.986_933_5, 12.110_316_32],
    [-2.18, 11.483_156_4, 12.123_631_21],
    [-23.58, 4.310_543_7, 12.139_908_96],
    [631.92, 7.606_082_7, 12.140_833_18],
    [1.92, 3.729_009, 12.158_035_15],
    [-4.66, 10.635_059_4, 12.338_343_47],
    [-17.86, 3.254_208_6, 12.368_860_33],
    [4.47, 12.733_616_4, 12.372_749_05],
    [1.97, 16.029_155_5, 12.373_673_27],
    [17.2, 10.160_259, 12.549_168_65],
    [294.0, 6.283_185_3, 12.566_370_61],
    [-2.46, 2.406_111_6, 12.583_572_58],
    [-1.02, 5.086_203_3, 12.599_851_98],
    [79.96, 8.381_742_3, 12.600_776_2],
    [23.83, 11.677_281_4, 12.601_700_41],
    [2.59, 14.972_820_5, 12.602_624_63],
    [4.47, 4.029_868_2, 12.828_803_34],
    [1.95, 7.325_407_3, 12.829_727_56],
    [1.17, 9.157_401_9, 13.060_719_21],
];

#[rustfmt::skip]
const ORTHOWEIGHTS: [[f64; 12]; 3] = [
    [-6.778_32, -14.863_23, 0.478_84, -1.453_03, 0.164_06, 0.420_3, 0.093_98, 25.730_54, -4.779_74, 0.280_8, 1.945_39, -0.730_89],
    [14.862_83, -6.778_46, 1.452_34, 0.478_88, -0.420_56, 0.164_69, 15.302_76, -4.306_15, 0.075_64, 2.283_21, -0.457_17, -1.620_1],
    [-1.763_35, 1.033_64, -0.275_53, 0.345_69, -0.123_43, -0.101_46, -0.471_19, 1.289_97, -0.193_36, 0.027_24, 0.089_55, 0.047_26],
];

fn spectral_pair(terms: &[[f64; 3]], elapsed: f64, shift: f64) -> [f64; 2] {
    terms.iter().fold(
        [0.0, 0.0],
        |[cosine, sine], &[amplitude, phase, frequency]| {
            let angle = (phase - shift) % TAU + (frequency * elapsed) % TAU;
            let (sin, cos) = angle.sin_cos();
            [
                amplitude.mul_add(cos, cosine),
                (-amplitude).mul_add(sin, sine),
            ]
        },
    )
}

fn orthotide(terms: &[[f64; 3]], mjd: f64, shift: f64, weights: [f64; 6]) -> [f64; 6] {
    let [[future_cos, future_sin], [center_cos, center_sin], [past_cos, past_sin]] =
        [2.0, 0.0, -2.0].map(|offset| spectral_pair(terms, (mjd + offset) - 37_076.5, shift));
    let cos_sum = past_cos + future_cos;
    let sin_sum = past_sin + future_sin;
    let cos_delta = past_cos - future_cos;
    let sin_delta = past_sin - future_sin;
    let [factor, primary, side, quadratic, neighbor, coupling] = weights;
    [
        factor * center_cos,
        factor * center_sin,
        primary.mul_add(center_cos, -side * cos_sum),
        primary.mul_add(center_sin, -side * sin_sum),
        coupling.mul_add(
            sin_delta,
            quadratic.mul_add(center_cos, -neighbor * cos_sum),
        ),
        (-coupling).mul_add(
            cos_delta,
            quadratic.mul_add(center_sin, -neighbor * sin_sum),
        ),
    ]
}

fn ocean_tides(mjd: f64) -> [f64; 3] {
    let diurnal = orthotide(
        &DIURNAL,
        mjd,
        FRAC_PI_2,
        [0.0298, 0.1408, 0.0805, 0.6002, 0.3025, 0.1517],
    );
    let semidiurnal = orthotide(
        &SEMIDIURNAL,
        mjd,
        0.0,
        [0.02, 0.0905, 0.0638, 0.3476, 0.1645, 0.0923],
    );
    ORTHOWEIGHTS.map(|weights| {
        weights
            .into_iter()
            .zip(diurnal.into_iter().chain(semidiurnal))
            .map(|(weight, term)| weight * term)
            .sum()
    })
}

// Tables 5.1a (default quasi-diurnal band) and 5.1b.
// Original DATA amplitudes have default REAL precision before assignment
// to DOUBLE PRECISION. Preserve that rounding explicitly.
type LibrationTerm = ([i8; 6], [f32; 4]);
#[rustfmt::skip]
const POLAR_LIBRATION: [LibrationTerm; 10] = [
    ([1, -1, 0, -2, 0, -1], [-0.4, 0.3, -0.3, -0.4]),
    ([1, -1, 0, -2, 0, -2], [-2.3, 1.3, -1.3, -2.3]),
    ([1, 1, 0, -2, -2, -2], [-0.4, 0.3, -0.3, -0.4]),
    ([1, 0, 0, -2, 0, -1], [-2.1, 1.2, -1.2, -2.1]),
    ([1, 0, 0, -2, 0, -2], [-11.4, 6.5, -6.5, -11.4]),
    ([1, -1, 0, 0, 0, 0], [0.8, -0.5, 0.5, 0.8]),
    ([1, 0, 0, -2, 2, -2], [-4.8, 2.7, -2.7, -4.8]),
    ([1, 0, 0, 0, 0, 0], [14.3, -8.2, 8.2, 14.3]),
    ([1, 0, 0, 0, 0, -1], [1.9, -1.1, 1.1, 1.9]),
    ([1, 1, 0, 0, 0, 0], [0.8, -0.4, 0.4, 0.8]),
];
#[rustfmt::skip]
const AXIAL_LIBRATION: [LibrationTerm; 11] = [
    ([2, -2, 0, -2, 0, -2], [0.05, -0.03, -0.3, -0.6]),
    ([2, 0, 0, -2, -2, -2], [0.06, -0.03, -0.4, -0.7]),
    ([2, -1, 0, -2, 0, -2], [0.35, -0.2, -2.4, -4.1]),
    ([2, 1, 0, -2, -2, -2], [0.07, -0.04, -0.5, -0.8]),
    ([2, 0, 0, -2, 0, -1], [-0.07, 0.04, 0.5, 0.8]),
    ([2, 0, 0, -2, 0, -2], [1.75, -1.01, -12.2, -21.3]),
    ([2, 1, 0, -2, 0, -2], [-0.05, 0.03, 0.3, 0.6]),
    ([2, 0, -1, -2, 2, -2], [0.04, -0.03, -0.3, -0.6]),
    ([2, 0, 0, -2, 2, -2], [0.76, -0.44, -5.5, -9.6]),
    ([2, 0, 0, 0, 0, 0], [0.21, -0.12, -1.5, -2.6]),
    ([2, 0, 0, 0, 0, -1], [0.06, -0.04, -0.4, -0.8]),
];

// FUNDARG: Delaunay polynomials in arcseconds, increasing power order.
#[rustfmt::skip]
const DELAUNAY: [[f64; 5]; 5] = [
    [485_868.249_036, 1_717_915_923.217_8, 31.879_2, 0.051_635, -0.000_244_7],
    [1_287_104.793_05, 129_596_581.048_1, -0.553_2, 0.000_136, -0.000_011_49],
    [335_779.526_232, 1_739_527_262.847_8, -12.751_2, -0.001_037, 0.000_004_17],
    [1_072_260.703_69, 1_602_961_601.209, -6.370_6, 0.006_593, -0.000_031_69],
    [450_160.398_036, -6_962_890.543_1, 7.472_2, 0.007_702, -0.000_059_39],
];

fn fundamental_arguments(mjd: f64) -> [f64; 6] {
    let centuries = (mjd - 51_544.5) / 36_525.0;
    let gmst = centuries.mul_add(
        centuries.mul_add(
            centuries.mul_add(-0.000_006_2, 0.093_104),
            8_640_184.812_866 + 3_155_760_000.0,
        ),
        67_310.548_41,
    ) % 86_400.0;
    let [lunar_anomaly, solar_anomaly, latitude_arg, elongation, node] =
        DELAUNAY.map(|[constant, linear, quadratic, cubic, quartic]| {
            let arcsec = centuries.mul_add(
                centuries.mul_add(
                    centuries.mul_add(centuries.mul_add(quartic, cubic), quadratic),
                    linear,
                ),
                constant,
            ) % 1_296_000.0;
            arcsec * ARCSEC_TO_RAD
        });
    [
        (gmst / (86_400.0 / TAU) + PI) % TAU,
        lunar_anomaly,
        solar_anomaly,
        latitude_arg,
        elongation,
        node,
    ]
}

fn libration(terms: &[LibrationTerm], args: [f64; 6]) -> [f64; 2] {
    terms
        .iter()
        .fold([0.0, 0.0], |[first, second], &(multipliers, amplitudes)| {
            let angle = multipliers
                .into_iter()
                .zip(args)
                .map(|(multiplier, arg)| f64::from(multiplier) * arg)
                .sum::<f64>()
                % TAU;
            let (sin, cos) = angle.sin_cos();
            let [first_sin, first_cos, second_sin, second_cos] = amplitudes.map(f64::from);
            [
                cos.mul_add(first_cos, sin.mul_add(first_sin, first)),
                cos.mul_add(second_cos, sin.mul_add(second_sin, second)),
            ]
        })
}

/// Evaluate the published routines at the same numerical MJD argument.
///
/// A deterministic model delta, not a physical uncertainty estimate.
/// Domain restriction is a software guard, not a validated accuracy range.
///
/// # Errors
/// Nonfinite MJD or MJD outside the 1900–2100 research domain.
pub fn evaluate_model_mjd(mjd: f64) -> Result<SubdailyDeltas, SubdailyError> {
    if !(MIN_MODEL_MJD..=MAX_MODEL_MJD).contains(&mjd) {
        return Err(SubdailyError::InvalidModelEpoch);
    }
    let [polar_x, polar_y, rotation] = ocean_tides(mjd);
    let args = fundamental_arguments(mjd);
    let [libration_ut1_us, libration_lod_us_per_day] = libration(&AXIAL_LIBRATION, args);
    Ok(SubdailyDeltas {
        ocean_polar_uas: [polar_x, polar_y],
        ocean_ut1_us: rotation,
        libration_polar_uas: libration(&POLAR_LIBRATION, args),
        libration_ut1_us,
        libration_lod_us_per_day,
    })
}

/// Bind evaluation to a source sample using its TT MJD.
///
/// Follow the USNO matrix calculator's single-MJD convention. No change to the
/// sample, UT1, rotation matrix or reported uncertainty is made here.
/// Application requires an explicit source-regularization policy.
///
/// # Errors
/// Invalid source epoch or model domain.
pub fn evaluate_for_sample(sample: Sample<'_>) -> Result<EpochSubdaily<'_>, SubdailyError> {
    let epoch = sample.epoch().map_err(SubdailyError::Eop)?;
    let model_mjd = epoch.tt.seconds().mul_add(1.0 / 86_400.0, 51_544.5);
    let deltas = evaluate_model_mjd(model_mjd)?;
    Ok(EpochSubdaily {
        sample,
        model_mjd,
        deltas,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::contract::UtcInstant;
    use crate::jpl_eop::{Policy, Provider};

    fn close<const N: usize>(actual: [f64; N], expected: [f64; N]) -> Result<(), String> {
        for (value, reference) in actual.into_iter().zip(expected) {
            check!((value - reference).abs() <= 1e-5, "{value} != {reference}");
        }
        Ok(())
    }

    #[test]
    fn published_reference_examples() -> Result<(), String> {
        let ocean = evaluate_model_mjd(47_100.0).map_err(|e| format!("{e:?}"))?;
        let [polar_x, polar_y] = ocean.ocean_polar_uas;
        close(
            [polar_x, polar_y, ocean.ocean_ut1_us],
            [
                -162.838_637_327_964,
                117.790_752_584_267,
                -23.390_923_706_098,
            ],
        )?;
        let polar = evaluate_model_mjd(54_335.0).map_err(|e| format!("{e:?}"))?;
        close(
            polar.libration_polar_uas,
            [24.831_442_382_734, -14.092_406_920_418],
        )?;
        for (mjd, expected) in [
            (44_239.1, [2.441_143_834_387, -14.789_712_473_494]),
            (55_227.4, [-2.655_705_844_336, 27.394_458_265_998]),
        ] {
            let value = evaluate_model_mjd(mjd).map_err(|e| format!("{e:?}"))?;
            close(
                [value.libration_ut1_us, value.libration_lod_us_per_day],
                expected,
            )?;
        }
        Ok(())
    }

    #[test]
    fn invalid_model_epochs() -> Result<(), String> {
        for mjd in [
            f64::NAN,
            f64::INFINITY,
            f64::NEG_INFINITY,
            15_019.0,
            88_070.0,
        ] {
            check_eq!(
                evaluate_model_mjd(mjd),
                Err(SubdailyError::InvalidModelEpoch)
            );
        }
        for mjd in [MIN_MODEL_MJD, MAX_MODEL_MJD] {
            check!(evaluate_model_mjd(mjd).is_ok());
        }
        Ok(())
    }

    #[test]
    fn sample_identity_and_source_errors_preserved() -> Result<(), String> {
        let data = include_str!("../../../tests/fixtures/jpl-eop-selected.csv");
        let p = Provider::parse(data).map_err(|e| format!("{e:?}"))?;
        let at = UtcInstant::new(1_483_228_800_000).map_err(|e| format!("{e:?}"))?;
        let sample = p
            .sample(at, Policy::ObservedOnly)
            .map_err(|e| format!("{e:?}"))?;
        let result = evaluate_for_sample(sample).map_err(|e| format!("{e:?}"))?;
        check_eq!(result.sample(), sample);
        check!((result.model_mjd() - (57_754.0 + 69.184 / 86_400.0)).abs() < 1e-9);
        let expected = evaluate_model_mjd(result.model_mjd()).map_err(|e| format!("{e:?}"))?;
        check_eq!(result.deltas(), expected);
        Ok(())
    }
}
