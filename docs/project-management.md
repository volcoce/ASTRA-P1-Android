# Project management

GitHub Issues, Pull Requests, Projects and Actions are the project record. This document owns their conventions. [CONTRIBUTING.md](../CONTRIBUTING.md) owns engineering and review rules. Do not maintain a parallel roadmap or a second backlog.

## Work items and ownership

Use one issue per independently verifiable outcome. Use a parent issue for a multi-step objective and link child issues with native sub-issues where available, or explicit references otherwise. Do not close a parent just because one implementation PR merges.

Use the issue forms for bug reports, features and maintenance. Each actionable issue states the objective or actual/expected behavior, scope, acceptance criteria, dependencies and evidence. Assign a single accountable maintainer before work starts; the assignee coordinates work. Leave untriaged proposals unassigned rather than inventing ownership. Use synthetic data in evidence; follow [SECURITY.md](../SECURITY.md) for private vulnerability reports.

Use native issue types (Bug, Feature, Task) if supported by the repository owner; otherwise use the existing labels and issue form. Use the existing bug, enhancement, documentation, accessibility, question, help wanted and good first issue labels as applicable. Preserve GitHub's duplicate, invalid and wontfix dispositions; close with a reason and link duplicates. Do not duplicate Status or Priority in labels.

## One project board

Reuse the existing ASTRA Project if present; otherwise create one under the repository owner's account and link the repository. Use GitHub's built-in Title, Assignees, Status, Labels, Milestone and linked pull request fields. Add a single-select Priority field if missing. The project is the source of truth for Status and Priority; the repository issue owns scope, assignee and acceptance criteria. Repository milestones group deliverable outcomes, not arbitrary sprint dates.

| Status | Meaning |
| --- | --- |
| Backlog | Not yet selected or scoped |
| Ready | Scoped, acceptance criteria clear, no unresolved prerequisite |
| In Progress | Work has started and an owner is accountable |
| In Review | Implementation or evidence is awaiting review |
| Blocked | Work cannot proceed; record the reason and next unblock action |
| Done | All acceptance criteria verified, evidence linked, issue closed |

| Priority | Meaning |
| --- | --- |
| P0 | Critical safety, data loss, security, or release-blocking regression |
| P1 | Current milestone blocker or high-impact required work |
| P2 | Planned improvement with no immediate release blocker |
| P3 | Optional or exploratory work |

Triage priority by impact and dependency, not arrival date. Do not assign arbitrary deadlines. Keep a board grouped by Status, a backlog table sortable by Priority, and a milestone/roadmap view when milestones exist. Prefer native project workflows: auto-add new repository issues if available and initialize them in Backlog. Mark accepted completed issues Done; do not represent duplicates or abandoned work as successful delivery. Verify native workflow conditions before enabling automatic status changes. A merged PR is not proof that every linked issue is done. Update In Progress, In Review and Blocked deliberately. Keep PRs linked to issues rather than creating duplicate draft cards.

## Delivery and traceability

Reference the issue in each PR (for example Refs #23). Use a closing keyword only for a narrowly scoped issue whose complete acceptance criteria will be met by that merge; use a plain reference for umbrella issues and physical validation. Follow the [contribution rules](../CONTRIBUTING.md), including current checks and protected main. Record the tested SHA, commands, results, links to Actions, artifact digests when applicable, remaining limitations and rollback considerations. Use PASS, FAIL, NOT TESTED; green CI does not establish physical-device validation or release approval.

Close an issue only after every acceptance criterion is verified or explicitly dispositioned, evidence is linked and follow-up work has its own issue. Confirm post-merge CI when required. An umbrella closes only when all required outcomes are completed. Maintain the issue checklist as the delivery record.

## External configuration checklist

Repository files cannot themselves configure user-owned GitHub Projects, milestone objects, issue types or labels. Review existing configuration first and reconcile rather than create duplicates. Verify actual project link, fields, option names, views, native workflow settings, repository linkage and current issue memberships. For the maintenance milestone, group #23 and its remaining child work without an invented due date; keep later Rust integration in a distinct planned milestone only when scoped. Verify a real issue-to-PR-to-CI trace and status transitions before marking setup complete. Record evidence in #35. Do not change visibility, permissions, protection or release settings as part of this phase.
