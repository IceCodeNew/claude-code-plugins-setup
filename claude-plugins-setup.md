# Claude Code 插件与依赖安装手册

本手册用于在 Linux 上手动复现镜像环境。容器用户直接看[登录与认证](#5-登录与认证)和[验证](#6-验证)；构建与日常使用见 [README](README.md#快速开始)。

| 内容 | 管理方式 |
|---|---|
| CLI 工具 | `mise`；手动安装跟随最新，镜像固定版本见 [Dockerfile](build/Dockerfile) |
| Python 环境 | `uv` 共享 venv；安全 hooks 复用系统 Python 3.13 + `bashlex` |
| Claude 插件 | user scope 安装一次，由 `ccr` 按角色启用；归属见 [claude-plugins.tsv](claude-plugins.tsv) |
| 独立技能 | 安装至 `~/.claude/skills`，镜像软链接到 Codex 的 `~/.agents/skills` |

按第 1 至第 6 节顺序执行；已有配置合并而非覆盖；运行仓库脚本前进入 checkout 根目录。

## 1. 系统包和 mise

安装 `mise` registry 不提供的系统依赖（Debian/Ubuntu/Fedora 自带 `perl`）：

```bash
# Debian / Ubuntu
sudo apt update && sudo apt install -y git curl lsof tmux trash-cli
# Fedora: sudo dnf install -y git curl lsof tmux trash-cli
```

### 1.1 文件回收与交互式别名

`trash-cli` 使用 `trash-put` 回收、`trash-list` 查看、`trash-restore` 恢复（`trash-empty`/`trash-rm` 会永久删除）。由于 `rm` 与 `trash-put` 参数语义不同，交互式 shell 使用提醒别名（加入 `~/.bashrc` 或 `~/.zshrc`）：

```bash
alias rm='printf "%s\n" "Use trash-put -- <path>; trash-restore recovers files." >&2; false'
```

agent 的非交互 `rm` 拦截由[安全 hooks](#46-安全-hooks)执行。

### 1.2 安装 mise

```bash
curl https://mise.run | sh
echo 'eval "$(~/.local/bin/mise activate bash)"' >> ~/.bashrc
exec bash
```

启动 `claude` 的 shell 必须先激活 `mise`，确保 hook 和 LSP 在 `PATH` 上。

## 2. mise 配置

先安装 `[tools]`，再追加 `[env]`（共享 venv 需要 `uv` 就绪）。已有 `~/.config/mise/config.toml` 时合并条目。

### 2.1 工具

关键版本约束：`node = "26"` 满足 `context-mode`（`node:sqlite`，需 >= 24.15.0）；`rust` 需附带 `rust-src` 与 `rust-analyzer`；`typescript-language-server` 依赖 TypeScript 6 的 `tsserver.js`，通过 `postinstall` 建立软链接。

```bash
mkdir -p ~/.config/mise
cat > ~/.config/mise/config.toml <<'EOF'
[tools]
node = "26"
bun = "latest"
uv = "latest"
gh = "latest"
jq = "latest"
pnpm = "latest"
claude-code = "latest"
go = "latest"
"go:golang.org/x/tools/gopls" = "latest"
rust = { version = "latest", components = ["rust-src", "rust-analyzer"] }
"npm:typescript" = "6"
"npm:typescript-language-server" = { version = "latest", depends = ["npm:typescript"], postinstall = 'ln -sfn "$HOME/.local/share/mise/installs/npm-typescript/6/node_modules/typescript" "$MISE_TOOL_INSTALL_PATH/node_modules/typescript"' }
"npm:firecrawl-cli" = "latest"
"npm:cf" = "latest"
"pypi:nmem-cli" = "latest"
"npm:openskills" = "latest"
"npm:oxlint" = "latest"
"npm:oxfmt" = "latest"
ruff = "latest"
"github:redhat-et/ripwire" = "latest"

[tools."http:coderabbit"]
version = "latest"
url = "https://cli.coderabbit.ai/releases/{{ version }}/coderabbit-linux-x64.zip"
version_list_url = "https://cli.coderabbit.ai/releases/latest/VERSION"
EOF

mise install
```

按需工具（非必需）：`mise use -g wrangler@latest cloudflared@latest npm:@cookey/cli@latest`；`coderabbit` 需要 `cr` 别名时加 `alias cr=coderabbit`。

### 2.2 环境变量和共享 Python venv

`skill-creator`（`pyyaml`）、`pyright-lsp`（`pyright`）与 `waza-read`（`readability-lxml`、`html2text`）共用 Python 3.13 venv；`GITHUB_PERSONAL_ACCESS_TOKEN` 供 `github` MCP 读取 `gh` token。

```bash
cat >> ~/.config/mise/config.toml <<'EOF'

[env]
_.python.venv = { path = "{{ env.HOME }}/.local/share/claude-plugins-venv", create = true, python = "3.13" }
GITHUB_PERSONAL_ACCESS_TOKEN = "{{ exec(command='for g in $HOME/.local/share/mise/installs/gh/latest/*/bin/gh; do $g auth token 2>/dev/null || true; done') }}"
# CONTEXT7_API_KEY = "ctx7sk-..."
EOF

exec bash
uv pip install --python ~/.local/share/claude-plugins-venv/bin/python pyyaml pyright readability-lxml html2text
```

说明：全局 `_.python.venv` 会设置 `VIRTUAL_ENV`（`uv` 在其他项目会忽略它）；未经过 `mise activate` 启动 Claude 时 `pyright-lsp` 找不到该 venv。

## 3. 添加 marketplace 并安装插件

优先安装上游原生插件（Entire 在 [4.5 节](#45-entire-cli-与官方技能)安装）；非交互终端可加 `-y`：

```bash
claude plugin marketplace add anthropics/claude-plugins-official
claude plugin marketplace add anthropics/skills
claude plugin marketplace add https://github.com/nowledge-co/community.git
claude plugin marketplace add pydantic/skills
claude plugin marketplace add JetBrains/go-modern-guidelines
claude plugin marketplace add typesafe-ai/skills
claude plugin marketplace add trailofbits/skills
claude plugin marketplace add IceCodeNew/the-elements-of-style
claude plugin marketplace add mksglu/context-mode
claude plugin marketplace add tw93/Waza
claude plugin marketplace add tw93/kami
claude plugin marketplace add slidevjs/slidev
claude plugin marketplace update

for p in \
  claude-code-setup claude-md-management claude-security cloudflare \
  coderabbit commit-commands context7 feature-dev firecrawl github gopls-lsp \
  modern-web-guidance playground pyright-lsp redis-development remember \
  rust-analyzer-lsp skill-creator telegram typescript-lsp
do
  claude plugin install "$p@claude-plugins-official" --scope user
done
claude plugin install nowledge-mem@nowledge-community --scope user
claude plugin install pydantic@pydantic-skills --scope user
claude plugin install modern-go-guidelines@goland-claude-marketplace --scope user
claude plugin install typesafe@typesafe-ai --scope user
claude plugin install context-mode@context-mode --scope user
claude plugin install document-skills@anthropic-agent-skills --scope user
claude plugin install kami@kami --scope user
claude plugin install slidev@slidev-plugins --scope user

for p in waza-check waza-health waza-hunt waza-learn waza-read waza-think waza-ui waza-write; do
  claude plugin install "$p@waza" --scope user
done

for p in \
  agentic-actions-auditor audit-context-building differential-review fp-check gh-cli \
  modern-python review-walkthrough rust-review \
  sharp-edges static-analysis supply-chain-risk-auditor variant-analysis
do
  claude plugin install "$p@trailofbits" --scope user
done

for p in writing-tech writing-en writing-ja writing-zh; do
  claude plugin install "$p@elements-of-style" --scope user
done

for p in redis-development modern-web-guidance; do
  claude plugin disable "$p@claude-plugins-official" --scope user
done
for p in writing-tech writing-en writing-ja writing-zh; do
  claude plugin disable "$p@elements-of-style" --scope user
done
```

注意事项：`fp-check` 仅在 `review` 启用（含 Stop prompt hooks）；`remember` 仅在 `router` 启用；`modern-python` 仅在 `python` 启用（含 PATH shims）；`gh-cli` 会话结束会清理临时 `gh-clones-<session_id>` 目录；`static-analysis@trailofbits` 含 `semgrep`/`codeql`/`sarif-parsing` 技能（分析工具按需另装）；`context-mode` 数据存本机 `~/.context-mode`。

### 3.1 插件归属

环境共安装 53 个插件（47 启用、6 禁用）：52 个在 [profiles.json](build/profiles/profiles.json) 中按角色分派，`redis-development` 不分派。user scope 保持禁用 6 个：`modern-web-guidance`、`redis-development`、`writing-tech`、`writing-en`、`writing-ja`、`writing-zh`。

运行 `ccr refresh` 后，每个角色只启用自身声明的插件，并把 [build/profiles/commands](build/profiles/commands) 同步到 `~/.claude/commands/`（不覆盖同名用户文件）。核对已装插件：`claude plugin list`。

### 3.2 写作技能组合

- `dev`、`rust`、`go`、`python`、`frontend`、`review`、`oracle`、`librarian`：`writing-tech` + `writing-en` + `writing-zh`（`librarian` 额外启用 `writing-ja`）。
- `ux-writing` 在 `dev`/`review`/`librarian`/`frontend` 启用，`better-readme` 在 `dev`/`review`/`librarian` 启用。
- `quick` 与 `router` 不启用写作插件。

## 4. 第三方技能

本节只安装无原生插件的独立技能与 `ripwire` 自带技能（`cloudflare` 平台技能已随 `cloudflare@claude-plugins-official` 提供）。

### 4.1 上游直装

| 技能 | 上游 | 角色 |
|---|---|---|
| `i-see-n` | IceCodeNew/skills/i-see-n | dev/rust/go/python/frontend/oracle/librarian（`fast`）；review（完整） |
| `testing-discipline` | IceCodeNew/skills/testing-discipline | dev/rust/go/python/frontend/review |
| `axiomatic-design-audit` | IceCodeNew/skills/axiomatic-design-audit | dev/review/oracle |
| `code-review-page` | IceCodeNew/skills/code-review-page | review |
| `devflow` | IceCodeNew/skills/devflow | dev |
| `doc-coauthoring` | IceCodeNew/skills/doc-coauthoring | dev/librarian |
| `fast-rust`、`modular-go`、`friendly-python` | IceCodeNew/psiace-skills | 对应语言角色与 review |
| `how-to-read-code` | lichuang/how-to-read-code | dev/rust/go/python/frontend/review |
| `reclaim-code-entropy` | Yevanchen/reclaim-code-entropy | dev/rust/go/python/frontend（apply）；review（audit） |
| `scoped-change`、`worktree-pr`、`gh-stack` | scarletkc/agents、github/gh-stack | dev/rust/go/python/frontend（`gh-stack` 含 review） |
| `ux-writing`、`better-readme` | scarletkc/agents、tommy0103/better-readme-skill | dev/review/librarian（`ux-writing` 含 frontend） |
| `keel` | lencx/skills/skills/keel | dev/oracle |
| `website-login` | Lakr233/Cookey/skills/website-login | librarian |

### 4.2 ripwire 技能（官方 skills/install.sh）

```bash
bash ~/.local/share/mise/installs/github-redhat-et-ripwire/latest/skills/install.sh
```

升级 `ripwire` 后重新执行同一命令即可同步新增或移除的技能链接。

### 4.3 其余技能（openskills）

```bash
cd ~
for s in \
  IceCodeNew/skills/axiomatic-design-audit \
  IceCodeNew/skills/code-review-page \
  IceCodeNew/skills/devflow \
  IceCodeNew/skills/doc-coauthoring \
  IceCodeNew/skills/i-see-n \
  IceCodeNew/skills/testing-discipline \
  lichuang/how-to-read-code \
  IceCodeNew/psiace-skills/skills/fast-rust \
  IceCodeNew/psiace-skills/skills/friendly-python \
  IceCodeNew/psiace-skills/skills/modular-go \
  github/gh-stack/skills/gh-stack \
  Yevanchen/reclaim-code-entropy/skills/reclaim-code-entropy \
  scarletkc/agents/skills/scoped-change \
  scarletkc/agents/skills/ux-writing \
  scarletkc/agents/skills/worktree-pr \
  tommy0103/better-readme-skill/skills/better-readme \
  lencx/skills/skills/keel \
  Lakr233/Cookey/skills/website-login
do
  openskills install "$s" -g -y
done
gh extension install github/gh-stack
```

让 Codex 复用已装技能（含 `review-walkthrough`）：

```bash
(
  set -euo pipefail
  walkthrough=$(claude plugin list --json | jq -er \
    '.[] | select(.id == "review-walkthrough@trailofbits" and .scope == "user") | .installPath')
  mkdir -p "$HOME/.agents/skills"
  for s in "$HOME"/.claude/skills/*; do
    ln -sfnT "$s" "$HOME/.agents/skills/${s##*/}"
  done
  ln -sfnT "$walkthrough/skills/review-walkthrough" "$HOME/.agents/skills/review-walkthrough"
)
```

更新技能用 `openskills update`。若持久卷留有已下线或转为插件的旧目录（`tdd`、`piglet`、`karpathy-guidelines`、`team-onboarding`、`internal-comms`、`thermos`、`test-audit`、`check`..`write` 等），用 `openskills remove <name>` 并删掉 `~/.agents/skills/<name>` 后再 `ccr refresh --strict`。

#### 全局指令

将 [system-prompt.md](https://github.com/IceCodeNew/skills/blob/master/system-prompt.md) 安装为 `~/.claude/CLAUDE.md`，并软链接给 Codex（已有文件会保留）：

```bash
(
  set -euo pipefail
  mkdir -p ~/.claude ~/.agents ~/.codex
  if [[ ! -e ~/.claude/CLAUDE.md && ! -L ~/.claude/CLAUDE.md ]]; then
    curl -fsSL --remove-on-error https://raw.githubusercontent.com/IceCodeNew/skills/master/system-prompt.md \
      -o ~/.claude/CLAUDE.md
  fi
  test -s ~/.claude/CLAUDE.md
  for file in ~/.codex/AGENTS.md ~/.agents/AGENTS.md; do
    [[ ! -e "$file" && ! -L "$file" ]] && ln -s ~/.claude/CLAUDE.md "$file"
  done
)
```

### 4.4 fff MCP 与搜索技能

安装固定提交与 SHA256 校验的 [fff](https://github.com/dmtrKovalenko/fff) MCP（v0.11.0 静态 musl）和 [searching-with-fff](https://github.com/IceCodeNew/searching-with-fff) 技能：

```bash
(
  set -euo pipefail
  installer=$(mktemp "${TMPDIR:-/tmp}/install-fff.XXXXXXXX.sh")
  trap 'rm -f "$installer"' EXIT
  curl -fsSL https://raw.githubusercontent.com/dmtrKovalenko/fff/c188e7a8f90e4ee4aabe18f93d5869dfb4289f12/install-mcp.sh -o "$installer"
  printf '%s  %s\n' 510ecb5a5151ded8f08efedfc73898464a8470ed8c256853db31a19216a25546 "$installer" | sha256sum -c -
  bash "$installer"
)
"$HOME/.local/bin/fff-mcp" --version

(
  set -euo pipefail
  checkout=$(mktemp -d "${TMPDIR:-/tmp}/fff-skill.XXXXXXXX")
  trap 'rm -rf "$checkout"' EXIT
  git -C "$checkout" init -q
  git -C "$checkout" fetch --depth 1 https://github.com/IceCodeNew/searching-with-fff.git 6c2e4675ffe7635e02f5d4f9c6b4793b4863b151
  git -C "$checkout" checkout --detach -q FETCH_HEAD
  openskills install "$checkout/searching-with-fff" -g -y
)
```

`fff` 不注册到 user scope，由 `ccr refresh` 从 [profiles.json](build/profiles/profiles.json) 写入各角色与 router 的 `mcp.json`（连同 `cloudflare-docs`）；若持久 home 存在旧 user-scope 注册，运行 `claude mcp remove --scope user fff` 清理。`fff` 以启动目录所在 worktree 根为搜索范围；跳过镜像默认 MCP 项可设 `CLAUDE_DEV_SKIP_MCP="fff"`。

### 4.5 Entire CLI 与官方技能

```bash
mise use -g github:entireio/cli@latest
entire version
claude plugin marketplace add entireio/skills
claude plugin install entire@entire-skills --scope user
```

安装不启用记录；不要用裸 `entire` 做检查。需在当前项目启用且关闭自动推送 checkpoint 时运行：

```bash
ENTIRE_TELEMETRY_OPTOUT=1 entire enable --agent claude-code --local \
  --no-init-repo --telemetry=false --skip-push-sessions
```

注意：不带 `--skip-push-sessions` 时 `git push` 会推送会话 checkpoint（含未脱敏本地 transcript），公开仓库需确认上传范围。

### 4.6 安全 hooks

[build/hooks](build/hooks) 提供四个独立可执行 Python hook（stdin/stdout JSON），注册器位于 [build/harness/claude/configure-claude.py](build/harness/claude/configure-claude.py)：

| 脚本 | 职责 | 事件 |
|---|---|---|
| `block-rm.py` | 全模式拒绝 `Bash`/`context-mode` 执行 shell `rm`（保留普通文本与 Docker `rm`/`--rm`）；按 `PATH` 提示 `trash-put` 或 `trash` | `PreToolUse` |
| `protected-branches.py` | 拦截对默认分支、GitHub 受保护分支及[策略分支](build/hooks/protected-branches.json)的直接 push 与未授权 PR 合并（支持 `git -C` 字面路径与 `entire://` remote） | `PreToolUse`、`UserPromptSubmit` |
| `require-tmux.py` | 要求常见 dev server 在 tmux 中启动 | `PreToolUse` |
| `post-edit-check.py` | 编辑后运行本地 `ruff`/`oxlint`/`rustfmt`/`gofmt`（20 秒超时，不下载包） | `PostToolUse` |

镜像已装到 `/opt/claude-safety/{hooks,harness/claude}` 并自动注册。手动安装（保留 checkout）：

```bash
uv venv --python 3.13 "$HOME/.local/share/claude-hooks-venv"
uv pip install --python "$HOME/.local/share/claude-hooks-venv/bin/python" 'bashlex==0.18'
"$HOME/.local/share/claude-hooks-venv/bin/python" -E -s build/harness/claude/configure-claude.py
```

选择性启停（可列多个角色名，或 `--uninstall` 移除全部注册；修改后运行 `ccr refresh` 同步到所有角色并重启会话）：

```bash
/usr/bin/python3.13 -E -s /opt/claude-safety/harness/claude/configure-claude.py --disable post-edit-check
/usr/bin/python3.13 -E -s /opt/claude-safety/harness/claude/configure-claude.py --enable post-edit-check
```

**合并授权（仅 `bypassPermissions` 模式）**：在当前仓库会话中由用户单独回复 `允许合并 PR #123` 授权、`撤销合并 PR #123` 撤销、`撤销所有合并授权` 清空。授权绑定会话、host、仓库和 PR，引用与自动消息不生效。

**边界**：hooks 检查常见包装命令（`nice`/`time`/`setsid`/`timeout`/`busybox`/`toybox`/`bash -c`/`find -exec`）并对无法解析的 shell 语法保守拒绝，但不是进程沙箱；任意脚本或改名二进制不在拦截范围。

### 4.7 重新加载

技能用 `/reload-skills`，MCP 用 `/mcp` 检查重连，hooks 修改后用 `/hooks` 核对并重启会话。

### 4.8 路由配置与 ccr

镜像已装 `/usr/local/bin/ccr` 与 `/opt/cc-router`，首次登录后运行 `ccr refresh --strict && ccr doctor --strict && ccr`。手动安装：

```bash
install -Dm755 build/ccr/ccr.py ~/.local/bin/ccr
mkdir -p ~/.local/share/cc-router
cp -R build/profiles/* ~/.local/share/cc-router/
cp -R build/hooks ~/.local/share/cc-router/hooks
export PATH="$HOME/.local/bin:$PATH"
export CLAUDE_HOOK_PYTHON="$HOME/.local/share/claude-hooks-venv/bin/python"
export CCR_HOOKS_DIR="$HOME/.local/share/cc-router/hooks"
ccr refresh --strict && ccr doctor --strict
```

将三条 `export` 写入 `~/.bashrc`（或 `~/.zshrc`）。`ccr` 使用独立配置目录 `~/.local/state/cc-router/claude/`（软链接 `skills`/`commands`/`agents`/`plugins`/`.credentials.json`，清空 user MCP），因此 `ccr doctor` 提示 user settings 插件被忽略属预期行为。

模型档位默认 `CCR_ROUTER_MODEL=haiku`、`CCR_HARD_MODEL=opus`、`CCR_MEDIUM_MODEL=sonnet`、`CCR_EASY_MODEL=haiku`，修改环境变量后重新运行 `ccr refresh` 生效。

### 4.9 持久化 home

挂载 `/home/nonroot` 卷时，卷内文件会覆盖新镜像中的工具、插件和技能。升级时在容器内重跑第 1–4 节的更新命令并执行 `ccr refresh --strict`。

## 5. 登录与认证

先检查或登录 Claude Code：`claude auth status` / `claude auth login`。其余集成按需配置（凭据不写入镜像）：

| 集成 | 登录/配置 |
|---|---|
| GitHub（`gh-cli` / `github` MCP / `commit-commands`） | `gh auth login`（登录后重开 shell 使 `GITHUB_PERSONAL_ACCESS_TOKEN` 生效） |
| CodeRabbit | `coderabbit auth login`（EU 区加 `--region eu`） |
| Firecrawl | `firecrawl login --browser` 或设置 `FIRECRAWL_API_KEY` |
| Cloudflare cf CLI / MCP | `cf auth login --no-browser`（或 `CLOUDFLARE_API_TOKEN`）；MCP 需在 Claude 内 `/mcp` 另行授权 |
| Telegram | Claude 内 `/telegram:configure <bot token>`，启动加 `--channels plugin:telegram@claude-plugins-official` |
| Nowledge Mem（远程） | `nmem config client set url <url>` 与 `api-key <key>`，`nmem status` |
| `remember` / `context-mode` | 复用 Claude 登录或本地运行，无需额外配置 |

## 6. 验证

```bash
for c in perl jq gh node bun nmem firecrawl coderabbit cf \
         pyright-langserver typescript-language-server gopls rust-analyzer cargo claude; do
  printf '%-28s %s\n' "$c" "$(command -v $c || echo MISSING)"
done
python -c 'import yaml; print("pyyaml ok")'
node -e 'import("node:sqlite")' && echo "node:sqlite ok"
"$HOME/.local/bin/fff-mcp" --version
gh stack --help | head -1
ccr profiles && ccr doctor --strict
```

启动 `ccr` 后在会话内检查 `/mcp`（含 `fff`、`context-mode`）、`/hooks`、`/plugin`、`/skills`；用 `ccr spawn --profile dev --tier easy --name verify --prompt-file -` 检查子会话中 `fff`、`block-rm`..`post-edit-check` 与 `/feature`。

仓库测试与镜像 smoke 验收见 [CONTRIBUTING.md](CONTRIBUTING.md)。
