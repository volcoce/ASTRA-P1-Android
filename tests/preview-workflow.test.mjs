import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = path => readFileSync(new URL('../' + path, import.meta.url), 'utf8');
const workflow = read('.github/workflows/android.yml');
const restore = read('.github/actions/restore-web-assets/action.yml');
const validation = read('scripts/validate.sh');
function job(name) {
  const block = workflow.split('\n  ' + name + ':\n')[1];
  assert.ok(block, 'Missing job ' + name);
  return block.split(/\n  [\w-]+:\n/)[0];
}

test('preview consumers restore the same build before testing or packaging', () => {
  const producer = job('assets');
  assert.equal(workflow.match(/bash scripts\/validate\.sh assets\b/g)?.length, 1);
  assert.ok(producer.includes('bash scripts/validate.sh assets'));
  assert.match(validation, /assets\)\s+npm run bundle/);
  assert.ok(producer.includes('sha256sum runtime.bundle.js astra.bundle.css'));
  assert.ok(producer.includes('steps.publish.outputs.artifact-id'));
  for (const [name, command] of [
    ['web-functional', 'bash scripts/validate.sh engine'],
    ['web-responsive', 'bash scripts/validate.sh responsive'],
    ['web-matrix', 'bash scripts/validate.sh matrix'],
    ['android', 'bash scripts/validate.sh android-build']
  ]) {
    const source = job(name);
    assert.match(source, /^    needs: assets$/m);
    const index = source.indexOf('uses: ./.github/actions/restore-web-assets');
    assert.ok(index >= 0 && index < source.indexOf(command), name);
    assert.ok(source.includes('needs.assets.outputs.artifact-id'));
  }
  assert.ok(restore.includes('inputs.artifact-id'));
  const check = restore.indexOf('sha256sum --check --strict SHA256SUMS');
  assert.ok(check >= 0 && check < restore.indexOf('cp runtime.bundle.js astra.bundle.css'));
});

test('debug requires all preview jobs to succeed even if a prerequisite failed', () => {
  const gate = job('debug');
  assert.match(gate, /needs: \[assets, web, android\]/);
  assert.match(gate, /if: always\(\)/);
  assert.doesNotMatch(workflow + restore, /continue-on-error:/);
  for (const name of ['assets', 'web', 'android']) {
    assert.ok(gate.includes('needs.' + name + '.result'));
    assert.ok(gate.includes('test "$' + name.toUpperCase() + '" = success'));
  }
});

test('preview CI has read-only repository access and pins external actions', () => {
  assert.match(workflow, /^permissions:\n  contents: read\njobs:/m);
  for (const [, action] of (workflow + restore).matchAll(/- uses: (\S+)/g)) {
    if (!action.startsWith('./')) assert.match(action, /@[a-f0-9]{40}$/, action);
  }
});
