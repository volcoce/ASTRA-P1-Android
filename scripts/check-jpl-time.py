"""Compare research time scales with independent ERFA routines and frozen USNO rows."""
import csv
import datetime as dt
import math
import sys
import erfa

def opt(s):
    return None if s in ("", "-") else float(s)

def add(a,b):
    return None if a is None or b is None else a+b

def verify(c, row):
    scale = c["scale"]
    x = float(c["epoch"])
    d, u = opt(c["rotation"]), opt(c["error"])
    scenario, su = opt(c["tai_scenario"]), opt(c["tai_error"])
    ut = delta = dut = tai = ue = de = due = None
    te = 0.0
    if scale.startswith("UTC"):
        civil = dt.datetime.fromtimestamp(x/1000, dt.timezone.utc)
        fraction = (civil.hour*3600+civil.minute*60+civil.second+civil.microsecond/1e6)/86400
        # Avoid UTC quasi-JD stretching on leap days: use calendar day fraction.
        tai = float(erfa.dat(civil.year,civil.month,civil.day,fraction)) if scenario is None else scenario
        te = 0.0 if scenario is None else su
        utc = (x-946728000000)/1000
        offset = 32.184+tai
        tt = utc+offset
        if d is not None:
            if scale == "UTC_DUT1":
                dut,due=d,u
                ut,ue=utc+d,u
                delta,de=offset-d,add(te,u)
            else:
                delta,de=d,u
                ut,ue=tt-d,add(te,u)
                dut,due=offset-d,add(te,u)
    elif scale == "UT1":
        ut,ue=x,0.0
        delta,de=d,u
        tt,te=x+d,u
    elif scale == "TT":
        tt=x
        if d is not None:
            delta,de=d,u
            ut,ue=tt-d,u
    elif scale == "TDB":
        tt=x
        for _ in range(8):
            tt=x-float(erfa.dtdb(2451545.0,tt/86400,0,0,0,0))
    else:
        raise ValueError(scale)
    tdb=tt+float(erfa.dtdb(2451545.0,tt/86400,0,0,0,0))
    if scale=="TDB":
        tdb=x
    expected=[tt,tdb,ut,delta,dut,tai,te,ue,de,due,te]
    if len(row)!=13:
        raise AssertionError(row)
    for i,(want,actual) in enumerate(zip(expected,map(opt,row[1:12]))):
        if want is None or actual is None:
            assert want is actual,(c["id"],i,want,actual)
        else:
            assert math.isfinite(actual) and abs(want-actual)<= (8e-6 if i<6 else 1e-10),(c["id"],i,want,actual)
    assert row[12] == str(-1577880000<=tt<=1577880000).lower()
    return abs(float(row[1])-tt),abs(float(row[2])-tdb)

with open(sys.argv[1], newline="") as f:
    cases=list(csv.DictReader(f))
with open(sys.argv[2], newline="") as f:
    rows=list(csv.reader(f))
assert len(rows)==len(cases) and len({r[0] for r in rows})==len(rows)
max_tt=max_tdb=0
for c,row in zip(cases,rows):
    assert c["id"]==row[0]
    a,b=verify(c,row)
    max_tt=max(max_tt,a)
    max_tdb=max(max_tdb,b)
print(f"JPL time scales: {len(cases)} cases PASS; max TT {max_tt:.12g} s, TDB {max_tdb:.12g} s")
