import { existsSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';

const requiredDocuments = [
  'README.md',
  'AGENTS.md',
  'CONTRIBUTING.md',
  'ARCHITECTURE.md',
  'SECURITY.md',
];
const errors = [];

for (const filename of requiredDocuments) {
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
