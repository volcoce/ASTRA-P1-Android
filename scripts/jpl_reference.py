"""Research-only CSPICE/ERFA oracle, same declared apparent-place convention."""
import math
import erfa
import numpy as np
import spiceypy as spice

C = 299792.458
AU = 149597870.7
JD = 2451545.0

def apparent(tt, target):
    day = tt / 86400.0
    et = tt + erfa.dtdb(JD, day, 0.0, 0.0, 0.0, 0.0)
    obs, _ = spice.spkez(399, et, 'J2000', 'NONE', 0)
    sun, _ = spice.spkez(10, et, 'J2000', 'NONE', 0)
    r, delay = spice.spkez(target, et, 'J2000', 'CN', 399)
    earth_from_sun = obs[:3] - sun[:3]
    em = np.linalg.norm(earth_from_sun) / AU
    e = earth_from_sun / np.linalg.norm(earth_from_sun)
    p = r[:3] / np.linalg.norm(r[:3])
    if target != 10:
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
    return expected_lon, expected_lat, delay
