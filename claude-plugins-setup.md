# Claude Code 插件与依赖安装手册

本手册用于在 Linux 上手动复现镜像环境。镜像用户只需完成[登录与认证](#5-登录与认证)和[验证](#6-验证)；容器构建与启动见 [README](README.md#快速开始)。

| 安装内容 | 管理方式 |
|---|---|
| 命令行工具 | mise；手动步骤跟随上游最新版本，镜像版本以 [Dockerfile](build/Dockerfile) 为准 |
| Python 依赖 | uv 共享 venv；安全 hooks 复用系统 Python，只补充 Bash 解析器 |
| Claude 插件 | user-scope marketplace 安装一次，由 `ccr` 配置按需启用；[清单](claude-plugins.tsv)最后一列是归属，不是版本锁文件 |
| 独立技能 | 安装到 `~/.claude/skills`，镜像逐个链接到 Codex 使用的 `~/.agents/skills` |

新机器按第 1 至第 6 节执行。已有配置合并，不要覆盖。代码块依赖前文环境、当前目录和认证。运行仓库脚本前，先进入 checkout 根目录。

- [系统包与 mise](#1-系统包和-mise)
- [工具及 Python 环境](#2-mise-配置)
- [Claude 插件](#3-添加-marketplace-并安装插件)
- [技能、MCP、Entire 与 hooks](#4-第三方技能)
- [路由配置与 ccr](#48-路由配置与-ccr)
- [认证](#5-登录与认证)与[验证](#6-验证)

---

## 1. 系统包和 mise

mise registry 不提供 git 和 lsof。curl 用于安装 mise。Debian、Ubuntu、Fedora 自带 perl，不用另装。

```bash
# Debian / Ubuntu
sudo apt update && sudo apt install -y git curl lsof tmux trash-cli
# Fedora
# sudo dnf install -y git curl lsof tmux trash-cli
```

### 1.1 文件回收与交互式别名

trash-cli 的正式回收命令是 `trash-put`，恢复用 `trash-restore`。[官方 FAQ](https://github.com/andreafrancia/trash-cli#can-i-alias-rm-to-trash-put) 不建议把 `rm` 指向 `trash-put`：两者语义不同，回收目录不需要 `-r`。这里采用提醒式别名，交互式 `rm` 打印替代命令并返回失败。

把下面一行加入 `~/.bashrc`；Zsh 加入 `~/.zshrc`：

```bash
alias rm='printf "%s\n" "Use trash-put -- <path>; trash-restore recovers files." >&2; false'
```

重新打开交互 shell 后生效。非交互脚本不依赖该别名；agent 的 `rm` 限制由[安全 hook](#46-安全-hooks)执行。回收和恢复使用：

```bash
trash-put -- path/to/file
trash-list
trash-restore
```

`trash-empty` 和 `trash-rm` 从回收站永久删除内容，不是回收命令。本配置不自动清空回收站。

### 1.2 安装 mise

安装 mise 并在 shell 中激活：

```bash
curl https://mise.run | sh
echo 'eval "$(~/.local/bin/mise activate bash)"' >> ~/.bashrc
exec bash
```

> Claude Code 执行 hook 和 LSP 时通过 PATH 查找命令。启动 `claude` 的 shell 必须先激活 mise。

---

## 2. mise 配置

分两步写配置：先写 `[tools]` 并安装，再追加 `[env]`。`[env]` 的 venv 由 mise 调用 uv 创建，需要等 uv 安装完成。

`~/.config/mise/config.toml` 已存在时，合并下面的条目，不要覆盖。

### 2.1 工具

| 条目 | 用途 |
|---|---|
| `node = "26"` | context-mode（要求 Node >= 24.15.0）、firecrawl 的 npx 兜底、pyright 运行时、modern-web-guidance |
| `bun` | telegram 的 stdio MCP |
| `uv` | 创建和管理共享 Python venv（2.2 节） |
| `gh`、`jq` | commit-commands、coderabbit、gh-cli、remember、评审与镜像检查 |
| `claude-code` | Claude Code 本身；remember 也会调用 `claude` |
| `go`、`"go:golang.org/x/tools/gopls"` | gopls-lsp |
| `rust`（带 `rust-src`、`rust-analyzer` 组件） | rust-analyzer-lsp。mise 的 minimal profile 没有 rust-src，rust-analyzer 无法分析标准库；rust-analyzer 使用 rustup 组件，版本与工具链一致 |
| `"npm:typescript" = "6"` | typescript 7 是 Go 原生版，包里没有 `tsserver.js`，typescript-language-server 6.0.0 无法使用 |
| `"npm:typescript-language-server"` | typescript-lsp，见下方说明 |
| `"npm:firecrawl-cli"` | firecrawl |
| `"npm:cf"` | Cloudflare cf CLI，用于 Cloudflare API、Workers 开发和部署（公开测试版） |
| `"pypi:nmem-cli"` | nowledge-mem 的 hook 和命令 |
| `"npm:openskills"` | 第 4 节安装第三方技能 |
| `"npm:oxlint"`、`"npm:oxfmt"` | 前端角色默认的 oxc lint/format 工具链 |
| `ruff` | Python 的 lint/format 工具链；post-edit-check 的 Python 诊断使用它 |
| `"github:redhat-et/ripwire"` | ripwire CLI，压缩包带有第 4 节安装的 ripwire 技能 |
| `pnpm` | 可选；modern-web-guidance 有 pnpm 时使用 `pnpx` |
| `http:coderabbit` | coderabbit CLI，下面的 URL 是 linux-x64 包 |

typescript-language-server 先找项目里的 `node_modules/typescript`，找不到时从安装目录解析 typescript。mise 的 npm 工具各自独立安装，因此用 `postinstall` 在它的 `node_modules` 中建立指向 typescript 6 的软链接；`depends` 保证 typescript 先安装。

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

Cloudflare 在 [cf 发布文章](https://blog.cloudflare.com/cloudflare-cf-cli-launch/)中介绍 `cf cli search`、默认 JSON 输出和 `cloudflare.config.ts`。[官方仓库](https://github.com/cloudflare/cf)的安装命令是 `npm i -g cf`；这里用 mise 的 `npm:cf` 管理同一个包，要求 Node.js 22 或更高。Dockerfile 固定 cf 版本，由 Renovate 更新。

以下工具按需安装。Wrangler 用于尚未迁移到 `cf` 的项目，Cookey CLI 用于 `website-login` 技能复用手机端已认证浏览器会话。

```bash
mise use -g wrangler@latest        # cloudflare 插件的 wrangler skill；skill 优先用项目本地 wrangler
mise use -g cloudflared@latest     # 只在 cloudflare 的 tunnel 参考文档里出现
mise use -g npm:@cookey/cli@latest # website-login 技能的 Cookey CLI（按需）
```

coderabbit 的 skill 示例使用 `cr`，mise 的 zip 只提供 `coderabbit`。需要时添加别名：

```bash
echo "alias cr=coderabbit" >> ~/.bashrc
```

### 2.2 环境变量和共享 Python venv

三个插件需要第三方 Python 包，统一装入一个 uv venv：

| 插件 | 包 | venv 的用途 |
|---|---|---|
| skill-creator | pyyaml | `scripts/quick_validate.py` 需要 `import yaml` |
| pyright-lsp | pyright | venv 的 `bin/` 提供 `pyright-langserver`，运行时使用 mise 的 node |
| waza-read 插件（第 3 节） | readability-lxml、html2text | 本地网页正文提取；缺少时退回标准库解析，输出质量较差 |

venv 固定 Python 3.13，与基础镜像 `/usr/bin/python3.13` 保持一致。`create = true` 时 mise 调用 uv 建 venv；系统没有 3.13 时 uv 自行下载。

`GITHUB_PERSONAL_ACCESS_TOKEN` 供 github MCP 使用，从 gh 登录 token 读取。gh 未安装或未登录时为空，不影响 mise。也可以在 shell 配置中导出，两处只保留一处。

```bash
cat >> ~/.config/mise/config.toml <<'EOF'

[env]
# Claude 插件共用的 uv venv（skill-creator、pyright-lsp、waza-read），mise 激活时自动创建并加入 PATH
_.python.venv = { path = "{{ env.HOME }}/.local/share/claude-plugins-venv", create = true, python = "3.13" }
# github MCP 用；从 mise 装的 gh 读取登录 token，gh 未安装或未登录时为空
GITHUB_PERSONAL_ACCESS_TOKEN = "{{ exec(command='for g in $HOME/.local/share/mise/installs/gh/latest/*/bin/gh; do $g auth token 2>/dev/null || true; done') }}"
# 可选：提高 context7 的速率限制
# CONTEXT7_API_KEY = "ctx7sk-..."
EOF

exec bash   # 重新激活 mise，venv 在这一步创建

V=~/.local/share/claude-plugins-venv
uv pip install --python "$V/bin/python" pyyaml pyright readability-lxml html2text
```

升级这几个包：

```bash
uv pip install --python ~/.local/share/claude-plugins-venv/bin/python -U pyyaml pyright readability-lxml html2text
```

副作用：`_.python.venv` 写在全局配置中，所有激活 mise 的 shell 都会激活这个 venv。`python`、`python3` 指向它，`VIRTUAL_ENV` 也会被设置。在其他 uv 项目中运行 `uv` 时，它会提示 `VIRTUAL_ENV` 与项目 `.venv` 不一致并忽略，不影响结果。

IDE 等不经过 `mise activate` 的方式启动 claude 时，venv 不在 PATH：pyright-lsp 找不到 `python`。

---

## 3. 添加 marketplace 并安装插件

scope 默认是 user。优先安装上游维护的 Claude Code 原生插件，只有未提供插件市场或只暴露合集包的技能才在第 4 节以独立技能安装。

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
```

安装官方与社区插件。Entire 官方插件在 [4.5 节](#45-entire-cli-与官方技能)安装。

```bash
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
```

安装 [Trail of Bits 插件](https://github.com/trailofbits/skills)：

```bash
for p in \
    agentic-actions-auditor audit-context-building differential-review fp-check gh-cli \
    modern-python review-walkthrough rust-review \
    sharp-edges static-analysis supply-chain-risk-auditor variant-analysis
do
    claude plugin install "$p@trailofbits" --scope user
done
```

插件保留上游名称，用完整 ID 中的 `@trailofbits` 区分来源，例如 `differential-review@trailofbits`，技能用 `/differential-review:differential-review` 调用。`static-analysis@trailofbits` 一并提供 `semgrep`、`codeql` 和 `sarif-parsing` 三个技能。更新时运行 `claude plugin marketplace update trailofbits` 和 `claude plugin update <插件名>@trailofbits`；在 `/plugin` 的 Marketplaces 中为 `trailofbits` 开启 auto-update 后可自动更新，不需要本地转换。

安装写作技能插件（[the-elements-of-style](https://github.com/IceCodeNew/the-elements-of-style)）。Claude Code 的 marketplace 把每个技能列为独立插件，因此四个技能分别安装（上游已在 v2 移除 `writing-personal`）。插件默认禁用，由 ccr 按角色启用：

```bash
for p in writing-tech writing-en writing-ja writing-zh; do
  claude plugin install "$p@elements-of-style" --scope user
done
```

写作组合见 [3.2 写作技能组合](#32-写作技能组合)。

`fp-check` 包含 Stop 和 SubagentStop prompt hooks，可能增加模型调用费用；本仓库只在 `review` 配置启用它，路由和其他配置不加载。`remember` 只在 `router` 启用，避免每个子会话重复记录会话记忆。`context-mode` 通过本地沙箱与 SQLite FTS5 索引压缩大输出与长会话上下文（依赖 Node >= 24.15.0，内置 `node:sqlite`），在 `router` 和除 `quick` 外的 8 个专业角色启用，数据仅存于本机 `~/.context-mode`。`feature-dev` 在 `dev`、`oracle`、`review` 启用，直接提供官方只读子代理（`code-architect`、`code-explorer`、`code-reviewer`）。

`gh-cli` 的 hooks 拦截 GitHub 网页抓取及 curl/wget 请求，改用 `gh`，并通过 PATH shim 限制部分 `gh` 用法；它在 `dev`、`rust`、`go`、`python`、`frontend`、`review` 配置启用。认证见[登录与认证](#5-登录与认证)。会话结束会删除该会话的 `gh-clones-<session_id>` 临时克隆目录，其中的修改也会丢失；需要保留的工作放在其他目录。

`modern-python` 添加 PATH shims，拦截直接运行的 python/pip/pipx/uv-pip 命令并提示改用 uv；它只在 `python` 角色启用，`review` 不重复启用，避免拦截只读检查命令。`modern-go-guidelines`（提供 `use-modern-go`）和 `pydantic` 在对应语言开发角色和 `review` 启用。CodeQL、Semgrep 等分析工具按任务需要另行安装，安装插件不会安装这些工具。

`typesafe` 来自 [TypeSafe 官方技能仓库](https://github.com/typesafe-ai/skills)，提供 TypeSafe API 的使用说明，可用 `/typesafe:typesafe-ai` 调用。更新时运行 `claude plugin marketplace update typesafe-ai` 和 `claude plugin update typesafe@typesafe-ai`。使用 TypeSafe API 需要另行配置 API key，安装插件不需要。

脚本或管道中 stdin/stdout 不是终端时，给需要确认的安装加 `-y`。

`modern-web-guidance` 只由 `frontend` 配置启用；`redis-development` 保留安装但不默认启用；四个 `writing-*` 插件只由 `ccr` 配置启用。为 plain `claude` 保持禁用：

```bash
for p in redis-development modern-web-guidance; do
  claude plugin disable "$p@claude-plugins-official" --scope user
done
for p in writing-tech writing-en writing-ja writing-zh; do
  claude plugin disable "$p@elements-of-style" --scope user
done
```

### 3.1 插件归属

插件只安装一次（user scope）。每个插件在 [profiles.json](build/profiles/profiles.json) 中归入一个或多个配置。运行 [4.8 的 `ccr refresh`](#48-路由配置与-ccr) 后，每个配置的 `settings.json` 显式禁用其他插件，并启用本配置的插件。

53 个插件都有归属：52 个分派给 router 或对应角色，`redis-development` 不分派。user scope 默认启用 47 个，禁用 6 个：`modern-web-guidance`、`redis-development`、`writing-tech`、`writing-en`、`writing-ja`、`writing-zh`。

写作插件的归属见 [3.2](#32-写作技能组合)。

插件清单和 Dockerfile 是安装内容的来源。

环境安装 53 个插件（47 启用、6 禁用）。临时启用、排障和切换配置不需要重新联网；配置层只决定 `enabledPlugins` 和 `skillOverrides`。镜像只包含清单中的插件，未列出的插件不存在。

`~/.claude/commands/` 下的命令承载评审、计划、研究和开发流程：`/plan`、`/research`、`/feature`、`/review`、`/security-check`。命令正文是流程和验证要求，模型和用户都可调用。router 需要 `context-mode`、`remember` 和 `nowledge-mem` 的技能，因此不启用 `--disable-slash-commands`。实现类命令由 prompt 和 `disallowedTools` 限制。`ccr refresh` 把 [build/profiles/commands](build/profiles/commands) 同步到 `~/.claude/commands/`；同名但非 ccr 生成的文件会跳过并告警，不会覆盖用户自定义命令。

`ccr` 为所有会话生成共享配置目录 `~/.local/state/cc-router/claude/`，用 `--setting-sources user` 只加载该目录。目录中的 `settings.json` 只保留 `theme` 等少量偏好，不复制用户设置。`skills`、`commands`、`agents`、`plugins`、`.credentials.json` 符号链接到真实 `~/.claude`；`.claude.json` 保留 project trust，清空 user MCP。各配置再用 `--settings` 覆盖 `enabledPlugins` 和 hooks。这样用户 `settings.json`、user MCP 和专业配置的 hooks 不会进入会话，命令、只读子代理和 standalone skills 仍可使用。`fp-check` 只在 `review` 配置启用。

清单中的版本列只供核对，命令不据此锁定版本。批量安装前，先添加对应 marketplace：

```bash
cut -f1 claude-plugins.tsv | xargs -n1 claude plugin install --scope user
```

核对：

```bash
claude plugin list
```

### 3.2 写作技能组合

四个 `writing-*` 插件来自 [the-elements-of-style](https://github.com/IceCodeNew/the-elements-of-style)：`writing-tech` 管技术文本，`writing-en`、`writing-ja`、`writing-zh` 只放各自语言的规则（上游已移除 `writing-personal`）。

- `dev`、`rust`、`go`、`python`、`frontend`、`review`、`oracle`、`librarian`：`writing-tech` + `writing-en` + `writing-zh`。中文和英文是常态组合。
- `librarian`：额外启用 `writing-ja`。
- `quick` 不启用写作插件和 `context-mode`，保留 fff 搜索、ripwire 技能、单文件编辑和命令执行能力；本地只读搜索用 `--read-only` 强制。router 不启用写作插件。

`ux-writing` 在 `dev`、`review`、`librarian`、`frontend` 启用，`better-readme` 在 `dev`、`review`、`librarian` 启用，与 `i-see-n` `fast` 套件的文档规则保持一致。

---

## 4. 第三方技能

技能通常跟随上游默认分支。已提供 Claude Code 原生插件的技能（Waza 8 个独立插件、`document-skills`、`kami`、`slidev`、`playground`、`pydantic`、`modern-go-guidelines`、Trail of Bits 系列、写作插件、`feature-dev` 只读子代理）已在第 3 节安装；本节只安装没有独立原生插件的技能，以及 ripwire 自带技能。

Cloudflare CLI 与技能分开安装。Cloudflare 在 [cloudflare/skills](https://github.com/cloudflare/skills) 维护平台技能；第 3 节的 `cloudflare@claude-plugins-official` 已从该仓库安装，包含 cloudflare、wrangler、agents-sdk 等技能，在 `router` 和 `dev` 启用，本节不重复安装。该插件只供 Claude Code 使用，不通过镜像的 `~/.agents/skills` 提供给 Codex。使用 cf 时先运行 `cf --help`、`cf cli search "任务"` 发现命令。

### 4.1 上游直装

以下独立技能从各自上游直接安装（4.3）：

| 保留技能 | 上游 | 归属角色 |
|---|---|---|
| `i-see-n` | IceCodeNew/skills/i-see-n | dev / rust / go / python / frontend / oracle / librarian（`fast` 套件）；review（完整套件） |
| `testing-discipline` | IceCodeNew/skills/testing-discipline | dev / rust / go / python / frontend / review |
| `axiomatic-design-audit` | IceCodeNew/skills/axiomatic-design-audit | dev / review / oracle |
| `code-review-page` | IceCodeNew/skills/code-review-page | review |
| `devflow` | IceCodeNew/skills/devflow | dev |
| `doc-coauthoring` | IceCodeNew/skills/doc-coauthoring | dev / librarian |
| `fast-rust`、`modular-go`、`friendly-python` | IceCodeNew/psiace-skills | 对应语言角色与 review（`piglet` 已合入 `friendly-python`） |
| `how-to-read-code` | lichuang/how-to-read-code | dev / rust / go / python / frontend / review |
| `reclaim-code-entropy` | Yevanchen/reclaim-code-entropy | dev / rust / go / python / frontend（apply）；review（audit） |
| `scoped-change`、`worktree-pr`、`gh-stack` | scarletkc/agents、github/gh-stack | dev / rust / go / python / frontend（`gh-stack` 含 review） |
| `ux-writing`、`better-readme` | scarletkc/agents、tommy0103/better-readme-skill | dev / review / librarian（`ux-writing` 含 frontend） |
| `keel` | lencx/skills/skills/keel | dev / oracle |
| `website-login` | Lakr233/Cookey/skills/website-login | librarian |

旧技能 `tdd`、`piglet`、`karpathy-guidelines`、`team-onboarding`、`internal-comms`、`thermos`、`thermo-nuclear-review`、`thermo-nuclear-code-quality-review`、`test-audit` 已下线。Waza 的 8 个技能已改由第 3 节的 `@waza` 插件按角色提供；如果持久化主目录保留了旧独立技能目录，执行 `openskills remove` 清理后再运行 `ccr refresh --strict`。

### 4.2 ripwire 技能（官方 skills/install.sh）

mise 安装的 ripwire 压缩包带有 `skills/` 目录和 `skills/install.sh`。脚本把每个 `ripwire*` 技能软链接进 `~/.claude/skills`，链接目标是脚本所在目录。通过 mise 的 `latest` 路径执行，链接指向 `latest`，`mise upgrade` 后仍然有效。`ripwire-opt-remarks` 只用于开发 ripwire 本身，脚本默认跳过。

```bash
bash ~/.local/share/mise/installs/github-redhat-et-ripwire/latest/skills/install.sh
```

ripwire 升级后技能列表可能变化，重新执行同一条命令即可：新技能建立链接，上游删掉的技能被清理。

### 4.3 其余技能（openskills）

按子目录安装 [IceCodeNew/skills](https://github.com/IceCodeNew/skills) 与 [IceCodeNew/psiace-skills](https://github.com/IceCodeNew/psiace-skills) 中的技能，openskills 会在每个技能的 `.openskills.json` 中分别记录仓库和子路径。`openskills update` 沿用已记录的来源。如果持久化的主目录中已有其他来源的同名技能，先将对应的 `~/.claude/skills/<技能名>` 移到技能目录外备份，再执行安装命令。

`code-review-page` 组合 `i-see-n` 与第 3 节安装的 `review-walkthrough@trailofbits` 渲染器和模板。

`how-to-read-code` 在仓库根目录提供 `SKILL.md`，安装后按名称分派到实现角色与 `review`。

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
missing=0
for p in waza-check waza-health waza-hunt waza-learn waza-read waza-think waza-ui waza-write; do
  claude plugin list --json | jq -e --arg id "${p}@waza" \
    'any(.[]; .id == $id and .scope == "user" and ((.errors // []) | length == 0))' >/dev/null || {
    echo "missing Waza plugin: ${p}@waza" >&2
    missing=1
  }
done
if [ "$missing" = 0 ]; then
  echo "Waza plugins ok; run ccr refresh --strict after 4.8 installs ccr"
else
  echo "install the missing Waza plugins, then rerun this check" >&2
fi
```

镜像通过符号链接让 Codex 复用已安装的技能。手动安装时执行：

```bash
(
  set -euo pipefail
  walkthrough=$(claude plugin list --json | jq -er '
    .[] | select(.id == "review-walkthrough@trailofbits" and .scope == "user") | .installPath')
  mkdir -p "$HOME/.agents/skills"
  for s in "$HOME"/.claude/skills/*; do
    ln -sfnT "$s" "$HOME/.agents/skills/${s##*/}"
  done
  ln -sfnT "$walkthrough/skills/review-walkthrough" "$HOME/.agents/skills/review-walkthrough"
)
```

已有持久化 home 中若保留了已下线或已转为插件的旧独立技能，用下面命令清理后再运行 `ccr refresh --strict`，避免它们以未分类技能出现在 `ccr doctor` 中：

```bash
for old in \
  tech-doc-style-chinese japanese-tech-writing tdd piglet karpathy-guidelines \
  team-onboarding internal-comms \
  thermos thermo-nuclear-review thermo-nuclear-code-quality-review \
  test-audit check health hunt learn read think ui write
do
  openskills remove "$old" 2>/dev/null || true
  [ -L "$HOME/.agents/skills/$old" ] && unlink "$HOME/.agents/skills/$old"
done
```

更新全部 openskills 技能：

```bash
openskills update
```

技能依赖的命令：

| 技能 | 依赖 | 安装 |
|---|---|---|
| gh-stack | `gh stack` | gh 扩展，见下方命令 |

```bash
gh extension install github/gh-stack
```

#### 全局指令

镜像把 [system-prompt.md](https://github.com/IceCodeNew/skills/blob/master/system-prompt.md) 安装为 `~/.claude/CLAUDE.md`。`ccr refresh` 将它链接到共享配置目录。Codex 从 `~/.codex/AGENTS.md` 读取全局指令，`~/.agents/AGENTS.md` 也指向同一文件。

手动安装时，如果已有自定义指令，先备份并合并内容。以下命令用于首次安装，已有文件和链接会保留。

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
    if [[ ! -e "$file" && ! -L "$file" ]]; then
      ln -s ~/.claude/CLAUDE.md "$file"
    fi
  done
)
```

`openskills update` 只更新技能。更新全局指令时，另行下载 `system-prompt.md`，核对差异后合并到 `~/.claude/CLAUDE.md`。若 `ccr` 已安装，运行 `ccr refresh --strict`。

### 4.4 fff MCP 与搜索技能

[fff](https://github.com/dmtrKovalenko/fff) 提供本地文件查找和内容搜索。这里采用 fff 官方 MCP；社区技能和 `routing.md` 在 [IceCodeNew/searching-with-fff](https://github.com/IceCodeNew/searching-with-fff) 维护，本仓库只负责安装。通用技能目录不含 Amp 专属说明或配置；Amp 的 adapter 在独立仓库的 `amp/`，其他 harness 不安装。Claude Code 的操作保留在本手册。

官方安装脚本只安装二进制并打印注册建议，不自动注册 MCP，也不更改 Claude 的工具选择。下面固定已审查的 commit 和 SHA256；脚本内固定 v0.11.0，并校验对应平台的二进制。Linux amd64/arm64 使用静态 musl 可执行文件，不需要再装 Rust 或 Python/Node 搜索绑定。升级时重新审查脚本、内置版本和校验值，不能只替换 URL。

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
# fff 不注册到 user scope；4.8 的 ccr refresh 会把它写进每个角色和 router 的 mcp.json
```

技能与镜像使用下面固定提交的安装步骤。镜像固定 `FFF_SKILL_REVISION=6c2e4675ffe7635e02f5d4f9c6b4793b4863b151`（已合入技能仓库 master），只复制通用子目录，不安装 Amp adapter。手动复现：

```bash
(
  set -euo pipefail
  checkout=$(mktemp -d "${TMPDIR:-/tmp}/fff-skill.XXXXXXXX")
  trap 'rm -rf "$checkout"' EXIT
  git -C "$checkout" init -q
  git -C "$checkout" fetch --depth 1 https://github.com/IceCodeNew/searching-with-fff.git 6c2e4675ffe7635e02f5d4f9c6b4793b4863b151
  git -C "$checkout" checkout --detach -q FETCH_HEAD
  test "$(git -C "$checkout" rev-parse HEAD)" = 6c2e4675ffe7635e02f5d4f9c6b4793b4863b151
  openskills install "$checkout/searching-with-fff" -g -y
)
```

MCP 使用绝对二进制路径，不依赖 PATH。不要给服务传构建目录或固定仓库路径：fff 默认搜索启动目录，Git 子目录会解析到当前 worktree 根，工具参数不能切换到另一个仓库。通过 `ccr spawn --profile dev|rust|go|python|frontend|review|librarian|oracle|quick` 在目标 worktree 启动子会话，本地只读搜索用 `ccr spawn --profile quick --tier medium --read-only`。用 `/mcp` 检查 `fff` 是否 connected，用 `/skills` 检查 `searching-with-fff`，也可以显式调用 `/searching-with-fff`。所有角色和 router 都加载 fff；它比反复 grep 更快，成本低于模型默认的多轮搜索。

技能 description 用于模型判断是否加载技能。正文选择 fff server 的 `find_files`、`grep` 或 `multi_grep`，并要求解析宿主暴露的工具名前缀（Claude Code 中为 `mcp__fff__*`），细节放在按需读取的 `routing.md`。这些是引导，不是强制工具拦截，也不保证每次自动触发。连接失败时技能要求报告问题，不静默换成 grep/rg 或自制扫描器。本节不新增 hooks、不修改 `CLAUDE.md`、不设置全局 MCP 加载环境变量。

#### 减少无关会话的影响

Claude Code 没有像 skill description 那样按关键词或行为自动启用单个 MCP server 的官方机制。MCP 注册、连接和工具定义加载是不同阶段：

| 方法 | 能解决什么 | 限制 |
|---|---|---|
| local/project scope | 只在所选项目提供 fff，避免其他项目加载 | local 私有配置保存在 `~/.claude.json` 的项目记录；project 写入 `.mcp.json`，需要项目信任或审批 |
| `/mcp` 中 Disable/Enable | user-scope 服务按项目持久禁用，需要时重新启用 | skill 不会自行启用被禁用的 server |
| Tool Search | 按需加载完整工具定义 | 工具名称和 server instructions 仍会加载；自定义 API 地址默认回退到预加载，代理必须兼容 tool reference 才能开启 |
| `MCP_DISCOVERY_CACHE=1`（可选） | 缓存发现结果，允许延迟连接到首次使用 | 主要减少启动和连接工作，不等于省掉工具定义上下文；不是关键词触发 |

fff 不注册到 user scope，只写进每个角色和 router 的 `mcp.json`。存在旧 user-scope 注册时，先移除：

```bash
claude mcp remove --scope user fff
# 只想在单个项目使用 fff 时，改用项目 MCP 配置，不要改回 user scope
# 可参考 build/profiles/profiles.json 的 mcpServers，把 fff 写进项目的 .mcp.json
```

单次会话完全不加载已注册 MCP，可用 `claude --strict-mcp-config --mcp-config '{"mcpServers":{}}'`；这也会排除其他 MCP，不适合作为日常默认值。

当前官方文档的 `ENABLE_TOOL_SEARCH` 未设置时默认延迟 MCP 定义，但有模型和代理兼容性回退；`auto` 按上下文占比阈值决定是否延迟，`true` 强制延迟，`false` 预加载。这里不修改它，避免影响其他 server。Claude Code v2.1.280+ 默认把每个工具 description 和每个 server instructions 各截到 2,048 字符；这不是全部 MCP 的总上下文上限。`CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` 是全局设置，不在本方案中调整。详情见 [Claude Code MCP 文档](https://code.claude.com/docs/en/mcp)。

也可用 `openskills install IceCodeNew/searching-with-fff/searching-with-fff -g -y` 跟随默认分支，并用 `openskills update searching-with-fff` 更新。上面固定提交的安装应审查新提交后重新执行 checkout/安装步骤，不能依赖临时 checkout 做更新。移除时先从 `profiles.json` 的 `mcpServers` 和各配置的 `mcp` 列表去掉 fff 并运行 `ccr refresh`，旧 user scope 再执行 `claude mcp remove --scope user fff`，最后用 `openskills remove searching-with-fff`；二进制和 fff 缓存由用户核对路径及使用状态后另行清理。镜像通过重建更新；已有 `/home/nonroot` 卷会遮住新镜像内的配置和技能，需要在卷中执行相同安装或更新步骤。

#### 持久化 home 的注册修复

新镜像的 `/usr/local/share/claude-dev/mcp.json` 默认为空。独立 MCP 服务器（`fff` 写入全部角色与 router，`cloudflare-docs` 写入 `dev`、`frontend`、`librarian`）由 `ccr refresh` 从 [profiles.json](build/profiles/profiles.json) 生成到 `~/.local/state/cc-router/profiles/*/mcp.json` 和 `runtime/router-mcp.json`，启动会话时通过 `--mcp-config` 加载；插件自带的 MCP（`context-mode`、`context7`、`github`、`firecrawl`、`cloudflare`、`telegram`）随插件加载。持久化 home 中的旧 user-scope fff 不会自动删除，但 `ccr` 会忽略它；按上面的 `claude mcp remove --scope user fff` 清理。

`entrypoint.sh` 保留 `--init-mcp` 机制，供以后新增镜像级 MCP 默认项使用；损坏配置不会重置，入口脚本输出警告后仍提供 SSH。

已有运行环境执行一次刷新，不会启动 SSH：

```bash
ccr refresh --strict
jq '.mcpServers' ~/.local/state/cc-router/profiles/dev/mcp.json
```

当前 checkout 的入口脚本也支持 `bash build/entrypoint.sh --init-mcp <defaults.json>`。默认清单不放在 home 内，因此不会被持久卷覆盖。Claude CLI 可能同时执行自身的配置迁移。

注册不会为已启动的会话热加载工具。在 `/mcp` 中重新连接，或重新启动 Claude。需要移除默认项时，设置容器环境变量 `CLAUDE_DEV_SKIP_MCP="fff"`（多个名称以空格分隔），避免下次启动补回；该变量不删除已有注册，也不改变项目禁用记录。

### 4.5 Entire CLI 与官方技能

[Entire CLI](https://entire.io/features/cli) 提供会话 checkpoint、历史检索与代码解释。官方技能通过 `entire@entire-skills` 插件提供，包含检索、解释、审查、会话交接等工作流，不需要重复安装独立技能。插件不自动软链接给 Codex。

Entire CLI 通过 mise 的 GitHub backend 安装官方 release，下载、平台选择和安装由 mise 管理：

```bash
mise use -g github:entireio/cli@latest
entire version
```

同一 release 中的 `git-remote-entire` 一并提供。更新使用 `mise upgrade github:entireio/cli`；镜像不设置 `ENTIRE_NO_AUTO_UPDATE`，保留 Entire 自身的更新行为。

官方技能跟随上游默认分支安装：

```bash
claude plugin marketplace add entireio/skills
claude plugin install entire@entire-skills --scope user
```

已有持久化 home 会覆盖镜像中的工具与插件配置，需要在该 home 内执行上述 mise 和插件安装。

安装不会启用记录。不要用裸 `entire` 做安装检查，它可能启动设置流程。`entire enable` 会写入项目 `.claude/settings.json`、Git hooks 和 `.entire`，即使使用 `--local` 也会写入项目 hook 配置。启用后，后续 `git push` 默认推送会话 checkpoint，可能包含提示词、工具结果和图片；本地原始 transcript 不脱敏，提交中的秘密扫描也不等于完整隐私保护。公开仓库尤其需要核对上传内容。

明确要为当前项目启用记录后，运行：

```bash
ENTIRE_TELEMETRY_OPTOUT=1 entire enable --agent claude-code --local \
  --no-init-repo --telemetry=false --skip-push-sessions
```

该命令关闭自动推送 checkpoint，不保证完全不联网。镜像默认设置 `ENTIRE_TELEMETRY_OPTOUT=1`，不禁用自动更新。远程历史检索仍需单独登录；技能中的跨会话检索和提交关联操作也需按实际工作流确认。

### 4.6 安全 hooks

#### 脚本入口与安装

[build/hooks](build/hooks) 按职责提供可直接执行的 Python hook，JSON 从 stdin 读入，结果写到 stdout。每个 hook 只负责一项策略；`_hook_common.py` 只复用 shell 解析和 hook 协议，不分发或组合策略。不需要安装本仓库的 Python 包，也没有仅转调 Python 的 shell 包装。复制使用时保留整个 hooks 目录，依赖 Python 与 `bashlex`。

| 脚本 | 职责 | 使用事件 |
|---|---|---|
| `block-rm.py` | 各模式拒绝通过 `Bash` 或 `context-mode`（`ctx_execute`/`ctx_batch`）执行 shell `rm`；`PATH` 中有 trash-cli 的 `trash-put` 时提示改用它，否则提示 `trash` | 工具执行前 |
| `protected-branches.py` | 统一检查 `Bash`、`context-mode` 和 GitHub MCP 的 push、PR 合并及指定 PR 的会话授权 | 工具执行前、用户提交消息 |
| `require-tmux.py` | 要求通过 `Bash` 或 `context-mode` 启动的 dev server 运行在 tmux 中 | 工具执行前 |
| `post-edit-check.py` | 编辑后文件级诊断 | 写入或编辑后 |
| [`configure-claude.py`](build/harness/claude/configure-claude.py) | 位于 `build/harness/claude`，只配置 Claude Code 的 hook 注册及启停 | 手动执行或镜像启动 |

镜像在 Dockerfile 的 `venv` 阶段统一安装 Python 依赖。hooks 复用 `/usr/bin/python3.13`，只向其本地依赖目录补充 `bashlex`；脚本放在 `/opt/claude-safety/hooks`，注册器放在 `/opt/claude-safety/harness/claude`，不创建 hooks 专用 venv。解释器、依赖和脚本都不受 home 卷覆盖，并自动注册 Claude Code hooks。手动安装在本仓库根目录执行，checkout 需长期保留：

```bash
uv venv --python 3.13 "$HOME/.local/share/claude-hooks-venv"
uv pip install --python "$HOME/.local/share/claude-hooks-venv/bin/python" 'bashlex==0.18'
"$HOME/.local/share/claude-hooks-venv/bin/python" -E -s build/harness/claude/configure-claude.py
```

注册器使用当前 Python 解释器的绝对路径注册各脚本，不需要为 hook 增加 shell 启动层。`-E -s` 忽略 Python 环境变量和用户级 site-packages，并允许从同一可信 hooks 目录加载 `_hook_common.py`；不要把不可信文件放入该目录。Python 3.13 是镜像验证使用的版本。

其他 harness 可直接调用入口，不运行 `configure-claude.py`。例如：

```bash
printf '%s\n' '{"tool_name":"Bash","tool_input":{"command":"rm -- example"},"permission_mode":"default"}' \
  | "$HOME/.local/share/claude-hooks-venv/bin/python" -E -s build/hooks/block-rm.py
```

输入沿用 `tool_name`、`tool_input`、`cwd`、`session_id`、`permission_mode` 和 `hook_event_name` 等事件字段。输出采用 Claude Code 的 `hookSpecificOutput` 协议；其他 harness 必须映射事件字段，并将 `permissionDecision: deny` 转为真正的阻止执行。仅显示 JSON 不构成保护。跨 harness 的消息来源判定由宿主负责，不保证即插即用。

#### 选择性启停

在镜像中配置所有默认 hooks：

```bash
/usr/bin/python3.13 -E -s /opt/claude-safety/harness/claude/configure-claude.py
```

仅关闭或重新启用编辑后检查：

```bash
/usr/bin/python3.13 -E -s /opt/claude-safety/harness/claude/configure-claude.py --disable post-edit-check
/usr/bin/python3.13 -E -s /opt/claude-safety/harness/claude/configure-claude.py --enable post-edit-check
```

手动安装使用已安装 `bashlex` 的 Python 解释器，并把脚本路径换成 checkout 中的 `build/harness/claude/configure-claude.py`。可列出多个职责名称：`block-rm`、`protected-branches`、`require-tmux`、`post-edit-check`。选择保存在用户 `settings.json`；初始化不重新启用已关闭项，并保留其他用户 hooks。`--uninstall` 移除全部注册和启停选择。`/hooks` 可查看独立注册，修改后重启会话。

`configure-claude.py` 只维护 plain `claude` 的 user-scope 注册。`ccr` 的专业配置不读取用户 settings；`ccr refresh` 读取同样的 `CLAUDE_DEV_HOOK_*` 选择，把启用中的 hook 写进每个配置的 `settings.json`。关闭 `post-edit-check` 后重新运行 `ccr refresh` 即可在所有配置生效。

#### 分支保护与合并授权

各模式禁止直接 push 到受保护分支，普通功能分支 push 和 force push 不额外限制。默认分支、GitHub 标记的受保护分支与[常见分支策略](build/hooks/protected-branches.json)共用同一判断；策略不默认匹配 `dev*` 或 `staging`，但它们如果是默认分支或已受 GitHub 保护，仍会被拦截。

push 需明确指定目标；不接受未知的变量展开、批量或通配 refspec。remote 配置 push 映射时，需写明 `source:refs/heads/destination`，避免源名称掩盖真实目标。直接 push 不能使用 PR 授权绕过，需改走 PR。

可用独立命令 `git -C /path/to/worktree push origin feature` 选择工作树。支持 `-C <目录>`、`-C<目录>`、相对路径和连续 `-C`；相对路径从前一个目录解析，空 `-C ''` 保持目录不变。remote、push 映射和 HEAD 均在最终目录中检查。此形式只接受字面参数，不接受其他 Git 前置选项、shell 展开、重定向、wrapper 或复合命令；路径中的 `$`、反引号、`~`、`*`、`?`、方括号和花括号也会保守拒绝。`cd`、`pushd`、`export` 与 push 同句仍被拒绝。

`bypassPermissions` 模式合并受保护分支前，用户在当前仓库的对话中单独回复：

```text
允许合并 PR #123
```

授权绑定会话、GitHub host、仓库和 PR，不跨会话复用；同一会话在恢复或压缩后保留授权。`撤销合并 PR #123` 移除当前会话同编号 PR 的授权，不依赖网络；`撤销所有合并授权` 清除当前会话授权。引用、代码示例、工具结果和已标识自动消息不提供授权。

拒绝只阻止本次操作。agent 应用普通消息申请授权，同时继续测试、文档及其他不依赖合并的工作，不使用阻塞式提问。授权不会执行合并，也不能取消已经向 GitHub 提交的自动合并或队列任务。

支持 `gh pr merge`（含 `--auto`）、REST 合并与 GitHub MCP `merge_pull_request`。GraphQL 合并和不透明请求体改用明确的 `gh pr merge <number> -R owner/repo`。无法确认目标、元数据或授权状态时拒绝执行。

#### 其他规则与边界

- `block-rm` 覆盖绝对路径、常见包装命令、命令替换和嵌套 shell；普通文本、Docker `--rm` 和 `docker rm` 不误当成 shell `rm`。
- dev server 使用 tmux，普通构建或帮助命令不受限。
- 编辑后使用本地 ruff、oxlint、rustfmt、gofmt；缺工具时提示并跳过，不隐式下载包，不构建整个项目。诊断保留状态和完整输出，最长运行 20 秒。
- `nice`、`time`、`setsid`、`timeout` 和 `busybox`/`toybox sh -c` 后面的命令同样检查。无法解析的 shell 语法会被拒绝并说明原因。
- hooks 是工具调用保护，不是进程隔离。任意解释器脚本、改名二进制及其他程序内部子进程不在保证范围；用户或宿主可修改、禁用 hooks。
- CLI/Paseo 等宿主必须如实传递用户输入。hook 无法区分恶意宿主伪造的、与人类输入相同的裸文本。

### 4.7 重新加载

技能使用 `/reload-skills` 重新加载；MCP 注册使用 `/mcp` 检查和重连，必要时重启。hooks 修改后检查 `/hooks` 并重启会话，不把技能重载当作 hook 或 MCP 重载。

### 4.8 路由配置与 ccr

`ccr` 是唯一日常入口。它读取 [profiles.json](build/profiles/profiles.json)，生成每个配置的 settings、prompt、mcp 和 router agent，然后用后台会话分发任务。完整协议见 [README 日常使用](README.md#日常使用)。

镜像已包含 `/usr/local/bin/ccr` 和 `/opt/cc-router`，首次登录后直接运行：

```bash
ccr refresh --strict
ccr doctor --strict
ccr
```

`ccr` 默认以 Claude Code 的 `auto` 权限模式启动，派生的子会话默认继承同一模式；`ccr spawn --permission-mode <mode>` 可对单次派发覆盖。需要跳过全部权限检查时运行 `ccr yolo`，它以 `bypassPermissions` 启动路由，子会话也继承。`auto` 是否可用取决于账号、提供商和模型；不可用时 Claude Code 回退到 Manual。细节见 [Claude Code 权限模式](https://code.claude.com/docs/en/permission-modes)。

本地只读搜索用 `ccr spawn --profile quick --tier medium --read-only`；`--read-only` 在子会话 settings 中加入 Edit、Write、NotebookEdit 的 deny，并设置 `CCR_READ_ONLY=1`。

路由为每个子会话设任务超时（`easy` 15 分钟、`medium` 30 分钟、`hard` 60 分钟），每 10 分钟检查全部子会话；20 分钟没有新输出或进展时先提醒，再停下并缩小范围重派。两个期限都是软限制，停下前要核对会话 JSONL、ledger 和后台任务输出。进度汇报和提问规则（每 10 分钟汇报、超时判断、卡点重试、8 分钟等待、中文提问格式）统一维护在 [router prompt](build/profiles/prompts/router.md) 的 “Timeouts and drift” 和 “Progress, blockers, and questions” 两节；README 只引用这一处。

`dev`、`rust`、`go`、`python`、`frontend`、`oracle`、`quick` 和 `review` 在完成设计、实现或修复后做消融：逐个移除新增的抽象和设计，只保留当前需求需要的部分。所有配置的交付物都按最终状态自包含地写，不提草稿、版本、评审轮次或被取代的决定。

进入子会话后可以调用 `~/.claude/commands/` 下的命令，例如 `/plan`、`/research`、`/feature`、`/review`、`/security-check`。路由保留命令可见，但 prompt 要求实现类命令分发给对应配置；只有只读的 `/plan`、`/research` 可按用户明确要求原地执行。命令来源见 [build/profiles/commands](build/profiles/commands)。

手动安装时，把脚本和 profile 源放到用户目录。`ccr` 依次查找 `$CCR_SOURCE_DIR`、`/opt/cc-router`、`~/.local/share/cc-router`：

```bash
install -Dm755 build/ccr/ccr.py ~/.local/bin/ccr
mkdir -p ~/.local/share/cc-router
cp -R build/profiles/* ~/.local/share/cc-router/
cp -R build/hooks ~/.local/share/cc-router/hooks
export PATH="$HOME/.local/bin:$PATH"
export CLAUDE_HOOK_PYTHON="$HOME/.local/share/claude-hooks-venv/bin/python"
export CCR_HOOKS_DIR="$HOME/.local/share/cc-router/hooks"
ccr refresh --strict
ccr doctor --strict
```

把两条 `export` 加进 `~/.bashrc`（Zsh 用 `~/.zshrc`），否则新开的 shell 在自动 refresh 时会回退到系统 Python，找不到 `bashlex`。`CLAUDE_HOOK_PYTHON` 指向[4.6](#46-安全-hooks)创建的 hooks venv。

模型档位用环境变量覆盖，默认 `CCR_ROUTER_MODEL=haiku`、`CCR_HARD_MODEL=opus`、`CCR_MEDIUM_MODEL=sonnet`、`CCR_EASY_MODEL=haiku`。路由要「便宜、快、上下文大」时，把它设成提供商中符合条件的别名，然后重新运行 `ccr refresh`：

```bash
export CCR_ROUTER_MODEL=fable   # 例：网关把 fable 映射到 1M 上下文的便宜模型
export CCR_HARD_MODEL=opus
export CCR_MEDIUM_MODEL=sonnet
export CCR_EASY_MODEL=haiku
ccr refresh
```

升级插件或技能后重新运行 `ccr refresh`；持久化 home 的启动脚本也会自动执行。旧的 user-scope fff 按 4.4 移除。`ccr` 不修改用户 `settings.json`，只写 `~/.claude/agents/ccr-router.md`（已有文件先备份为 `.bak`）。路由和子会话使用 `~/.local/state/cc-router/claude/` 共享配置目录，`~/.claude/agents` 等以符号链接进入，所以该文件会自动加载；`ccr` 仍用 `--agents` 内联传入同一份定义作为兜底。

`ccr doctor` 会提示 user settings 中已启用的插件被 ccr 忽略。这是预期结果：plain `claude` 仍按用户 `settings.json` 加载插件，各配置的启用集合只由 `ccr` 生成的文件决定。

### 4.9 持久化 home

容器可把 `/home/nonroot` 挂载为卷，保留认证、配置和会话数据。卷会遮住新镜像中的工具、插件和技能；重建镜像不会更新卷内的这些内容。

升级时，在持久化 home 内重新执行第 1 至第 4 节的 mise、插件和技能安装步骤，再运行 `ccr refresh --strict`。启动脚本会运行 `ccr refresh`，让配置跟随已安装插件重新生成。MCP 注册补齐不等于整体升级该卷。

---

## 5. 登录与认证

先完成 Claude Code 本身的认证；已通过环境变量或宿主配置凭据时，只检查状态：

```bash
claude auth status
claude auth login
```

各集成单独配置，不把凭据写入 Dockerfile：

| 插件 | 操作 |
|---|---|
| commit-commands、coderabbit autofix、github MCP、gh-cli | `gh auth login` |
| coderabbit | `coderabbit auth login`（EU 区加 `--region eu`） |
| firecrawl | `firecrawl login --browser`，或 `firecrawl login --api-key fc-...`，或设置 `FIRECRAWL_API_KEY` |
| cloudflare MCP | 在 claude 中执行 `/mcp`，选中后在浏览器授权 |
| telegram | 在 claude 中执行 `/telegram:configure <bot token>`，然后用 `claude --channels plugin:telegram@claude-plugins-official` 启动 |
| nowledge-mem | 本机运行 Mem 时不用配置；连接远程服务器见下 |
| cloudflare wrangler（可选） | `wrangler login`；没有浏览器时设置 `CLOUDFLARE_API_TOKEN`，turnstile 还需要 `CLOUDFLARE_ACCOUNT_ID` |
| Cloudflare cf CLI | `cf auth login`；SSH 或容器中用 `cf auth login --no-browser`，按提示在本机浏览器完成设备授权；自动化可设置 `CLOUDFLARE_API_TOKEN` |
| remember、context-mode | 沿用 claude 本身的登录或纯本地运行，不用单独配置 |

```bash
gh auth login
coderabbit auth login
firecrawl login --browser
cf auth login --no-browser

# nowledge-mem 远程模式
nmem config client set url "https://your-server"   # 换成服务器地址
nmem config client set api-key "your-api-key"     # 换成 API key
nmem status
```

修改 `[env]` 或登录 gh 后，从新开的 shell 重启 claude，github MCP 才能拿到 token。

cf 的 OAuth 登录与 Cloudflare MCP 授权是两件事，需要分别授权。`CLOUDFLARE_API_TOKEN` 优先于 cf 保存的 OAuth 凭据；使用 OAuth 登录时先取消该变量。凭据只在运行时配置，不写入 Dockerfile。

---

## 6. 验证

检查工具在 PATH 上；perl 来自系统，fff 用绝对路径验证：

```bash
for c in perl jq gh node bun nmem firecrawl coderabbit cf \
         pyright-langserver typescript-language-server gopls rust-analyzer cargo claude; do
  printf '%-28s %s\n' "$c" "$(command -v $c || echo MISSING)"
done

# 共享 venv 已激活：python、python3.13、pyright-langserver 都应来自 ~/.local/share/claude-plugins-venv/bin
echo "VIRTUAL_ENV=$VIRTUAL_ENV"
command -v python python3.13 pyright-langserver
python -c 'import yaml; print("pyyaml ok")'
ls -l "$(mise where npm:typescript-language-server)/node_modules/typescript"   # 指向 typescript 6
rustc --print sysroot | xargs -I{} test -d {}/lib/rustlib/src/rust/library && echo "rust-src ok"
[ -n "$GITHUB_PERSONAL_ACCESS_TOKEN" ] && echo "github token ok" || echo "github token EMPTY"
gh auth status
coderabbit auth status
firecrawl --status
cf --version
cf cli search "list zones"   # 命令发现，不执行 API 操作
cf auth whoami              # 登录后核对身份
nmem status
openskills list
"$HOME/.local/bin/fff-mcp" --version
jq '.mcpServers | keys' ~/.local/state/cc-router/profiles/dev/mcp.json
jq '.mcpServers | keys' ~/.local/state/cc-router/profiles/librarian/mcp.json
ccr profiles
ccr doctor --strict
test -r ~/.claude/skills/searching-with-fff/SKILL.md
test -r ~/.agents/skills/searching-with-fff/SKILL.md
test -r ~/.claude/skills/i-see-n/SKILL.md
test -r ~/.claude/skills/how-to-read-code/SKILL.md
test -s ~/.claude/CLAUDE.md
test ~/.local/state/cc-router/claude/CLAUDE.md -ef ~/.claude/CLAUDE.md
test ~/.codex/AGENTS.md -ef ~/.claude/CLAUDE.md
test ~/.agents/AGENTS.md -ef ~/.claude/CLAUDE.md
jq -e '.skillOverrides["code-review-page"] == "on" and .skillOverrides["i-see-n"] == "on" and .enabledPlugins["review-walkthrough@trailofbits"] and .enabledPlugins["feature-dev@claude-plugins-official"] and .enabledPlugins["context-mode@context-mode"]' \
  ~/.local/state/cc-router/profiles/review/settings.json
jq -e '.enabledPlugins["context-mode@context-mode"] == true' \
  ~/.local/state/cc-router/runtime/router-settings.json
node -e 'import("node:sqlite")' && echo "node:sqlite ok"
gh stack --help | head -1
```

启动路由 `ccr` 后：

```text
/mcp                  # fff + context-mode + nmem/remember/cloudflare/telegram 的插件 MCP
/hooks                # 路由 hint + 安全 PreToolUse hooks + context-mode/remember/nmem 的 hooks
/plugin               # 只启用 context-mode/nmem/remember/cloudflare/telegram
/skills               # searching-with-fff + 上述插件的技能
```

用 `ccr spawn --profile dev --tier easy --name verify --prompt-file -` 派一个验证子会话，attach 后检查：

```text
/mcp                  # dev 配置应看到 fff connected
/hooks                # block-rm、protected-branches、require-tmux、post-edit-check
/skills               # 只应出现 dev 配置的技能
/feature              # 命令可被模型或用户直接调用
```

### 仓库验收

在 checkout 根目录执行；镜像 smoke 还会校验已安装脚本和实际交互式别名。手动运行安全测试时设置专用解释器：

```bash
CLAUDE_HOOK_PYTHON="$HOME/.local/share/claude-hooks-venv/bin/python" python3 -B build/test-safety-hooks.py
python3 -B build/test-mcp-bootstrap.py
python3 -B build/test-fff.py
python3 -B build/test-entire.py
python3 -B build/test-docs.py
```

这些检查使用隔离目录，不通过测试合并远端 PR。完整镜像验证：

```bash
docker buildx build --target smoke --file build/Dockerfile .
```
