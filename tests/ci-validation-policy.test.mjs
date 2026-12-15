import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const read = path => readFileSync(new URL('../' + path, import.meta.url), 'utf8');
const workflows = readdirSync(new URL('../.github/workflows/', import.meta.url))
  .filter(name => /\.ya?ml$/.test(name));

// Runtime baselines verified against upstream action.yml when adopting each
// major. A new action or major requires review of its pinned manifest.
const node24Minimum = new Map([
  ['actions/checkout', 5],
  ['actions/setup-node', 5],
  ['actions/setup-python', 6],
  ['actions/setup-java', 5],
  ['actions/upload-artifact', 6],
  ['actions/download-artifact', 7],
  ['gradle/actions/setup-gradle', 5]
]);

test('workflows and composite actions use reviewed Node 24 release families and immutable pins', () => {
  const sources = [
    ...workflows.map(name => '.github/workflows/' + name),
    ...readdirSync(new URL('../.github/actions/', import.meta.url), {recursive: true})
      .filter(name => /(?:^|[\\/])action\.ya?ml$/.test(name))
      .map(name => '.github/actions/' + name.replaceAll('\\', '/'))
  ];
  for (const path of sources) {
    for (const [, action, comment = ''] of read(path).matchAll(/^\s*(?:-\s+)?uses:\s*(\S+)([^\r\n]*)/gm)) {
      if (action.startsWith('./')) continue;
      assert.match(action, /@[a-f0-9]{40}$/, path + ': ' + action);
      const family = action.split('@')[0];
      const minimum = node24Minimum.get(family);
      assert.ok(minimum, 'Review runtime of new external action: ' + family);
      const version = comment.match(/^\s*# v(\d+)(?:\.\d+){0,2}\s*$/);
      assert.ok(version && Number(version[1]) >= minimum, path + ': expected reviewed Node 24 release of ' + family);
    }
  }
});

test('workflow display names are standardized and required job IDs remain stable', () => {
  const expected = {
    'android.yml': ['Android Preview', 'debug'],
    'css-b6.yml': ['Historical Visual Regression', 'b6'],
    'repository-standards.yml': ['Repository Standards', 'repository-standards'],
    'rust-core.yml': ['Rust Core Parity', 'rust-core']
  };
  const names = new Set();
  for (const filename of workflows) {
    const source = read('.github/workflows/' + filename);
    const name = source.match(/^name: (.+)$/m)?.[1];
    assert.ok(name && !name.startsWith('ASTRA') && !names.has(name), filename);
    names.add(name);
    if (expected[filename]) {
      assert.equal(name, expected[filename][0]);
      assert.match(source, new RegExp('^  ' + expected[filename][1] + ':$', 'm'));
    }
  }
  assert.equal(names.size, workflows.length);
});

test('shared artifact restore fails on digest mismatch before verifying bundle checksums', () => {
  const restore = read('.github/actions/restore-web-assets/action.yml');
  assert.match(restore, /digest-mismatch: error/);
  assert.match(restore, /sha256sum --check --strict SHA256SUMS/);
  assert.ok(restore.indexOf('digest-mismatch: error') < restore.indexOf('sha256sum --check'));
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
  const verify = source.indexOf('bash scripts/validate.sh android-evidence');
  const validation = read('scripts/validate.sh');
  assert.match(validation, /android-build\)\s+gradle --no-daemon :app:assembleDebug :app:lintDebug :app:testDebugUnitTest/);
  assert.match(validation, /android-evidence\)\s+python3 scripts\/check-android-test-results\.py app\/build\/test-results\/testDebugUnitTest/);
  assert.match(validation, /python3 tests\/test_apk_assets\.py/);
  assert.match(validation, /python3 scripts\/check-apk-assets\.py app\/build\/outputs\/apk\/debug\/app-debug\.apk/);
  assert.ok(verify > source.indexOf('bash scripts/validate.sh android-build') && verify < source.indexOf('Upload preview APK pending final validation'));
  assert.ok(source.includes('ASTRA-android-unit-tests'));
  assert.match(source, /Upload preview APK pending final validation\s+if: \$\{\{ success\(\) && steps\.android\.outcome == 'success' \}\}/);
});

test('local full validation and CI share every current-version stage', () => {
  const script = read('scripts/validate.sh');
  const android = read('.github/workflows/android.yml');
  const rust = read('.github/workflows/rust-core.yml');
  const standards = read('.github/workflows/repository-standards.yml');
  const all = script.slice(script.indexOf('  all)'), script.indexOf('  standards)'));
  assert.match(script, /^set -euo pipefail$/m);
  for (const [source, stages] of [
    [android, ['dependencies', 'assets', 'lint-css', 'engine', 'browser-install', 'smoke', 'referential', 'catalog', 'responsive', 'matrix', 'visual', 'android-sdk', 'signing', 'android-build', 'android-evidence']],
    [rust, ['rust-toolchain', 'rust-format', 'rust-lint', 'rust-tests', 'rust-wasm', 'rust-parity']],
    [standards, ['standards']]
  ]) {
    for (const stage of stages) {
      assert.ok(source.includes('bash scripts/validate.sh ' + stage), 'CI missing ' + stage);
      assert.match(all, new RegExp('\\b' + stage + '\\b'), 'local full validation missing ' + stage);
      assert.ok(script.includes('  ' + stage + ')'), 'script missing ' + stage);
    }
  }
  assert.ok(all.includes('android-build android-evidence'));
  assert.ok(all.includes('matrix visual'));
});

test('Android runtime manifest includes the HTML dependencies and excludes CSS sources', () => {
  const names = read('app/runtime-assets.txt').trim().split(/\r?\n/);
  const assets = 'app/src/main/assets/';
  const html = read(assets + 'index.html');
  assert.equal(new Set(names).size, names.length);
  assert.ok(names.includes('index.html'));
  assert.ok(names.includes('THIRD_PARTY_NOTICES.txt'));
  for (const [, asset] of html.matchAll(/(?:src|href)="([^"]+)"/g)) {
    assert.ok(names.includes(asset), 'Missing HTML runtime asset: ' + asset);
  }
  assert.deepEqual(names.filter(name => name.endsWith('.css')), ['astra.bundle.css']);
  assert.ok(!names.includes('manifest.webmanifest'));
  assert.ok(read(assets + 'manifest.webmanifest').length > 0);
});

test('Rust parity runs the native ephemeris comparison with locked JS dependencies', () => {
  const workflow = read('.github/workflows/rust-core.yml');
  const script = read('scripts/validate.sh');
  const install = workflow.indexOf('bash scripts/validate.sh dependencies');
  assert.ok(install >= 0 && install < workflow.indexOf('bash scripts/validate.sh rust-parity'));
  assert.ok(script.includes('node --test tests/rust-parity.mjs tests/ephemeris-native-parity.mjs'));
});

test('parallel web validation preserves all stages and fails closed at both aggregate gates', () => {
  const source = read('.github/workflows/android.yml');
  const job = id => {
    const start = source.indexOf('  ' + id + ':\n');
    assert.ok(start >= 0, 'Missing job ' + id);
    const rest = source.slice(start + id.length + 4);
    const end = rest.search(/^  [a-z][a-z-]*:\s*$/m);
    return end < 0 ? rest : rest.slice(0, end);
  };
  for (const [id, stages] of [
    ['web-functional', ['lint-css', 'engine', 'smoke', 'referential', 'catalog', 'visual']],
    ['web-responsive', ['responsive']],
    ['web-matrix', ['matrix']]
  ]) {
    const worker = job(id);
    assert.match(worker, /needs: assets/);
    assert.match(worker, /artifact-id: \$\{\{ needs\.assets\.outputs\.artifact-id \}\}/);
    assert.ok(worker.includes('bash scripts/validate.sh dependencies'));
    assert.ok(worker.includes('bash scripts/validate.sh browser-install --with-deps'));
    assert.doesNotMatch(worker, /continue-on-error:/);
    for (const stage of stages) {
      assert.equal(source.split('run: bash scripts/validate.sh ' + stage + '\n').length - 1, 1, stage);
      assert.ok(worker.includes('run: bash scripts/validate.sh ' + stage + '\n'), stage);
    }
  }
  const functional = job('web-functional');
  assert.ok(functional.indexOf('run: bash scripts/validate.sh smoke') < functional.indexOf('run: bash scripts/validate.sh visual'));
  const web = job('web');
  assert.match(web, /needs: \[web-functional, web-responsive, web-matrix\]/);
  assert.match(web, /if: always\(\)/);
  assert.match(web, /FUNCTIONAL: \$\{\{ needs\.web-functional\.result \}\}/);
  assert.match(web, /RESPONSIVE: \$\{\{ needs\.web-responsive\.result \}\}/);
  assert.match(web, /MATRIX: \$\{\{ needs\.web-matrix\.result \}\}/);
  assert.ok(web.includes('test "$FUNCTIONAL" = success && test "$RESPONSIVE" = success && test "$MATRIX" = success'));
  const debug = job('debug');
  assert.match(debug, /needs: \[assets, web, android\]/);
  assert.match(debug, /if: always\(\)/);
  assert.ok(debug.includes('test "$ASSETS" = success && test "$WEB" = success && test "$ANDROID" = success'));
  assert.doesNotMatch(web + debug, /continue-on-error:/);
});

test('Rust lint policy is inherited and covers default, experimental and WASM targets', () => {
  const workspace = read('rust/Cargo.toml');
  const crate = read('rust/astra-core/Cargo.toml');
  const validation = read('scripts/validate.sh');
  const workflow = read('.github/workflows/rust-core.yml');
  assert.match(workspace, /\[workspace\.lints\.rust\]/);
  assert.match(workspace, /unsafe_code = "deny"/);
  assert.match(workspace, /unsafe_op_in_unsafe_fn = "deny"/);
  assert.match(workspace, /warnings = \{ level = "deny", priority = -1 \}/);
  assert.match(workspace, /\[workspace\.lints\.clippy\]/);
  for (const group of ['all', 'pedantic', 'nursery']) {
    assert.ok(workspace.includes(group + ' = { level = "deny", priority = -1 }'), group);
  }
  for (const lint of ['allow_attributes_without_reason', 'dbg_macro', 'todo', 'unimplemented', 'mem_forget', 'undocumented_unsafe_blocks', 'large_stack_arrays', 'inefficient_to_string']) {
    assert.ok(workspace.includes(lint + ' = "deny"'), lint);
  }
  assert.match(crate, /\[lints\]\s+workspace = true/);
  const stage = validation.split('  rust-lint)')[1].split(';;')[0];
  for (const command of [
    'cargo clippy --workspace --all-targets --locked -- -D warnings',
    'cargo clippy --workspace --all-targets --all-features --locked -- -D warnings',
    'cargo clippy --workspace --lib --all-features --target wasm32-unknown-unknown --locked -- -D warnings'
  ]) {
    assert.ok(stage.includes(command), command);
  }
  assert.match(workflow, /- name: Rust lint\s+run: bash scripts\/validate\.sh rust-lint/);
  for (const lint of ["unwrap_used","expect_used","indexing_slicing","arithmetic_side_effects","unreachable","unimplemented","unchecked_duration_subtraction","todo","string_slice","panic_in_result_fn","panic","exit","as_conversions"]) {
    assert.ok(workspace.includes(lint + ' = "deny"'), lint);
  }
});
