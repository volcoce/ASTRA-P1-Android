"""Offline comparison against frozen Horizons DE441 positions.

The raw cross-model DE442 screen is reported, not reclassified as a pass.
DE440 (fit to the same data as DE441) is the independent model control.
"""
import csv
import math
import pathlib
import sys
from decimal import Decimal
import erfa
import numpy as np

sample_ids = {0, 32, 64, 96, 128, 160, 192, 224, 256}
target_ids = {10, 301, 199, 299, 4, 5, 6, 7, 8, 9}
limit = 0.1

def read_grid(path):
    grid = {}
    with open(path, newline='', encoding='utf-8') as f:
        for scale, sample, tt, et, target, lon, lat, delay in csv.reader(f):
            key = int(target), int(sample) if scale == 'TT' else -1
            if key[1] in sample_ids:
                if key in grid:
                    raise ValueError(f'duplicate grid sample: {key}')
                grid[key] = (Decimal(tt), float(lon), float(lat))
    if set(grid) != {(t,s) for t in target_ids for s in sample_ids}:
        raise ValueError(f'incomplete grid: {path}')
    return grid

def signed(x, y):
    return ((x-y+180)%360-180)*3600

def matched_frame(ra, dec, tt):
    ar, dr = math.radians(ra), math.radians(dec)
    vec = np.array([math.cos(dr)*math.cos(ar), math.cos(dr)*math.sin(ar), math.sin(dr)])
    day = float(tt)/86400
    x,y,z = erfa.pnm06a(2451545.,day)@vec
    eps = erfa.obl06(2451545.,day)+erfa.nut06a(2451545.,day)[1]
    yy,zz = math.cos(eps)*y+math.sin(eps)*z, -math.sin(eps)*y+math.cos(eps)*z
    return math.degrees(math.atan2(yy,x))%360, math.degrees(math.atan2(zz,math.hypot(x,yy)))

old, new = read_grid(sys.argv[1]), read_grid(sys.argv[2])
reference = {}
with open('tests/fixtures/jpl-horizons-de441.csv', newline='', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        reference.setdefault(int(row['target']), []).append(row)
if set(reference)!=target_ids or any(len(rows)!=9 for rows in reference.values()):
    raise ValueError('incomplete independent fixture')
report = []
for target, rows in reference.items():
    rows.sort(key=lambda row:Decimal(row['jd_tt']))
    for sample,row in zip(sorted(sample_ids),rows,strict=True):
        tt,lon440,lat440 = old[target,sample]
        tt442,lon442,lat442 = new[target,sample]
        jd = Decimal('2451545')+tt/Decimal(86400)
        if tt!=tt442 or abs(jd-Decimal(row['jd_tt']))*86400>Decimal('0.01'):
            raise ValueError('epoch mismatch')
        ec_lon,ec_lat,ra,dec = (float(row[k]) for k in ('ecl_lon_iau76','ecl_lat_iau76','ra_icrf_apparent','dec_icrf_apparent'))
        lon441,lat441 = matched_frame(ra,dec,tt)
        values = (signed(lon442,ec_lon),(lat442-ec_lat)*3600,
                  signed(lon440,lon441),(lat440-lat441)*3600,
                  signed(lon442,lon441),(lat442-lat441)*3600,
                  signed(lon442,lon440),(lat442-lat440)*3600)
        if not all(map(math.isfinite,values)):
            raise ValueError('nonfinite residual')
        report.append((target,sample,*values))
headers = ['target','sample','raw31_442_lon','raw31_442_lat','matched_440_lon','matched_440_lat',
           'matched_442_lon','matched_442_lat','model_shift_lon','model_shift_lat']
output = pathlib.Path(sys.argv[3])
with output.open('w',newline='',encoding='utf-8') as f:
    writer=csv.writer(f)
    writer.writerow(headers)
    writer.writerows(report)
def max_pair(rows,index):
    return tuple(max(abs(row[i]) for row in rows) for i in (index,index+1))
for target in sorted(target_ids):
    group = [row for row in report if row[0]==target]
    print(f'Horizons DE441 target {target}: DE440 max {max_pair(group,4)}, DE442 max {max_pair(group,6)}, model shift max {max_pair(group,8)} arcsec')
control = max_pair(report,4)
cross = max_pair(report,6)
print(f'Horizons DE441 control DE440: {len(report)} positions, max lon/lat {control} arcsec')
print(f'Horizons DE441 cross-model DE442: {len(report)} positions, max lon/lat {cross} arcsec; raw 0.1 arcsec screen {"PASS" if max(cross)<=limit else "FAIL (different model)"}')
if len(report)!=90 or max(control)>limit:
    raise ValueError('DE440/DE441 matched-frame control exceeds original 0.1 arcsec limit')
print('Horizons matched-model-family control PASS; no independent DE442 absolute-accuracy claim')
