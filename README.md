# claude-code-plugins-setup

预装 Claude Code、Codex、ripwire、Entire CLI 与安全 hooks 的 Linux 开发镜像。每个角色按需加载插件和技能，适用于可信单人开发环境，不提供多租户隔离。

## 快速开始

前置条件：Docker（含 Buildx）、SSH 客户端与 SSH 公钥。

```bash
docker buildx build --load -t claude-dev --file build/Dockerfile .
docker run -d --name claude-dev -p 8964:8964 \
  -e SSH_AUTHORIZED_KEYS="$(cat ~/.ssh/id_ed25519.pub)" \
  claude-dev
ssh -p 8964 nonroot@localhost
```

首次登录后完成[登录与认证](claude-plugins-setup.md#5-登录与认证)，再按[验证](claude-plugins-setup.md#6-验证)检查环境。不使用容器时，按[手动安装手册](claude-plugins-setup.md#1-系统包和-mise)在 Linux 本机复现。

## 日常使用

`ccr` 是唯一日常入口，负责路由意图、派发后台子会话与维护上下文：

```bash
ccr                 # 启动路由（默认 auto 权限模式；不可用时回退 Manual）
ccr yolo            # 启动路由（bypassPermissions 模式）
ccr profiles        # 查看角色、插件与技能归属
ccr doctor --strict # 检查配置隔离与生成物
ccr spawn --profile rust --tier easy --name small --prompt-file - <<'PROMPT'
Fix the clippy warning in src/lib.rs. Do not change unrelated code.
PROMPT
ccr spawn --profile quick --tier medium --read-only # 只读搜索（禁用 Edit/Write/NotebookEdit）
ccr summary         # 汇总子会话进度
```

路由与子会话的超时、停滞干预及交付规则见 [router.md](build/profiles/prompts/router.md)，权限覆盖与模型配置见[路由配置与 ccr](claude-plugins-setup.md#48-路由配置与-ccr)。

## 功能范围

| 功能 | 说明 |
|---|---|
| 路由与角色 | `ccr` 分发 `quick`、`dev`、`rust`、`go`、`python`、`c-cpp`、`frontend`、`review`、`librarian`、`oracle`；配置见 [profiles.json](build/profiles/profiles.json) |
| 角色命令 | `/plan`、`/research`、`/feature`、`/review`、`/security-check`；定义见 [commands](build/profiles/commands) |
| 开发与审查套件 | 开发与文档角色按 `i-see-n` `fast` profile 执行；`review` 执行完整评审（Phase 1 `review` + Phase 2 `deep`），按需用 [code-review-page](https://github.com/IceCodeNew/skills/tree/master/code-review-page) 和 [review-walkthrough](https://github.com/trailofbits/skills/tree/main/plugins/review-walkthrough/skills/review-walkthrough) 生成交互式 HTML 评审页 |
| 全局指令与子代理 | Claude Code、`ccr` 与 Codex 共享 [system-prompt.md](https://github.com/IceCodeNew/skills/blob/master/system-prompt.md)；只读子代理 `code-architect`、`code-explorer`、`code-reviewer` 由 `feature-dev` 在 `dev`/`oracle`/`review` 提供；[安装与更新](claude-plugins-setup.md#全局指令) |
| 写作与文档技能 | `writing-tech`、`writing-en`、`writing-zh`、`ux-writing`、`better-readme` 及 `document-skills`/`kami`/`slidev`/`playground` 按角色启用；[组合](claude-plugins-setup.md#32-写作技能组合) |
| 工具链 | `mise` 管理 CLI，`uv` 管理共享 Python 环境；前端新项目默认 `oxlint`/`oxfmt`，已有项目沿用仓库配置 |
| 代码搜索与 MCP | 全部 10 个角色启用 [ripwire](claude-plugins-setup.md#42-ripwire-技能官方-skillsinstallsh) 做代码导航与调用图分析，未索引文件由内置 `Glob`/`Grep` 兜底；`cloudflare-docs` 在 `dev`/`frontend`/`librarian` 加载，`context-mode` 在 `router` 及除 `quick` 外的专业角色加载；[MCP 配置](claude-plugins-setup.md#44-独立-mcp-配置) |
| Entire | 预装 CLI 与官方插件，不自动启用会话记录；[启用与范围](claude-plugins-setup.md#45-entire-cli-与官方技能) |
| 安全 hooks 与回收 | 拦截 shell `rm`（交互式 `rm` 提示 `trash-put` 并返回失败）、阻止未经授权的受保护分支推送、要求 dev server 运行在 tmux、编辑后运行本地 linter；[规则与启停](claude-plugins-setup.md#46-安全-hooks) |

## 注意事项

- 容器以 `nonroot`（UID 65532）运行 `sshd`，仅允许公钥登录，`nonroot` 拥有免密 `sudo`。
- 挂载 `/home/nonroot` 持久卷会遮住新镜像中的工具、插件和技能；升级方法见[持久化 home](claude-plugins-setup.md#49-持久化-home)。

## 文档与开发

- [安装手册](claude-plugins-setup.md)：本机复现、插件与技能、MCP、hooks、认证和验证。
- [插件清单](claude-plugins.tsv)：安装状态与角色归属快照（非版本锁文件）。
- [配置清单](build/profiles/profiles.json)：角色插件、技能、MCP、模型与 prompt 的单一来源。
- 镜像构建、profile 生成与验证流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。
