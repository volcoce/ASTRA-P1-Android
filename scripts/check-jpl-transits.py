"""Generate and validate synthetic transit cases against CSPICE/ERFA.

The oracle uses a 15-minute grid and golden-section extremum refinement,
rather than the Rust hourly grid and ternary refinement. Neither grid is a
mathematical proof of absence of arbitrarily narrow reversals.
"""
import csv
import functools
import math
import pathlib
import sys
from datetime import datetime, timezone

import spiceypy as spice
from jpl_reference import apparent

HEADER = ['name', 'target', 'natal', 'aspect', 'orb', 'start', 'end']
TIME_LIMIT = 0.02
TANGENT_ANGLE = 1e-8

def tt(day):
    return datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()-946728000+69.184

def signed(x):
    return (x+180)%360-180

@functools.lru_cache(maxsize=100000)
def longitude(target, time):
    return apparent(time, target)[0]

def golden(f, a, b, minimum=True):
    sign = 1 if minimum else -1
    ratio = (math.sqrt(5)-1)/2
    c, d = b-ratio*(b-a), a+ratio*(b-a)
    fc, fd = sign*f(c), sign*f(d)
    for _ in range(120):
        if b-a < 0.00001:
            break
        if fc < fd:
            b, d, fd = d, c, fc
            c = b-ratio*(b-a)
            fc = sign*f(c)
        else:
            a, c, fc = c, d, fd
            d = a+ratio*(b-a)
            fd = sign*f(d)
    return (a+b)/2

def cases():
    start, end = tt('2026-02-24'), tt('2026-02-28')
    station = golden(lambda t: longitude(199,t),start,end,False)
    peak = longitude(199,station)
    if not start+3600 < station < end-3600 or not 345 < peak < 359:
        raise ValueError(f'expected Mercury maximum, got {station}, {peak}')
    print(f'independent Mercury extremum: TT {station:.6f}, longitude {peak:.12f}')
    return [
        ('mercury-triple',199,345.,0.,1.,tt('2026-02-01'),tt('2026-04-20')),
        ('mercury-continuous',199,345.,0.,10.,tt('2026-02-01'),tt('2026-04-20')),
        ('moon-wrap',301,0.,0.,1.,tt('2026-03-18'),tt('2026-03-22')),
        ('moon-opposition',301,180.,180.,1.,tt('2026-03-18'),tt('2026-03-22')),
        ('moon-square',301,90.,90.,1.,tt('2026-03-18'),tt('2026-03-22')),
        ('solar-clipped',10,0.,0.,1.,tt('2026-03-20'),tt('2026-03-21')),
        ('mercury-tangent-exact',199,peak,0.,0.1,start,end),
        ('mercury-tangent-orb',199,peak+1.,0.,1.,start,end),
        ('mercury-near-miss',199,peak+1.000002,0.,1.,start,end),
        ('mercury-narrow',199,peak+0.999998,0.,1.,start,end),
    ], station

def measure(case, time):
    _, target, natal, aspect, _, _, _ = case
    delta = signed(longitude(target,time)-natal)
    if aspect == 0:
        return delta
    if aspect == 180:
        return signed(delta-180)
    return abs(delta)-aspect

def root(f,a,b,level):
    left=f(a)-level
    right=f(b)-level
    if left == 0:
        return a
    if right == 0:
        return b
    if left*right>=0:
        raise ValueError('oracle not bracketed')
    for _ in range(90):
        m=(a+b)/2
        value=f(m)-level
        if b-a<=0.0001 or value==0:
            return m
        if (value<0)==(left<0):
            a=m
        else:
            b=m
    raise ValueError('oracle did not converge')

def oracle(case):
    name,_,_,_,orb,start,end=case
    f=lambda t:measure(case,t)
    count=math.ceil((end-start)/900)
    grid=[start+(end-start)*i/count for i in range(count+1)]
    points=[(t,f(t)) for t in grid]
    turns=[]
    for (a,va),(b,vb),(c,vc) in zip(points,points[1:],points[2:]):
        if max(abs(va-vb),abs(vb-vc))>90:
            continue
        if vb<=min(va,vc) and vb<max(va,vc):
            turns.append(golden(f,a,c))
        elif vb>=max(va,vc) and vb>min(va,vc):
            turns.append(golden(f,a,c,False))
    points=sorted(set(points+[(t,f(t)) for t in turns]))
    roots=[]
    for level,label in [(-orb,'LowerOrb'),(0.,'Exact'),(orb,'UpperOrb')]:
        for (a,va),(b,vb) in zip(points,points[1:]):
            if abs(va-vb)>90:
                continue
            if (va-level)*(vb-level)<0:
                roots.append((root(f,a,b,level),label))
        for (a,va),(b,vb),(c,vc) in zip(points,points[1:],points[2:]):
            if vb==level and (va-level)*(vc-level)<0:
                roots.append((b,label))
    roots.sort()
    breaks=sorted(set([start,end,*turns,*(t for t,label in roots if label!='Exact')]))
    windows=[]
    for a,b in zip(breaks,breaks[1:]):
        if abs(f((a+b)/2))<=orb:
            if windows and windows[-1][1]==a:
                windows[-1]=(windows[-1][0],b)
            else:
                windows.append((a,b))
    return roots,windows

def load_results(path, expected):
    result={name:{'window':[],'contact':[]} for name in expected}
    summaries=set()
    with open(path,newline='',encoding='utf-8') as file:
        for name,kind,*row in csv.reader(file):
            if name not in result:
                raise ValueError(f'unexpected case {name}')
            if kind=='summary':
                if name in summaries or len(row)!=3 or float(row[2])!=3600:
                    raise ValueError(f'invalid summary {name}')
                summaries.add(name)
                result[name]['counts']=tuple(map(int,row[:2]))
            elif kind in ('window','contact'):
                result[name][kind].append(row)
            else:
                raise ValueError(f'unknown output {kind}')
    if summaries!=set(expected):
        raise ValueError('missing case summaries')
    for name,data in result.items():
        if data['counts']!=(len(data['window']),len(data['contact'])):
            raise ValueError(f'count mismatch {name}')
    return result

def validate(case,data,station):
    name,_,_,_,orb,start,end=case
    f=lambda t:measure(case,t)
    roots,windows=oracle(case)
    actual=[]
    candidates=[]
    for t,level,kind,residual,motion in data['contact']:
        t,residual=float(t),float(residual)
        if not (math.isfinite(t) and start<=t<=end and abs(residual)<=TANGENT_ANGLE*1.01):
            raise ValueError(f'{name}: invalid contact {t} {residual}')
        if level not in ('Exact','LowerOrb','UpperOrb') or kind not in ('Crossing','Endpoint','TangentCandidate'):
            raise ValueError(f'{name}: invalid contact type')
        value={'Exact':0.,'LowerOrb':-orb,'UpperOrb':orb}[level]
        if abs(f(t)-value)>2e-8:
            raise ValueError(f'{name}: independent contact residual')
        if kind=='Crossing':
            actual.append((t,level,motion))
        elif kind=='TangentCandidate':
            candidates.append((t,level,motion))
    got=[]
    for a,b,clip_a,clip_b,uncertain in data['window']:
        a,b=float(a),float(b)
        if not (start<=a<b<=end and clip_a in ('true','false') and clip_b in ('true','false') and uncertain in ('true','false')):
            raise ValueError(f'{name}: invalid window')
        if (clip_a=='true')!=(a==start) or (clip_b=='true')!=(b==end):
            raise ValueError(f'{name}: incorrect clipping')
        if got and a<=got[-1][1]:
            raise ValueError(f'{name}: overlapping windows')
        if abs(f((a+b)/2))>orb+2e-8:
            raise ValueError(f'{name}: outside orb')
        got.append((a,b,uncertain))
    if name.startswith('mercury-tangent'):
        level='Exact' if name.endswith('exact') else 'LowerOrb'
        # In a numerical tangent band the exact number of tiny crossings is
        # ill-conditioned; insist on a stationary candidate, never a certain
        # positive-duration orb window for a merely tangent boundary.
        if not any(l==level and abs(t-station)<30 and motion=='Some(Stationary)' for t,l,motion in candidates):
            raise ValueError(f'{name}: missing stationary tangent candidate {candidates}')
        if name.endswith('orb'):
            if any(flag!='true' or b-a>120 for a,b,flag in got):
                raise ValueError(f'{name}: falsely certain tangent window {got}')
            windows=[]
            got=[]
        roots=[(t,l) for t,l in roots if not (l==level and abs(t-station)<120)]
        actual=[(t,l,m) for t,l,m in actual if not (l==level and abs(t-station)<120)]
    else:
        if candidates or any(flag=='true' for _,_,flag in got):
            raise ValueError(f'{name}: unexpected tangent uncertainty')
    if len(actual)!=len(roots) or len(got)!=len(windows):
        raise ValueError(f'{name}: cardinality Rust {len(actual)}/{len(got)} reference {len(roots)}/{len(windows)}')
    if name in ('mercury-triple','mercury-continuous'):
        exact=[(t,m) for t,l,m in actual if l=='Exact']
        motion=[m for _,m in exact]
        expected_windows=3 if name=='mercury-triple' else 1
        if motion!=['Some(Direct)','Some(Retrograde)','Some(Direct)'] or len(got)!=expected_windows:
            raise ValueError(f'{name}: expected {expected_windows} windows and three direct/retrograde/direct contacts, got {motion}')
        if name=='mercury-continuous':
            a,b,_=got[0]
            if not all(a<t<b for t,_ in exact):
                raise ValueError(f'{name}: all three contacts must belong to one continuous window')
    if name=='mercury-near-miss' and (got or actual):
        raise ValueError(f'{name}: false positive')
    if name=='mercury-narrow' and (len(got)!=1 or got[0][1]-got[0][0]>=3600):
        raise ValueError(f'{name}: expected sub-hour window')
    if name=='solar-clipped' and (len(got)!=1 or got[0][0]!=start or got[0][1]!=end):
        raise ValueError(f'{name}: expected interval clipped at both ends')
    if name.startswith('moon-') and (len(got)!=1 or sum(l=='Exact' for _,l,_ in actual)!=1):
        raise ValueError(f'{name}: expected one crossing and window')
    limit=2.0 if name=='mercury-narrow' else TIME_LIMIT
    errors=[]
    for (t,label,motion),(expected,expected_label) in zip(actual,roots,strict=True):
        if label!=expected_label or abs(t-expected)>limit:
            raise ValueError(f'{name}: root error {t-expected} {label}/{expected_label}')
        errors.append(abs(t-expected))
    for (a,b,_),(x,y) in zip(got,windows,strict=True):
        if max(abs(a-x),abs(b-y))>limit:
            raise ValueError(f'{name}: window error {a-x}, {b-y}')
        errors.extend([abs(a-x),abs(b-y)])
    print(f'{name}: {len(got)} windows, {len(actual)} resolved crossings, {len(candidates)} tangent candidates; max delta {max(errors,default=0):.9f} s')

def main():
    mode,kernel,case_file,*rest=sys.argv[1:]
    spice.furnsh(kernel)
    expected,station=cases()
    path=pathlib.Path(case_file)
    if mode=='generate':
        with path.open('w',newline='',encoding='utf-8') as file:
            writer=csv.writer(file)
            writer.writerow(HEADER)
            writer.writerows(expected)
    elif mode=='validate':
        with path.open(newline='',encoding='utf-8') as file:
            rows=list(csv.reader(file))
        if rows[0]!=HEADER or len(rows)!=len(expected)+1:
            raise ValueError('invalid case file')
        for row,case in zip(rows[1:],expected,strict=True):
            if row[0]!=case[0] or int(row[1])!=case[1] or any(float(a)!=b for a,b in zip(row[2:],case[2:],strict=True)):
                raise ValueError('case file differs from independent oracle')
        data=load_results(rest[0],[c[0] for c in expected])
        for case in expected:
            validate(case,data[case[0]],station)
        print(f'JPL transit search: {len(expected)} independent cases PASS')
    else:
        raise ValueError(mode)
    spice.kclear()

if __name__=='__main__':
    main()
