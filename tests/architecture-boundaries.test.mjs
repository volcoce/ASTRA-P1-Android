import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, readdir, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { basename, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';

const engine = fileURLToPath(new URL('../astro/', import.meta.url));

// Use the existing bundler's resolver rather than trying to parse ES modules
// with regular expressions. Every engine module is a root, not just runtime.
async function inspectEngine(directory) {
  const names = (await readdir(directory, { withFileTypes: true }))
    .filter(entry => entry.isFile() && entry.name.endsWith('.mjs'))
    .map(entry => entry.name).sort();
  assert.ok(names.length, 'No engine modules found');
  const graph = new Map(names.map(name => [name, new Set()]));
  await build({
    absWorkingDir: directory,
    entryPoints: names.map(name => './' + name),
    outdir: 'out',
    bundle: true,
    write: false,
    platform: 'browser',
    format: 'esm',
    logLevel: 'silent',
    plugins: [{
      name: 'engine-boundaries',
      setup(builder) {
        builder.onResolve({ filter: /.*/ }, args => {
          if (args.kind === 'entry-point') return;
          const source = basename(args.importer);
          const target = args.path.slice(2);
          if (!graph.has(source)) {
            return { errors: [{ text: 'Unexpected importer: ' + args.importer }] };
          }
          if (args.path === 'astronomy-engine') {
            return { path: args.path, external: true };
          }
          if (!args.path.startsWith('./') || !graph.has(target)) {
            return { errors: [{ text: source + ' imports outside engine boundary: ' + args.path }] };
          }
          graph.get(source).add(target);
          // Let esbuild resolve the validated local module normally.
          return;
        });
      }
    }]
  });
  const active = new Set();
  const finished = new Set();
  function visit(name, path) {
    if (active.has(name)) {
      throw new Error('Engine dependency cycle: ' + [...path.slice(path.indexOf(name)), name].join(' -> '));
    }
    if (finished.has(name)) return;
    active.add(name);
    for (const target of [...graph.get(name)].sort()) visit(target, [...path, name]);
    active.delete(name);
    finished.add(name);
  }
  for (const name of names) visit(name, []);
  return graph;
}

async function fixture(t, files) {
  const directory = await mkdtemp(join(tmpdir(), 'astra-engine-architecture-'));
  t.after(() => rm(directory, { recursive: true, force: true }));
  await Promise.all(Object.entries(files).map(([name, source]) =>
    writeFile(join(directory, name), source)));
  return directory;
}

test('every JavaScript engine module respects the import boundary and is acyclic', async () => {
  const graph = await inspectEngine(engine);
  assert.ok(graph.has('runtime.mjs'), 'Missing browser engine entry point');
});

test('architecture check accepts shared dependencies and the approved external package', async t => {
  const directory = await fixture(t, {
    'a.mjs': 'import { x } from "./shared.mjs"; export { x };',
    'b.mjs': 'export { x } from "./shared.mjs";',
    'shared.mjs': 'import "astronomy-engine"; export const x = 1;'
  });
  const graph = await inspectEngine(directory);
  assert.deepEqual([...graph.get('a.mjs')], ['shared.mjs']);
  assert.deepEqual([...graph.get('b.mjs')], ['shared.mjs']);
});

test('architecture check rejects an unconnected cycle including a re-export', async t => {
  const directory = await fixture(t, {
    'runtime.mjs': 'export const x = 1;',
    'a.mjs': 'export * from "./b.mjs";',
    'b.mjs': 'import "./a.mjs";'
  });
  await assert.rejects(inspectEngine(directory), /Engine dependency cycle: a\.mjs -> b\.mjs -> a\.mjs/);
});

test('architecture check rejects a self-cycle', async t => {
  const directory = await fixture(t, { 'a.mjs': 'import "./a.mjs";' });
  await assert.rejects(inspectEngine(directory), /Engine dependency cycle: a\.mjs -> a\.mjs/);
});

test('architecture check rejects a parent-directory import', async t => {
  const directory = await fixture(t, { 'a.mjs': 'import "../ui.mjs";' });
  await assert.rejects(inspectEngine(directory), /outside engine boundary: \.\.\/ui\.mjs/);
});

test('architecture check rejects unapproved packages', async t => {
  const directory = await fixture(t, { 'a.mjs': 'import "node:fs";' });
  await assert.rejects(inspectEngine(directory), /outside engine boundary: node:fs/);
});

test('architecture check rejects a missing local module', async t => {
  const directory = await fixture(t, { 'a.mjs': 'export * from "./missing.mjs";' });
  await assert.rejects(inspectEngine(directory), /outside engine boundary: \.\/missing\.mjs/);
});

test('architecture check rejects an external literal dynamic import', async t => {
  const directory = await fixture(t, {
    'a.mjs': 'export const load = () => import("../ui.mjs");'
  });
  await assert.rejects(inspectEngine(directory), /outside engine boundary: \.\.\/ui\.mjs/);
});
