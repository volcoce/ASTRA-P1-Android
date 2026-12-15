"""Acquire public Horizons data serially and compare in a matched IAU frame.

Live API acquisition is research-only. Raw responses and requests are retained
even when a request fails. No external API dependency is added to app runtime.
"""
import csv
import hashlib
import json
import math
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
import erfa
import numpy as np

source, output = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
output.mkdir(parents=True, exist_ok=True)
samples = {0, 32, 64, 96, 128, 160, 192, 224, 256}
rows = {}
with source.open(newline='', encoding='utf-8') as f:
    for scale, sample, tt, et, target, lon, lat, delay in csv.reader(f):
        if scale == 'TT' and int(sample) in samples:
            rows.setdefault(int(target), []).append((Decimal(tt), float(lon), float(lat)))
if set(rows) != {10,301,199,299,4,5,6,7,8,9} or any(len(r)!=9 for r in rows.values()):
    raise ValueError('incomplete Rust sample grid')
def circular(x,y):
    return abs((x-y+180)%360-180)*3600
results = []
for target, values in rows.items():
    values.sort()
    epochs = [Decimal('2451545')+tt/Decimal(86400) for tt,_,_ in values]
    params = dict(format='text', COMMAND=f"'{target}'", CENTER="'500@399'",
                  EPHEM_TYPE='OBSERVER', TLIST_TYPE='JD', TIME_TYPE='TT',
                  TLIST="'"+' '.join(f'{jd:.10f}' for jd in epochs)+"'",
                  QUANTITIES="'31,45'", CAL_FORMAT='JD', CSV_FORMAT='YES',
                  ANG_FORMAT='DEG', EXTRA_PREC='YES', APPARENT='AIRLESS',
                  REF_SYSTEM='ICRF', OBJ_DATA='NO', MAKE_EPHEM='YES')
    url = 'https://ssd.jpl.nasa.gov/api/horizons.api?'+urllib.parse.urlencode(params)
    metadata = {'retrieved_utc':datetime.now(timezone.utc).isoformat(),'url':url,'params':params}
    path = output/f'{target}.json'
    path.write_text(json.dumps(metadata,indent=2)+'\n')
    with urllib.request.urlopen(url,timeout=45) as response:
        raw = response.read(2_000_001)
    if len(raw)>2_000_000:
        raise ValueError('unexpected Horizons response size')
    (output/f'{target}.txt').write_bytes(raw)
    metadata['sha256'] = hashlib.sha256(raw).hexdigest()
    path.write_text(json.dumps(metadata,indent=2)+'\n')
    text = raw.decode('utf-8')
    if not re.search(r'Target body name:.*\('+str(target)+r'\)',text) or not re.search(r'Center body name:.*\(399\)',text):
        raise ValueError(f'wrong target or center: {target}')
    if 'ObsEcLon' not in text or 'ObsEcLat' not in text or 'ICRF' not in text or '$$SOE' not in text or '$$EOE' not in text:
        raise ValueError(f'missing Horizons columns: {target}')
    table = text.split('$$SOE',1)[1].split('$$EOE',1)[0].strip()
    parsed = list(csv.reader(table.splitlines()))
    if len(parsed)!=len(values):
        raise ValueError(f'wrong row count: {target}')
    for record, (tt,lon,lat), jd in zip(parsed,values,epochs,strict=True):
        fields = [x.strip() for x in record if x.strip()]
        # With JD and quantities 31,45: JD, optional status flags, four angles.
        ec_lon,ec_lat,ra,dec = map(float,fields[-4:])
        if abs(Decimal(fields[0])-jd)*86400>Decimal('0.01'):
            raise ValueError(f'epoch mismatch: {target} {fields[0]} {jd}')
        if not all(map(math.isfinite,(ec_lon,ec_lat,ra,dec))) or not (0<=ra<=360 and -90<=dec<=90):
            raise ValueError(f'invalid angles: {target}')
        day=float(tt)/86400
        ar,dr=math.radians(ra),math.radians(dec)
        vec=np.array([math.cos(dr)*math.cos(ar),math.cos(dr)*math.sin(ar),math.sin(dr)])
        x,y,z=erfa.pnm06a(2451545.,day)@vec
        eps=erfa.obl06(2451545.,day)+erfa.nut06a(2451545.,day)[1]
        yy,zz=math.cos(eps)*y+math.sin(eps)*z,-math.sin(eps)*y+math.cos(eps)*z
        matched_lon=math.degrees(math.atan2(yy,x))%360
        matched_lat=math.degrees(math.atan2(zz,math.hypot(x,yy)))
        results.append((target,str(tt),circular(lon,ec_lon),abs(lat-ec_lat)*3600,
                        circular(lon,matched_lon),abs(lat-matched_lat)*3600))
    time.sleep(1)
with (output/'residuals.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.writer(f)
    w.writerow(['target','tt_seconds','raw31_lon_arcsec','raw31_lat_arcsec','matched45_lon_arcsec','matched45_lat_arcsec'])
    w.writerows(results)
for target in sorted(rows):
    group=[r for r in results if r[0]==target]
    print(f'Horizons {target}: {len(group)} positions; raw31 max lon/lat {max(r[2] for r in group):.9g}/{max(r[3] for r in group):.9g}; matched45 max {max(r[4] for r in group):.9g}/{max(r[5] for r in group):.9g} arcsec')
if len(results)!=90:
    raise ValueError('incomplete Horizons evidence')
# Predeclared research screen; no physical accuracy claim or relaxed fallback.
if any(max(r[4:])>0.1 for r in results):
    raise ValueError('matched-frame Horizons residual exceeds 0.1 arcsec screening target; investigate model/convention differences')
print('Horizons matched-frame screen: 90 positions PASS')
