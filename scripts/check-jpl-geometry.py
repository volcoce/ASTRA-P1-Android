"""Independent ERFA frame and vector-intersection checks for research geometry."""
import csv
import datetime as dt
import math
from itertools import product
import sys

import erfa
import numpy as np

ANGLE_TOL = 1e-7  # degree; numerical comparison, not physical accuracy
MATRIX_TOL = 2e-10
DAYS = (57752, 57753, 57754, 61388, 61389, 61390)
TIMES = (0, 43200000)
SITES = ((0., 0.), (48., 2.), (-33., 151.))


def tai(day):
    y, m, d, _ = erfa.jd2cal(2400000.5, float(day))
    return float(erfa.dat(y, m, d, 0))


def angle(actual, expected):
    delta = abs((actual - expected + 180) % 360 - 180)
    assert math.isfinite(actual) and delta <= ANGLE_TOL, (actual, expected, delta)
    return delta


def direction_angle(v):
    return math.degrees(math.atan2(v[1], v[0])) % 360


with open(sys.argv[1]) as f:
    assert f.readline().startswith("astra-eop-v1,")
    rows = {int(r[0]): r for r in csv.reader(f)}
with open(sys.argv[2]) as f:
    all_results = list(csv.reader(f))
results = [r for r in all_results if r[0] != "polar"]
polar_results = [r for r in all_results if r[0] == "polar"]

expected_cases = {(d, t, lat, lon) for d in DAYS for t in TIMES for lat, lon in SITES}
assert len(results) == len(expected_cases)
seen = set()
max_angle = max_matrix = max_corrected_angle = max_corrected_matrix = 0.
max_meridian_angle = max_meridian_normal = 0.
max_placidus_angle = max_placidus_residual = 0.
max_spread_delta = max_birth_delta = max_combined_delta = 0.
combined_cases = 0
known_spreads = unknown_spreads = 0
for row in results:
    assert len(row) == 106, row
    day, ms = map(int, row[:2])
    lat, lon = map(float, row[2:4])
    key = day, ms, lat, lon
    assert key in expected_cases and key not in seen, key
    seen.add(key)
    left = rows[day]
    right = rows[day+1] if ms else left
    leap = tai(day+1) - tai(day) if ms else 0
    f = ms / 1000 / (86400 + leap)
    xp, yp, dut = [float(left[i]) + f*(float(right[i])-float(left[i]) -
                  (leap if i == 8 else 0)) for i in (4, 6, 8)]
    civil = dt.datetime.fromtimestamp(((day-40587)*86400000+ms)/1000, dt.timezone.utc)
    utc = erfa.dtf2d("UTC", civil.year, civil.month, civil.day, civil.hour,
                     civil.minute, civil.second)
    ut = erfa.utcut1(*utc, dut)
    tt = erfa.taitt(*erfa.utctai(*utc))
    eps = erfa.obl06(*tt) + erfa.nut06a(*tt)[1]
    gast = erfa.gst06a(*ut, *tt)
    expected = [erfa.era00(*ut), erfa.gmst06(*ut, *tt), gast, eps]
    for actual, ref in zip(map(float, row[4:8]), expected):
        max_angle = max(max_angle, angle(actual, math.degrees(ref)))
    if ms:
        assert row[8] == "-", row
    else:
        err = float(left[9])*360*3600*1.00273781191135448/86400
        assert abs(float(row[8])-err) <= 1e-12
    matrix = erfa.c2t06a(*tt, *ut, math.radians(xp/3600), math.radians(yp/3600))
    actual_matrix = np.array(row[9:18], dtype=float).reshape(3, 3)
    error = float(np.max(np.abs(matrix-actual_matrix)))
    assert math.isfinite(error) and error <= MATRIX_TOL, (key, error)
    max_matrix = max(max_matrix, error)
    assert np.max(np.abs(actual_matrix @ actual_matrix.T-np.eye(3))) < 1e-12
    # ERFA Cartesian rotation; project with independent explicit basis vectors.
    p, l = map(math.radians, (lat, lon))
    v = matrix @ np.array([.3, -.5, .8])
    east = np.array([-math.sin(l), math.cos(l), 0])
    north = np.array([-math.sin(p)*math.cos(l), -math.sin(p)*math.sin(l), math.cos(p)])
    up = np.array([math.cos(p)*math.cos(l), math.cos(p)*math.sin(l), math.sin(p)])
    e, n, u = (v @ axis for axis in (east, north, up))
    az = math.degrees(math.atan2(e, n))
    alt = math.degrees(math.atan2(u, math.hypot(e, n)))
    # Nominal equatorial local basis; rotate it to ecliptic coordinates.
    t = gast+l
    east_eq = np.array([-math.sin(t), math.cos(t), 0])
    zenith = np.array([math.cos(p)*math.cos(t), math.cos(p)*math.sin(t), math.sin(p)])
    rot = np.array([[1, 0, 0], [0, math.cos(eps), math.sin(eps)],
                    [0, -math.sin(eps), math.cos(eps)]])
    east_ecl, zenith_ecl = rot @ east_eq, rot @ zenith
    asc = np.cross([0, 0, 1], zenith_ecl)
    if asc @ east_ecl < 0:
        asc = -asc
    mc = np.cross([0, 0, 1], east_ecl)
    if mc @ (rot @ np.array([math.cos(t), math.sin(t), 0])) < 0:
        mc = -mc
    angles = [az, alt, math.degrees(t), direction_angle(asc), direction_angle(mc)]
    for actual, ref in zip(map(float, row[18:23]), angles):
        max_angle = max(max_angle, angle(actual, ref))
    for k, actual in enumerate(map(float, row[23:35])):
        max_angle = max(max_angle, angle(actual, direction_angle(asc)+30*k))
    # CIO method: use model s, add measured/predicted dX,dY in radians.
    dx, dy = [float(left[i])+f*(float(right[i])-float(left[i])) for i in (10, 12)]
    cx, cy, cio = erfa.xys06a(*tt)
    rc2i = erfa.c2ixys(cx+math.radians(dx/3600000), cy+math.radians(dy/3600000), cio)
    rpom = erfa.pom00(math.radians(xp/3600), math.radians(yp/3600), erfa.sp00(*tt))
    expected_corrected = erfa.c2tcio(rc2i, erfa.era00(*ut), rpom)
    actual_corrected = np.array(row[35:44], dtype=float).reshape(3, 3)
    error = float(np.max(np.abs(actual_corrected-expected_corrected)))
    assert math.isfinite(error) and error <= MATRIX_TOL, (key, error)
    assert np.max(np.abs(actual_corrected @ actual_corrected.T-np.eye(3))) < 1e-12
    assert np.max(np.abs(actual_corrected-actual_matrix)) > 1e-10, key
    max_corrected_matrix = max(max_corrected_matrix, error)
    v = expected_corrected @ np.array([.3, -.5, .8])
    e, n, u = (v @ axis for axis in (east, north, up))
    for actual, ref in zip(map(float, row[44:46]),
                           (math.degrees(math.atan2(e, n)),
                            math.degrees(math.atan2(u, math.hypot(e, n))))):
        max_corrected_angle = max(max_corrected_angle, angle(actual, ref))
    # Corrected astronomical meridian: CIP expressed in ITRS, geodetic
    # zenith, and true-ecliptic model basis. Independent plane cross products.
    pole = rpom @ np.array([0., 0., 1.])
    east_corrected = np.cross(pole, up)
    east_corrected /= np.linalg.norm(east_corrected)
    upper = np.cross(east_corrected, pole)
    basis = expected_corrected @ erfa.pnm06a(*tt).T @ rot.T
    normal_actual = np.array(row[48:51], dtype=float)
    normal_error = float(np.max(np.abs(normal_actual-east_corrected)))
    assert math.isfinite(normal_error) and normal_error <= MATRIX_TOL, (key, normal_error)
    max_meridian_normal = max(max_meridian_normal, normal_error)
    for plane, positive, actual in ((up, east_corrected, float(row[46])),
                                    (east_corrected, upper, float(row[47]))):
        crossing = np.cross([0., 0., 1.], basis.T @ plane)
        if crossing @ (basis.T @ positive) < 0:
            crossing = -crossing
        max_meridian_angle = max(max_meridian_angle, angle(actual, direction_angle(crossing)))
        rad = math.radians(actual)
        direction = basis @ np.array([math.cos(rad), math.sin(rad), 0.])
        assert abs(direction @ plane) < 2e-9, (key, actual)
        assert direction @ positive > 0, (key, actual)
    # Independent Placidus oracle: compute the geometric altitude crossing
    # at each ecliptic longitude in the corrected equatorial frame, then
    # use a dense bracket grid plus repeated linear interpolation.
    def semi_arc(longitude):
        rad = math.radians(longitude)
        direction = basis @ np.array([math.cos(rad), math.sin(rad), 0.])
        dec = math.asin(float(np.clip(direction @ pole, -1, 1)))
        latitude = math.asin(float(np.clip(up @ pole, -1, 1)))
        return math.degrees(math.acos(-math.tan(latitude)*math.tan(dec)))

    def hour(longitude):
        rad = math.radians(longitude)
        direction = basis @ np.array([math.cos(rad), math.sin(rad), 0.])
        ra = math.degrees(math.atan2(direction @ east_corrected, direction @ upper))
        return ra+360 if ra < -90 else ra

    asc_cross = np.cross([0., 0., 1.], basis.T @ up)
    if asc_cross @ (basis.T @ east_corrected) < 0:
        asc_cross = -asc_cross
    mc_cross = np.cross([0., 0., 1.], basis.T @ east_corrected)
    if mc_cross @ (basis.T @ upper) < 0:
        mc_cross = -mc_cross
    asc_ref, mc_ref = direction_angle(asc_cross), direction_angle(mc_cross)
    asc_unwrapped = mc_ref + (asc_ref-mc_ref) % 360

    def root(start, end, fraction, nocturnal, actual):
        def residual(lon):
            semi = semi_arc(lon)
            target = semi+(180-semi)*fraction if nocturnal else semi*fraction
            return hour(lon)-target
        # Independently assert one sign crossing on a dense longitude grid.
        grid = np.linspace(start, end, 257)
        values = np.array([residual(v) for v in grid])
        assert values[0] < 0 < values[-1], key
        hits = np.where((values[:-1] <= 0) & (values[1:] > 0))[0]
        assert len(hits) == 1, (key, hits)
        lo, hi = grid[hits[0]], grid[hits[0]+1]
        # Iterative grid interpolation instead of the Rust scalar bisection.
        for _ in range(10):
            grid = np.linspace(lo, hi, 17)
            values = np.array([residual(v) for v in grid])
            i = int(np.searchsorted(values, 0, side="right"))-1
            assert 0 <= i < 16
            lo, hi = grid[i], grid[i+1]
            if hi-lo < 1e-10:
                break
        ref = (lo+hi)/2
        residual_actual = abs(residual(actual))
        assert residual_actual < 1e-6, (key, residual_actual)
        return angle(actual, ref), residual_actual

    cusps = list(map(float, row[51:63]))
    assert all(0 <= v < 360 for v in cusps), (key, cusps)
    offsets = [(v-cusps[0]) % 360 for v in cusps]
    assert all(a < b for a,b in zip(offsets, offsets[1:])), (key, cusps)
    for i, ref in ((0, asc_ref), (3, mc_ref+180),
                   (6, asc_ref+180), (9, mc_ref)):
        max_placidus_angle = max(max_placidus_angle, angle(cusps[i], ref))
    for i in range(6):
        max_placidus_angle = max(max_placidus_angle, angle(cusps[i+6], cusps[i]+180))
    for i, start, end, fraction, nocturnal in (
        (10, mc_ref, asc_unwrapped, 1/3, False),
        (11, mc_ref, asc_unwrapped, 2/3, False),
        (1, asc_unwrapped, mc_ref+180, 1/3, True),
        (2, asc_unwrapped, mc_ref+180, 2/3, True),
    ):
        error, residual = root(start, end, fraction, nocturnal, cusps[i])
        max_placidus_angle = max(max_placidus_angle, error)
        max_placidus_residual = max(max_placidus_residual, residual)
    # For exact daily samples, independently reconstruct the entire corrected
    # frame at every published-error corner, then recompute all Placidus roots.
    # No interpolation uncertainty or probability is fabricated.
    def scenario_cusps(shifts, time_shift=0, lat_shift=0., lon_shift=0.):
        dd, sx, sy, sdx, sdy = shifts
        trial_civil = civil + dt.timedelta(milliseconds=time_shift)
        trial_day = (trial_civil.date()-dt.date(1858, 11, 17)).days
        trial_seconds = (trial_civil.hour*3600+trial_civil.minute*60+
                         trial_civil.second+trial_civil.microsecond/1e6)
        start = rows[trial_day]
        finish = rows[trial_day+1] if trial_seconds else start
        leap_trial = tai(trial_day+1)-tai(trial_day) if trial_seconds else 0
        frac = trial_seconds/(86400+leap_trial)
        px, py, dut_trial, ox, oy = [
            float(start[i])+frac*(float(finish[i])-float(start[i])-
                                  (leap_trial if i == 8 else 0))
            for i in (4, 6, 8, 10, 12)]
        utc_trial = erfa.dtf2d("UTC", trial_civil.year, trial_civil.month,
                              trial_civil.day, trial_civil.hour, trial_civil.minute,
                              trial_civil.second+trial_civil.microsecond/1e6)
        tt_trial = erfa.taitt(*erfa.utctai(*utc_trial))
        ut_trial = erfa.utcut1(*utc_trial, dut_trial+dd)
        xx, yy, ss = erfa.xys06a(*tt_trial)
        ci = erfa.c2ixys(xx+math.radians((ox+sdx)/3600000),
                         yy+math.radians((oy+sdy)/3600000), ss)
        pm = erfa.pom00(math.radians((px+sx)/3600),
                        math.radians((py+sy)/3600), erfa.sp00(*tt_trial))
        c2t = erfa.c2tcio(ci, erfa.era00(*ut_trial), pm)
        pole_trial = pm[:, 2]
        pp, ll = map(math.radians, (lat+lat_shift, lon+lon_shift))
        up_trial = np.array([math.cos(pp)*math.cos(ll), math.cos(pp)*math.sin(ll), math.sin(pp)])
        east_trial = np.cross(pole_trial, up_trial)
        east_trial /= np.linalg.norm(east_trial)
        upper_trial = np.cross(east_trial, pole_trial)
        ee = erfa.obl06(*tt_trial)+erfa.nut06a(*tt_trial)[1]
        rotation = np.array([[1, 0, 0], [0, math.cos(ee), math.sin(ee)],
                             [0, -math.sin(ee), math.cos(ee)]])
        axes = c2t @ erfa.pnm06a(*tt_trial).T @ rotation.T
        def intersect(normal, branch):
            v = np.cross([0., 0., 1.], axes.T @ normal)
            return direction_angle(v if v @ (axes.T @ branch) > 0 else -v)
        a0 = intersect(up_trial, east_trial)
        m0 = intersect(east_trial, upper_trial)
        a1 = m0 + (a0-m0) % 360
        lat_trial = math.asin(float(np.clip(up_trial @ pole_trial, -1, 1)))
        # Project ecliptic vectors into the corrected equatorial basis.
        coeff = np.stack((east_trial, upper_trial, pole_trial)) @ axes[:, :2]

        def solve(lo, hi, fraction, nocturnal):
            def residual(lon):
                rad = math.radians(lon)
                e, m, d = coeff @ np.array([math.cos(rad), math.sin(rad)])
                arc = math.degrees(math.acos(-math.tan(lat_trial)*d/math.hypot(e, m)))
                h = math.degrees(math.atan2(e, m))
                if h < -90:
                    h += 360
                return h-(arc+(180-arc)*fraction if nocturnal else arc*fraction)
            # Dense grid refinement (not Rust's binary subdivision).
            assert residual(lo) < 0 < residual(hi), key
            for _ in range(12):
                grid = np.linspace(lo, hi, 9)
                residuals = [residual(v) for v in grid]
                j = int(np.searchsorted(residuals, 0, side="right"))-1
                assert 0 <= j < 8, key
                lo, hi = grid[j], grid[j+1]
                if hi-lo < 1e-10:
                    break
            return (lo+hi)/2 % 360

        h11 = solve(m0, a1, 1/3, False)
        h12 = solve(m0, a1, 2/3, False)
        h2 = solve(a1, m0+180, 1/3, True)
        h3 = solve(a1, m0+180, 2/3, True)
        return np.array([a0, h2, h3, m0+180, h11+180, h12+180,
                         a0+180, h2+180, h3+180, m0, h11, h12]) % 360

    central = scenario_cusps(np.zeros(5))
    time_width = 0 if ms == 0 and day in (57752, 61388) else 60000
    birth_max = np.zeros(12)
    for delta_time, delta_lat, delta_lon in product(
            (-time_width, 0, time_width), (-.01, 0, .01), (-.02, 0, .02)):
        trial = scenario_cusps(np.zeros(5), delta_time, delta_lat, delta_lon)
        birth_max = np.maximum(birth_max, np.abs((trial-central+180) % 360-180))
    birth_measured = np.array(row[77:91], dtype=float)
    assert np.all(np.isfinite(birth_measured)) and np.all(birth_measured >= 0), key
    error = float(np.max(np.abs(birth_measured-np.r_[birth_max[0], birth_max[9], birth_max])))
    assert error <= 2e-8, (key, error)
    max_birth_delta = max(max_birth_delta, error)
    if (day, ms) in ((57752, 0), (57754, 0), (61390, 43200000)):
        combined_max = np.zeros(12)
        interpolated = False
        for delta_time, delta_lat, delta_lon in product(
                (-time_width, 0, time_width), (-.01, 0, .01), (-.02, 0, .02)):
            trial_civil = civil + dt.timedelta(milliseconds=delta_time)
            trial_day = (trial_civil.date()-dt.date(1858, 11, 17)).days
            subdaily = trial_civil.time() != dt.time(0)
            interpolated |= subdaily
            error_rows = [rows[trial_day], rows[trial_day+1]] if subdaily else [rows[trial_day]]
            magnitudes = np.array([max(float(r[i]) for r in error_rows)
                                   for i in (9, 5, 7, 11, 13)])
            for signs in product((-1, 1), repeat=5):
                trial = scenario_cusps(magnitudes*np.array(signs),
                                       delta_time, delta_lat, delta_lon)
                combined_max = np.maximum(combined_max,
                                          np.abs((trial-central+180) % 360-180))
        assert row[91] == str(int(interpolated)), key
        actual = np.array(row[92:106], dtype=float)
        expected = np.r_[combined_max[0], combined_max[9], combined_max]
        error = float(np.max(np.abs(actual-expected)))
        assert np.all(np.isfinite(actual)) and np.all(actual >= 0), key
        assert error <= 2e-8, (key, error)
        max_combined_delta = max(max_combined_delta, error)
        combined_cases += 1
    else:
        assert row[91:106] == ["-"]*15, key
    if ms:
        assert row[63:77] == ["-"]*14, key
        unknown_spreads += 1
        continue
    errors = np.array([float(left[i]) for i in (9, 5, 7, 11, 13)])
    spread = np.zeros(12)
    for signs in product((-1, 1), repeat=5):
        trial = scenario_cusps(errors*np.array(signs))
        spread = np.maximum(spread, np.abs((trial-central+180) % 360-180))
    expected_spread = np.r_[spread[0], spread[9], spread]
    measured = np.array(row[63:77], dtype=float)
    assert np.all(np.isfinite(measured)) and np.all(measured >= 0), key
    assert np.max(measured) > 0, key
    error = float(np.max(np.abs(measured-expected_spread)))
    assert error <= 2e-8, (key, error, measured, expected_spread)
    max_spread_delta = max(max_spread_delta, error)
    known_spreads += 1
assert seen == expected_cases
assert known_spreads == unknown_spreads == 18
assert combined_cases == 9
print(f"JPL Earth geometry: {len(seen)}/{len(expected_cases)} cases PASS; "
      f"max angular delta {max_angle:.12g} deg; matrix delta {max_matrix:.12g}")

print(f"JPL celestial pole offsets: {len(seen)}/{len(expected_cases)} cases PASS; "
      f"max angular delta {max_corrected_angle:.12g} deg; "
      f"matrix delta {max_corrected_matrix:.12g}")

print(f"JPL corrected meridian: {len(seen)}/{len(expected_cases)} cases PASS; "
      f"max angular delta {max_meridian_angle:.12g} deg; "
      f"normal delta {max_meridian_normal:.12g}")

print(f"JPL corrected Placidus: {len(seen)}/{len(expected_cases)} cases PASS; "
      f"max angular delta {max_placidus_angle:.12g} deg; "
      f"semi-arc residual {max_placidus_residual:.12g} deg")

print(f"JPL EOP angle/cusp spread: {known_spreads} daily cases x 32 corners PASS; "
      f"{unknown_spreads} unknown interpolation cases PASS; "
      f"max spread delta {max_spread_delta:.12g} deg")

print(f"JPL birth input spread: {len(seen)} cases x 27 grid scenarios PASS; "
      f"max spread delta {max_birth_delta:.12g} deg")

print(f"JPL combined input spread: {combined_cases} cases x 864 scenarios PASS; "
      f"max spread delta {max_combined_delta:.12g} deg")

# Independent boundary oracle: use ERFA's corrected frame, check physical
# rise/set existence by the maximum ecliptic declination and corrected
# latitude. For accepted cusps verify the actual semi-arc equations.
polar_seen = set()
polar_ok = polar_refused = 0
max_polar_residual = 0.
for row in polar_results:
    assert len(row) == 18, row
    day, ms = map(int, row[1:3])
    lat, lon, offset = map(float, row[3:6])
    sign = 1 if lat > 0 else -1
    key = day, ms, sign, lon, offset
    assert key not in polar_seen, key
    polar_seen.add(key)
    start = rows[day]
    finish = rows[day+1] if ms else start
    leap = tai(day+1)-tai(day) if ms else 0
    f = ms/1000/(86400+leap)
    xp, yp, dut, dx, dy = [
        float(start[i])+f*(float(finish[i])-float(start[i])-(leap if i == 8 else 0))
        for i in (4, 6, 8, 10, 12)]
    civil = dt.datetime.fromtimestamp(((day-40587)*86400000+ms)/1000, dt.timezone.utc)
    utc = erfa.dtf2d("UTC", civil.year, civil.month, civil.day,
                     civil.hour, civil.minute, civil.second)
    tt = erfa.taitt(*erfa.utctai(*utc))
    ut = erfa.utcut1(*utc, dut)
    eps = erfa.obl06(*tt)+erfa.nut06a(*tt)[1]
    assert abs(abs(lat)-(90-math.degrees(eps)+offset)) < ANGLE_TOL, key
    x, y, cio = erfa.xys06a(*tt)
    ci = erfa.c2ixys(x+math.radians(dx/3600000), y+math.radians(dy/3600000), cio)
    pm = erfa.pom00(math.radians(xp/3600), math.radians(yp/3600), erfa.sp00(*tt))
    matrix = erfa.c2tcio(ci, erfa.era00(*ut), pm)
    rot = np.array([[1, 0, 0], [0, math.cos(eps), math.sin(eps)],
                    [0, -math.sin(eps), math.cos(eps)]])
    axes = matrix @ erfa.pnm06a(*tt).T @ rot.T
    pole = pm[:, 2]
    p, l = map(math.radians, (lat, lon))
    up = np.array([math.cos(p)*math.cos(l), math.cos(p)*math.sin(l), math.sin(p)])
    east = np.cross(pole, up)
    east /= np.linalg.norm(east)
    upper = np.cross(east, pole)
    corrected_lat = math.asin(float(np.clip(up @ pole, -1, 1)))
    max_decl = math.asin(float(np.linalg.norm(axes[:, :2].T @ pole)))
    rises_and_sets = abs(corrected_lat)+max_decl < math.pi/2
    assert rises_and_sets == (offset < 0), key
    if not rises_and_sets:
        assert row[6:] == ["-"]*12, key
        polar_refused += 1
        continue
    cusps = np.array(row[6:], dtype=float)
    assert np.all(np.isfinite(cusps)) and np.all((cusps >= 0) & (cusps < 360)), key
    offsets = (cusps-cusps[0]) % 360
    assert np.all(np.diff(offsets) > 0), key
    for i in range(6):
        angle(cusps[i+6], cusps[i]+180)
    for i, normal, positive in ((0, up, east), (9, east, upper)):
        v = np.cross([0., 0., 1.], axes.T @ normal)
        if v @ (axes.T @ positive) < 0:
            v = -v
        angle(cusps[i], direction_angle(v))
    for i, fraction, below in ((10, 1/3, False), (11, 2/3, False),
                               (1, 1/3, True), (2, 2/3, True)):
        rad = math.radians(cusps[i])
        direction = axes @ np.array([math.cos(rad), math.sin(rad), 0.])
        dec = math.asin(float(direction @ pole))
        arc = math.degrees(math.acos(-math.tan(corrected_lat)*math.tan(dec)))
        hour = math.degrees(math.atan2(direction @ east, direction @ upper))
        if hour < -90:
            hour += 360
        target = arc+(180-arc)*fraction if below else arc*fraction
        residual = abs(hour-target)
        assert residual <= 1e-6, (key, i, residual)
        max_polar_residual = max(max_polar_residual, residual)
    polar_ok += 1
expected_polar = {(d, t, sign, lon, offset)
                  for d, t in ((57754, 0), (61390, 43200000))
                  for sign in (-1, 1) for lon in (0., 90.)
                  for offset in (-.001, -.0002, .0002, .001)}
assert polar_seen == expected_polar
assert polar_ok == polar_refused == 16
print(f"JPL polar boundary: {polar_ok} valid, {polar_refused} circumpolar refusals PASS; "
      f"max semi-arc residual {max_polar_residual:.12g} deg")
