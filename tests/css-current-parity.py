#!/usr/bin/env python3
"""Strict current-version CSS refactor comparison; independent of historical B6."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops
from playwright.sync_api import BrowserType, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'app/src/main/assets/astra.bundle.css'
OUT = ROOT / 'tests/artifacts/current-css-parity'
FLAGS = ['--disable-gpu', '--disable-gpu-rasterization', '--num-raster-threads=1',
         '--disable-partial-raster', '--run-all-compositor-stages-before-draw',
         '--disable-threaded-animation', '--disable-threaded-scrolling']


def run(*args, cwd=ROOT, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()


def smoke():
    # Keep the existing smoke fixture and screenshot semantics unchanged.
    launch = BrowserType.launch

    def deterministic_launch(browser_type, *args, **kwargs):
        flags = list(kwargs.get('args') or [])
        kwargs['args'] = flags + [flag for flag in FLAGS if flag not in flags]
        return launch(browser_type, *args, **kwargs)

    BrowserType.launch = deterministic_launch
    try:
        runpy.run_path(str(ROOT / 'tests/ui-smoke.py'), run_name='__main__')
    finally:
        BrowserType.launch = launch


FIXTURE = '''<!doctype html><html><head><meta charset="utf-8"></head>
<body><main>
<svg class="natal-wheel wheel-modern" width="240" height="160" viewBox="0 0 240 160">
 <g id="active" class="natal-planet-hit is-active is-sun" tabindex="0" role="button">
  <circle id="disc" class="wheel-planet-disc" cx="70" cy="70" r="20"/>
  <text id="glyph" class="natal-planet" x="70" y="76" text-anchor="middle">☉</text>
 </g>
 <g class="natal-planet-hit is-moon" tabindex="0" role="button">
  <circle class="wheel-planet-disc" cx="160" cy="70" r="20"/>
  <text class="natal-planet" x="160" y="76" text-anchor="middle">☽</text>
 </g>
</svg>
<section id="detail" class="astra-event-detail"><p>Event details</p></section>
<section class="astra-journal-editor"><button id="mood" class="mood on">Mood</button></section>
<section class="astra-event-feed"><button id="event" class="event-button">Event</button></section>
</main></body></html>'''


def targeted(bundle, dest):
    states = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=FLAGS)
        for width in (320, 393, 1280):
            for theme in ('light', 'dark'):
                for motion in ('reduce', 'no-preference'):
                    for focus in (False, True):
                        case = f'{width}-{theme}-{motion}-focus-{int(focus)}'
                        page = browser.new_page(viewport={'width': width, 'height': 844},
                                                device_scale_factor=1, reduced_motion=motion)
                        page.set_content(FIXTURE)
                        page.evaluate('(theme) => document.documentElement.dataset.astraTheme = theme', theme)
                        page.add_style_tag(content=bundle.decode('utf-8'))
                        if focus:
                            page.keyboard.press('Tab')
                            assert page.locator('#active').evaluate("e => e.matches(':focus-visible')"), case
                        for selector in ('#disc', '#glyph', '#detail', '#mood', '#event'):
                            assert page.locator(selector).is_visible(), (case, selector)
                        page.evaluate('() => document.fonts.ready')
                        computed = page.evaluate('''() => Object.fromEntries(
                            ['disc','glyph','detail','mood','event'].map(id => {
                              const s=getComputedStyle(document.getElementById(id));
                              return [id, Object.fromEntries(
                                ['fill','stroke','stroke-width','animation-name',
                                 'animation-duration','transition-property',
                                 'transition-duration','outline-style','outline-width']
                                .map(key => [key,s.getPropertyValue(key)]))];
                            }))''')
                        if motion == 'reduce':
                            assert computed['detail']['animation-name'] == 'none', case
                            for name in ('mood', 'event'):
                                assert computed[name]['transition-duration'] == '0s', (case, name)
                        states[case] = computed
                        page.screenshot(path=str(dest / (case + '.png')), animations='disabled')
                        page.close()
        browser_version = browser.version
        browser.close()
    return {'browser': browser_version, 'states': states}


def compare(before, after):
    left = {p.relative_to(before).as_posix(): p for p in before.rglob('*.png')}
    right = {p.relative_to(after).as_posix(): p for p in after.rglob('*.png')}
    if not left or left.keys() != right.keys():
        raise AssertionError(f'Capture sets differ: {sorted(left.keys() ^ right.keys())}')
    if sum(name.startswith('targeted/') for name in left) != 24 or not any(
            name.startswith('smoke/') for name in left):
        raise AssertionError('Required targeted or current smoke screenshots missing')
    cases = {}
    for name in sorted(left):
        with Image.open(left[name]) as x, Image.open(right[name]) as y:
            x, y = x.convert('RGBA'), y.convert('RGBA')
            if x.size != y.size:
                cases[name] = {'before_size': x.size, 'after_size': y.size, 'equal': False}
                continue
            channels = ImageChops.difference(x, y).split()
            mask = channels[0]
            for channel in channels[1:]:
                mask = ImageChops.lighter(mask, channel)
            changed = sum(mask.histogram()[1:])
            cases[name] = {'pixels': x.width * x.height, 'changed_pixels': changed,
                           'equal': changed == 0}
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base')
    parser.add_argument('--smoke-worker', action='store_true')
    args = parser.parse_args()
    if args.smoke_worker:
        smoke()
        return
    if not args.base:
        parser.error('--base is required')
    base = git('rev-parse', '--verify', args.base + '^{commit}')
    head = git('rev-parse', 'HEAD')
    unchanged = ['astro', 'app/src/main/assets/app.js', 'app/src/main/assets/index.html',
                 'app/src/main/assets/theme-bootstrap.js', 'tests/ui-smoke.py',
                 'package.json', 'package-lock.json', 'scripts/build-css.mjs',
                 'scripts/css-sources.mjs']
    if git('diff', '--name-only', base, head, '--', *unchanged):
        raise AssertionError('Comparison requires unchanged runtime, build and smoke inputs')
    OUT.mkdir(parents=True, exist_ok=False)
    run('npm', 'run', 'build:css')
    candidate = BUNDLE.read_bytes()
    with tempfile.TemporaryDirectory(prefix='astra-css-parity-') as tmp:
        work = Path(tmp) / 'base'
        run('git', 'worktree', 'add', '--detach', str(work), base)
        try:
            run('npm', 'ci', '--no-audit', '--no-fund', cwd=work)
            run('npm', 'run', 'build:css', cwd=work)
            baseline = (work / BUNDLE.relative_to(ROOT)).read_bytes()
        finally:
            run('git', 'worktree', 'remove', '--force', str(work))
    computed = {}
    try:
        for label, bundle in (('before', baseline), ('after', candidate)):
            dest = OUT / label
            (dest / 'targeted').mkdir(parents=True)
            BUNDLE.write_bytes(bundle)
            computed[label] = targeted(bundle, dest / 'targeted')
            env = {**os.environ, 'TZ': 'UTC', 'LANG': 'en_US.UTF-8',
                   'ASTRA_SCREENSHOT_DIR': str(dest / 'smoke')}
            run(sys.executable, str(Path(__file__).resolve()), '--smoke-worker', env=env)
    finally:
        BUNDLE.write_bytes(candidate)
    cases = compare(OUT / 'before', OUT / 'after')
    report = {'base': base, 'candidate': head,
              'bundle_sha256': {'before': hashlib.sha256(baseline).hexdigest(),
                                'after': hashlib.sha256(candidate).hexdigest()},
              'computed': computed, 'computed_equal': computed['before'] == computed['after'],
              'cases': cases, 'compared': len(cases),
              'passed': computed['before'] == computed['after'] and all(c['equal'] for c in cases.values())}
    (OUT / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f"Current CSS parity: {sum(c['equal'] for c in cases.values())}/{len(cases)} pixel-identical; "
          f"computed states equal: {report['computed_equal']}", flush=True)
    if not report['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
