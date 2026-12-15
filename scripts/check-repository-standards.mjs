import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';

const requiredDocuments = [
  'README.md',
  'AGENTS.md',
  'CONTRIBUTING.md',
  'ARCHITECTURE.md',
  'SECURITY.md',
  'UI_ARCHITECTURE.md',
  'DESIGN.md',
  'CHANGELOG.md',
];
const additionalContractDocuments = [
  'docs/development.md',
  'docs/rust-core-contract.md',
  'docs/maintenance-inventory.md',
  'docs/project-management.md',
];
const errors = [];
const requiredCommands = ['dev', 'bundle', 'lint:css', 'test', 'test:ui'];
const packageJson = JSON.parse(readFileSync('package.json', 'utf8'));
for (const name of requiredCommands) {
  if (!Object.hasOwn(packageJson.scripts ?? {}, name)) {
    errors.push(`Documented npm command is missing: ${name}`);
  }
}


for (const filename of [...requiredDocuments, ...additionalContractDocuments]) {
  if (!existsSync(filename)) {
    errors.push(`Missing required document: ${filename}`);
    continue;
  }

  const text = readFileSync(filename, 'utf8');
  if (text.trim().length < 100) {
    errors.push(`Required document has no meaningful content: ${filename}`);
  }
  if (text.includes('volcoce/ASTRA-P1-Android')) {
    errors.push(`Outdated repository URL in ${filename}`);
  }

  for (const match of text.matchAll(/\[[^\]]+\]\(([^)]+)\)/g)) {
    const target = match[1].split('#', 1)[0].trim();
    if (!target || /^(https?:|mailto:)/i.test(target)) continue;
    const targetPath = resolve(dirname(filename), decodeURIComponent(target));
    if (!existsSync(targetPath)) {
      errors.push(`Broken relative document link in ${filename}: ${target}`);
    }
  }
}

// Keep onboarding in the README and verify detailed commands in the linked guide.
const readme = readFileSync('README.md', 'utf8');
const development = existsSync('docs/development.md') ? readFileSync('docs/development.md', 'utf8') : '';
for (const name of requiredCommands) {
  const command = name === 'test' ? 'npm test' : `npm run ${name}`;
  if (!development.includes(`\`${command}\``)) {
    errors.push(`docs/development.md does not document required command: ${command}`);
  }
}
const readmeLines = readme.split(/\r?\n/);
for (const command of ['npm ci', 'npm run dev']) {
  if (!readmeLines.includes(command)) {
    errors.push(`README.md must include the quick-start command: ${command}`);
  }
}
if (!readme.includes('](docs/development.md)')) {
  errors.push('README.md must link to docs/development.md');
}

// The shared validation script owns the browser dependency pins.
const validation = readFileSync('scripts/validate.sh', 'utf8');
const androidWorkflow = readFileSync('.github/workflows/android.yml', 'utf8');
if (!androidWorkflow.includes('run: bash scripts/validate.sh browser-install --with-deps')) {
  errors.push('Android CI must use the shared browser dependency installation');
}
const browserDependencies = validation.match(/^\s*python -m pip install ([^\r\n]+)/m);
if (!browserDependencies) {
  errors.push('Android CI must declare pinned browser test dependencies');
} else {
  for (const dependency of browserDependencies[1].trim().split(/\s+/)) {
    if (!/^[A-Za-z0-9._-]+==[0-9][A-Za-z0-9._-]*$/.test(dependency) ||
        !development.includes(dependency)) {
      errors.push('docs/development.md must document the CI browser dependency pin: ' + dependency);
    }
  }
}

// Validate the real paths declared by the canonical architecture ownership map.
const architecture = readFileSync('ARCHITECTURE.md', 'utf8');
const ownedPaths = [...architecture.matchAll(/^\|\s*`([^`]+\/)`\s*\|/gm)].map((match) => match[1]);
if (ownedPaths.length < 5) errors.push('ARCHITECTURE.md has no usable module ownership table');
for (const ownedPath of ownedPaths) {
  if (!existsSync(ownedPath)) {
    errors.push(`ARCHITECTURE.md describes missing module path: ${ownedPath}`);
  }
}

// Guard the static JavaScript astronomy import boundary without a new parser or
// dependency. The browser bridge remains in astro/runtime.mjs by design.
for (const filename of readdirSync('astro').filter((name) => name.endsWith('.mjs'))) {
  const source = readFileSync('astro/' + filename, 'utf8');
  for (const match of source.matchAll(/^\s*import\s+(?:[^'"\n]*?\s+from\s+)?['"]([^'"]+)['"]/gm)) {
    const specifier = match[1];
    if (specifier === 'astronomy-engine') continue;
    if (!specifier.startsWith('./') || specifier.includes('..') ||
        !specifier.endsWith('.mjs') || !existsSync(resolve('astro', specifier))) {
      errors.push('astro/' + filename + ' imports outside the engine boundary: ' + specifier);
    }
  }
}

const standardsWorkflow = readFileSync('.github/workflows/repository-standards.yml', 'utf8');
if (!standardsWorkflow.includes('run: bash scripts/validate.sh standards') ||
    !validation.includes('node scripts/check-repository-standards.mjs') ||
    !standardsWorkflow.includes('PR_TITLE:')) {
  errors.push('Repository-standards CI must run this gate with the PR title');
}

// Guard the presence of the native GitHub workflow entry points without a new dependency.
for (const filename of [
  '.github/ISSUE_TEMPLATE/bug.yml',
  '.github/ISSUE_TEMPLATE/feature.yml',
  '.github/ISSUE_TEMPLATE/maintenance.yml',
  '.github/ISSUE_TEMPLATE/config.yml',
  '.github/pull_request_template.md',
]) {
  if (!existsSync(filename) || !readFileSync(filename, 'utf8').trim()) {
    errors.push('Missing project management template: ' + filename);
  }
}
if (!readFileSync('CONTRIBUTING.md', 'utf8').includes('docs/project-management.md')) {
  errors.push('CONTRIBUTING.md must link the project management policy');
}

const title = process.env.PR_TITLE ?? '';
const conventional = /^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([a-z0-9._/-]+\))?!?: .+/;
if (title && !conventional.test(title)) {
  errors.push('Pull request title must follow Conventional Commits');
}

if (errors.length > 0) {
  for (const error of errors) console.error(`ERROR: ${error}`);
  process.exitCode = 1;
} else {
  console.log('Repository documentation, links and contribution conventions: PASS');
}
