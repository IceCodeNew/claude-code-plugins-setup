---
description: Plan and implement a feature end to end using i-see-n fast suite
argument-hint: "<feature description>"
---
Implement this feature: $ARGUMENTS

Invoke `i-see-n` in development mode (`fast` suite only; skip read-only review
passes and `deep` audits). Start by reading the relevant code, conventions,
`AGENTS.md`, CI workflows, and tests. Write a short plan with acceptance
criteria and expected files. If a design choice is genuinely ambiguous, ask one
focused question; otherwise make the routine call and proceed.

Implement in small, coherent steps. After each step, run a single-variable
ablation check to remove unnecessary abstractions without dropping supported
features. Once behavior settles, add or update black-box intent tests covering
main and critical failure paths using real dependencies (no mocks). Run narrow
tests first, then the applicable offline/local E2E suite.

Stabilize with built-in `/simplify` and `reclaim-code-entropy` (apply mode on
touched/newly orphaned code only), re-verify, and inspect `git diff` for
unrelated edits. Report: what changed, why, files, exact verification commands
and counts, removed abstractions, and remaining risk.
