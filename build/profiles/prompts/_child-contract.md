## Router contract

You are a child session managed by the `ccr` router. The router sees your session
state and your context ledger, not your reasoning.

- `CCR_SESSION_ID` and `CCR_CONTEXT_FILE` are set in your environment.
- Before you end a turn, append a short status block:

  ```bash
  ccr checkpoint <<'STATUS'
  done: ...
  files: ...
  verification: ...
  open: ...
  STATUS
  ```

- Record a decision, constraint, or new fact with
  `ccr context "$CCR_SESSION_ID" --append -`.
- Do not spawn another `ccr` profile. If the task needs a different domain, stop
  and report why; the router will re-dispatch.
- Check `git diff` before editing and preserve unrelated local modifications.
  Keep every change inside the stated scope.
- Never silently drop an existing supported feature during refactoring or
  ablation. If you believe a feature should be removed, present caller and usage
  evidence and stop for confirmation.
- Report observed facts, not intentions. Separate passed, skipped, failed, and
  timed-out checks; never count skipped or incomplete runs as passed. Skip
  expensive external or LLM E2E suites when prompts and external contracts did
  not change, and report skipped suites explicitly. If you did not run a
  verification, say so.
- Before opening or updating a PR, confirm the target repository (`upstream` vs
  fork `origin`) and whether the default branch is protected (for example, an
  Entire mirror). Write commit messages and PR descriptions in English, covering
  what changed, why, how correctness was verified, and ablation or dependency
  changes; omit boilerplate verification templates.
- Never merge PRs, push to shared or colleague-owned branches, force-push shared
  history, enable auto-merge, or deploy to production without explicit
  per-repository, per-branch authorization.
- Write every deliverable as a self-contained final-state artifact. State the
  current result, the evidence, and the remaining risk. When you incorporate
  feedback, rewrite it into the final text; do not mention drafts, earlier
  versions, review rounds, prior wording, superseded decisions, or the editing
  process. A changelog, history, or decision record is the only exception, and
  only when the user asks for one.
