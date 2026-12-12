# ASTRA — Codex agent team

Open the repository in Codex (local checkout or connected GitHub environment). Trust project configuration only after reviewing it. The root session coordinates the five specialist profiles; no service, API key, cron job or independent agent process is installed. Models and permissions inherit from the session; default reasoning is medium for the primary agent and low for spawned agents, subject to client support and explicit overrides. The project configuration caps concurrent spawned threads at two (in addition to the primary session). Profiles are project-scoped TOML files, not GitHub Copilot agents.

| Profile | Scope |
| --- | --- |
| astra_frontend | UI, shared components, CSS and browser interaction |
| astra_engine | Astronomical calculation and numerical correctness |
| astra_android | Native WebView, lifecycle, insets, keyboard and performance |
| astra_qa | Reproduction, CI logs, test design, failure artifacts |
| astra_reviewer | Independent read-only diff review and integration risks |

Typical workflow: parent checks branch and CI and works alone by default. For a complex task, use one specialist for a bounded independent investigation; reserve two concurrent specialists for major audits. Do not recursively delegate or repeat the same analysis. Assign a single writer per file and close specialists after their reports. Run focused local tests and preserve full required CI checks; use an independent review when its value justifies the extra work. Parent runs integrated checks and requests merge only after required gates pass. Reviewer reports severity, file/line, reproduction and impact; no direct edits. QA may edit tests only when expressly assigned, with proof that the test continues to protect the intended behavior. Never use live personal data in fixtures. Do not merge a cumulative branch out of order. Avoid unnecessary B6 reruns according to the actual workflow currently in the branch.

## First task to give Codex

> Read AGENTS.md. Resume ASTRA P0 from the actual GitHub state. Diagnose the current blocker directly using existing CI evidence. If a separate investigation is necessary, delegate only a narrowly scoped question to astra_qa or another relevant specialist. Use a second subagent only for a major audit or independent complex review. Work on one branch at a time; retain full test strength, run integrated checks, and report exact results. Do not claim physical Galaxy A15 tests or publish a stable APK without device evidence. Do not add a new module before P0 closes.

Official configuration: https://developers.openai.com/codex/subagents and https://developers.openai.com/codex/guides/agents-md.
