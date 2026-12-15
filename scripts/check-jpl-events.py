"""Independent bisection with CSPICE/ERFA; external phase times are minute-rounded."""
import csv
import math
import sys
import spiceypy as spice
from jpl_reference import apparent

def signed(degrees):
    return (degrees + 180.0) % 360.0 - 180.0

def residual(kind, first, second, degrees, tt):
    if kind == 'station':
        return signed(apparent(tt + 60.0, first)[0] - apparent(tt - 60.0, first)[0]) * 720.0
    value = apparent(tt, first)[0]
    if kind == 'separation':
        value -= apparent(tt, second)[0]
    elif kind != 'longitude':
        raise ValueError(kind)
    return signed(value - degrees)

spice.furnsh(sys.argv[1])
count = 0
maximum = 0.0
phase_reference = {}
with open('tests/fixtures/jpl-usno-phases-2026.csv', newline='', encoding='utf-8') as file:
    for row in csv.DictReader(file):
        # 2026 confirmed TT-UTC = 69.184 s. This does not extrapolate future UTC.
        phase_reference[row['name']] = (int(row['unix_ms'])-946728000000)/1000+69.184
phase_failures = []
with open(sys.argv[2], newline='', encoding='utf-8') as file:
    for name, kind, a, b, d, center, start, end, root, lo, hi, value in csv.reader(file):
        a, b, d = int(a), int(b), float(d)
        center, start, end, root, lo, hi, value = map(float, (center, start, end, root, lo, hi, value))
        if not (all(map(math.isfinite, (center,start,end,root,lo,hi,value)))
                and start <= lo <= root <= hi <= end and hi-lo <= 0.001001 and abs(value) <= 1e-6):
            raise ValueError(f'{name}: invalid Rust bracket or residual')
        def f(tt):
            return residual(kind, a, b, d, tt)
        left, right = f(start), f(end)
        if left * right >= 0 or max(abs(left), abs(right)) >= 90:
            raise ValueError(f'{name}: independent bracket not sign-changing')
        # Sample the entire declared bracket to reject extra sign changes on this grid.
        # This is not a mathematical proof of isolation or a grazing-event search.
        samples = [f(start + (end-start)*i/64) for i in range(65)]
        changes = sum(x*y < 0 for x,y in zip(samples,samples[1:]))
        if changes != 1 or any(abs(x)>=90 or not math.isfinite(x) for x in samples):
            raise ValueError(f'{name}: ambiguous sampled bracket')
        low, high = start, end
        for _ in range(80):
            mid = (low+high)/2
            if high-low <= 0.0001:
                break
            if f(mid)*left > 0:
                low = mid
            else:
                high = mid
        expected = (low+high)/2
        error = abs(root-expected)
        # Numerical station derivative is less conditioned than angle crossings.
        limit = 0.1 if kind == 'station' else 0.01
        if error > limit or abs(f(root)) > 1e-6:
            raise ValueError(f'{name}: root error {error:.9f} s, residual {f(root):.12g}')
        if name in phase_reference:
            current_delta = root-phase_reference[name]
            print(f'{name}: historical phase fixture delta {root-center:.3f} s; current USNO delta {current_delta:.3f} s')
            if abs(current_delta)>90:
                phase_failures.append((name,current_delta))
        maximum = max(maximum,error)
        count += 1
        print(f'{name}: reference delta {error:.9f} s; center delta {root-center:.3f} s; bracket {hi-lo:.9f} s')
if count != 8:
    raise ValueError(f'expected eight roots, got {count}')
print(f'JPL event roots: {count}; maximum same-convention difference {maximum:.9f} s')
spice.kclear()
if phase_failures:
    raise ValueError(f'current USNO phase screening failures (>90 s): {phase_failures}')
