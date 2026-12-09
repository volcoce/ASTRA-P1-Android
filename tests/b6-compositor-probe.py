#!/usr/bin/env python3
"""Independent diagnostic: historical B6 disclosure compositor, never an acceptance gate."""
import argparse
import hashlib
import itertools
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
SETTLE = """async () => {
  await document.fonts.ready;
  for (let i=0;i<5;i++) await new Promise(requestAnimationFrame);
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

def geometry(state):
    return [state['viewport'],state['scroll'],state['document'],
            [e['rect'] for e in state['elements']]]

def worker(out, prior, mode):
    from playwright.sync_api import Page
    b6 = runpy.run_path(str(B6), run_name='historical_b6_probe')
    original = Page.screenshot
    out.mkdir(parents=True, exist_ok=True)
    records = []

    def screenshot(page, *args, **kwargs):
        path = kwargs.get('path')
        case = Path(path).name if path else ''
        if case not in CASES:
            return original(page,*args,**kwargs)
        target = out / Path(case).stem
        target.mkdir()
        record = {'case':case,'browser':page.context.browser.version,'mode':mode,'stages':{}}
        records.append(record)
        # Diagnostic only. One intervention per fresh historical suite; never
        # change the audited refs, the strict comparator, or the acceptance gate.
        panel = page.locator('#detailPanel')
        original_style = panel.get_attribute('style') if mode != 'raw' else None
        if mode != 'raw':
            page.evaluate("""async mode => {
              const panel = document.querySelector('#detailPanel');
              const animations = panel.getAnimations().filter(a =>
                a.animationName === 'astra-p2-sheet-in');
              if (animations.length !== 1)
                throw new Error('Expected exactly one historical sheet animation');
              await Promise.all(animations.map(a => a.finished));
              await document.fonts.ready;
              for (let i=0;i<5;i++) await new Promise(requestAnimationFrame);
              if (animations.some(a => a.playState !== 'finished'))
                throw new Error('Sheet animation did not finish');
              if (['wait_release_fill','static_final_transform','static_final_promoted'].includes(mode)) {
                const final = getComputedStyle(panel);
                if (final.animationFillMode !== 'both')
                  throw new Error('Unexpected original fill mode');
                const transform = final.transform, opacity = final.opacity;
                if (transform !== 'matrix(1, 0, 0, 1, 0, 0)' || opacity !== '1')
                  throw new Error('Unexpected final animation style');
                if (mode !== 'wait_release_fill') {
                  // Preserve the actual final stacking/transform semantics, not
                  // merely the element rectangle, before releasing the fill.
                  panel.style.setProperty('transform',transform,'important');
                  panel.style.setProperty('opacity',opacity,'important');
                  if (mode === 'static_final_promoted')
                    panel.style.setProperty('will-change','transform','important');
                }
                panel.style.setProperty('animation-fill-mode','none','important');
                for (let i=0;i<5;i++) await new Promise(requestAnimationFrame);
                if (mode !== 'wait_release_fill' &&
                    (getComputedStyle(panel).transform !== transform ||
                     getComputedStyle(panel).opacity !== opacity))
                  throw new Error('Static final style changed');
              }
            }""",mode)
            record['before_first_capture'] = page.evaluate(STATE)
        # Raw control still takes its first screenshot without CDP or a DOM
        # geometry read. All additional captures are independent evidence only.
        result = original(page,*args,**kwargs)
        natural = target / 'natural.png'
        shutil.copy2(path,natural)
        state0 = page.evaluate(STATE)
        record['stages']['natural'] = {'after':state0}
        # Separate the effect of repeated screenshots from attaching CDP.
        # Neither image is used to replace or select the natural capture.
        for index in range(1,3):
            name = 'unobserved_repeat_'+str(index)
            options = dict(kwargs)
            options['path'] = str(target/(name+'.png'))
            page.evaluate(SETTLE)
            before = page.evaluate(STATE)
            original(page,*args,**options)
            after = page.evaluate(STATE)
            record['stages'][name] = {
                'before':before,'after':after,
                'same_geometry_as_natural':geometry(before)==geometry(state0),
                'same_geometry_across_capture':geometry(before)==geometry(after)
            }
        if mode in ('wait_release_fill','static_final_transform','static_final_promoted'):
            panel.evaluate("(e,s)=>s===null?e.removeAttribute('style'):e.setAttribute('style',s)",original_style)
            page.evaluate(SETTLE)
        session = page.context.new_cdp_session(page)
        events = []
        session.on('LayerTree.layerTreeDidChange',lambda event: events.append(event.get('layers',[])))
        session.send('DOM.enable')
        root = session.send('DOM.getDocument')['root']['nodeId']
        node = session.send('DOM.querySelector',{'nodeId':root,'selector':'#detailPanel'})['nodeId']
        backend = session.send('DOM.describeNode',{'nodeId':node})['node']['backendNodeId']
        record['panel_backend_node_id'] = backend
        session.send('LayerTree.enable')
        panel = page.locator('#detailPanel')
        original_style = panel.get_attribute('style')

        def restore():
            panel.evaluate("(e,s)=>s===null?e.removeAttribute('style'):e.setAttribute('style',s)",original_style)

        def layer_state():
            layers = events[-1] if events else []
            reasons = []
            for layer in layers:
                try:
                    value = session.send('LayerTree.compositingReasons',{'layerId':layer['layerId']})
                except Exception as exc:
                    value = {'unavailable':str(exc)}
                reasons.append({'layerId':layer['layerId'],'backendNodeId':layer.get('backendNodeId'),
                                'reasons':value})
            return {'layers':layers,'reasons':reasons}

        def stage(name, declarations):
            restore()
            if declarations:
                panel.evaluate("""(e,decl)=>{for(const [k,v] of Object.entries(decl))
                   e.style.setProperty(k,v,'important')}""",declarations)
            page.evaluate(SETTLE)
            before = page.evaluate(STATE)
            before_layers = layer_state()
            first_event = len(events)
            options = dict(kwargs)
            options['path'] = str(target/(name+'.png'))
            original(page,*args,**options)
            page.evaluate(SETTLE)
            after = page.evaluate(STATE)
            record['stages'][name] = {
                'before':before,'after':after,'same_geometry_as_natural':geometry(before)==geometry(state0),
                'same_geometry_across_capture':geometry(before)==geometry(after),
                'layers_before':before_layers,'layers_after':layer_state(),
                'capture_layer_events':events[first_event:],
            }
        try:
            stage('observed_control',{})
            stage('promote',{'will-change':'transform'})
            stage('remove_animation',{'animation':'none','transition':'none'})
            stage('remove_animation_hint',{'animation':'none','transition':'none','will-change':'auto'})
            stage('restore_control',{})
        finally:
            restore()
            page.evaluate(SETTLE)
            session.detach()
            paths = sorted(target.glob('*.png'))
            old = {k:prior/k/'screenshots'/case for k in ('baseline','baseline-repeat','b5','b5-repeat')}
            for k,p in old.items():
                if not p.is_file():
                    raise RuntimeError('Missing prior evidence: '+str(p))
            record['prior_pair'] = diff(old['baseline'],old['b5'])
            record['comparisons'] = {p.stem:{k:diff(p,v) for k,v in old.items()} for p in paths}
            record['within_probe'] = {a.stem+'--'+b.stem:diff(a,b) for a,b in itertools.combinations(paths,2)}
            record['sha256'] = {p.stem:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
            write(out/'probe.json',records)
            print('B6 compositor probe:',json.dumps({'case':case,'comparisons':record['comparisons'],
                'geometry':{k:v.get('same_geometry_as_natural') for k,v in record['stages'].items()}},
                ensure_ascii=False),flush=True)
        return result

    Page.screenshot = screenshot
    try:
        b6['capture_worker'](out/'capture-diagnostics.json')
        if {r['case'] for r in records} != set(CASES):
            raise RuntimeError('Probe did not reach both historical disclosures')
    finally:
        Page.screenshot = original
        write(out/'probe.json',records)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label',choices=REFS)
    parser.add_argument('--prior',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--worker',action='store_true')
    parser.add_argument('--mode',choices=('raw','wait_finished','wait_release_fill','static_final_transform','static_final_promoted'),default='raw')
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
            for mode in ('raw','static_final_transform','static_final_promoted'):
                for index in range(1,4):
                    subprocess.run([sys.executable,str(Path(__file__).resolve()),'--worker',
                        '--mode',mode,'--prior',str(prior),
                        '--output',str(out/mode/f'repeat-{index}')],
                        cwd=work,env=env,check=True)
        finally:
            subprocess.run(['git','worktree','remove','--force',str(work)],cwd=ROOT,check=True)

if __name__ == '__main__':
    main()
