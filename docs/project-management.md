# Project management

GitHub Issues, Pull Requests, Projects and Actions are the project record. This document owns their conventions. [CONTRIBUTING.md](../CONTRIBUTING.md) owns engineering and review rules. Do not maintain a parallel roadmap or a second backlog.

## Work items and ownership

Use one issue per independently verifiable outcome. Use a parent issue for a multi-step objective and link child issues with native sub-issues where available, or explicit references otherwise. Do not close a parent just because one implementation PR merges.

Use the issue forms for bug reports, features and maintenance. Each actionable issue states the objective or actual/expected behavior, scope, acceptance criteria, dependencies and evidence. Assign a single accountable maintainer before work starts; the assignee coordinates work. Leave untriaged proposals unassigned rather than inventing ownership. Use synthetic data in evidence; follow [SECURITY.md](../SECURITY.md) for private vulnerability reports.

Use native issue types (Bug, Feature, Task) if supported by the repository owner; otherwise use the existing labels and issue form. Use the existing bug, enhancement, documentation, accessibility, question, help wanted and good first issue labels as applicable. Preserve GitHub's duplicate, invalid and wontfix dispositions; close with a reason and link duplicates. Do not duplicate Status in labels.

## One project board

Use the existing [ASTRA Project](https://github.com/users/volcoce/projects/2) for the repository. Maintain the native Title, Assignees, Status, Labels, Milestone, Type, Linked pull requests and Sub-issues progress fields. The project is the source of truth for Status; the repository issue owns scope, assignee and acceptance criteria. Repository milestones group deliverable outcomes, not arbitrary sprint dates. Do not introduce a custom priority field or priority codes; select the next actionable work by impact, dependencies and blockers.

| Status | Meaning |
| --- | --- |
| Backlog | Not yet selected or scoped |
| Ready | Scoped, acceptance criteria clear, no unresolved prerequisite |
| In Progress | Work has started and an owner is accountable |
| In Review | Implementation or evidence is awaiting review |
| Blocked | Work cannot proceed; record the reason and next unblock action |
| Done | All acceptance criteria verified, evidence linked, issue closed |

Maintain three views: [Backlog](https://github.com/users/volcoce/projects/2/views/1) (table), [Board](https://github.com/users/volcoce/projects/2/views/2) (grouped by Status), and [Milestones](https://github.com/users/volcoce/projects/2/views/3) (table grouped by Milestone). Use a roadmap with dates only when actual dates have been agreed.

### Native automation

- Auto-add to project: repository `volcoce/Astra`, filter `is:issue is:open`.
- Auto-add sub-issues to project: enabled.
- Item added to project: initialize issues in Backlog.
- Item reopened: move issues to Ready.
- Keep Item closed, Auto-close issue, Pull request merged, Pull request linked to issue, review-driven status workflows, Auto-archive items and Sync with issue status disabled. Do not infer completion from a merge or closure reason alone.

Update status from trusted lifecycle evidence and explicit maintainer decisions. Preserve Blocked until deliberately unblocked. Mark accepted completed work Done only after issue closure as completed; automatic Done additionally requires a nonempty, fully checked task checklist. Do not treat duplicates or abandoned work as successful delivery. The Project status and issue state are intentionally independent. Keep PRs linked to issues rather than creating duplicate draft cards.


### Lifecycle and explicit status synchronization

The project remains the source of truth. The [status command](../scripts/update-project-status.mjs) makes a deliberate status decision repeatable without drag-and-drop. It is not a second status database. It queries the user-owned ProjectV2 directly via GitHub GraphQL, verifies the token's owner, project identity and live Status options, accepts only existing unarchived ASTRA issue cards, defaults to dry run, and verifies a write. The initial GitHub CLI generic owner lookup returned `unknown owner type` in the first live run; direct user lookup avoids resolving an unrelated organization and exposes GraphQL authorization failures. No additional permission is requested. The bounded query refuses incomplete listings above 100 fields or cards; add pagination before expanding that limit. It never changes issue state, creates cards, adds PR cards or moves abandoned/duplicate issues to Done. Before requesting Done, verify acceptance criteria, evidence and completed issue closure according to this policy.

From an authenticated GitHub CLI session with project access:

```bash
node scripts/update-project-status.mjs 52 in-progress
node scripts/update-project-status.mjs 52 in-progress --apply
```

The [Project Status Sync workflow](../.github/workflows/project-status-sync.yml) accepts exact owner-authored issue comments, for example `/board in-progress`, or an owner-only manual dispatch on main. Allowed keys: backlog, ready, in-progress, in-review, blocked, done. Ordinary comments, PR comments, non-owner commands and other repositories are ignored.

Lifecycle policy:
- A same-repository, owner-authored PR targeting main with a standalone non-closing `Refs #52` line moves the issue to In Progress while draft and In Review when ready. Multiple PRs are evaluated together; any ready PR takes precedence.
- When a PR ends or its explicit reference is removed, an open issue returns to In Progress if no other active PR remains. A merge alone never marks Done or closes an issue.
- Closed-as-completed issues with a nonempty fully checked task checklist move to Done. Other closures are reported for manual disposition. Reopened issues without active PRs become Ready. Blocked is preserved for open issues until an explicit maintainer command unblocks them.
- No assignment-only or branch-name inference. Unrelated backlog and ready decisions are preserved. Missing statuses initialize to Backlog; open Done cards are corrected.
- A push changing this workflow or its policy script/tests on main, and a daily scheduled run, reconcile all existing active cards against live issues and open PRs. Exact owner comment `/board audit` on #23 produces a read-only inventory; `/board reconcile` applies safe transitions. Equivalent manual dispatch modes are available. Missing cards, archived and non-issue items, and incomplete closures are reported, not created, deleted or silently accepted. Manual evidence-review statuses without an active PR are preserved on whole-board reconciliation.

Automated writes re-read the live status and skip a detected conflict with a newer maintainer decision; automatic Done rechecks the issue checklist before mutation. GitHub does not expose a compare-and-swap status mutation, so this is not an atomic lock.

Every privileged job uses only the trusted main checkout; no PR head checkout or shell interpolation of comment text. PR lifecycle uses the ordinary pull_request event restricted to same-repository owner-authored PRs targeting main. Fork and non-owner events are rejected before the secret-bearing step. The workflow definition itself is taken from the PR event revision; this assumes repository write access remains trusted, as for other repository Actions secrets. Do not grant untrusted collaborators write access or enable secrets for fork workflows. The previous pull_request_target event produced startup failures without jobs in runs 49626286706 and 49626515651; the exact startup cause was unavailable. The existing project credential and four native workflows remain unchanged. No issue state or repository protections are changed by the script.

Activation requires owner setup after review and merge: create a dedicated authorized user-project credential following [GitHub's Projects automation guidance](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/automating-projects-using-actions), with project write and private repository read access (the documented classic PAT route uses project and repo scopes; these are broad, review the scope/expiry before choosing it). Store it directly as the repository Actions secret `ASTRA_PROJECT_TOKEN`; never paste the token into chat, issues, code or logs. The default repository GITHUB_TOKEN does not have personal project access. A missing secret causes a clear failure on a valid command, not a claimed update. No token or permissions are provisioned by this PR. Test an owner-approved real transition and verify the Board before declaring activation complete. Revoke the credential and disable the workflow to stop automatic updates. The local CLI command remains available without the Actions secret.

## Delivery and traceability

Reference the issue in each PR (for example `Refs #23`). For umbrella issues, incomplete work and physical validation, use non-closing references only. Do not attach a closing Development link or use closing keywords for those issues, including in commit messages.

A manually linked pull request can automatically close the linked issue when merged into the default branch, even without a closing keyword. This repository-level behavior is independent of the Project's status workflows. Use an explicit Development link or a closing keyword only for a narrowly scoped issue when closure on merge is intended, all acceptance criteria are satisfied by that merge, and no required validation remains outstanding. Before merging, inspect the linked issues and remove any unintended closing associations. Verify the native Linked pull requests field where such an association is appropriate; a cross-reference alone does not establish a native closing link. See [GitHub's linking documentation](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue) and [repository auto-closing settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/managing-auto-closing-issues).

Follow the [contribution rules](../CONTRIBUTING.md), including current checks and protected main. Record the tested SHA, commands, results, links to Actions, artifact digests when applicable, remaining limitations and rollback considerations. Use PASS, FAIL, NOT TESTED; green CI does not establish physical-device validation or release approval.

Close an issue only after every acceptance criterion is verified or explicitly dispositioned, evidence is linked and follow-up work has its own issue. Confirm post-merge CI when required. An umbrella closes only when all required outcomes are completed. Maintain the issue checklist as the delivery record.

## External configuration checklist

Repository files cannot themselves configure user-owned GitHub Projects, milestone objects, issue types or labels. Review existing configuration first and reconcile rather than create duplicates. Verify actual project link, fields, option names, views, native workflow settings, repository linkage and current issue memberships. Group work by its actual deliverable scope, not merely its parent issue. Repository Cleanup, Standardization and Maintainability owns repository engineering; Quality Assurance and Release Readiness owns validation evidence; UI/UX and Accessibility Refinement owns product interface improvements. Keep cross-milestone dependencies explicit. Assign no invented due dates; scope later Rust integration separately. Review milestone, assignee, labels, native type and Project status at creation and before closure. Verify a real issue-to-PR-to-CI trace and status transitions before marking setup complete. Record evidence in #35. Do not change visibility, permissions, protection or release settings as part of this phase.
