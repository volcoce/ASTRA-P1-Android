import test from 'node:test';
import assert from 'node:assert/strict';
import { eventRequest, request, validateIssue, sync } from '../scripts/update-project-status.mjs';

const repo = { full_name: 'volcoce/Astra' };
const url = 'https://github.com/volcoce/Astra/issues/52';
const open = { number: 52, html_url: url, state: 'open', state_reason: null };
const event = {
  repository: repo, action: 'created', issue: { number: 52 },
  comment: { user: { login: 'volcoce' }, body: '/board in-progress' },
};

test('exact owner command only, no PR comments or other repositories', () => {
  assert.deepEqual(eventRequest(event, 'issue_comment', 'volcoce'), request(52, 'in-progress'));
  assert.equal(eventRequest(event, 'issue_comment', 'other'), null);
  assert.equal(eventRequest({ ...event, issue: { number: 82, pull_request: {} } }, 'issue_comment', 'volcoce'), null);
  assert.equal(eventRequest({ ...event, repository: { full_name: 'other/Astra' } }, 'issue_comment', 'volcoce'), null);
  assert.equal(eventRequest({ ...event, comment: { ...event.comment, body: '/board done\nextra' } }, 'issue_comment', 'volcoce'), null);
  assert.equal(eventRequest({ ...event, comment: { ...event.comment, user: { login: 'other' } } }, 'issue_comment', 'volcoce'), null);
  assert.throws(() => request('52;echo bad', 'done'));
  assert.throws(() => request(52, 'unknown'));
});

test('manual dispatch only from main and owner', () => {
  const e = { repository: repo, inputs: { issue: '52', status: 'blocked' } };
  assert.deepEqual(eventRequest(e, 'workflow_dispatch', 'volcoce', 'refs/heads/main'), request(52, 'blocked'));
  assert.equal(eventRequest(e, 'workflow_dispatch', 'volcoce', 'refs/heads/feature'), null);
});

test('Done requires completed closure; active states require open issue', () => {
  validateIssue(open, 'In Progress', '52');
  assert.throws(() => validateIssue(open, 'Done', '52'));
  assert.throws(() => validateIssue({ ...open, state: 'closed', state_reason: 'not_planned' }, 'Done', '52'));
  assert.throws(() => validateIssue({ ...open, state: 'closed', state_reason: 'completed' }, 'Ready', '52'));
  validateIssue({ ...open, state: 'closed', state_reason: 'completed' }, 'Done', '52');
  assert.throws(() => validateIssue({ ...open, pull_request: {} }, 'Ready', '52'));
});

function mock({ initial = 'Ready', missing = false, incomplete = false, verify = true } = {}) {
  const calls = [];
  let status = initial;
  const command = args => {
    calls.push(args);
    switch (args[0] + ' ' + args[1]) {
      case 'api repos/volcoce/Astra/issues/52': return open;
      case 'project view': return { id: 'P', title: 'ASTRA', number: 2 };
      case 'project field-list': return { fields: [{ id: 'F', name: 'Status', options: [{ id: 'O', name: 'In Progress' }] }] };
      case 'project item-list': return {
        totalCount: incomplete ? 2 : missing ? 0 : 1,
        items: missing ? [] : [{ id: 'I', content: { url }, status }],
      };
      case 'project item-edit':
        if (verify) status = 'In Progress';
        return {};
      default: throw Error('Unexpected command');
    }
  };
  return { command, calls };
}

test('dry-run, exact mutation, idempotency, and verification', () => {
  const change = request(52, 'in-progress');
  const { command, calls } = mock();
  assert.equal(sync(change, false, command).result, 'dry-run');
  assert.ok(!calls.some(a => a[1] === 'item-edit'));
  assert.equal(sync(change, true, command).result, 'verified');
  assert.deepEqual(calls.find(a => a[1] === 'item-edit'), [
    'project', 'item-edit', '--id', 'I', '--project-id', 'P', '--field-id', 'F',
    '--single-select-option-id', 'O', '--format', 'json',
  ]);
  assert.equal(sync(change, true, command).result, 'unchanged');
  assert.equal(calls.filter(a => a[1] === 'item-edit').length, 1);
});

test('refuses missing card, incomplete listing and unverifiable change', () => {
  const change = request(52, 'in-progress');
  for (const settings of [{ missing: true }, { incomplete: true }]) {
    const { command, calls } = mock(settings);
    assert.throws(() => sync(change, true, command));
    assert.ok(!calls.some(a => a[1] === 'item-edit'));
  }
  assert.throws(() => sync(change, true, mock({ verify: false }).command));
});
