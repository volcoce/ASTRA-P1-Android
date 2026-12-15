import test from 'node:test';
import assert from 'node:assert/strict';
import { eventRequest, request, validateIssue, sync, referencedIssues, trustedPull, lifecyclePlan, acceptanceComplete, lifecycle, reconcile } from '../scripts/update-project-status.mjs';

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


function mock({ initial = 'Ready', missing = false, archived = false, incomplete = false,
  verify = true, viewer = 'volcoce', error = false } = {}) {
  const calls = [];
  let status = initial;
  const command = args => {
    calls.push(args);
    if (args[1] === 'repos/volcoce/Astra/issues/52') return open;
    assert.equal(args[1], 'graphql');
    const query = args.find(a => a.startsWith('query='));
    if (query.startsWith('query=mutation')) {
      if (verify) status = 'In Progress';
      return { data: { updateProjectV2ItemFieldValue: { projectV2Item: { id: 'I' } } } };
    }
    assert.ok(query.includes('user(login: $owner)'));
    assert.ok(args.includes('owner=volcoce'));
    assert.ok(args.includes('number=2'));
    if (error) return { errors: [{ message: 'Forbidden' }] };
    return { data: {
      viewer: { login: viewer },
      user: { login: 'volcoce', projectV2: {
        id: 'P', title: 'ASTRA', number: 2,
        fields: {
          pageInfo: { hasNextPage: false },
          nodes: [{ id: 'F', name: 'Status', options: [{ id: 'O', name: 'In Progress' }] }],
        },
        items: {
          pageInfo: { hasNextPage: incomplete },
          totalCount: missing ? 0 : 1,
          nodes: missing ? [] : [{
            id: 'I', isArchived: archived, content: { url },
            fieldValueByName: { name: status, optionId: status === 'In Progress' ? 'O' : 'R' },
          }],
        },
      } },
    } };
  };
  return { command, calls };
}

const writes = calls => calls.filter(a => a.some(v => v.startsWith('query=mutation')));

test('dry-run, exact mutation, idempotency, and verification', () => {
  const change = request(52, 'in-progress');
  const { command, calls } = mock();
  assert.equal(sync(change, false, command).result, 'dry-run');
  assert.equal(writes(calls).length, 0);
  assert.equal(sync(change, true, command).result, 'verified');
  assert.deepEqual(writes(calls)[0].slice(4), [
    '-f', 'project=P', '-f', 'item=I', '-f', 'field=F', '-f', 'option=O',
  ]);
  assert.equal(sync(change, true, command).result, 'unchanged');
  assert.equal(writes(calls).length, 1);
});

test('refuses missing, archived, incomplete, forbidden or wrong-owner project and unverifiable change', () => {
  const change = request(52, 'in-progress');
  for (const settings of [{ missing: true }, { archived: true }, { incomplete: true },
    { viewer: 'other' }, { error: true }]) {
    const { command, calls } = mock(settings);
    assert.throws(() => sync(change, true, command));
    assert.equal(writes(calls).length, 0);
  }
  assert.throws(() => sync(change, true, mock({ verify: false }).command));
});

const pull = {
  user: { login: 'volcoce' }, head: { repo }, base: { repo, ref: 'main' },
  body: 'Refs #52, #23.', state: 'open', draft: false,
};
test('explicit non-closing references and trusted PR only', () => {
  assert.deepEqual(referencedIssues(pull.body), ['52', '23']);
  assert.deepEqual(referencedIssues('Refs #52 and #23\nFixes #37\nMention #50'), ['52', '23']);
  assert.deepEqual(referencedIssues('Example Refs #52\nRefs #0\nRefs #52 extra'), []);
  assert.equal(trustedPull(pull), true);
  assert.equal(trustedPull({ ...pull, head: { repo: { full_name: 'fork/Astra' } } }), false);
  assert.equal(trustedPull({ ...pull, user: { login: 'other' } }), false);
});
test('draft, review, multiple PRs, partial merge and explicit blockers', () => {
  assert.equal(lifecyclePlan(open, 'Backlog', [{ ...pull, draft: true }]).status, 'In Progress');
  assert.equal(lifecyclePlan(open, 'In Progress', [pull]).status, 'In Review');
  assert.equal(lifecyclePlan(open, 'In Review', [pull, { ...pull, draft: true }]).status, 'In Review');
  assert.equal(lifecyclePlan(open, 'In Review', [], { finishedPull: true }).status, 'In Progress');
  assert.equal(lifecyclePlan(open, 'Blocked', [pull]).status, null);
  assert.equal(lifecyclePlan(open, 'Ready', []).status, null);
  assert.equal(lifecyclePlan(open, 'Done', []).status, 'Ready');
  assert.equal(lifecyclePlan(open, null, []).status, 'Backlog');
});
test('automatic Done requires completed issue and checked acceptance, not merge', () => {
  const closed = { ...open, state: 'closed', state_reason: 'completed', body: '- [x] verified' };
  assert.equal(acceptanceComplete(closed), true);
  assert.equal(lifecyclePlan(closed, 'In Review', []).status, 'Done');
  for (const issue of [{ ...closed, body: '- [x] verified\n- [ ] pending' },
    { ...closed, body: 'no checklist' }, { ...closed, state_reason: 'not_planned' },
    { ...closed, state_reason: 'duplicate' }]) {
    assert.equal(lifecyclePlan(issue, 'In Review', []).status, null);
  }
  assert.equal(lifecyclePlan({ ...closed, state: 'open' }, 'In Review', [], { finishedPull: true }).status, 'In Progress');
});
test('lifecycle events are owner-only and target trusted base, audit never applies', () => {
  const e = { repository: repo, action: 'opened', pull_request: pull };
  assert.deepEqual(lifecycle(e, 'pull_request', 'volcoce', 'refs/heads/main'),
    { numbers: ['52','23'], finishedPull: false, apply: true });
  assert.equal(lifecycle(e, 'pull_request', 'other', 'refs/heads/main'), null);
  assert.equal(lifecycle(e, 'pull_request_target', 'volcoce', 'refs/heads/main'), null);
  assert.equal(lifecycle({ ...e, pull_request: { ...pull, base: { repo, ref: 'feature' } } },
    'pull_request', 'volcoce', 'refs/pull/90/merge'), null);
  assert.deepEqual(lifecycle({ ...e, action: 'closed' }, 'pull_request', 'volcoce', 'refs/heads/main'),
    { numbers: ['52','23'], finishedPull: true, apply: true });
  assert.equal(lifecycle({ ...e, pull_request: { ...pull, head: { repo: { full_name: 'fork/Astra' } } } },
    'pull_request', 'volcoce', 'refs/heads/main'), null);
  const audit = { ...event, issue: { number: 23 }, comment: { user: { login: 'volcoce' }, body: '/board audit' } };
  assert.deepEqual(lifecycle(audit, 'issue_comment', 'volcoce'), { all: true, apply: false });
  assert.equal(lifecycle({ ...audit, issue: { number: 52 } }, 'issue_comment', 'volcoce'), null);
});
test('whole-board audit preserves explicit decisions and never writes', () => {
  const { command, calls } = mock({ initial: 'Ready' });
  const result = reconcile({ all: true, apply: false }, args => {
    if (args[1].startsWith('repos/' + repo.full_name + '/pulls?')) return [[pull]];
    if (args[1].startsWith('repos/' + repo.full_name + '/issues?')) return [[open]];
    const response = command(args);
    const fields = response.data?.user?.projectV2?.fields?.nodes;
    if (fields) fields[0].options = ['Backlog','Ready','In Progress','In Review','Blocked','Done'].map(name => ({ name,id:name }));
    return response;
  });
  assert.equal(result.length, 1);
  assert.equal(result[0].to, 'In Review');
  assert.equal(writes(calls).length, 0);
});

test('automatic writes recheck the live status and acceptance before mutation', () => {
  const change = request(52, 'in-progress');
  const { command, calls } = mock({ initial: 'Blocked' });
  assert.equal(sync(change, true, command, { from: 'Ready' }).result, 'conflict');
  assert.equal(writes(calls).length, 0);
  const closed = { ...open, state: 'closed', state_reason: 'completed', body: '- [ ] still pending' };
  const unchecked = args => args[1] === 'repos/volcoce/Astra/issues/52' ? closed : command(args);
  assert.throws(() => sync(request(52, 'done'), true, unchecked, { from: 'Ready', requireChecked: true }), /checklist changed/);
  assert.equal(writes(calls).length, 0);
});
test('editing a PR reference includes the former card for reconciliation', () => {
  const changed = { repository: repo, action: 'edited', pull_request: { ...pull, body: 'Refs #23.' },
    changes: { body: { from: 'Refs #52, #23.' } } };
  const context = lifecycle(changed, 'pull_request', 'volcoce', 'refs/heads/main');
  assert.deepEqual(context.numbers, ['23', '52']);
  assert.deepEqual(context.removed, ['52']);
  assert.equal(lifecyclePlan(open, 'In Review', [changed.pull_request], { removedReference: true }).status, 'In Progress');
});
