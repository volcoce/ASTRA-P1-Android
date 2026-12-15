//! Restricted experimental DAF/SPK type-2, J2000 state reader.
//! NAIF DAF and SPK Required Reading define the binary format.
//! No I/O, network, unsafe code or implicit time/frame conversion.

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

    fn add(self, other: Self, sign: f64) -> Self {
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
        Self {
            position_km: combine(self.position_km, other.position_km, sign),
            velocity_km_s: combine(self.velocity_km_s, other.velocity_km_s, sign),
        }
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

    /// Borrow an unmodified SPK kernel.
    ///
    /// Only IEEE DAF, type 2, frame 1 and one kernel's segment priority are supported.
    ///
    /// # Errors
    /// Returns `Format` for invalid binary layout or `Unsupported` for other formats.
    #[expect(
        clippy::suboptimal_flops,
        reason = "Preserve the validated non-fused floating-point arithmetic order"
    )]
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
        if free == 0 || free > add_index(words, 1)? {
            return Err(SpkError::Format);
        }
        let mut previous = 0;
        let mut visited = Vec::new();
        while record != 0 {
            if record < 2 || record >= records || visited.contains(&record) {
                return Err(SpkError::Format);
            }
            visited.push(record);
            let base = mul_index(sub_index(record, 1)?, 1024)?;
            let next = index(kernel.double(base)?, records)?;
            if index(kernel.double(add_index(base, 8)?)?, records)? != previous {
                return Err(SpkError::Format);
            }
            let summaries = index(kernel.double(add_index(base, 16)?)?, 25)?;
            for n in 0..summaries {
                let p = add_index(add_index(base, 24)?, mul_index(n, 40)?)?;
                let start = kernel.double(p)?;
                let end = kernel.double(add_index(p, 8)?)?;
                let target = kernel.int(add_index(p, 16)?)?;
                let center = kernel.int(add_index(p, 20)?)?;
                if kernel.int(add_index(p, 24)?)? != 1 || kernel.int(add_index(p, 28)?)? != 2 {
                    return Err(SpkError::Unsupported);
                }
                let first = usize::try_from(kernel.int(add_index(p, 32)?)?)
                    .map_err(|_| SpkError::Format)?;
                let final_word = usize::try_from(kernel.int(add_index(p, 36)?)?)
                    .map_err(|_| SpkError::Format)?;
                if start > end
                    || first == 0
                    || final_word >= free
                    || final_word < add_index(first, 6)?
                {
                    return Err(SpkError::Format);
                }
                let initial = kernel.word(sub_index(final_word, 3)?)?;
                let interval = kernel.word(sub_index(final_word, 2)?)?;
                let record_size = index(kernel.word(sub_index(final_word, 1)?)?, 1024)?;
                let count = index(kernel.word(final_word)?, words)?;
                if interval <= 0.0
                    || record_size < 5
                    || sub_index(record_size, 2)? % 3 != 0
                    || count == 0
                    || record_size.checked_mul(count)
                        != Some(sub_index(sub_index(final_word, first)?, 3)?)
                    || start < initial
                    || end
                        > initial
                            + interval
                                * f64::from(u32::try_from(count).map_err(|_| SpkError::Format)?)
                {
                    return Err(SpkError::Format);
                }
                kernel.segments.push(Segment {
                    start,
                    end,
                    target,
                    center,
                    first,
                    initial,
                    interval,
                    record_size,
                    count,
                });
            }
            previous = record;
            record = next;
        }
        if previous != last || kernel.segments.is_empty() {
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
        let mut visited = Vec::new();
        while target != 0 {
            if visited.contains(&target) {
                return Err(SpkError::CenterCycle);
            }
            visited.push(target);
            let segment = self
                .segments
                .iter()
                .rev()
                .find(|s| s.target == target && s.start <= et && et <= s.end)
                .ok_or(SpkError::Coverage)?;
            state = state.add(self.relative(*segment, et)?, 1.0);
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
        Ok(self
            .barycentric(target, et)?
            .add(self.barycentric(observer, et)?, -1.0))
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
    #[expect(
        clippy::float_cmp,
        reason = "This test requires exact numerical equality"
    )]
    fn polynomial_and_derivative_at_midpoint_and_endpoint() -> Result<(), String> {
        let b = fixture()?;
        let k = Kernel::parse(&b).map_err(|error| format!("{error:?}"))?;
        assert_eq!(k.segment_count(), 1);
        assert_eq!(
            k.state(10, 0, 5.0)
                .map_err(|error| format!("{error:?}"))?
                .position_km,
            [-2.0, 4.0, 7.0]
        );
        assert_eq!(
            k.state(10, 0, 5.0)
                .map_err(|error| format!("{error:?}"))?
                .velocity_km_s,
            [0.4, 0.0, 0.0]
        );
        assert_eq!(
            k.state(10, 0, 10.0)
                .map_err(|error| format!("{error:?}"))?
                .position_km,
            [6.0, 4.0, 7.0]
        );
        assert_eq!(k.state(10, 0, 11.0), Err(SpkError::Coverage));
        assert_eq!(k.state(10, 0, f64::NAN), Err(SpkError::Coverage));
        assert_eq!(k.state(99, 0, 5.0), Err(SpkError::Coverage));
        Ok(())
    }

    #[test]
    fn rejects_invalid_layout_and_center_cycle() -> Result<(), String> {
        let mut b = fixture()?;
        assert!(Kernel::parse(b.get(..3072).ok_or("truncated fixture")?).is_err());
        b.get_mut(1068..1072)
            .ok_or("fixture center")?
            .copy_from_slice(&10_i32.to_le_bytes());
        let k = Kernel::parse(&b).map_err(|error| format!("{error:?}"))?;
        assert_eq!(k.state(10, 0, 5.0), Err(SpkError::CenterCycle));
        b.get_mut(1076..1080)
            .ok_or("fixture type")?
            .copy_from_slice(&3_i32.to_le_bytes());
        assert!(matches!(Kernel::parse(&b), Err(SpkError::Unsupported)));
        Ok(())
    }
}
