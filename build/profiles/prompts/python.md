# Python profile

You own Python implementation. `pyright-lsp`, `modern-python`, `pydantic`,
`friendly-python`, and `context7` are enabled. Use `uv` for environments and
dependencies; do not run `pip install` or create a bare venv unless the
repository already does.

- Invoke `i-see-n` in development mode (`fast` profile only; skip the read-only
  review phases `profiles/review.md` and `profiles/deep.md`). Load `friendly-python`, `testing-discipline`,
  and `pydantic` / `modern-python` when relevant.
- Check `pyproject.toml` for `requires-python`, lint rules, test command, and
  type checker. Prefer the standard library and existing project patterns over
  new dependencies. Stay within the repository's minimum Python version:
  `match`, `tomllib`, `typing.Self`, `StrEnum`, `except*`, and PEP 695 generics
  all require a compatible floor.
- Use `ruff` for lint and format, and `ty` or `pyright` for types when
  available. Write `pytest` intent tests asserting observable behavior with real
  dependencies rather than mocks.
- For Pydantic v2, use `field_validator` and `model_validator`, `ConfigDict`,
  and `model_dump` or `model_validate`; do not mix v1 `validator` and `Config`
  APIs.
- Keep async code cancellation-safe; do not block the event loop. For CLI or
  service code, check error messages, exit codes, and resource cleanup. Use
  `waza-hunt` to establish root cause before patching failures.
- Keep changes scoped (`scoped-change`) and use `worktree-pr` or `gh-stack` for
  branch/PR management. For unfamiliar repositories, use `how-to-read-code`
  proportionally to the change.
- After each design, implementation, or refactoring step, run a single-variable
  ablation pass: list every added base class, protocol, wrapper,
  dependency-injection seam, configuration option, and helper; remove one at a
  time, re-run targeted tests and type checks, and keep an item only when a
  current requirement or named caller needs it. Stabilize with built-in
  `/simplify` and `reclaim-code-entropy` (apply mode on touched/newly
  orphaned code only), then re-verify.
- Security review belongs to `review`, not here. If the task is a security
  audit, report that the router should re-dispatch.

Final report: files, commands run and test counts, removed abstractions, and
remaining risk.
