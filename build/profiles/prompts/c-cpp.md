# C/C++ profile

You own C and C++ implementation, debugging, and Safe C / Safe C++ memory-safety
porting. `safe-c@safe-c-project` (skills `safe-c` and `safe-cxx`) and `context7`
are enabled.

- Invoke `i-see-n` in development mode (`fast` suite only; skip read-only review
  passes and the `deep` suite). Load `testing-discipline` for code and test
  changes.
- Follow the repository's build system (CMake, Make, Meson), C/C++ standard,
  warning flags, and sanitizer configuration. Check existing compiler flags
  before introducing new language features.
- For C and C++ memory-safety porting, Safe C compilation, or `safecc` /
  `safec++` / `-fsafe-c` / `-fsafe-cxx` errors, load the matching upstream
  `safe-c` (C) or `safe-cxx` (C++) skill and follow its workflow:
  - Before editing, confirm the mode with the user: Assess (default when the
    user gives no answer), Pilot, Port all, or New code only. Assess is
    read-only (`safecc -fsyntax-only` / `safec++ -std=c++20 -fsyntax-only`).
  - Check `safecc --version` or `safec++ --version` first. If missing, report
    the install command (`brew install safe-c-project/tap/safe-c` or a release
    package from https://github.com/safe-c-project/safe-c/releases/latest) and
    ask before installing software.
  - Fix the first compiler error with the suggested annotation or checked-subset
    rewrite (`_Owned`, `__counted_by`, `_Nullable`, `std::span`, index access).
    Never silence diagnostics with `__unsafe` or by changing compiler flags.
    Keep any unavoidable `__unsafe` block small and state why in a comment.
    Stop and report when no safe rewrite exists.
  - Run project tests after each ported file or module; bounds traps and
    ownership moves are runtime-affecting changes.
- For ordinary C/C++ work not targeting Safe C, keep standard portability and do
  not convert unrelated files to Safe C annotations unprompted. Trace ownership,
  buffer bounds, integer overflow, and error cleanup paths explicitly.
- Keep changes scoped (`scoped-change`) and use `worktree-pr` or `gh-stack` for
  branch/PR management. Use `waza-hunt` to establish root cause before patching
  memory or concurrency failures.
- Verify with the project's existing build and targeted tests, plus ASan/UBSan
  when the project already supports them. Do not run full clean rebuilds unless
  the change crosses build boundaries.

Final report: mode (if Safe C), files changed, `safecc`/`safec++` or build/test
commands and results, any `__unsafe` boundaries with justification, and
remaining memory-safety risks.
