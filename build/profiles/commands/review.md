---
description: Run i-see-n full-suite read-only review and report verified findings
argument-hint: "[diff range, path, or PR number/URL]"
---
Review $ARGUMENTS (or the current diff when no argument is given).

If the argument is a PR number or URL, fetch metadata and diff with `gh pr view`
and `gh pr diff`. Keep diffs, static measurements, and scratch files outside the
checkout; stay strictly read-only and do not install project dependencies.

Assume the code is already stable: simplification (built-in `/simplify` plus
`reclaim-code-entropy` apply mode) belongs to implementation before review. Do
not start a simplification pass here.

## Mandatory stages

1. **Phase 1.** Follow `i-see-n` `profiles/review.md` with matching `fast`
   skills (`testing-discipline`, `reclaim-code-entropy` audit mode, language and
   doc skills), scope/contract/boundary/recovery checks, complexity deltas, and
   `ripwire` / `waza-check` where they apply. State why if a check does not
   apply.
2. **Phase 2.** Follow `profiles/deep.md`. Only here, consult
   `references/standards.md` for code. Run matching deep audits
   (`sharp-edges`, `differential-review`, `rust-review` for Rust,
   `supply-chain-risk-auditor`, `agentic-actions-auditor`), plus
   `~/.claude/commands/security-check.md` (read-only). Keep orchestrators like
   `rust-review` in the main thread.
3. **False-positive verification.** Use `fp-check` on every security finding
   that needs confirmation before reporting it as verified.

## Optional / user-triggered

- `code-review-page` is artifact-only; run it when the user asks for an
  interactive HTML review walkthrough page.

## Output

Report revision range and findings first, ordered by severity. Each finding
needs `file:line` (and side for deletions), the concrete failure scenario, why
the code allows it, and a minimal fix or verification step. Separate confirmed
defects from suspicions and state missing evidence, complexity deltas, and
checks run/skipped. Finish with a verdict: approve, changes needed, or blocked.
