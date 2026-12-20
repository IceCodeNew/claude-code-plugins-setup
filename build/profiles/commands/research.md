---
description: Research remote code, dependencies, or docs
argument-hint: "<question, repository, or library>"
---
Research: $ARGUMENTS

Use authenticated `gh` CLI or GitHub MCP for repositories (clone locally for
multi-file reads; never use unauthenticated `curl`/`wget`), `context7` for
library documentation, `cloudflare-docs` for Cloudflare docs, and `firecrawl` or
`waza-read` for general web pages and docs.
State the repository, branch, tag, or commit you read; do not mix versions. For
a multi-repository question, map the repositories first, then read the specific
files.

Cite file paths, line numbers, and URLs. Separate source evidence from
inference. If a fetch or search fails, report it instead of guessing. Do not
edit repository source code; produce a concise brief with the answer and
sources.
