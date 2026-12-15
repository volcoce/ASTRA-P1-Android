"""Independent ERFA frame and vector-intersection checks for research geometry."""
import csv
import datetime as dt
import math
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
    results = list(csv.reader(f))

expected_cases = {(d, t, lat, lon) for d in DAYS for t in TIMES for lat, lon in SITES}
assert len(results) == len(expected_cases)
seen = set()
max_angle = max_matrix = max_corrected_angle = max_corrected_matrix = 0.
max_meridian_angle = max_meridian_normal = 0.
for row in results:
    assert len(row) == 51, row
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
assert seen == expected_cases
print(f"JPL Earth geometry: {len(seen)}/{len(expected_cases)} cases PASS; "
      f"max angular delta {max_angle:.12g} deg; matrix delta {max_matrix:.12g}")

print(f"JPL celestial pole offsets: {len(seen)}/{len(expected_cases)} cases PASS; "
      f"max angular delta {max_corrected_angle:.12g} deg; "
      f"matrix delta {max_corrected_matrix:.12g}")

print(f"JPL corrected meridian: {len(seen)}/{len(expected_cases)} cases PASS; "
      f"max angular delta {max_meridian_angle:.12g} deg; "
      f"normal delta {max_meridian_normal:.12g}")
