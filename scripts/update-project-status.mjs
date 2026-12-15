// Deliberate status updates for the one ASTRA project. No issue mutations.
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

export function sync(change, apply, command = gh) {
  const { issue: number, status } = change;
  const issue = command(['api', 'repos/' + repo + '/issues/' + number]);
  validateIssue(issue, status, number);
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

function main() {
  const args = process.argv.slice(2);
  const apply = args.at(-1) === '--apply';
  if (apply) args.pop();
  let change;
  if (args.length === 1 && args[0] === '--event') {
    change = eventRequest(JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH, 'utf8')),
      process.env.GITHUB_EVENT_NAME, process.env.GITHUB_ACTOR, process.env.GITHUB_REF);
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
