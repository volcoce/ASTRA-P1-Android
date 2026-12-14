import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL('../'+p,import.meta.url),'utf8');
test('B6 historical audit has narrow automatic triggers and manual dispatch',()=>{
 const y=read('.github/workflows/css-b6.yml');
 const block=y.slice(y.indexOf('    paths:'),y.indexOf('  workflow_dispatch:'));
 const paths=[...block.matchAll(/^\s*- '([^']+)'/gm)].map(m=>m[1]).sort();
 assert.deepEqual(paths,['.github/workflows/css-b6.yml','tests/css-b6-cascade.mjs','tests/css-b6-policy.test.mjs','tests/css-b6.py'].sort());
 assert.match(y,/^\s{2}workflow_dispatch:/m);
 assert.match(y,/node tests\/css-b6-cascade\.mjs/);
 assert.match(y,/run: python tests\/css-b6\.py/);
 assert.match(y,/if: always\(\)[\s\S]*name: ASTRA-B6-strict-evidence/);
});
test('Current-version CI is not path filtered and keeps the UI and Android gates',()=>{
 const y=read('.github/workflows/android.yml');
 const triggers=y.slice(y.indexOf('on:'),y.indexOf('permissions:'));
 assert.match(triggers,/pull_request:/);
 assert.doesNotMatch(triggers,/paths(?:-ignore)?:/);
 const validation=read('scripts/validate.sh');
 for(const [stage,cmd] of [['lint-css','npm run lint:css'],['engine','npm test'],['smoke','python tests/ui-smoke.py'],['referential','python tests/ui-referential.py'],['catalog','python tests/ui-catalog.py'],['responsive','python tests/ui-responsive.py'],['matrix','python tests/ui-final-matrix.py'],['visual','python tests/visual-regression.py'],['android-build',':app:assembleDebug :app:lintDebug :app:testDebugUnitTest']]){
  assert.ok(y.includes('bash scripts/validate.sh '+stage),stage);
  const body=validation.split('  '+stage+')\n')[1]?.split('\n    ;;')[0];
  assert.ok(body?.includes(cmd),cmd);
 }
});
test('B6 keeps exact historical comparisons and fatal coverage errors',()=>{
 const s=read('tests/css-b6.py');
 assert.match(s,/v\['before'\]==v\['after'\]==v\['compared'\]==103 and not v\['differences'\]/);
 assert.match(s,/if not summary\['visual_pass'\]: raise SystemExit\(1\)/);
 assert.match(s,/if report\['commit'\] != ref or report\['errors'\] or report\['unmatched_cdp_ranges'\]:/);
 assert.match(s,/raise RuntimeError\(f'\{label\}: invalid coverage'\)/);
 assert.match(s,/failed-evidence/);
 assert.match(s,/suite-errors\.json/);
});

test('B6 monthly gesture synchronization preserves the historical fixture and strict gate',()=>{
 const s=read('tests/css-b6.py'), y=read('.github/workflows/css-b6.yml');
 assert.match(s,/HISTORICAL_SMOKE_BLOB = '2e1486cf8f1d101f07520416b8e66db78772486a'/);
 assert.match(s,/source\.count\(old\) != 1/);
 assert.match(s,/expect\(page\.locator\('#app \.loading'\)\)\.to_have_count\(0\)/);
 assert.match(s,/NamedTemporaryFile/);
 assert.match(s,/ThreadPoolExecutor\(max_workers=workers\)/);
 assert.match(s,/choices=\(1, 2\)/);
 assert.match(s,/capture-timings\.json/);
 assert.match(s,/stage\('browser-capture'/);
 assert.match(y,/run: python tests\/css-b6\.py --workers 2/);
});
