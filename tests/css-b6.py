#!/usr/bin/env python3
"""B6: isolated, reproducible CSS regression evidence. Never modifies production."""
import argparse
import csv
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image, ImageChops
from importlib.metadata import version

ROOT = Path(__file__).resolve().parents[1]
REFS = {
    'baseline': '1f3790dc760322d7bf8b90e8b7822e5bf91a00bd',
    'b1': 'c5d2735edb9ab7f2be6b1ee8619ead385447279f',
    'b2': '666a85ea96787cc889050f9dc58aea2e2bde0e69',
    'b5': '8191a4ba01ca6c9ff8897d4d273adfa626d43f62',
}
OUT = ROOT / 'tests/artifacts/b6'
SHOT_DIRS = ('screenshots', 'p1-screenshots', 'ui-catalog')
WORKTREE_LOCK = threading.Lock()
HISTORICAL_SMOKE_BLOB = '2e1486cf8f1d101f07520416b8e66db78772486a'
# Keep historical rendering on one CPU raster path. Rounded-border antialias
# pixels varied by 1–2 RGB levels even with identical capture geometry.
# This changes the capture environment, not the application or comparison.
# Partial raster can reuse tiles painted before the scroll/resize, even on CPU.
# Require complete tile raster and compositor stages before drawing. The
# capture remains a single unmodified PNG; no retry or pixel tolerance.
RASTER_ARGS = (
    '--disable-gpu', '--disable-gpu-rasterization', '--num-raster-threads=1',
    '--disable-partial-raster', '--run-all-compositor-stages-before-draw',
    '--disable-threaded-animation', '--disable-threaded-scrolling',
)

def run(args, cwd=ROOT, env=None):
    print('+', ' '.join(map(str,args)), flush=True)
    subprocess.run(list(map(str,args)), cwd=cwd, env=env, check=True)

def output(args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


# The four historical refs contain exactly the same smoke fixture. Keep their
# tracked sources untouched; adapt only the test's synchronization, never the
# app, capture, assertions or gesture dispatch. Reject an unknown fixture.
def synchronized_smoke_source(path):
    raw = path.read_bytes()
    blob = hashlib.sha1(f'blob {len(raw)}\x00'.encode() + raw).hexdigest()
    if blob != HISTORICAL_SMOKE_BLOB:
        raise RuntimeError(f'Unexpected historical smoke fixture: {blob}')
    source = raw.decode('utf-8')
    old = """            # Month gestures navigate months; daily gestures navigate civil days.
            month_before=page.locator('.astra-calendar-month-head h2').inner_text()
            swipe_surface('.astra-calendar-board',-110,5)
            assert page.locator('.astra-calendar-month-head h2').inner_text()!=month_before
            swipe_surface('.astra-calendar-board',110,5)
            assert page.locator('.astra-calendar-month-head h2').inner_text()==month_before
            swipe_surface('.astra-calendar-board',5,-120)
            assert page.locator('.astra-calendar-month-head h2').inner_text()==month_before"""
    new = """            # Month gestures navigate months; daily gestures navigate civil days.
            # refresh() replaces #app synchronously, then again after calculation.
            # Resolve the next gesture target only after the actual busy state ends.
            def await_month_render():
                expect(page.locator('#app .loading')).to_have_count(0)
                expect(page.locator('.astra-calendar-board')).to_be_visible()
            await_month_render()
            month_before=page.locator('.astra-calendar-month-head h2').inner_text()
            swipe_surface('.astra-calendar-board',-110,5)
            assert page.locator('.astra-calendar-month-head h2').inner_text()!=month_before
            await_month_render()
            assert page.locator('.astra-calendar-month-head h2').inner_text()!=month_before
            swipe_surface('.astra-calendar-board',110,5)
            assert page.locator('.astra-calendar-month-head h2').inner_text()==month_before
            await_month_render()
            assert page.locator('.astra-calendar-month-head h2').inner_text()==month_before
            swipe_surface('.astra-calendar-board',5,-120)
            assert page.locator('.astra-calendar-month-head h2').inner_text()==month_before
            await_month_render()
            assert page.locator('.astra-calendar-month-head h2').inner_text()==month_before"""
    if source.count(old) != 1:
        raise RuntimeError('B6 monthly gesture adapter anchor is not unique')
    return source.replace(old, new, 1)


# Applied identically to all historical worktrees, without editing their sources.
# A single screenshot is taken; no retry, mask, tolerance or best-of selection.
def capture_worker(report_path):
    import runpy
    import traceback
    from playwright.sync_api import BrowserType, Page
    original = Page.screenshot
    original_launch = BrowserType.launch

    def launch(browser_type, *args, **kwargs):
        if browser_type.name != 'chromium':
            raise RuntimeError('B6 capture requires the pinned Chromium browser')
        flags = list(kwargs.get('args') or [])
        for flag in RASTER_ARGS:
            key = flag.split('=', 1)[0]
            if any(existing.split('=', 1)[0] == key and existing != flag for existing in flags):
                raise RuntimeError(f'B6 conflicting raster flag: {key}')
            if flag not in flags:
                flags.append(flag)
        kwargs['args'] = flags
        return original_launch(browser_type, *args, **kwargs)
    original_run_path = runpy.run_path
    report = []
    suite_errors = []
    def diagnostic_run_path(path, *args, **kwargs):
        try:
            if Path(path).name == 'ui-smoke.py' and kwargs.get('run_name') == '__main__':
                source = Path(path)
                adapted = synchronized_smoke_source(source)
                write(report_path.with_name('smoke-adapter.json'), {
                    'original_blob': HISTORICAL_SMOKE_BLOB,
                    'adapted_sha256': hashlib.sha256(adapted.encode()).hexdigest(),
                    'change': 'Wait for calendar calculation between original touch gestures',
                })
                # A temporary sibling preserves the fixture's __file__-relative
                # repository paths. No tracked file is edited.
                with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                        dir=source.parent, prefix='b6-smoke-', suffix='.py') as fixture:
                    fixture.write(adapted)
                    fixture.flush()
                    return original_run_path(fixture.name, *args, **kwargs)
            return original_run_path(path, *args, **kwargs)
        except Exception as exc:
            # The historical coverage harness catches suite exceptions and may
            # reduce AssertionError to an empty message. Retain the full stack.
            if Path(path).name in ('ui-smoke.py', 'ui-referential.py', 'ui-catalog.py'):
                detail = {'suite': Path(path).name, 'type': type(exc).__name__,
                          'message': str(exc), 'traceback': traceback.format_exc()}
                suite_errors.append(detail)
                print(detail['traceback'], file=sys.stderr, flush=True)
            raise
    settle = """async () => {
      const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
      const snapshot = () => ({
        viewport: [innerWidth, innerHeight, devicePixelRatio],
        document: [document.documentElement.scrollWidth, document.documentElement.scrollHeight],
        scroll: [scrollX, scrollY],
        nav: (() => { const e=document.querySelector('.bottom-nav'); if(!e)return null;
          const r=e.getBoundingClientRect(); return {position:getComputedStyle(e).position,
            rect:[r.x,r.y,r.width,r.height]}; })(),
        fonts: [...document.fonts].map(f => [f.family, f.style, f.weight, f.status]),
        disclosure: (() => {
          const panel = document.querySelector('#detailPanel');
          if (!panel || !panel.getClientRects().length) return null;
          return [...panel.querySelectorAll('*'), panel].filter(e => e.getClientRects().length).map(e => {
            const r=e.getBoundingClientRect(), s=getComputedStyle(e);
            return {tag:e.localName, rect:[r.x,r.y,r.width,r.height],
              scroll:[e.scrollLeft,e.scrollTop,e.scrollWidth,e.scrollHeight],
              border:[s.borderTopWidth,s.borderRightWidth,s.borderBottomWidth,s.borderLeftWidth,
                s.borderTopLeftRadius,s.borderTopRightRadius,s.borderBottomRightRadius,s.borderBottomLeftRadius],
              paint:[s.backgroundColor,s.borderColor,s.boxShadow,s.outline,s.transform,s.opacity],
              focused:e===document.activeElement};
          });
        })(),
        svgText: [...document.querySelectorAll('svg text')].filter(e => e.getClientRects().length).map(e => {
          const b = e.getBBox(), m = e.getScreenCTM(), r = e.getBoundingClientRect(), s = getComputedStyle(e);
          return {text:e.textContent, bbox:[b.x,b.y,b.width,b.height],
            rect:[r.x,r.y,r.width,r.height], matrix:m?[m.a,m.b,m.c,m.d,m.e,m.f]:null,
            length:e.getComputedTextLength(), font:[s.fontFamily,s.fontSize,s.fontWeight,s.fontStyle]};
        })
      });
      let previous = '', consecutive = 0;
      for (let i=0; i<120; i++) {
        await document.fonts.ready;
        await frame();
        const state = snapshot(), key = JSON.stringify(state);
        consecutive = document.fonts.status === 'loaded' && key === previous ? consecutive+1 : 0;
        if (consecutive >= 3) return state;
        previous = key;
      }
      throw new Error('B6 capture: fonts/SVG layout did not stabilize');
    }"""
    def screenshot(page, *args, **kwargs):
        path = kwargs.get('path')
        name = Path(path).name if path else ''
        disclosure = name in ('event-disclosure-padded-mobile-320.png',
                              'event-disclosure-padded-desktop-1280.png')
        if not (name.startswith('overview-') or disclosure):
            return original(page, *args, **kwargs)
        raw = page.evaluate(settle)
        entry = {'case': name, 'browser': page.context.browser.version,
                 'raster_args': list(RASTER_ARGS), 'raw': raw}
        report.append(entry)
        try:
            if disclosure:
                # Full-page Chromium screenshots paint fixed elements at the current
                # scroll offset. The historical fixture resizes after a focus/click
                # without setting that offset. Capture the expanded panel at the
                # same semantic position (end of document) in every worktree.
                if not kwargs.get('full_page'):
                    raise RuntimeError(f'{name}: expected full-page screenshot')
                if not raw['nav'] or raw['nav']['position'] != 'fixed':
                    raise RuntimeError(f'{name}: navbar is not fixed')
                page.evaluate("""() => window.scrollTo({left:0,
                  top:document.scrollingElement.scrollHeight,behavior:'instant'})""")
            before = page.evaluate(settle)
            entry['before'] = before
            if disclosure:
                at_bottom = page.evaluate("""() => scrollX === 0 &&
                  Math.abs(scrollY-(document.scrollingElement.scrollHeight-
                    document.scrollingElement.clientHeight)) <= 1""")
                if not at_bottom or before['nav'] != raw['nav']:
                    raise RuntimeError(f'{name}: canonical scroll or fixed navbar geometry invalid')
            result = original(page, *args, **kwargs)
            after = page.evaluate(settle)
            entry['after'] = after
            if before != after:
                raise RuntimeError(f'{name}: geometry changed across capture')
            return result
        finally:
            if disclosure:
                page.evaluate("""p => window.scrollTo({left:p[0],top:p[1],behavior:'instant'})""",
                              raw['scroll'])
                restored = page.evaluate(settle)
                entry['restored'] = restored
                if restored['scroll'] != raw['scroll']:
                    raise RuntimeError(f'{name}: failed to restore original scroll position')
    Page.screenshot = screenshot
    BrowserType.launch = launch
    runpy.run_path = diagnostic_run_path
    try:
        tests = Path.cwd() / 'tests'
        sys.path.insert(0, str(tests))
        runpy.run_path(str(tests / 'css-coverage.py'), run_name='__main__')
    finally:
        Page.screenshot = original
        BrowserType.launch = original_launch
        runpy.run_path = original_run_path
        write(report_path, report)
        write(report_path.with_name('suite-errors.json'), suite_errors)
    cases = [row['case'] for row in report]
    if (len(cases) != 9 or len(set(cases)) != 9 or
        sum(name.startswith('overview-') for name in cases) != 7 or
        not {'event-disclosure-padded-mobile-320.png',
             'event-disclosure-padded-desktop-1280.png'} <= set(cases)):
        raise RuntimeError('B6 capture: missing overview or disclosure diagnostics')


def capture(label, ref, dest, workers=1):
    work = dest / 'checkout'
    dest.mkdir(parents=True)
    started = time.monotonic()
    timings = {}
    created = False
    passed = False

    def stage(name, args, cwd=ROOT, env=None):
        begin = time.monotonic()
        try:
            run(args, cwd, env)
        finally:
            timings[name] = round(time.monotonic() - begin, 3)
            print(f'B6 timing: {label} {name} {timings[name]}s', flush=True)

    try:
        # Git worktree metadata is shared; browser processes and workdirs are not.
        with WORKTREE_LOCK:
            stage('worktree-add', ['git','worktree','add','--detach',work,ref])
        created = True
        env = {**os.environ,'TZ':'UTC','LANG':'en_US.UTF-8',
               'ASTRA_SCREENSHOT_DIR':str(work/'tests/artifacts/screenshots')}
        stage('npm-ci', ['npm','ci'], work, env)
        stage('lint-css', ['npm','run','lint:css'], work, env)
        stage('bundle', ['npm','run','bundle'], work, env)
        stage('node-tests', ['npm','test'], work, env)
        stage('browser-capture', [sys.executable, str(Path(__file__).resolve()), '--capture-worker', str(dest/'capture-diagnostics.json')], work, env)
        art = work/'tests/artifacts'
        for name in SHOT_DIRS:
            shutil.copytree(art/name,dest/name)
        shutil.copy2(art/'css-coverage/css-coverage.json',dest/'coverage.json')
        shutil.copy2(art/'ui-referential.json',dest/'geometry.json')
        bundle = work/'app/src/main/assets/astra.bundle.css'
        shutil.copy2(bundle,dest/'astra.bundle.css')
        report=read(dest/'coverage.json')
        if report['commit'] != ref or report['errors'] or report['unmatched_cdp_ranges']:
            raise RuntimeError(f'{label}: invalid coverage')
        if report['bundle_sha256'] != hashlib.sha256(bundle.read_text(encoding='utf-8').encode()).hexdigest():
            raise RuntimeError(f'{label}: bundle hash mismatch')
        manifest={'commit':ref,'bundle_sha256':digest(bundle),
                  'bundle_bytes':bundle.stat().st_size,
                  'lock_sha256':digest(work/'package-lock.json'),
                  'node':output(['node','--version'],work),
                  'npm':output(['npm','--version'],work),
                  'python':sys.version,'playwright':version('playwright'),
                  'pillow':version('Pillow'),'platform':platform.platform(),
                  'capture_protocol_sha256':digest(Path(__file__).resolve()),
                  'capture_workers':workers,
                  'raster_args':list(RASTER_ARGS),
                  'browser_versions':sorted({row['browser'] for row in read(dest/'capture-diagnostics.json')})}
        write(dest/'manifest.json',manifest)
        passed = True
    except BaseException:
        # Never destroy the only evidence of a failed historical run.
        # Preserve partial outputs without treating them as successful captures.
        failed = dest/'failed-evidence'
        failed.mkdir(exist_ok=True)
        art = work/'tests/artifacts'
        if art.is_dir():
            shutil.copytree(art, failed/'artifacts', dirs_exist_ok=True)
        coverage = art/'css-coverage/css-coverage.json'
        if coverage.is_file():
            failure = read(coverage)
            print('B6 coverage errors:', json.dumps(failure.get('errors', []), ensure_ascii=False), flush=True)
            print('B6 unmatched CDP ranges:', len(failure.get('unmatched_cdp_ranges', [])), flush=True)
        raise
    finally:
        try:
            if created:
                with WORKTREE_LOCK:
                    stage('worktree-remove', ['git','worktree','remove','--force',work])
        finally:
            write(dest/'timings.json', {'label':label, 'commit':ref, 'passed':passed,
                  'stages_seconds':timings, 'wall_seconds':round(time.monotonic()-started,3)})

def capture_all(refs, workers):
    # Independent worktrees and browser processes; never reuse images or skip
    # a historical check. Bound concurrency and retain every failed capture.
    start = time.monotonic()
    failures = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(capture, label, ref, OUT/label, workers):label
                   for label,ref in refs.items()}
        for future in as_completed(futures):
            try:
                future.result()
            except Exception as exc:
                failures[futures[future]] = str(exc)
    elapsed = round(time.monotonic()-start,3)
    write(OUT/'capture-timings.json', {'workers':workers, 'cpu_count':os.cpu_count(),
          'wall_seconds':elapsed, 'failures':failures,
          'captures':{label:read(OUT/label/'timings.json') for label in refs
                      if (OUT/label/'timings.json').is_file()}})
    print(f'B6 capture wall time: {elapsed}s; workers={workers}', flush=True)
    if failures:
        raise RuntimeError('B6 captures failed: '+json.dumps(failures, sort_keys=True))

def images(root):
    return {p.relative_to(root).as_posix():p for d in SHOT_DIRS
            for p in (root/d).rglob('*.png')}

def compare_images(a,b,dest):
    left,right=images(a),images(b)
    if not left or not right:
        raise RuntimeError('No screenshots')
    diffs=[]
    for name in sorted(left.keys()|right.keys()):
        if name not in left or name not in right:
            diffs.append({'case':name,'status':'missing','side':'before' if name not in left else 'after'})
            continue
        with Image.open(left[name]) as x, Image.open(right[name]) as y:
            x,y=x.convert('RGBA'),y.convert('RGBA')
            if x.size!=y.size:
                diffs.append({'case':name,'status':'dimensions','before':x.size,'after':y.size})
                continue
            delta=ImageChops.difference(x,y)
            channels=delta.split()
            mask=channels[0]
            for ch in channels[1:]:
                mask=ImageChops.lighter(mask,ch)
            changed=sum(mask.histogram()[1:])
            if changed:
                target=dest/name
                target.parent.mkdir(parents=True,exist_ok=True)
                mask.point(lambda v:255 if v else 0).save(target)
                diffs.append({'case':name,'status':'pixels','changed':changed,
                              'total':x.width*x.height,'bounds':mask.getbbox()})
    return {'before':len(left),'after':len(right),'compared':len(left.keys()&right.keys()),
            'differences':diffs}

def signature(r):
    # Exact compiled selector/context/declaration text, not offsets.
    # A changed selector group may be equivalent; report, do not guess.
    return json.dumps([r['context'],r['selector'],r['css']],ensure_ascii=False)

def observed_delta(a,b):
    def index(root):
        rows=defaultdict(list)
        for r in read(root/'coverage.json')['rules']:
            if r['used'] and not r['technical']:
                rows[signature(r)].append(r)
        return rows
    x,y=index(a),index(b)
    removed,added=[],[]
    for k in x.keys()|y.keys():
        n=len(x[k])-len(y[k])
        if n>0: removed.extend(x[k][:n])
        if n<0: added.extend(y[k][:-n])
    return {'removed_or_changed':removed,'added_or_changed':added,
            'net':sum(map(len,y.values()))-sum(map(len,x.values())),
            'note':'Exact compiled signatures only; minifier regrouping and selector pruning require manual reconciliation.'}

def residual(root):
    rows=[]
    for r in read(root/'coverage.json')['rules']:
        if r['technical'] or r['used']: continue
        tags=[]
        if any(c.startswith(('@media ','@supports ','@container ')) for c in r['context']):
            tags.append('conditional')
        import re
        if re.search(r':(?:hover|active|focus(?:-visible|-within)?|visited|disabled|checked|invalid|target|open)\b',r['selector']):
            tags.append('interaction-or-state')
        if re.search(r'\[(?:aria-|data-|hidden\b|open\b|disabled\b)',r['selector']):
            tags.append('attribute-state')
        if '::' in r['selector']: tags.append('pseudo-element')
        if not tags: tags=['unclassified']
        rows.append({'selector':r['selector'],'context':r['context'],'css':r['css'],
                     'source_candidates':r['source_candidates'],'tags':tags,
                     'decision':'retain pending review','start':r['start']})
    return rows

def main():
    global OUT
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reuse',action='store_true',help='Compare existing evidence, without rerunning suites')
    parser.add_argument('--workers', type=int, choices=(1, 2), default=1,
                        help='Independent captures on the same host; default serial')
    parser.add_argument('--output-dir', type=Path, default=OUT, help='New evidence directory; preserve prior runs')
    args=parser.parse_args()
    OUT=args.output_dir.resolve()
    OUT.mkdir(parents=True,exist_ok=True)
    refs={**REFS,'baseline-repeat':REFS['baseline'],'b5-repeat':REFS['b5']}
    if not args.reuse:
        for label,ref in refs.items():
            if (OUT/label).exists():
                raise SystemExit(f'Existing evidence: {OUT/label}; move it aside or use --reuse')
        capture_all(refs,args.workers)
    manifests={label:read(OUT/label/'manifest.json') for label in refs}
    for label,ref in refs.items():
        if manifests[label]['commit']!=ref: raise RuntimeError('Wrong reference: '+label)
        if digest(OUT/label/'astra.bundle.css')!=manifests[label]['bundle_sha256']:
            raise RuntimeError('Changed bundle: '+label)
        r=read(OUT/label/'coverage.json')
        if r['commit']!=ref or r['errors'] or r['unmatched_cdp_ranges']:
            raise RuntimeError('Invalid coverage: '+label)
    for key in ('lock_sha256','node','npm','python','playwright','pillow','platform'):
        if len({m[key] for m in manifests.values()})!=1:
            raise RuntimeError('Different environments: '+key)
    # Old evidence remains inspectable; do not mix different capture protocols.
    for key in ('capture_protocol_sha256','browser_versions','raster_args','capture_workers'):
        values={json.dumps(m.get(key),sort_keys=True) for m in manifests.values()}
        if len(values)!=1: raise RuntimeError('Different capture environments: '+key)
    pairs=[('baseline','baseline-repeat'),('b5','b5-repeat'),('baseline','b5'),
           ('baseline-repeat','b5-repeat')]
    comparisons={a+'--'+b:compare_images(OUT/a,OUT/b,OUT/'diffs'/(a+'--'+b)) for a,b in pairs}
    write(OUT/'visual.json',comparisons)
    for pair, comparison in comparisons.items():
        for diff in comparison['differences']:
            print('B6 visual difference:', pair, json.dumps(diff), flush=True)
    write(OUT/'b2-observed-delta.json',observed_delta(OUT/'b1',OUT/'b2'))
    write(OUT/'final-observed-delta.json',observed_delta(OUT/'baseline',OUT/'b5'))
    rows=residual(OUT/'b5')
    write(OUT/'residual.json',rows)
    with (OUT/'residual.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['start','selector','context','tags','source_candidates','decision','css'])
        writer.writeheader()
        for row in rows:
            writer.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,list) else v for k,v in row.items()})
    summary={'visual':{k:{'compared':v['compared'],'differences':len(v['differences'])} for k,v in comparisons.items()},
             'residual_count':len(rows),'residual_tags':dict(Counter(t for r in rows for t in r['tags'])),
             'b2_net_observed':read(OUT/'b2-observed-delta.json')['net'],
             'manual_review_required':['residual dispositions','B2 signature reconciliation','physical Android','CI'],
             'visual_pass':all(v['before']==v['after']==v['compared']==103 and not v['differences'] for v in comparisons.values())}
    write(OUT/'summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    if not summary['visual_pass']: raise SystemExit(1)

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--capture-worker':
        capture_worker(Path(sys.argv[2]))
    else:
        main()
