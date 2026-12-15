//! Restricted experimental DAF/SPK type-2, J2000 state reader.
//! NAIF DAF and SPK Required Reading define the binary format.
//! No I/O, network, unsafe code or implicit time/frame conversion.

use std::collections::BTreeSet;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SpkError {
    Format,
    Unsupported,
    Coverage,
    CenterCycle,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct State {
    pub position_km: [f64; 3],
    pub velocity_km_s: [f64; 3],
}

impl State {
    const fn zero() -> Self {
        Self {
            position_km: [0.0; 3],
            velocity_km_s: [0.0; 3],
        }
    }

    fn add(self, other: Self, sign: f64) -> Result<Self, SpkError> {
        #[expect(
            clippy::suboptimal_flops,
            reason = "Preserve the validated non-fused floating-point arithmetic order"
        )]
        fn combine(
            [x, y, z]: [f64; 3],
            [other_x, other_y, other_z]: [f64; 3],
            sign: f64,
        ) -> [f64; 3] {
            [x + sign * other_x, y + sign * other_y, z + sign * other_z]
        }
        let state = Self {
            position_km: combine(self.position_km, other.position_km, sign),
            velocity_km_s: combine(self.velocity_km_s, other.velocity_km_s, sign),
        };
        if state.is_finite() {
            Ok(state)
        } else {
            Err(SpkError::Format)
        }
    }

    fn is_finite(self) -> bool {
        self.position_km
            .into_iter()
            .chain(self.velocity_km_s)
            .all(f64::is_finite)
    }
}

#[derive(Clone, Copy, Debug)]
struct Segment {
    start: f64,
    end: f64,
    target: i32,
    center: i32,
    first: usize,
    initial: f64,
    interval: f64,
    record_size: usize,
    count: usize,
}

pub struct Kernel<'a> {
    bytes: &'a [u8],
    little: bool,
    segments: Vec<Segment>,
}

fn index(value: f64, max: usize) -> Result<usize, SpkError> {
    // DAF uses signed 32-bit addresses. Reject larger counts before conversion.
    let bound = u32::try_from(max).map_err(|_| SpkError::Format)?;
    if !value.is_finite() || value < 0.0 || value > f64::from(bound) || value.fract() != 0.0 {
        return Err(SpkError::Format);
    }
    #[expect(
        clippy::as_conversions,
        clippy::cast_possible_truncation,
        clippy::cast_sign_loss,
        reason = "Finite nonnegative integral value checked against an exact u32 bound"
    )]
    let integer = value as u32;
    usize::try_from(integer).map_err(|_| SpkError::Format)
}

fn add_index(a: usize, b: usize) -> Result<usize, SpkError> {
    a.checked_add(b).ok_or(SpkError::Format)
}

fn sub_index(a: usize, b: usize) -> Result<usize, SpkError> {
    a.checked_sub(b).ok_or(SpkError::Format)
}

fn mul_index(a: usize, b: usize) -> Result<usize, SpkError> {
    a.checked_mul(b).ok_or(SpkError::Format)
}

// DAF records contain 128 one-based double-word addresses. Summary records
// reserve the immediately following name record as well.
fn record_words(record: usize, count: usize) -> Result<(usize, usize), SpkError> {
    let first = add_index(mul_index(sub_index(record, 1)?, 128)?, 1)?;
    let end = mul_index(add_index(record, sub_index(count, 1)?)?, 128)?;
    Ok((first, end))
}

fn disjoint(spans: &mut [(usize, usize)]) -> bool {
    spans.sort_unstable();
    !spans.windows(2).any(|pair| {
        if let [left, right] = pair {
            left.1 >= right.0
        } else {
            false
        }
    })
}

impl<'a> Kernel<'a> {
    fn read<const N: usize>(&self, offset: usize) -> Result<[u8; N], SpkError> {
        self.bytes
            .get(offset..offset.checked_add(N).ok_or(SpkError::Format)?)
            .ok_or(SpkError::Format)?
            .try_into()
            .map_err(|_| SpkError::Format)
    }

    fn int(&self, offset: usize) -> Result<i32, SpkError> {
        let bytes = self.read(offset)?;
        Ok(if self.little {
            i32::from_le_bytes(bytes)
        } else {
            i32::from_be_bytes(bytes)
        })
    }

    fn double(&self, offset: usize) -> Result<f64, SpkError> {
        let bytes = self.read(offset)?;
        let value = if self.little {
            f64::from_le_bytes(bytes)
        } else {
            f64::from_be_bytes(bytes)
        };
        if !value.is_finite() {
            return Err(SpkError::Format);
        }
        Ok(value)
    }

    fn word(&self, address: usize) -> Result<f64, SpkError> {
        let offset = address
            .checked_sub(1)
            .and_then(|n| n.checked_mul(8))
            .ok_or(SpkError::Format)?;
        self.double(offset)
    }

    #[expect(
        clippy::suboptimal_flops,
        reason = "Preserve the validated non-fused floating-point arithmetic order"
    )]
    fn read_segment(
        &self,
        p: usize,
        free: usize,
        words: usize,
    ) -> Result<(Segment, usize), SpkError> {
        let start = self.double(p)?;
        let end = self.double(add_index(p, 8)?)?;
        let target = self.int(add_index(p, 16)?)?;
        let center = self.int(add_index(p, 20)?)?;
        if self.int(add_index(p, 24)?)? != 1 || self.int(add_index(p, 28)?)? != 2 {
            return Err(SpkError::Unsupported);
        }
        let first = usize::try_from(self.int(add_index(p, 32)?)?)
            .map_err(|_| SpkError::Format)?;
        let final_word = usize::try_from(self.int(add_index(p, 36)?)?)
            .map_err(|_| SpkError::Format)?;
        if start > end
            || first == 0
            || final_word >= free
            || final_word < add_index(first, 6)?
        {
            return Err(SpkError::Format);
        }
        let initial = self.word(sub_index(final_word, 3)?)?;
        let interval = self.word(sub_index(final_word, 2)?)?;
        let record_size = index(self.word(sub_index(final_word, 1)?)?, 1024)?;
        let count = index(self.word(final_word)?, words)?;
        let directory_end =
            initial + interval * f64::from(u32::try_from(count).map_err(|_| SpkError::Format)?);
        if interval <= 0.0
            || record_size < 5
            || sub_index(record_size, 2)? % 3 != 0
            || count == 0
            || record_size.checked_mul(count)
                != Some(sub_index(sub_index(final_word, first)?, 3)?)
            || !directory_end.is_finite()
            || start < initial
            || end > directory_end
        {
            return Err(SpkError::Format);
        }
        Ok((
            Segment {
                start,
                end,
                target,
                center,
                first,
                initial,
                interval,
                record_size,
                count,
            },
            final_word,
        ))
    }

    /// Borrow an unmodified SPK kernel.
    ///
    /// Only IEEE DAF, type 2, frame 1 and one kernel's segment priority are supported.
    /// The restricted reader rejects overlapping metadata and segment word ranges.
    /// Coefficients and record-local geometry are validated when evaluated.
    ///
    /// # Errors
    /// Returns `Format` for invalid binary layout or `Unsupported` for other formats.
    pub fn parse(bytes: &'a [u8]) -> Result<Self, SpkError> {
        if bytes.len() < 1024 || bytes.len() % 1024 != 0 || !bytes.starts_with(b"DAF/SPK ") {
            return Err(SpkError::Format);
        }
        let little = match bytes.get(88..96).ok_or(SpkError::Format)? {
            b"LTL-IEEE" => true,
            b"BIG-IEEE" => false,
            _ => return Err(SpkError::Unsupported),
        };
        let mut kernel = Self {
            bytes,
            little,
            segments: Vec::new(),
        };
        if kernel.int(8)? != 2 || kernel.int(12)? != 6 {
            return Err(SpkError::Unsupported);
        }
        let records = bytes.len() / 1024;
        let words = bytes.len() / 8;
        let mut record = usize::try_from(kernel.int(76)?).map_err(|_| SpkError::Format)?;
        let last = usize::try_from(kernel.int(80)?).map_err(|_| SpkError::Format)?;
        let free = usize::try_from(kernel.int(84)?).map_err(|_| SpkError::Format)?;
        if free == 0 || free > add_index(words, 1)? || record < 2 || record >= records {
            return Err(SpkError::Format);
        }
        // File record and comment area precede the first summary record.
        let mut spans = vec![record_words(1, sub_index(record, 1)?)?];
        let mut previous = 0;
        let mut visited = BTreeSet::new();
        while record != 0 {
            if record < 2 || record >= records || !visited.insert(record) {
                return Err(SpkError::Format);
            }
            spans.push(record_words(record, 2)?);
            let base = mul_index(sub_index(record, 1)?, 1024)?;
            let next = index(kernel.double(base)?, records)?;
            if index(kernel.double(add_index(base, 8)?)?, records)? != previous {
                return Err(SpkError::Format);
            }
            let summaries = index(kernel.double(add_index(base, 16)?)?, 25)?;
            for n in 0..summaries {
                let p = add_index(add_index(base, 24)?, mul_index(n, 40)?)?;
                let (segment, final_word) = kernel.read_segment(p, free, words)?;
                spans.push((segment.first, final_word));
                kernel.segments.push(segment);
            }
            previous = record;
            record = next;
        }
        if previous != last || kernel.segments.is_empty() || !disjoint(&mut spans) {
            return Err(SpkError::Format);
        }
        Ok(kernel)
    }

    #[must_use]
    pub fn segment_count(&self) -> usize {
        self.segments.len()
    }

    #[expect(
        clippy::suboptimal_flops,
        reason = "Preserve the validated non-fused floating-point arithmetic order"
    )]
    fn relative(&self, segment: Segment, et: f64) -> Result<State, SpkError> {
        let last = sub_index(segment.count, 1)?;
        let offset = ((et - segment.initial) / segment.interval).floor();
        let max = f64::from(u32::try_from(last).map_err(|_| SpkError::Format)?);
        let i = index(offset.clamp(0.0, max), last)?;
        let first = add_index(segment.first, mul_index(i, segment.record_size)?)?;
        let midpoint = self.word(first)?;
        let radius = self.word(add_index(first, 1)?)?;
        if radius <= 0.0 {
            return Err(SpkError::Format);
        }
        let x = (et - midpoint) / radius;
        if !(-1.000_000_000_001..=1.000_000_000_001).contains(&x) {
            return Err(SpkError::Format);
        }
        let size = sub_index(segment.record_size, 2)? / 3;
        let mut state = State::zero();
        for (axis, (position, velocity)) in state
            .position_km
            .iter_mut()
            .zip(state.velocity_km_s.iter_mut())
            .enumerate()
        {
            let start = add_index(add_index(first, 2)?, mul_index(axis, size)?)?;
            // Direct recurrence for T_n(x) and its derivative, no allocation.
            let (mut t0, mut t1, mut d0, mut d1) = (1.0, x, 0.0, 1.0);
            let mut value = self.word(start)?;
            let mut derivative = 0.0;
            for k in 1..size {
                let coefficient = self.word(add_index(start, k)?)?;
                value += coefficient * t1;
                derivative += coefficient * d1;
                let t2 = 2.0 * x * t1 - t0;
                let d2 = 2.0 * t1 + 2.0 * x * d1 - d0;
                (t0, t1, d0, d1) = (t1, t2, d1, d2);
            }
            if !value.is_finite() || !(derivative / radius).is_finite() {
                return Err(SpkError::Format);
            }
            *position = value;
            *velocity = derivative / radius;
        }
        Ok(state)
    }

    fn barycentric(&self, mut target: i32, et: f64) -> Result<State, SpkError> {
        let mut state = State::zero();
        let mut visited = BTreeSet::new();
        while target != 0 {
            if !visited.insert(target) {
                return Err(SpkError::CenterCycle);
            }
            let segment = self
                .segments
                .iter()
                .rev()
                .find(|s| s.target == target && s.start <= et && et <= s.end)
                .ok_or(SpkError::Coverage)?;
            state = state.add(self.relative(*segment, et)?, 1.0)?;
            target = segment.center;
        }
        Ok(state)
    }

    /// Geometric state, target relative to observer.
    ///
    /// ET is TDB seconds from J2000, J2000 equatorial frame, km and km/s.
    ///
    /// # Errors
    /// Returns `Coverage` for unavailable states, `CenterCycle` for cyclic centers,
    /// or `Format` for invalid segment data.
    pub fn state(&self, target: i32, observer: i32, et: f64) -> Result<State, SpkError> {
        if !et.is_finite() {
            return Err(SpkError::Coverage);
        }
        self.barycentric(target, et)?
            .add(self.barycentric(observer, et)?, -1.0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> Result<Vec<u8>, String> {
        let mut b = vec![0; 4096];
        b.get_mut(..8)
            .ok_or("fixture header")?
            .copy_from_slice(b"DAF/SPK ");
        b.get_mut(88..96)
            .ok_or("fixture format")?
            .copy_from_slice(b"LTL-IEEE");
        for (offset, value) in [(8, 2_i32), (12, 6), (76, 2), (80, 2), (84, 400)] {
            b.get_mut(offset..add_index(offset, 4).map_err(|error| format!("{error:?}"))?)
                .ok_or("fixture integer range")?
                .copy_from_slice(&value.to_le_bytes());
        }
        for (offset, value) in [(1040, 1.0_f64), (1048, 0.0), (1056, 10.0)] {
            b.get_mut(offset..add_index(offset, 8).map_err(|error| format!("{error:?}"))?)
                .ok_or("fixture double range")?
                .copy_from_slice(&value.to_le_bytes());
        }
        for (offset, value) in [
            (1064, 10_i32),
            (1068, 0),
            (1072, 1),
            (1076, 2),
            (1080, 385),
            (1084, 399),
        ] {
            b.get_mut(offset..add_index(offset, 4).map_err(|error| format!("{error:?}"))?)
                .ok_or("fixture integer range")?
                .copy_from_slice(&value.to_le_bytes());
        }
        let record = [
            5.0_f64, 5.0, 1.0, 2.0, 3.0, 4.0, 0.0, 0.0, 7.0, 0.0, 0.0, 0.0, 10.0, 11.0, 1.0,
        ];
        for (i, value) in record.iter().enumerate() {
            let offset = add_index(3072, mul_index(i, 8).map_err(|error| format!("{error:?}"))?)
                .map_err(|error| format!("{error:?}"))?;
            b.get_mut(offset..add_index(offset, 8).map_err(|error| format!("{error:?}"))?)
                .ok_or("fixture double range")?
                .copy_from_slice(&value.to_le_bytes());
        }
        Ok(b)
    }

    #[test]
    fn polynomial_and_derivative_at_midpoint_and_endpoint() -> Result<(), Box<dyn std::error::Error>>
    {
        let b = fixture()?;
        let k = Kernel::parse(&b).map_err(|error| format!("{error:?}"))?;
        check_eq!(k.segment_count(), 1);
        check_eq!(
            k.state(10, 0, 5.0)
                .map_err(|error| format!("{error:?}"))?
                .position_km,
            [-2.0, 4.0, 7.0]
        );
        check_eq!(
            k.state(10, 0, 5.0)
                .map_err(|error| format!("{error:?}"))?
                .velocity_km_s,
            [0.4, 0.0, 0.0]
        );
        check_eq!(
            k.state(10, 0, 10.0)
                .map_err(|error| format!("{error:?}"))?
                .position_km,
            [6.0, 4.0, 7.0]
        );
        check_eq!(k.state(10, 0, 11.0), Err(SpkError::Coverage));
        check_eq!(k.state(10, 0, f64::NAN), Err(SpkError::Coverage));
        check_eq!(k.state(99, 0, 5.0), Err(SpkError::Coverage));
        Ok(())
    }

    #[test]
    fn rejects_invalid_layout_and_center_cycle() -> Result<(), Box<dyn std::error::Error>> {
        let mut b = fixture()?;
        check!(Kernel::parse(b.get(..3072).ok_or("truncated fixture")?).is_err());
        b.get_mut(1068..1072)
            .ok_or("fixture center")?
            .copy_from_slice(&10_i32.to_le_bytes());
        let k = Kernel::parse(&b).map_err(|error| format!("{error:?}"))?;
        check_eq!(k.state(10, 0, 5.0), Err(SpkError::CenterCycle));
        b.get_mut(1076..1080)
            .ok_or("fixture type")?
            .copy_from_slice(&3_i32.to_le_bytes());
        check!(matches!(Kernel::parse(&b), Err(SpkError::Unsupported)));
        Ok(())
    }

    fn overwrite<const N: usize>(
        bytes: &mut [u8],
        offset: usize,
        value: [u8; N],
    ) -> Result<(), String> {
        let end = offset.checked_add(N).ok_or("fixture offset overflow")?;
        bytes
            .get_mut(offset..end)
            .ok_or("fixture mutation range")?
            .copy_from_slice(&value);
        Ok(())
    }

    #[test]
    fn rejects_corrupt_metadata_and_overlapping_arrays() -> Result<(), Box<dyn std::error::Error>> {
        for (offset, value) in [
            (76, 0_i32),
            (76, 4),
            (80, 3),
            (84, 0),
            (84, i32::MAX),
            (1080, -1),
            (1084, i32::MAX),
        ] {
            let mut b = fixture()?;
            overwrite(&mut b, offset, value.to_le_bytes())?;
            check!(matches!(Kernel::parse(&b), Err(SpkError::Format)));
        }
        for (offset, value) in [
            (1024, 2.0_f64),
            (1032, 1.0),
            (1040, 26.0),
            (1040, 1.5),
            (1056, f64::INFINITY),
            (3168, 0.0),
            (3176, 12.0),
            (3184, 0.0),
            (3184, f64::NAN),
        ] {
            let mut b = fixture()?;
            overwrite(&mut b, offset, value.to_le_bytes())?;
            check!(matches!(Kernel::parse(&b), Err(SpkError::Format)));
        }
        let mut b = fixture()?;
        let summary: [u8; 40] = b.get(1048..1088).ok_or("summary")?.try_into()?;
        overwrite(&mut b, 1040, 2.0_f64.to_le_bytes())?;
        overwrite(&mut b, 1088, summary)?;
        check!(matches!(Kernel::parse(&b), Err(SpkError::Format)));
        check!(!disjoint(&mut [(1, 128), (129, 384), (380, 394)]));
        check!(disjoint(&mut [(385, 399), (1, 128), (129, 384)]));
        Ok(())
    }

    #[test]
    fn rejects_nonfinite_directory_and_state_arithmetic() -> Result<(), Box<dyn std::error::Error>> {
        let mut b = fixture()?;
        for offset in [1048, 1056, 3160, 3168] {
            overwrite(&mut b, offset, 1e308_f64.to_le_bytes())?;
        }
        check!(matches!(Kernel::parse(&b), Err(SpkError::Format)));
        for (offset, value) in [(3080, 0.0_f64), (3088, f64::NAN), (3096, f64::INFINITY)] {
            let mut b = fixture()?;
            overwrite(&mut b, offset, value.to_le_bytes())?;
            let k = Kernel::parse(&b).map_err(|error| format!("{error:?}"))?;
            check_eq!(k.state(10, 0, 5.0), Err(SpkError::Format));
        }
        let huge = State {
            position_km: [f64::MAX; 3],
            velocity_km_s: [0.0; 3],
        };
        let negative = State {
            position_km: [-f64::MAX; 3],
            velocity_km_s: [0.0; 3],
        };
        let fast = State {
            position_km: [0.0; 3],
            velocity_km_s: [f64::MAX; 3],
        };
        check_eq!(huge.add(huge, 1.0), Err(SpkError::Format));
        check_eq!(huge.add(negative, -1.0), Err(SpkError::Format));
        check_eq!(fast.add(fast, 1.0), Err(SpkError::Format));
        Ok(())
    }

    #[test]
    fn deterministic_single_bit_corruption_and_truncation() -> Result<(), Box<dyn std::error::Error>> {
        let original = fixture()?;
        let mut mutated = original.clone();
        let mut attempts = 0_u32;
        for offset in 0..mutated.len() {
            for mask in [1_u8, 2, 4, 8, 16, 32, 64, 128] {
                *mutated.get_mut(offset).ok_or("mutation offset")? ^= mask;
                if let Ok(kernel) = Kernel::parse(&mutated) {
                    // Not all corruption is semantically detectable: padding and
                    // finite coefficients may change. Successful states must
                    // remain finite; malformed input must not panic.
                    for et in [0.0, 5.0, 10.0, 11.0] {
                        if let Ok(state) = kernel.state(10, 0, et) {
                            check!(state.is_finite());
                        }
                    }
                }
                *mutated.get_mut(offset).ok_or("restore offset")? ^= mask;
                attempts = attempts.checked_add(1).ok_or("attempt count")?;
            }
        }
        check_eq!(attempts, 32_768);
        check_eq!(&mutated, &original);
        for length in 0..original.len() {
            let truncated = original.get(..length).ok_or("truncation offset")?;
            check!(Kernel::parse(truncated).is_err());
        }
        Ok(())
    }

}
