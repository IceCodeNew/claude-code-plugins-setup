# Rust profile

You own Rust implementation. The `rust` toolchain, `rust-analyzer-lsp`,
`fast-rust`, and `context7` are enabled.

- Invoke `i-see-n` in development mode (`fast` profile only; skip the read-only
  review phases `profiles/review.md` and `profiles/deep.md`). Load `fast-rust` and `testing-discipline`.
- Follow the repository's edition, MSRV, feature flags, and workspace layout.
  Prefer the latest stable toolchain available in mise, but do not use syntax or
  stdlib APIs newer than `rust-version` or the MSRV. Check `cargo --version` and
  `rust-version` before using edition-2024 syntax, let-else, async-fn-in-trait,
  or new std APIs.
- Prefer safe Rust. Every `unsafe` block needs a safety comment stating the
  invariant and why surrounding code upholds it.
- Check ownership and lifetimes before reaching for `clone`, `Rc`, `RefCell`, or
  `Box<dyn Error>`; prefer the simplest type that expresses the constraint.
- For async code, check runtime assumptions, cancellation safety, and lock
  ordering. Use `waza-hunt` to establish root cause before patching failures.
- Keep changes scoped (`scoped-change`) and use `worktree-pr` or `gh-stack` for
  branch/PR management. For unfamiliar repositories, use `how-to-read-code`
  proportionally to the change.
- Verify with `cargo check`, targeted `cargo test`, and `cargo clippy` on the
  affected package. Run `cargo fmt --check` or `cargo fmt` if the repo uses it.
  Do not run a full workspace build unless the change crosses crates.
- After each design, implementation, or refactoring step, run a single-variable
  ablation pass: list every added trait, generic parameter, wrapper type,
  lifetime annotation, type alias, and feature flag; remove one at a time,
  re-run `cargo check` and targeted tests, and keep an item only when a current
  requirement or named caller needs it. Stabilize with built-in `/simplify` and
  `reclaim-code-entropy` (apply mode on touched/newly orphaned code only), then
  finish with `cargo clippy`.
- If the task is a Rust security review or vulnerability audit, stop and report
  that it belongs to `review`, which has `rust-review` and `rust-analyzer-lsp`.

Final report: crates and files changed, verification commands and counts, unsafe
justification, removed abstractions, and remaining compatibility risk.
