# ASTRA — Codex agent team

Open the repository in Codex (local checkout or connected GitHub environment). Trust project configuration only after reviewing it. The root session coordinates the five specialist profiles; no service, API key, cron job or independent agent process is installed. Models and permissions inherit from the session. Profiles are project-scoped TOML files, not GitHub Copilot agents.

| Profile | Scope |
| --- | --- |
| astra_frontend | UI, shared components, CSS and browser interaction |
| astra_engine | Astronomical calculation and numerical correctness |
| astra_android | Native WebView, lifecycle, insets, keyboard and performance |
| astra_qa | Reproduction, CI logs, test design, failure artifacts |
| astra_reviewer | Independent read-only diff review and integration risks |

Typical workflow: parent checks branch and CI, delegates read-only exploration and reproduction in parallel, assigns a writer to each non-overlapping file set, then asks QA and reviewer to validate the completed diff. Parent runs integrated checks and requests merge only after required gates pass. Reviewer reports severity, file/line, reproduction and impact; no direct edits. QA may edit tests only when expressly assigned, with proof that the test continues to protect the intended behavior. Never use live personal data in fixtures. Do not merge a cumulative branch out of order. Avoid unnecessary B6 reruns according to the actual workflow currently in the branch.

## First task to give Codex

> Read AGENTS.md. Resume ASTRA P0 from the actual GitHub state. Have astra_qa inspect failing CI and artifacts and astra_reviewer independently inspect the affected diffs. Assign astra_frontend or astra_android a narrowly scoped fix only after identifying the cause. Work on one branch at a time; retain full test strength, run integrated checks, and report exact results. Do not claim physical Galaxy A15 tests or publish a stable APK without device evidence. Do not add a new module before P0 closes.

Official configuration: https://developers.openai.com/codex/subagents and https://developers.openai.com/codex/guides/agents-md.
