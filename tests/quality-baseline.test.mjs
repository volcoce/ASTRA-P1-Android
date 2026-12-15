import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = path => readFileSync(new URL('../' + path, import.meta.url), 'utf8');
const pkg = JSON.parse(read('package.json'));
const lock = JSON.parse(read('package-lock.json'));

test('quality baseline: npm lockfile matches manifest and exact direct dependency versions', () => {
  assert.equal(lock.lockfileVersion, 3);
  assert.equal(lock.name, pkg.name);
  assert.equal(lock.version, pkg.version);
  assert.equal(lock.packages[''].name, pkg.name);
  assert.equal(lock.packages[''].version, pkg.version);
  for (const section of ['dependencies', 'devDependencies']) {
    assert.deepEqual(lock.packages[''][section] ?? {}, pkg[section] ?? {});
    for (const [name, version] of Object.entries(pkg[section] ?? {})) {
      assert.match(version, /^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$/, name + ' must be pinned');
      assert.equal(lock.packages['node_modules/' + name]?.version, version, name);
    }
  }
});

test('quality baseline: CI installs npm dependencies from the lockfile only', () => {
  for (const workflow of ['android.yml', 'css-b6.yml']) {
    const source = read('.github/workflows/' + workflow);
    if (workflow === 'android.yml') {
      const validation = read('scripts/validate.sh');
      const consumers = ['assets', 'web-functional', 'web-responsive', 'web-matrix'];
      assert.equal(source.match(/bash scripts\/validate\.sh dependencies\b/g)?.length, consumers.length);
      for (const id of consumers) {
        const job = source.split('\n  ' + id + ':\n')[1]?.split(/\n  [\w-]+:\n/)[0];
        assert.ok(job, 'Missing dependency consumer ' + id);
        assert.equal(job.match(/bash scripts\/validate\.sh dependencies\b/g)?.length, 1, id);
      }
      assert.match(validation, /dependencies\)\s+npm ci\b/);
      assert.doesNotMatch(validation, /\bnpm\s+(?:install|i|update)\b/);
    } else {
      assert.match(source, /\bnpm\s+ci\b/, workflow);
    }
    assert.doesNotMatch(source, /\bnpm\s+(?:install|i|update)\b/, workflow);
  }
});

test('quality baseline: Android and npm preview versions agree', () => {
  const gradle = read('app/build.gradle.kts');
  const android = gradle.match(/\bversionName\s*=\s*"([^"]+)"/)?.[1];
  const suffix = gradle.match(/\bversionNameSuffix\s*=\s*"([^"]+)"/)?.[1];
  assert.ok(android && suffix, 'Android base version and preview suffix required');
  assert.match(android, /^\d+\.\d+\.\d+$/);
  assert.equal(pkg.version, android + suffix);
});

test('quality baseline: Android manifest retains minimal permission and transport policy', () => {
  const manifest = read('app/src/main/AndroidManifest.xml');
  const permissions = [...manifest.matchAll(/<uses-permission(?:-sdk-23)?\b[^>]*\bandroid:name\s*=\s*"([^"]+)"/g)].map(match => match[1]);
  assert.deepEqual(permissions.sort(), ['android.permission.INTERNET']);
  assert.match(manifest, /android:usesCleartextTraffic\s*=\s*"false"/);
  assert.match(manifest, /android:allowBackup\s*=\s*"false"/);
});
