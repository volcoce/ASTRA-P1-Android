"""Compare the same-kernel geometric vectors with CSPICE (research only)."""
import csv
import math
import sys
import spiceypy as spice

for kernel, values in zip(sys.argv[1::2], sys.argv[2::2], strict=True):
    spice.kclear()
    spice.furnsh(kernel)
    max_p = 0.0
    max_v = 0.0
    count = 0
    with open(values, newline='', encoding='utf-8') as file:
        for row in csv.reader(file):
            _, et, target, *data = map(float, row)
            actual = data[:6]
            expected, _ = spice.spkez(int(target), et, 'J2000', 'NONE', 399)
            p = math.dist(actual[:3], expected[:3])
            v = math.dist(actual[3:], expected[3:])
            if not (p <= 0.001 and v <= 1e-8):
                raise ValueError(f'{kernel} {et} {target}: {p} km, {v} km/s')
            max_p = max(max_p, p)
            max_v = max(max_v, v)
            count += 1
    assert count == 2570
    print(f'{kernel}: {count} states; max {max_p:.12g} km, {max_v:.12g} km/s')
spice.kclear()
