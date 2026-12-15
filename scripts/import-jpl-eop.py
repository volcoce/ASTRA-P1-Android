#!/usr/bin/env python3
"""Normalize a locally obtained USNO finals2000A file; no network access."""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path

FIELDS = ((18,27),(27,36),(37,46),(46,55),(58,68),(68,78),
          (97,106),(106,115),(116,125),(125,134),(79,86),(86,93))

def normalize(raw, version):
    if not version or len(version)>160 or any(not(c.isascii() and (c.isalnum() or c in "-_.")) for c in version):
        raise ValueError("invalid version")
    rows=[]
    previous=None
    for line in raw.decode("ascii").splitlines():
        if not line.strip():
            continue
        if len(line)<15 or line[6]!=" " or (len(line)>15 and line[15]!=" "):
            raise ValueError("invalid date header")
        mjd=float(line[7:15])
        if not mjd.is_integer():
            raise ValueError("non-midnight row")
        day=int(mjd)
        # finals2000A specifies the two-digit year century using MJD 51544.
        year=int(line[0:2])+(1900 if day<=51543 else 2000)
        civil=dt.date(year,int(line[2:4]),int(line[4:6]))
        if (civil-dt.date(1858,11,17)).days!=day:
            raise ValueError("calendar date and MJD disagree")
        if previous is not None and day<=previous:
            raise ValueError("duplicate or unordered MJD")
        previous=day
        # Date-only placeholders are legitimate missing days. Never drop
        # malformed lines or a row with remaining optional/Bulletin B data.
        if not line[15:].strip():
            continue
        if not line[16:78].strip():
            raise ValueError("missing primary EOP with other data")
        flags=[line[16:17],line[57:58],line[95:96].strip()]
        if any(f not in ("I","P") for f in flags[:2]) or flags[2] not in ("I","P",""):
            raise ValueError("invalid quality flag")
        values=[line[a:b].strip() for a,b in FIELDS]
        for i,v in enumerate(values):
            if v and not math.isfinite(float(v)):
                raise ValueError("nonfinite EOP")
            if i%2 and v and (not values[i-1] or float(v)<0):
                raise ValueError("invalid uncertainty")
            limit=10 if i<6 else 1000
            if v and abs(float(v))>limit:
                raise ValueError("EOP outside provider range")
        if not all(values[i] for i in (0,2,4)):
            raise ValueError("missing primary EOP")
        if not flags[2] and any(values[i] for i in (6,7,8,9)):
            raise ValueError("missing nutation quality")
        rows.append(",".join([str(day),*flags,*values]))
    if not rows or len(rows)>100000:
        raise ValueError("invalid row count")
    return ("astra-eop-v1,"+version+"\n"+"\n".join(rows)+"\n").encode("ascii")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("input",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--version",required=True)
    parser.add_argument("--source",required=True)
    args=parser.parse_args()
    if args.input.stat().st_size>8_000_000:
        raise ValueError("source too large")
    raw=args.input.read_bytes()
    data=normalize(raw,args.version)
    args.output.write_bytes(data)
    metadata={"schema":"astra-eop-v1","version":args.version,"source":args.source,
              "raw_sha256":hashlib.sha256(raw).hexdigest(),
              "normalized_sha256":hashlib.sha256(data).hexdigest(),
              "rows":len(data.splitlines())-1}
    args.output.with_suffix(".provenance.json").write_text(json.dumps(metadata,indent=2)+"\n")

if __name__=="__main__":
    main()
