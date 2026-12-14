import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const read = path => readFileSync(new URL('../' + path, import.meta.url), 'utf8');
const workflows = readdirSync(new URL('../.github/workflows/', import.meta.url))
  .filter(name => /\.ya?ml$/.test(name));

test('all workflows pin external actions by commit SHA', () => {
  for (const name of workflows) {
    const source = read('.github/workflows/' + name);
    for (const [, action] of source.matchAll(/^\s*(?:-\s+)?uses:\s*(\S+)/gm)) {
      if (!action.startsWith('./')) assert.match(action, /@[a-f0-9]{40}$/, name + ': ' + action);
    }
  }
});

test('current Android, Rust and repository workflows target main without path filters', () => {
  for (const name of ['android.yml', 'rust-core.yml', 'repository-standards.yml']) {
    const source = read('.github/workflows/' + name);
    const triggers = source.slice(source.indexOf('on:'), source.indexOf('permissions:'));
    assert.match(triggers, /pull_request:/);
    assert.match(triggers, /push:/);
    const branches = [...triggers.matchAll(/branches:\s*\[([^\]]+)\]/g)].map(m => m[1].trim());
    assert.deepEqual(branches, ['main', 'main'], name);
    assert.doesNotMatch(triggers, /paths(?:-ignore)?:/);
  }
});

test('Android verifies unit-test evidence before uploading the preview APK', () => {
  const source = read('.github/workflows/android.yml');
  const verify = source.indexOf('python3 scripts/check-android-test-results.py app/build/test-results/testDebugUnitTest');
  assert.ok(verify > source.indexOf(':app:testDebugUnitTest') && verify < source.indexOf('Upload preview APK pending final validation'));
  assert.ok(source.includes('ASTRA-android-unit-tests'));
  assert.match(source, /Upload preview APK pending final validation\s+if: \$\{\{ success\(\) && steps\.android\.outcome == 'success' \}\}/);
});
