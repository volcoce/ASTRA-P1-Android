// Deliberate and lifecycle status updates for the one ASTRA project. No issue mutations.
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const owner = 'volcoce';
const repo = 'volcoce/Astra';
const project = '2';
const statuses = new Map([
  ['backlog', 'Backlog'], ['ready', 'Ready'], ['in-progress', 'In Progress'],
  ['in-review', 'In Review'], ['blocked', 'Blocked'], ['done', 'Done'],
]);

export function request(number, key) {
  const issue = String(number);
  if (!/^[1-9]\d*$/.test(issue) || !Number.isSafeInteger(Number(issue)) || !statuses.has(key)) {
    throw Error('Expected issue number and backlog|ready|in-progress|in-review|blocked|done');
  }
  return { issue, status: statuses.get(key) };
}

export function eventRequest(event, name, actor, ref) {
  if (actor !== owner || event.repository?.full_name !== repo) return null;
  if (name === 'issue_comment') {
    if (event.action !== 'created' || event.comment?.user?.login !== owner ||
        event.issue?.pull_request || !event.issue?.number) return null;
    const match = /^\/board (backlog|ready|in-progress|in-review|blocked|done)$/.exec(event.comment.body.trim());
    return match ? request(event.issue.number, match[1]) : null;
  }
  if (name === 'workflow_dispatch' && ref === 'refs/heads/main') {
    return request(event.inputs.issue, event.inputs.status);
  }
  return null;
}

export function validateIssue(issue, status, number) {
  if (issue.pull_request || issue.number !== Number(number) ||
      issue.html_url !== 'https://github.com/' + repo + '/issues/' + number) {
    throw Error('Not an ASTRA issue');
  }
  if (status === 'Done') {
    if (issue.state !== 'closed' || issue.state_reason !== 'completed') {
      throw Error('Done requires an issue already closed as completed after acceptance');
    }
  } else if (issue.state !== 'open') {
    throw Error('Only open issues can receive an active status');
  }
}

function gh(args) {
  return JSON.parse(execFileSync('gh', args, { encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 }));
}

// Query a user-owned project directly. The generic gh project commands
// resolve both User and Organization, which can hide authorization errors.
const projectQuery = `query($owner: String!, $number: Int!) {
  viewer { login }
  user(login: $owner) {
    login
    projectV2(number: $number) {
      id title number
      fields(first: 100) {
        pageInfo { hasNextPage }
        nodes { ... on ProjectV2SingleSelectField { id name options { id name } } }
      }
      items(first: 100) {
        totalCount
        pageInfo { hasNextPage }
        nodes {
          id isArchived
          content { ... on Issue { url } }
          fieldValueByName(name: "Status") {
            ... on ProjectV2ItemFieldSingleSelectValue { name optionId }
          }
        }
      }
    }
  }
}`;

const editMutation = `mutation($project: ID!, $item: ID!, $field: ID!, $option: String!) {
  updateProjectV2ItemFieldValue(input: {
    projectId: $project, itemId: $item, fieldId: $field,
    value: { singleSelectOptionId: $option }
  }) { projectV2Item { id } }
}`;

function graph(command, query, variables) {
  const args = ['api', 'graphql', '-f', 'query=' + query];
  for (const [key, value] of Object.entries(variables)) {
    args.push(typeof value === 'number' ? '-F' : '-f', key + '=' + value);
  }
  const response = command(args);
  if (response.errors?.length || !response.data) {
    throw Error('GitHub GraphQL request failed; verify token account and project access');
  }
  return response.data;
}

function readProject(command) {
  const data = graph(command, projectQuery, { owner, number: Number(project) });
  const p = data.user?.projectV2;
  if (data.viewer?.login !== owner || data.user?.login !== owner ||
      p?.title !== 'ASTRA' || p.number !== Number(project) || !p.id) {
    throw Error('Unexpected project or token owner; verify account and project access');
  }
  if (!Array.isArray(p.fields?.nodes) || p.fields.pageInfo?.hasNextPage !== false ||
      !Array.isArray(p.items?.nodes) || p.items.pageInfo?.hasNextPage !== false ||
      p.items.totalCount !== p.items.nodes.length) {
    throw Error('Project listing incomplete; no change made');
  }
  return p;
}

export function sync(change, apply, command = gh, guard = null) {
  const { issue: number, status } = change;
  const issue = command(['api', 'repos/' + repo + '/issues/' + number]);
  validateIssue(issue, status, number);
  if (guard?.requireChecked && !acceptanceComplete(issue)) {
    throw Error('Acceptance checklist changed; automatic Done refused');
  }
  const p = readProject(command);
  const field = p.fields.nodes.find(f => f?.name === 'Status');
  const option = field?.options?.find(o => o.name === status);
  if (!field?.id || !option?.id) throw Error('Expected Status option missing');
  const matches = p.items.nodes.filter(i => i?.content?.url === issue.html_url);
  if (matches.length > 1) throw Error('Duplicate project items');
  const item = matches[0];
  if (!item || item.isArchived !== false) {
    throw Error('Issue not found on active project; verify membership or native auto-add first');
  }
  if (!item.id) throw Error('Missing item ID');
  if (item.fieldValueByName?.optionId === option.id) return { result: 'unchanged', number, status };
  if (guard && (item.fieldValueByName?.name ?? null) !== guard.from) {
    return { result: 'conflict', number, status: item.fieldValueByName?.name ?? null, reason: 'live status changed after planning; preserve newer decision' };
  }
  if (!apply) return { result: 'dry-run', number, from: item.fieldValueByName?.name ?? null, status };
  const mutation = graph(command, editMutation, {
    project: p.id, item: item.id, field: field.id, option: option.id,
  });
  if (mutation.updateProjectV2ItemFieldValue?.projectV2Item?.id !== item.id) {
    throw Error('Unexpected status mutation response; inspect the project');
  }
  const verified = readProject(command);
  if (verified.id !== p.id || !verified.items.nodes.some(i =>
    i?.id === item.id && i.isArchived === false && i.content?.url === issue.html_url &&
    i.fieldValueByName?.optionId === option.id && i.fieldValueByName?.name === status)) {
    throw Error('Status write could not be verified; inspect the project');
  }
  return { result: 'verified', number, status };
}


// Only explicit, non-closing references on an owner-authored same-repository
// PR may drive an issue card. Free-form mentions, branches and assignees are
// not evidence of work starting. Never execute PR code in a privileged job.
export function referencedIssues(body) {
  const result = new Set();
  for (const line of String(body ?? '').split(/\r?\n/)) {
    const match = /^Refs\s+(#\d+(?:(?:\s*,\s*|\s+and\s+)#\d+)*)\.?\s*$/i.exec(line.trim());
    if (!match) continue;
    for (const number of match[1].matchAll(/#(\d+)/g)) {
      if (/^[1-9]\d*$/.test(number[1]) && Number.isSafeInteger(Number(number[1]))) result.add(number[1]);
    }
  }
  return [...result];
}

export function trustedPull(pr) {
  return pr?.user?.login === owner && pr.head?.repo?.full_name === repo &&
    pr.base?.repo?.full_name === repo && pr.base?.ref === 'main';
}

export function acceptanceComplete(issue) {
  const checks = String(issue.body ?? '').split(/\r?\n/)
    .map(line => /^\s*[-*+]\s+\[([ xX])\]\s+/.exec(line))
    .filter(Boolean);
  return checks.length > 0 && checks.every(match => match[1].toLowerCase() === 'x');
}

export function lifecyclePlan(issue, current, pulls, context = {}) {
  const number = String(issue.number);
  if (issue.state === 'closed') {
    if (issue.state_reason === 'completed' && acceptanceComplete(issue)) {
      return { status: 'Done', reason: 'completed closure with checked acceptance' };
    }
    return { status: null, reason: 'closed without verified completion; inspect, do not mark Done' };
  }
  if (issue.state !== 'open') throw Error('Unexpected issue state');
  if (current === 'Blocked') return { status: null, reason: 'preserve explicit blocker' };
  const relevant = pulls.filter(pr => trustedPull(pr) && pr.state === 'open' &&
    referencedIssues(pr.body).includes(number));
  if (relevant.some(pr => pr.draft === false)) {
    return { status: 'In Review', reason: 'open non-draft implementation PR' };
  }
  if (relevant.some(pr => pr.draft === true)) {
    return { status: 'In Progress', reason: 'open draft implementation PR' };
  }
  if (context.finishedPull || context.removedReference) return { status: 'In Progress', reason: 'PR ended or reference removed; issue remains open' };
  if (current === 'Done' || context.reopened) return { status: 'Ready', reason: 'open/reopened issue without an active PR' };
  if (current === null) return { status: 'Backlog', reason: 'missing initial status' };
  return { status: null, reason: 'preserve deliberate status; no lifecycle evidence' };
}

function readAll(command, endpoint) {
  const pages = command(['api', endpoint, '--paginate', '--slurp']);
  if (!Array.isArray(pages) || !pages.every(Array.isArray)) throw Error('Incomplete API listing');
  return pages.flat();
}

export function lifecycle(event, name, actor, ref) {
  if (actor !== owner || event.repository?.full_name !== repo) return null;
  if (name === 'issue_comment' && !event.issue?.pull_request &&
      event.issue?.number === 23 && event.comment?.user?.login === owner && event.action === 'created') {
    const body = event.comment.body.trim();
    if (body === '/board audit' || body === '/board reconcile') {
      return { all: true, apply: body === '/board reconcile' };
    }
  }
  if (name === 'workflow_dispatch' && ref === 'refs/heads/main' &&
      ['audit', 'reconcile'].includes(event.inputs?.mode)) {
    return { all: true, apply: event.inputs.mode === 'reconcile' };
  }
  if ((name === 'push' || name === 'schedule') && ref === 'refs/heads/main') {
    return { all: true, apply: true };
  }
  if (name === 'issues' && ['closed', 'reopened'].includes(event.action) && !event.issue?.pull_request) {
    return { numbers: [String(event.issue.number)], reopened: event.action === 'reopened', apply: true };
  }
  if (name === 'pull_request_target' && trustedPull(event.pull_request) &&
      ['opened', 'reopened', 'ready_for_review', 'converted_to_draft', 'synchronize', 'edited', 'closed'].includes(event.action)) {
    const numbers = referencedIssues(event.pull_request.body);
    const removed = event.action === 'edited' ? referencedIssues(event.changes?.body?.from)
      .filter(number => !numbers.includes(number)) : [];
    return { numbers: [...numbers, ...removed], finishedPull: event.action === 'closed',
      ...(removed.length ? { removed } : {}), apply: true };
  }
  return null;
}

export function reconcile(context, command = gh) {
  const p = readProject(command);
  const pulls = readAll(command, 'repos/' + repo + '/pulls?state=open&per_page=100');
  const issues = readAll(command, 'repos/' + repo + '/issues?state=all&per_page=100')
    .filter(i => !i.pull_request);
  const byUrl = new Map(issues.map(i => [i.html_url, i]));
  const field = p.fields.nodes.find(f => f?.name === 'Status');
  if (!field?.id || ![...statuses.values()].every(s => field.options?.some(o => o.name === s))) {
    throw Error('Expected project Status options missing');
  }
  const plan = [];
  const seen = new Set();
  for (const item of p.items.nodes) {
    const issue = byUrl.get(item?.content?.url);
    if (!issue || item.isArchived !== false) {
      if (context.all) plan.push({ item: item.id, result: 'ignored', reason: 'archived, non-issue or outside repository' });
      continue;
    }
    const number = String(issue.number);
    if (!context.all && !context.numbers.includes(number)) continue;
    if (seen.has(number)) throw Error('Duplicate project items; no reconciliation writes made');
    seen.add(number);
    const current = item.fieldValueByName?.name ?? null;
    if (current !== null && ![...statuses.values()].includes(current)) throw Error('Unexpected status');
    const decision = lifecyclePlan(issue, current, pulls,
      { ...context, removedReference: context.removed?.includes(number) === true });
    plan.push({ number, from: current, to: decision.status ?? current, reason: decision.reason,
      result: decision.status && decision.status !== current ? 'pending' : 'unchanged' });
  }
  if (!context.all) for (const number of context.numbers) {
    if (!seen.has(number)) plan.push({ number, result: 'ignored', reason: 'no active issue card' });
  }
  if (context.all) for (const issue of issues) {
    if (issue.state === 'open' && !seen.has(String(issue.number))) {
      plan.push({ number: String(issue.number), result: 'ignored', reason: 'open issue missing active card; inspect native auto-add' });
    }
  }
  // Print all decisions before writing. Each write re-reads the live project
  // and issue, then verifies the result. No cards created or issues closed.
  console.log(JSON.stringify({ mode: context.apply ? 'reconcile' : 'audit', cards: p.items.totalCount, plan }));
  for (const entry of plan.filter(row => row.result === 'pending')) {
    if (!context.apply) continue;
    console.log(JSON.stringify(sync({ issue: entry.number, status: entry.to }, true, command,
      { from: entry.from, requireChecked: entry.to === 'Done' })));
  }
  return plan;
}

function main() {
  const args = process.argv.slice(2);
  const apply = args.at(-1) === '--apply';
  if (apply) args.pop();
  let change;
  if (args.length === 1 && args[0] === '--event') {
    const event = JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH, 'utf8'));
    const name = process.env.GITHUB_EVENT_NAME;
    const actor = process.env.GITHUB_ACTOR;
    const ref = process.env.GITHUB_REF;
    const context = lifecycle(event, name, actor, ref);
    if (context) {
      reconcile({ ...context, apply: apply && context.apply });
      return;
    }
    change = eventRequest(event, name, actor, ref);
    if (!change) {
      console.log('No authorized board command');
      return;
    }
  } else if (args.length === 2) {
    change = request(...args);
  } else {
    throw Error('Usage: node scripts/update-project-status.mjs ISSUE STATUS [--apply]');
  }
  console.log(JSON.stringify(sync(change, apply)));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main();
