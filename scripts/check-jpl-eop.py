"""Compare EOP results with frozen USNO rows and independent ERFA UT1."""
import csv
import datetime as dt
import math
import sys
import erfa

def tai(day):
    y,m,d,_=erfa.jd2cal(2400000.5,float(day))
    return float(erfa.dat(y,m,d,0))

def compare(expected, actual, tol=1e-10):
    assert (expected is None)==(actual=="-"),(expected,actual)
    if expected is not None:
        assert math.isfinite(float(actual)) and abs(float(actual)-expected)<=tol,(expected,actual)

with open(sys.argv[1]) as f:
    version=f.readline().strip()
    rows={int(r[0]):r for r in csv.reader(f)}
with open(sys.argv[2]) as f:
    output=list(csv.reader(f))
assert len(output)==55 and len({(r[0],r[1]) for r in output})==55
valid=0
for row in output:
    day,ms=map(int,row[:2])
    if ms and day+1 not in rows:
        assert row[2:]==["Gap"],row
        continue
    l=rows[day]
    r=rows[day+1] if ms else l
    assert len(row)==24 and list(map(int,row[2:4]))==[day,day+bool(ms)],row
    f=ms/1000/(86400+tai(day+1)-tai(day)) if ms else 0
    values=[]
    for i,flag in enumerate([1,1,2,3,3,2]):
        j=4+2*i
        a,b=l[j],r[j]
        if not a or not b:
            assert row[4+3*i:7+3*i]==["-","-","-"],row
            values.append(None)
            continue
        a,b=float(a),float(b)
        if i==2 and ms:
            b-=tai(day+1)-tai(day)
        value=a+(b-a)*f
        error=max(float(l[j+1]),float(r[j+1])) if l[j+1] and r[j+1] else None
        quality="Predicted" if "P" in (l[flag],r[flag]) else "Observed"
        compare(value,row[4+3*i])
        compare(error,row[5+3*i])
        assert quality==row[6+3*i]
        values.append(value)
    civil=dt.datetime.fromtimestamp(((day-40587)*86400000+ms)/1000,dt.timezone.utc)
    a,b=erfa.dtf2d("UTC",civil.year,civil.month,civil.day,civil.hour,civil.minute,civil.second+civil.microsecond/1e6)
    u,v=erfa.utcut1(a,b,values[2])
    expected=(u-2451545.0)*86400+v*86400
    compare(expected,row[22],8e-6)
    compare(None if ms else float(l[9]),row[23])
    valid+=1
print(f"JPL EOP: {valid} valid samples, {len(output)-valid} gap refusals PASS")
