#!/usr/bin/env python3
"""Independent diagnostic: historical B6 disclosure compositor, never an acceptance gate."""
import argparse
import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
B6 = ROOT / 'tests/css-b6.py'
REFS = {
    'baseline': '1f3790dc760322d7bf8b90e8b7822e5bf91a00bd',
    'b5': '8191a4ba01ca6c9ff8897d4d273adfa626d43f62',
}
CASES = ('event-disclosure-padded-mobile-320.png',
         'event-disclosure-padded-desktop-1280.png')
STATE = """() => {
  const panel = document.querySelector('#detailPanel');
  if (!panel) throw new Error('Missing historical detail panel');
  const elements = [];
  for (let e = panel; e; e = e.parentElement) {
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    const keys = ['transform','transformOrigin','willChange','opacity','filter',
      'backdropFilter','contain','isolation','position','overflow','clipPath',
      'borderTopRightRadius','borderBottomRightRadius','borderRightWidth',
      'borderRightColor','backgroundColor','boxShadow','animationName',
      'animationFillMode','animationPlayState','transitionProperty'];
    elements.push({id:e.id, tag:e.tagName, className:e.className,
      rect:[r.x,r.y,r.width,r.height], style:Object.fromEntries(keys.map(k=>[k,s[k]])),
      animations:e.getAnimations().map(a=>({
        name:a.animationName||a.transitionProperty||null, playState:a.playState,
        currentTime:a.currentTime, pending:a.pending,
        timing:a.effect?.getComputedTiming(), keyframes:a.effect?.getKeyframes()
      }))});
  }
  return {elements, viewport:[innerWidth,innerHeight,devicePixelRatio],
    scroll:[scrollX,scrollY], document:[document.documentElement.scrollWidth,
    document.documentElement.scrollHeight], fonts:document.fonts.status};
}"""

def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

def diff(left, right):
    with Image.open(left) as a, Image.open(right) as b:
        a, b = a.convert('RGBA'), b.convert('RGBA')
        if a.size != b.size:
            return {'dimensions':[a.size,b.size]}
        channels = ImageChops.difference(a,b).split()
        mask = channels[0]
        for c in channels[1:]:
            mask = ImageChops.lighter(mask,c)
        return {'pixels':sum(mask.histogram()[1:]), 'bounds':mask.getbbox(),
                'max_channel_delta':max(c.getextrema()[1] for c in channels)}

# Change only browser scheduling/raster policy, one flag per experimental
# arm. Keep CSS, animation, viewport, scroll, references and comparator intact.
MODES = {
    'raw': (),
    'complete_compositor': ('--run-all-compositor-stages-before-draw',),
    'full_raster': ('--disable-partial-raster',),
    'main_thread_animation': ('--disable-threaded-animation',),
}

def worker(out, prior, mode):
    from playwright.sync_api import BrowserType, Page
    b6 = runpy.run_path(str(B6), run_name='historical_b6_probe')
    original = Page.screenshot
    original_launch = BrowserType.launch
    out.mkdir(parents=True, exist_ok=True)
    records = []
    flags = MODES[mode]
    launch_args = []

    def launch(browser_type, *args, **kwargs):
        existing = list(kwargs.get('args') or [])
        for flag in flags:
            key = flag.split('=', 1)[0]
            if any(x.split('=', 1)[0] == key and x != flag for x in existing):
                raise RuntimeError('Conflicting experimental switch: '+flag)
            if flag not in existing:
                existing.append(flag)
        kwargs['args'] = existing
        launch_args.append(existing.copy())
        return original_launch(browser_type,*args,**kwargs)

    def screenshot(page, *args, **kwargs):
        path = kwargs.get('path')
        case = Path(path).name if path else ''
        if case not in CASES:
            return original(page,*args,**kwargs)
        if any(r['case'] == case for r in records):
            raise RuntimeError('Duplicate disclosure capture: '+case)
        # One unmodified screenshot per historical case. No warm-up
        # screenshots, CSS overrides, CDP attachment, retry or best-of.
        result = original(page,*args,**kwargs)
        target = out / Path(case).stem
        target.mkdir()
        natural = target / 'natural.png'
        shutil.copy2(path,natural)
        state = page.evaluate(STATE)
        old = {k:prior/k/'screenshots'/case for k in ('baseline','baseline-repeat','b5','b5-repeat')}
        if not all(p.is_file() for p in old.values()):
            raise RuntimeError('Missing prior evidence for '+case)
        record = {
            'case':case,'mode':mode,'browser':page.context.browser.version,
            'flags':list(flags),'launch_args':launch_args.copy(),
            'state_after':state,
            'comparisons':{k:diff(natural,v) for k,v in old.items()},
            'sha256':hashlib.sha256(natural.read_bytes()).hexdigest(),
        }
        records.append(record)
        write(out/'probe.json',records)
        print('B6 raster probe:',json.dumps({
            'case':case,'mode':mode,'flags':list(flags),'browser':record['browser'],
            'comparisons':record['comparisons'],'sha256':record['sha256']
        }),flush=True)
        return result

    Page.screenshot = screenshot
    BrowserType.launch = launch
    try:
        # B6 wraps this launcher and screenshot with the exact existing
        # raster and scroll protocol in every arm.
        b6['capture_worker'](out/'capture-diagnostics.json')
        if {r['case'] for r in records} != set(CASES):
            raise RuntimeError('Probe did not reach both historical disclosures')
        if any(r['browser'] != '141.0.7390.37' for r in records):
            raise RuntimeError('Unexpected Chromium version')
        if not launch_args or any(not set(flags).issubset(a) for a in launch_args):
            raise RuntimeError('Experimental switches not supplied to every launch')
    finally:
        Page.screenshot = original
        BrowserType.launch = original_launch
        write(out/'probe.json',records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label',choices=REFS)
    parser.add_argument('--prior',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--worker',action='store_true')
    parser.add_argument('--mode',choices=tuple(MODES),default='raw')
    args=parser.parse_args()
    prior,out=args.prior.resolve(),args.output.resolve()
    if args.worker:
        worker(out,prior,args.mode)
        return
    if not args.label:
        parser.error('--label is required')
    env={**os.environ,'TZ':'UTC','LANG':'en_US.UTF-8'}
    with tempfile.TemporaryDirectory(prefix='astra-b6-probe-') as tmp:
        work=Path(tmp)/'historical'
        subprocess.run(['git','worktree','add','--detach',str(work),REFS[args.label]],cwd=ROOT,check=True)
        try:
            for cmd in (['npm','ci'],['npm','run','bundle']):
                subprocess.run(cmd,cwd=work,env=env,check=True)
            env['ASTRA_SCREENSHOT_DIR']=str(work/'tests/artifacts/screenshots')
            # Each mode/repeat starts a fresh browser suite. No choice of a
            # favourable screenshot and no mixing of intervention modes.
            for mode in MODES:
                for index in range(1,4):
                    subprocess.run([sys.executable,str(Path(__file__).resolve()),'--worker',
                        '--mode',mode,'--prior',str(prior),
                        '--output',str(out/mode/f'repeat-{index}')],
                        cwd=work,env=env,check=True)
        finally:
            subprocess.run(['git','worktree','remove','--force',str(work)],cwd=ROOT,check=True)

if __name__ == '__main__':
    main()
