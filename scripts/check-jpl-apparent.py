"""Same-convention cross-check against CSPICE and ERFA, not physical truth."""
import csv
import math
from pathlib import Path
import sys
import erfa
import numpy as np
import spiceypy as spice
from jpl_reference import solar_occultation_geometry

C = 299792.458
AU = 149597870.7
JD = 2451545.0
spice.furnsh(sys.argv[1])
maxima = [0.0, 0.0, 0.0, 0.0]
count = 0
with open(sys.argv[2], newline='', encoding='utf-8') as file:
    for scale, sample, tt_text, et_text, target_text, lon, lat, lt in csv.reader(file):
        tt, et, target = float(tt_text), float(et_text), int(target_text)
        day = tt / 86400.0
        if scale == 'UTC':
            # Verify actual UTC-to-TT independently, using ERFA's leap table.
            from datetime import datetime, timezone
            stamp = datetime.fromtimestamp(int(sample) / 1000, tz=timezone.utc)
            u1, u2 = erfa.dtf2d('UTC', stamp.year, stamp.month, stamp.day,
                                 stamp.hour, stamp.minute, stamp.second + stamp.microsecond / 1e6)
            a1, a2 = erfa.utctai(u1, u2)
            t1, t2 = erfa.taitt(a1, a2)
            expected_tt = ((t1 - JD) + t2) * 86400.0
            assert abs(tt - expected_tt) <= 2e-6
        expected_et = tt + erfa.dtdb(JD, day, 0.0, 0.0, 0.0, 0.0)
        t_error = abs(et - expected_et)
        # Use the same epoch for both implementations.
        obs, _ = spice.spkez(399, et, 'J2000', 'NONE', 0)
        sun, _ = spice.spkez(10, et, 'J2000', 'NONE', 0)
        r, delay = spice.spkez(target, et, 'J2000', 'CN', 399)
        earth_from_sun = obs[:3] - sun[:3]
        em = np.linalg.norm(earth_from_sun) / AU
        e = earth_from_sun / np.linalg.norm(earth_from_sun)
        p = r[:3] / np.linalg.norm(r[:3])
        occulted, _, _, _ = solar_occultation_geometry(target, et, r[:3])
        if target != 10 and not occulted:
            body, _ = spice.spkez(target, et - delay, 'J2000', 'NONE', 0)
            sun_at_emission, _ = spice.spkez(10, et - delay, 'J2000', 'NONE', 0)
            q = body[:3] - sun_at_emission[:3]
            q /= np.linalg.norm(q)
            p = erfa.ld(1.0, p, q, e, em, 1e-6 / max(em, 1.0)**2)
        v = obs[3:] / C
        proper = erfa.ab(p, v, em, math.sqrt(1.0 - float(v @ v)))
        eq = erfa.pnm06a(JD, day) @ proper
        _, deps = erfa.nut06a(JD, day)
        eps = erfa.obl06(JD, day) + deps
        x, y, z = eq
        yy = math.cos(eps) * y + math.sin(eps) * z
        zz = -math.sin(eps) * y + math.cos(eps) * z
        expected_lon = math.degrees(math.atan2(yy, x)) % 360.0
        expected_lat = math.degrees(math.atan2(zz, math.hypot(x, yy)))
        errors = [t_error, abs((float(lon) - expected_lon + 180) % 360 - 180) * 3600,
                  abs(float(lat) - expected_lat) * 3600, abs(float(lt) - delay)]
        if not all(math.isfinite(x) and x <= limit for x, limit in zip(
                errors, [2e-6, 0.0001, 0.0001, 2e-6], strict=True)):
            raise ValueError(f'{scale} {sample} {target}: {errors}')
        maxima = [max(a, b) for a, b in zip(maxima, errors, strict=True)]
        count += 1
assert count == 3220
print(f'{Path(sys.argv[1]).stem} apparent {count} states: max TDB(s), lon(arcsec), lat(arcsec), delay(s) {maxima}')
spice.kclear()
