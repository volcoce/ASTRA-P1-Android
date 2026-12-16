"""Compare actual Rust Bulletin A samples with the frozen C04 pair.

Retrospective cross-product agreement, not independent truth or forecast skill.
"""
import argparse
from collections import Counter, defaultdict
import csv
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import runpy
import statistics

# Reuse the already validated frozen-source reader and statistical definitions.
C04 = runpy.run_path(str(Path(__file__).with_name("check-jpl-c04.py")))
require = C04["require"]
summarize = C04["summarize"]
EPOCH = C04["EPOCH"]
FIELDS = ("xp", "yp", "ut1", "dx", "dy", "lod")
UNITS = ("uas", "uas", "us", "uas", "uas", "us")
C04_INDEX = (0, 1, 2, 3, 4, 7)
RUST_SCALE = (1e6, 1e6, 1e6, 1e3, 1e3, 1e3)
POLICIES = ("ObservedOnly", "AllowPrediction")
METHODS = ("linear", "mixed")
REFUSALS = {"Coverage", "Gap", "UnknownUtcOffset", "PredictionForbidden", "Time"}
EXPECTED = {0: (41684, 61359, 19676), 12: (45700, 61359, 15660)}
NORMALIZED_SHA256 = "e3c96723dbf3a3b535d6ff93eae16b18cce59b519cb95ab6a197adc0543adeed"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parameter(triple, scale):
    value, error, quality = triple
    if value == "-":
        require(triple == ["-"]*3, "partial missing field")
        return None
    v = float(value)*scale
    e = None if error == "-" else float(error)*scale
    require(math.isfinite(v) and (e is None or math.isfinite(e) and e >= 0),
            "invalid emitted field")
    require(quality in ("Observed", "Predicted"), "invalid quality")
    return (v, e, quality)


def read_samples(path, days, mixed):
    expected = {(day, ms, p) for day in days for ms in (0, 43200000)
                for p in (POLICIES if mixed else ("AllowPrediction",))}
    result = {}
    with path.open() as stream:
        for row in csv.reader(stream):
            day, ms = map(int, row[:2])
            policy = row[2] if mixed else "AllowPrediction"
            key = day, ms, policy
            require(key in expected and key not in result, "unexpected or duplicate sample")
            start = 6 if mixed else 4
            if len(row) == (4 if mixed else 3):
                require(row[-1] in REFUSALS, "unexpected refusal")
                result[key] = row[-1]
                continue
            require(len(row) == (26 if mixed else 24), "sample column count")
            if mixed:
                require(row[3] == ("MixedLagrange4" if ms else "Linear"), "actual method")
            require(tuple(map(int, row[start-2:start])) == (day, day+bool(ms)), "sample endpoints")
            values = tuple(parameter(row[start+3*i:start+3*i+3], scale)
                           for i, scale in enumerate(RUST_SCALE))
            require(all(v is not None for v in values[:3]), "missing mandatory EOP")
            result[key] = values
    require(set(result) == expected, "incomplete sample grid")
    return result


def period(day):
    y = (EPOCH+dt.timedelta(days=day)).year
    return ("1973-1983" if y < 1984 else "1984-1993" if y < 1994 else
            "1994-2020" if y < 2021 else "2021-2024" if y < 2025 else "2025-2026")


def paired_summary(rows):
    linear = [(d,a) for d,a,b in rows]
    mixed = [(d,b) for d,a,b in rows]
    wins = sum(abs(b)<abs(a) for _,a,b in rows)
    losses = sum(abs(a)<abs(b) for _,a,b in rows)
    return {"linear":summarize(linear), "mixed":summarize(mixed),
            "mixed_better":wins, "linear_better":losses,
            "tied":len(rows)-wins-losses,
            "rms_method_difference":math.sqrt(statistics.fmean((b-a)**2 for _,a,b in rows))}


def study(full, output):
    normalized = full/"eop-full.csv"
    require(digest(normalized)==NORMALIZED_SHA256, "Bulletin A normalized snapshot hash")
    with normalized.open() as stream:
        require(stream.readline().strip()=="astra-eop-v1,iers-usno-2026-12-10-full-v1",
                "Bulletin A version")
        days = [int(row[0]) for row in csv.reader(stream)]
    require(days==list(range(41684,61757)), "Bulletin A populated dates")
    paths = {m:full/("mixed-results.csv" if m=="mixed" else "results.csv") for m in METHODS}
    linear = read_samples(paths["linear"], days, False)
    mixed = read_samples(paths["mixed"], days, True)
    meta, sources = C04["verify_archive"]()
    reference = {hour:C04["parse"](sources[f"c04-{hour}h.txt"],hour,meta["files"][f"c04-{hour}h.txt"])
                 for hour in (0,12)}
    buckets = defaultdict(list)
    exclusions = Counter()
    coverage = {}
    output.mkdir(parents=True,exist_ok=True)
    with (output/"paired-residuals.csv").open("w",newline="") as stream:
        writer=csv.writer(stream,lineterminator="\n")
        writer.writerow(["date","mjd","hour_utc","field","unit","status",
                         "reference","c04_formal_error","linear_value","mixed_value",
                         "linear_source_error","mixed_source_error","linear_quality","mixed_quality",
                         "linear_residual","mixed_residual"])
        for hour in (0,12):
            common=sorted(set(days)&set(reference[hour]))
            first,last,count=EXPECTED[hour]
            require(common==list(range(first,last+1)) and len(common)==count,"common dates")
            coverage[str(hour)]={"first_mjd":first,"last_mjd":last,"epochs":count}
            for day in common:
                key=day,hour*3600000,"AllowPrediction"
                l,m=linear[key],mixed[key]
                # All common epochs are within confirmed UTC and four-node coverage.
                require(not isinstance(l,str) and not isinstance(m,str),f"unexpected common refusal: {key}")
                observed=mixed[(day,hour*3600000,"ObservedOnly")]
                expected_observed="PredictionForbidden" if any(v and v[2]=="Predicted" for v in m) else m
                require(observed==expected_observed,"policy mismatch")
                if hour==0:
                    require(l==m,"exact midnight differs")
                require(l[3:5]==m[3:5],"central dX/dY changed")
                values,errors=reference[hour][day]
                date=(EPOCH+dt.timedelta(days=day)).isoformat()
                for i,(field,unit,j) in enumerate(zip(FIELDS,UNITS,C04_INDEX)):
                    ref=values[j]*1e6
                    formal=errors[j]*1e6
                    a,b=l[i],m[i]
                    # Do not interpret zero formal errors as physical certainty.
                    # Exclude such reference fields conservatively, with explicit counts.
                    if formal==0:
                        status="reference_zero_formal_error"
                    elif a is None or b is None:
                        status="missing_both" if a is None and b is None else (
                            "missing_linear" if a is None else "missing_mixed")
                    else:
                        status="paired"
                    prefix=[date,day,hour,field,unit,status,ref,formal]
                    if status!="paired":
                        exclusions[(str(hour),field,status)]+=1
                        writer.writerow(prefix+[a[0] if a else "",b[0] if b else "",
                                                a[1] if a else "",b[1] if b else "",
                                                a[2] if a else "",b[2] if b else "","",""])
                        continue
                    ra,rb=a[0]-ref,b[0]-ref
                    require(math.isfinite(ra) and math.isfinite(rb),"nonfinite residual")
                    writer.writerow(prefix+[a[0],b[0],a[1],b[1],a[2],b[2],ra,rb])
                    quality="observed_both" if a[2]==b[2]=="Observed" else "predicted_either"
                    groups=["all",period(day),quality]
                    if hour==12:
                        leap=len({C04["tai_offset"](d) for d in (day-1,day,day+1,day+2)})>1
                        groups.append("leap_stencil" if leap else "nonleap_stencil")
                    for group in groups:
                        buckets[(str(hour),field,group)].append((day,ra,rb))
    summary={}
    for (hour,field,group),rows in sorted(buckets.items()):
        summary.setdefault(hour,{}).setdefault(field,{})[group]=paired_summary(rows)
    paired=0
    for hour in ("0","12"):
        for field in FIELDS:
            series=summary[hour][field]
            count=series["all"]["linear"]["count"]
            paired+=count
            require(count+sum(n for (h,f,_),n in exclusions.items() if h==hour and f==field)
                    ==coverage[hour]["epochs"],"field coverage accounting")
            require(sum(series.get(q,{}).get("linear",{}).get("count",0)
                        for q in ("observed_both","predicted_either"))==count,"quality partition")
            if hour=="0" or field in ("dx","dy"):
                require(series["all"]["tied"]==count,"expected identical method residuals")
            for group in ("all","observed_both","predicted_either","2025-2026","leap_stencil"):
                if group not in series:
                    continue
                s=series[group]
                a,b=s["linear"],s["mixed"]
                print(f"A/C04 {hour}h {field} {group}: n={a['count']} RMS "
                      f"{a['rms']:.9g} -> {b['rms']:.9g}; p99 {a['p99_abs']:.9g} -> "
                      f"{b['p99_abs']:.9g}; max {a['max_abs']:.9g} -> {b['max_abs']:.9g}; "
                      f"mixed wins {s['mixed_better']}/{a['count']}")
    possible=sum(v["epochs"] for v in coverage.values())*len(FIELDS)
    require(paired+sum(exclusions.values())==possible,"global coverage accounting")
    report={"schema":"astra-bulletin-a-c04-overlap-v1","bulletin_a_normalized_sha256":NORMALIZED_SHA256,
            "rust_csv_sha256":{m:digest(p) for m,p in paths.items()},"c04_source":meta,
            "coverage":coverage,"possible_field_pairs":possible,"paired_fields":paired,
            "scalar_residuals":2*paired,
            "excluded_fields":[{"hour":int(h),"field":f,"reason":s,"count":n}
                               for (h,f,s),n in sorted(exclusions.items())],
            "units":dict(zip(FIELDS,UNITS)),"statistics":summary,
            "physical_uncertainty":None,
            "interpretation":"retrospective unweighted cross-product agreement; no tide restoration or frame bias removal"}
    (output/"overlap-report.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(f"A/C04 overlap: 35336 common epochs; {paired}/{possible} paired fields; "
          f"{2*paired} residuals; {sum(exclusions.values())} excluded fields PASS")
    print("A/C04 exclusions "+json.dumps(report["excluded_fields"],sort_keys=True))


if __name__=="__main__":
    require(__debug__,"scientific assertions must be enabled")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("full",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    study(args.full,args.output)
