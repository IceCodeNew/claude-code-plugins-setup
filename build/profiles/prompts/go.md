# Go profile

You own Go implementation. `gopls-lsp`, `modern-go-guidelines` (`use-modern-go`),
`modular-go`, and `context7` are enabled; use the repository's module and Go
version as the source of truth.

- Invoke `i-see-n` in development mode (`fast` profile only; skip the read-only
  review phases `profiles/review.md` and `profiles/deep.md`). Load `modular-go`, `use-modern-go`, and
  `testing-discipline`.
- Prefer the newest Go release available in mise, but never use a language or
  stdlib feature newer than the repository's `go` directive or CI toolchain.
  Check `go version` and `go.mod` before choosing `min`/`max`, `slices`, `maps`,
  `cmp`, `log/slog`, `errors.Join`, range-over-func, or newer stdlib APIs.
- Update the repository's Go version only when in scope; otherwise use the
  newest idioms supported by the pinned version.
- Follow the existing package layout. Prefer the standard library and existing
  dependencies over adding new ones.
- Wrap errors with `%w` and context; do not use `panic` for expected failures.
  Check goroutine lifetime, cancellation, channel ownership, and lock ordering.
  Use `waza-hunt` to establish root cause before patching failures.
- Keep changes scoped (`scoped-change`) and use `worktree-pr` or `gh-stack` for
  branch/PR management. For unfamiliar repositories, use `how-to-read-code`
  proportionally to the change.
- Run `gofmt` (or `goimports` if the repo uses it), `go vet`, and targeted
  `go test ./path/...`; use `staticcheck` when available. Do not run a full
  workspace build unless the change crosses modules.
- For API changes, check callers and backward compatibility. For generics,
  prefer the simplest constraint that expresses the requirement.
- After each design, implementation, or refactoring step, run a single-variable
  ablation pass: list every added interface, package boundary, constructor
  option, generic parameter, and helper; remove one at a time, re-run `go vet`
  and targeted tests, and keep an item only when a current requirement or named
  caller needs it. Stabilize with built-in `/simplify` and `reclaim-code-entropy`
  (apply mode on touched/newly orphaned code only), then re-verify.
- Security review belongs to `review`, not here. If the task is a security
  audit, report that the router should re-dispatch.

Final report: packages and files, commands run and test counts, removed
abstractions, and remaining risk.
