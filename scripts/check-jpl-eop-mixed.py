"""Independent ERFA SI-axis and Vandermonde oracle for explicit mixed EOP."""
import argparse
from bisect import bisect_right
from collections import Counter
import csv
import datetime as dt
from functools import lru_cache
import json
import math
from pathlib import Path

import erfa
import numpy as np

EPOCH = dt.date(1858, 11, 17)
UTC_END = (dt.date(2027, 1, 1)-EPOCH).days
UTC_START = (dt.date(1972, 1, 1)-EPOCH).days
FIELDS = ("xp", "yp", "dut1", "dx", "dy", "lod")
FLAGS = (1, 1, 2, 3, 3, 2)
POLICIES = ("ObservedOnly", "AllowPrediction")
SELECTED = (57751,57752,57753,57754,57755,57756,61388,61389,61390,61391,
            61392,61393,61394,61405,61406,61407)
TIMES = (0,1,21600000,43200000,86399999)
PARAM_TOL = 1e-10
UT_TOL = 8e-6


@lru_cache(maxsize=None)
def tai(day):
    date = EPOCH+dt.timedelta(days=day)
    return float(erfa.dat(date.year,date.month,date.day,0.))


def compare(expected, actual, tol):
    assert (expected is None) == (actual == "-"), (expected,actual)
    if expected is not None:
        value = float(actual)
        assert math.isfinite(value) and abs(value-expected)<=tol, (expected,value,tol)
        return abs(value-expected)
    return 0.


def oracle(source, days, day, ms):
    position=bisect_right(days,day)
    if position==0:
        return "Coverage"
    left=days[position-1]
    if left==day and ms==0:
        if not UTC_START<=day<UTC_END:
            return "UnknownUtcOffset"
        nodes=[day]
        weights=np.array([1.])
        central=nodes
        central_weights=weights
        method="Linear"
        right=left
    else:
        if position==len(days):
            return "Coverage"
        right=days[position]
        if right!=left+1:
            return "Gap"
        if position<2 or position+1>=len(days):
            return "Coverage"
        nodes=days[position-2:position+2]
        if nodes!=[day-1,day,day+1,day+2] or left!=day:
            return "Gap"
        if any(not UTC_START<=d<UTC_END for d in nodes):
            return "UnknownUtcOffset"
        # Solve moment equations instead of evaluating Rust's products.
        # Coordinates in SI days relative to the target.
        xs=np.array([(d-day)*86400+tai(d)-tai(day)-ms/1000 for d in nodes])/86400
        assert xs[0]<xs[1]<0<xs[2]<xs[3]
        weights=np.linalg.solve(np.vstack([xs**power for power in range(4)]),
                                np.array([1.,0.,0.,0.]))
        central=nodes[1:3]
        f=(ms/1000)/(86400+tai(day+1)-tai(day))
        central_weights=np.array([1-f,f])
        method="MixedLagrange4"
    params=[]
    for i,flag in enumerate(FLAGS):
        j=4+2*i
        support,ws=(central,central_weights) if i in (3,4) else (nodes,weights)
        records=[source[d] for d in support]
        if any(not row[j] for row in records):
            params.append((None,None,"-"))
            continue
        v=np.array([float(row[j]) for row in records])
        if i==2 and len(support)>1:
            v-=np.array([tai(d) for d in support])
            value=float(ws@v)+tai(day)
        else:
            value=float(ws@v)
        limit=10 if i in (0,1,2) else 1000
        if not math.isfinite(value) or abs(value)>limit:
            return "Time"
        error=max(float(row[j+1]) for row in records) if all(row[j+1] for row in records) else None
        quality="Predicted" if any(row[flag]=="P" for row in records) else "Observed"
        params.append((value,error,quality))
    dut1=params[2][0]
    civil=dt.datetime.fromtimestamp(((day-40587)*86400000+ms)/1000,dt.timezone.utc)
    utc=erfa.dtf2d("UTC",civil.year,civil.month,civil.day,civil.hour,civil.minute,
                    civil.second+civil.microsecond/1e6)
    u,v=erfa.utcut1(*utc,dut1)
    ut1=(u-2451545.)*86400+v*86400
    return method,left,right,params,ut1,params[2][1] if ms==0 else None


def verify(normalized, results, full):
    with normalized.open() as stream:
        assert stream.readline().startswith("astra-eop-v1,")
        source={int(row[0]):row for row in csv.reader(stream)}
    days=sorted(source)
    expected={(d,ms,p) for d in (days if full else SELECTED)
              for ms in ((0,43200000) if full else TIMES) for p in POLICIES}
    seen=set()
    counts=Counter()
    maximum=0.
    max_ut1=0.
    cache={}
    with results.open() as stream:
        for record in csv.reader(stream):
            day,ms=int(record[0]),int(record[1])
            policy=record[2]
            key=day,ms,policy
            assert key in expected and key not in seen,key
            seen.add(key)
            epoch=day,ms
            if epoch not in cache:
                cache[epoch]=oracle(source,days,day,ms)
            ref=cache[epoch]
            if isinstance(ref,str):
                assert record[3:]==[ref],(key,ref,record)
                counts[(policy,ref)]+=1
                continue
            method,left,right,params,ut1,error=ref
            if policy=="ObservedOnly" and any(p[2]=="Predicted" for p in params):
                assert record[3:]==["PredictionForbidden"],(key,record)
                counts[(policy,"PredictionForbidden")]+=1
                continue
            assert len(record)==26 and record[3]==method,key
            assert list(map(int,record[4:6]))==[left,right],key
            for i,(value,uncertainty,quality) in enumerate(params):
                actual=record[6+3*i:9+3*i]
                maximum=max(maximum,compare(value,actual[0],PARAM_TOL))
                compare(uncertainty,actual[1],PARAM_TOL)
                assert actual[2]==quality,(key,FIELDS[i],actual,quality)
            max_ut1=max(max_ut1,compare(ut1,record[24],UT_TOL))
            compare(error,record[25],PARAM_TOL)
            counts[(policy,method)]+=1
    assert seen==expected
    assert counts[("AllowPrediction","MixedLagrange4")]>0
    assert counts[("ObservedOnly","PredictionForbidden")]>0
    assert counts[("AllowPrediction","Gap")]>0 if not full else True
    assert counts[("AllowPrediction","Coverage")]>0
    assert counts[("AllowPrediction","UnknownUtcOffset")]>0
    report={"schema":"astra-eop-mixed-oracle-v1","cases":len(seen),
            "counts":{p:{status:n for (policy,status),n in counts.items() if policy==p}
                      for p in POLICIES},
            "max_parameter_delta_native_units":maximum,
            "max_ut1_delta_seconds":max_ut1,"physical_interpolation_uncertainty":None}
    results.with_suffix(".report.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(f"EOP mixed {'full' if full else 'selected'}: {len(seen)} outcomes PASS; "
          f"max parameter {maximum:.12g} native units, UT1 {max_ut1:.12g} s")
    print(json.dumps(report["counts"],sort_keys=True))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("scientific assertions must be enabled")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("normalized",type=Path)
    parser.add_argument("results",type=Path)
    parser.add_argument("--full",action="store_true")
    args=parser.parse_args()
    verify(args.normalized,args.results,args.full)
