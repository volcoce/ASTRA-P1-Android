"""Independent Fortran deltas + ERFA frames and Placidus semi-arc equations."""
import csv
import datetime as dt
import math
from pathlib import Path
import sys
import erfa
import numpy as np

DAYS = (57752, 57753, 57754, 61388, 61389, 61390)
TIMES = (0, 43200000)
SITES = ((0., 0.), (48., 2.), (-33., 151.))
ANGLE_TOL = 1e-7
MATRIX_TOL = 2e-10


def epoch(day, ms):
    civil = dt.datetime.fromtimestamp(((day-40587)*86400000+ms)/1000, dt.timezone.utc)
    utc = erfa.dtf2d("UTC", civil.year, civil.month, civil.day, civil.hour, civil.minute, 0.)
    tt = erfa.taitt(*erfa.utctai(*utc))
    mjd = (tt[0]-2400000.5)+tt[1]
    return utc, tt, mjd


def tai(day):
    y, m, d, _ = erfa.jd2cal(2400000.5, float(day))
    return float(erfa.dat(y, m, d, 0))


def angle(actual, expected):
    delta = abs((actual-expected+180)%360-180)
    assert math.isfinite(actual) and delta <= ANGLE_TOL, (actual, expected, delta)
    return delta


def direction_angle(vector):
    return math.degrees(math.atan2(vector[1], vector[0]))%360


def verify(source, fortran, result):
    with open(source) as file:
        next(file)
        rows = {int(r[0]): r for r in csv.reader(file)}
    with open(fortran) as file:
        refs = {f"{float(r[0]):.9f}": list(map(float, r[1:])) for r in csv.reader(file)}
    assert len(refs) == 12
    seen = set()
    max_matrix = max_angle = max_residual = max_ut1 = 0.
    with open(result) as file:
        for record in csv.reader(file):
            assert len(record) == 41, record
            day, ms = map(int, record[:2])
            lat, lon = map(float, record[2:4])
            key = day, ms, lat, lon
            assert key not in seen
            seen.add(key)
            utc, tt, mjd = epoch(day, ms)
            ox, oy, od, lx, ly, ld, _ = refs[f"{mjd:.9f}"]
            assert abs(float(record[4])-mjd) < 1e-9
            left, right = rows[day], rows[day+1] if ms else rows[day]
            leap = tai(day+1)-tai(day) if ms else 0
            f = ms/1000/(86400+leap)
            xp, yp, dut, dx, dy = [
                float(left[i])+f*(float(right[i])-float(left[i])-(leap if i == 8 else 0))
                for i in (4, 6, 8, 10, 12)]
            xp += (ox+lx)/1e6
            yp += (oy+ly)/1e6
            dut += (od+ld)/1e6
            ut = erfa.utcut1(*utc, dut)
            ut_seconds = (ut[0]-2451545.)*86400+ut[1]*86400
            ut_error = abs(float(record[5])-ut_seconds)
            assert ut_error <= 8e-6
            max_ut1 = max(max_ut1, ut_error)
            for actual, ref in zip(map(float, record[6:9]),
                                   (erfa.era00(*ut), erfa.gmst06(*ut,*tt), erfa.gst06a(*ut,*tt))):
                max_angle = max(max_angle, angle(actual, math.degrees(ref)))
            px, py = math.radians(xp/3600), math.radians(yp/3600)
            nominal = erfa.c2t06a(*tt, *ut, px, py)
            x, y, s = erfa.xys06a(*tt)
            ci = erfa.c2ixys(x+math.radians(dx/3600000), y+math.radians(dy/3600000), s)
            pm = erfa.pom00(px, py, erfa.sp00(*tt))
            matrix = erfa.c2tcio(ci, erfa.era00(*ut), pm)
            for actual, expected in ((record[9:18], nominal), (record[18:27], matrix)):
                actual = np.array(actual, dtype=float).reshape(3,3)
                err = float(np.max(np.abs(actual-expected)))
                assert math.isfinite(err) and err <= MATRIX_TOL, (key, err)
                assert np.max(np.abs(actual@actual.T-np.eye(3))) < 1e-12
                max_matrix = max(max_matrix, err)
            p, l = map(math.radians, (lat, lon))
            up = np.array([math.cos(p)*math.cos(l), math.cos(p)*math.sin(l), math.sin(p)])
            pole = pm[:,2]
            east = np.cross(pole, up)
            east /= np.linalg.norm(east)
            upper = np.cross(east, pole)
            eps = erfa.obl06(*tt)+erfa.nut06a(*tt)[1]
            rot = np.array([[1,0,0],[0,math.cos(eps),math.sin(eps)],[0,-math.sin(eps),math.cos(eps)]])
            basis = matrix @ erfa.pnm06a(*tt).T @ rot.T
            cardinal = []
            for plane, positive in ((up,east),(east,upper)):
                v = np.cross([0.,0.,1.], basis.T@plane)
                if v@(basis.T@positive) < 0:
                    v = -v
                cardinal.append(direction_angle(v))
            asc, mc = cardinal
            for actual, ref in zip(map(float,record[27:29]), cardinal):
                max_angle = max(max_angle, angle(actual,ref))
            cusps = np.array(record[29:], dtype=float)
            assert np.all((cusps>=0)&(cusps<360))
            assert np.all(np.diff((cusps-cusps[0])%360)>0)
            for i, ref in ((0,asc),(3,mc+180),(6,asc+180),(9,mc)):
                max_angle = max(max_angle,angle(cusps[i],ref))
            for i in range(6):
                angle(cusps[i+6],cusps[i]+180)
            latitude = math.asin(float(np.clip(up@pole,-1,1)))
            def residual(lon, fraction, below):
                rad = math.radians(lon)
                v = basis@np.array([math.cos(rad),math.sin(rad),0.])
                dec = math.asin(float(np.clip(v@pole,-1,1)))
                semi = math.degrees(math.acos(-math.tan(latitude)*math.tan(dec)))
                hour = math.degrees(math.atan2(v@east,v@upper))
                if hour < -90:
                    hour += 360
                return hour-(semi+(180-semi)*fraction if below else semi*fraction)
            asc_u = mc+(asc-mc)%360
            for i, lo, hi, frac, below in ((10,mc,asc_u,1/3,False),(11,mc,asc_u,2/3,False),
                                          (1,asc_u,mc+180,1/3,True),(2,asc_u,mc+180,2/3,True)):
                grid = np.linspace(lo,hi,257)
                vals = np.array([residual(v,frac,below) for v in grid])
                hits = np.where((vals[:-1]<=0)&(vals[1:]>0))[0]
                assert len(hits)==1, key
                lo, hi = grid[hits[0]], grid[hits[0]+1]
                for _ in range(40):
                    mid = (lo+hi)/2
                    if residual(mid,frac,below)>0:
                        hi=mid
                    else:
                        lo=mid
                max_angle = max(max_angle,angle(cusps[i],(lo+hi)/2))
                err=abs(residual(cusps[i],frac,below))
                assert err<1e-6, (key,err)
                max_residual=max(max_residual,err)
    assert seen == {(d,t,p,l) for d in DAYS for t in TIMES for p,l in SITES}
    print(f"Subdaily geometry: {len(seen)} cases, {12*len(seen)} cusps PASS; "
          f"max UT1 {max_ut1:.12g} s, matrix {max_matrix:.12g}, "
          f"angle {max_angle:.12g} deg, semi-arc {max_residual:.12g} deg")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Scientific oracle assertions must be enabled")
    if sys.argv[1:] == ["generate"]:
        for day in DAYS:
            for ms in TIMES:
                print(f"{epoch(day,ms)[2]:.9f}")
    else:
        verify(*sys.argv[1:])
