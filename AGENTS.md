# ASTRA coding-agent working rules

Read [UI_ARCHITECTURE.md](UI_ARCHITECTURE.md) and [DESIGN.md](DESIGN.md) before making any UX or visual changes. The architecture specifies information hierarchy, navigation, components, states and accessibility; the design contract specifies visual identity. Both take precedence over generic templates. Read [README.md](README.md) for behavior and history.

- ASTRA is a functional chart-reading application, not a landing-page demo. Do not replace the existing user flows or remove functionality during cosmetic work.
- Respect P0/P1 information hierarchy: summary + quiet wheel on Mon ciel; separate Explorer, Comparer and Réglages destinations.
- Preserve astronomical longitudes, data precision behavior, birth-hour uncertainty, local storage format `astra-public-v1`, journal and graphic exports.
- Use existing HTML, vanilla JavaScript and CSS. Do not introduce a framework, remote analytics, icon kit, animation library or external fonts without a specific technical requirement.
- Avoid generic decorative gradients, needless cards, tiny interface text, fake precision and too many simultaneous controls.
- Keep accessibility and responsive behavior first-class: 320px viewport, keyboard/escape/focus, touch, reduced motion and labelled states.
- Test logic with `npm test`, syntax with `node --check app/src/main/assets/app.js`, browser interactions with `python tests/ui-smoke.py` in CI, and Android build/lint when relevant. Never claim physical device testing without performing it.
- For UX changes, describe the user problem, altered files, before/after effect, evidence and remaining limitations.
- External design-skill repositories are references; never execute their install scripts or copy their dependencies automatically.

## Codex orchestration

The primary Codex session is the orchestrator. Project agents are in .codex/agents/. Use them for independent investigations, focused implementation, QA and review, not for every trivial task. At most three subagents run concurrently. Prefer parallel read-only investigations; assign each editable file to exactly one writer (especially app.js, global CSS and workflows). The parent resolves overlaps, checks diffs and consolidates results. Agents must not push, merge, publish releases, change permissions or weaken tests without explicit owner approval.

During P0, prioritize stability over new modules (numerology, tarot, destiny matrix). Read the current branch and live CI before stating progress. Reproduce failures, preserve logs and artifacts, distinguish stale test assumptions, historical B6 audits and current application regressions. Use docs/p0-responsive.md and docs/css-b6-validation.md for their respective scope. Keep existing CSS layers, tokens and shared component ownership; do not introduce screen-specific workarounds. Test 320–1920 CSS px, light/dark, keyboard, touch and reduced motion. Check the actual workflow on the branch; run existing tests without changing assertions merely to pass. Use npm ci, npm run bundle, npm run lint:css, npm test and node --check app/src/main/assets/app.js; for UI changes use Playwright browser suites and the current responsive/final matrices when present. For Android follow the existing build/lint/signature workflow. Native device FPS and physical validation require actual device evidence. A green build alone is not a stable release. Report commit, commands, results, unresolved blockers and next action. See docs/codex-agents.md.
