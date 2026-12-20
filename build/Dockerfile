# syntax=mirror.gcr.io/docker/dockerfile:1.27.0@sha256:bde3983e9c939224420ddaf6b784cc30e09b035a4dea01f581230c50809f372e

# Stages are grouped by how often their inputs change, and each lands in the final image
# through COPY --link. A Claude Code bump rebuilds the claude stage and replaces its layer;
# every other layer keeps its digest, so CI skips them and users do not re-pull them.
# Stages that install "latest" versions (toolchains, cli, npm-tools, browsers, venv,
# agent-config) rebuild only when their own instructions or the mise stage change.

FROM icecodexi/python:debian-nonroot@sha256:083d6b22c4ad0f0c5e78484bad1b92fbcd110eeaca59a2697a48db3b1de86269 AS secure-mirrors
COPY --link <<npm <<pip <<uv /

registry=https://npm.flatt.tech/
npm

[global]
index-url = https://pypi.flatt.tech/simple/
pip

[[index]]
url = "https://pypi.flatt.tech/simple/"
default = true
uv

USER root:root
ENV HOME=/home/nonroot
RUN mkdir -p \
    "/secure-mirrors/${HOME}/.config/pnpm/" \
    "/secure-mirrors/${HOME}/.config/pip/" \
    "/secure-mirrors/${HOME}/.config/uv" \
    && cp -f /npm "/secure-mirrors/${HOME}/.npmrc" \
    && cp -f /npm "/secure-mirrors/${HOME}/.config/pnpm/auth.ini" \
    && cp -f /pip "/secure-mirrors/${HOME}/.config/pip/pip.conf" \
    && cp -f /uv  "/secure-mirrors/${HOME}/.config/uv/uv.toml"


FROM ghcr.io/astral-sh/uv:0.12.19@sha256:04d046b13e60d6bcec73cbc5e1cad25d680dea90c8573340950a0ac2d1aef424 AS uv-bin


FROM icecodexi/python:debian-nonroot@sha256:083d6b22c4ad0f0c5e78484bad1b92fbcd110eeaca59a2697a48db3b1de86269 AS mise
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
USER root:root
# git, curl and lsof are not in the mise registry; perl comes with Debian.
# openssh-server runs as nonroot (see entrypoint.sh); sudo stands in for root login.
RUN extrepo enable mise \
    && install_packages \
        libatomic1 mise \
        build-essential musl \
        curl \
        fd-find findutils \
        git patchutils \
        jq \
        lsof \
        ncdu \
        openssh-server \
        plocate procps psmisc px \
        ripgrep rsync \
        sudo \
        tmux trash-cli \
        vim \
        zstd \
    && rm -f /etc/ssh/ssh_host_* \
    && echo 'nonroot ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/nonroot
COPY --link <<sshd_config /etc/ssh/sshd_config.d/nonroot.conf
Port 8964
HostKey /home/nonroot/.ssh/ssh_host_ed25519_key
PasswordAuthentication no
sshd_config


ENV HOME=/home/nonroot
RUN mkdir -p \
    "${HOME}/.cache" "${HOME}/.config/mise/conf.d" "${HOME}/.local/share/mise" "${HOME}/.local/state/mise" "${HOME}/go/pkg" \
    && chown -R 65532:65532 "${HOME}"

USER nonroot:nonroot
ENV PNPM_HOME="${HOME}/.local/share/pnpm"
ENV PNPM_CONFIG_STORE_DIR="${PNPM_HOME}/store"
ENV PATH="${HOME}/.local/share/mise/shims:${PNPM_HOME}/bin:${PATH}" \
    SHELL=bash


FROM mise AS toolchains
# The minimal profile leaves out rust-docs (917M); clippy and rustfmt come from the default profile.
RUN --mount=type=cache,id=mise-cache,target=/home/nonroot/.cache/mise,uid=65532,gid=65532 \
    --mount=type=cache,id=mise-downloads-cache,target=/home/nonroot/.local/share/mise/downloads,uid=65532,gid=65532 \
    --mount=type=cache,id=sigstore-cache,target=/home/nonroot/.cache/sigstore-rust,uid=65532,gid=65532 \
    --mount=type=cache,id=go-build-cache,target=/home/nonroot/.cache/go-build,uid=65532,gid=65532 \
    --mount=type=cache,id=go-mod-cache,target=/home/nonroot/go/pkg/mod,uid=65532,gid=65532 \
    <<EOF
set -euo pipefail
cat > "${HOME}/.config/mise/conf.d/10-toolchains.toml" <<'CONFIG'
[tools]
rust = { version = "latest", profile = "minimal", components = ["rust-src", "rust-analyzer", "clippy", "rustfmt"] }
go = "latest"
"go:golang.org/x/tools/gopls" = "latest"
CONFIG
mise install
rm -rf "${HOME}/.local/share/mise/installs/.mise-installs.toml" "${HOME}/.local/share/mise/shims"
# go install leaves local telemetry counters (with an upload token) and a checksum-database
# cache behind; neither belongs in the image.
rm -rf "${HOME}/.config/go/telemetry" "${HOME}/go/pkg/sumdb"
EOF


FROM mise AS cli
# uv is the pinned uv-bin binary (also copied into the final image), not a mise tool; the pypi
# backend below uses it.
COPY --link --from=uv-bin /uv /uvx /usr/local/bin/
RUN --mount=type=cache,id=mise-cache,target=/home/nonroot/.cache/mise,uid=65532,gid=65532 \
    --mount=type=cache,id=mise-downloads-cache,target=/home/nonroot/.local/share/mise/downloads,uid=65532,gid=65532 \
    --mount=type=cache,id=sigstore-cache,target=/home/nonroot/.cache/sigstore-rust,uid=65532,gid=65532 \
    --mount=type=cache,id=uv-cache,target=/home/nonroot/.cache/uv,uid=65532,gid=65532 \
    <<EOF
set -euo pipefail
cat > "${HOME}/.config/mise/conf.d/20-cli.toml" <<'CONFIG'
[tools]
age = "latest"
atuin = "latest"
bat = "latest"
bat-extras = "latest"
bun = "latest"
cargo-binstall = "latest"
croc = "latest"
dive = "latest"
duf = "latest"
gh = "latest"
helm = "latest"
hyperfine = "latest"
kubecm = "latest"
kubectl = "latest"
shellcheck = "latest"
usage = "latest"

ast-grep = "latest"
tree-sitter = "latest"

"aqua:iffse/pay-respects" = "latest"

"pypi:nmem-cli" = "latest"

"github:aptible/supercronic" = "latest"
"github:entireio/cli" = "latest"
"github:redhat-et/ripwire" = "latest"

[tools."http:coderabbit"]
version = "latest"
version_list_url = "https://cli.coderabbit.ai/releases/latest/VERSION"
platforms.linux-x64 = { url = "https://cli.coderabbit.ai/releases/{{ version }}/coderabbit-linux-x64.zip" }
platforms.linux-arm64 = { url = "https://cli.coderabbit.ai/releases/{{ version }}/coderabbit-linux-arm64.zip" }
CONFIG
mise install
rm -rf "${HOME}/.local/share/mise/installs/.mise-installs.toml" "${HOME}/.local/share/mise/shims"
EOF


FROM mise AS node
# renovate: datasource=node-version packageName=node
ARG NODE_VERSION=26.10.0
# renovate: datasource=github-releases packageName=pnpm/pnpm
ARG PNPM_VERSION=12.23.0
RUN --mount=type=cache,id=mise-cache,target=/home/nonroot/.cache/mise,uid=65532,gid=65532 \
    --mount=type=cache,id=mise-downloads-cache,target=/home/nonroot/.local/share/mise/downloads,uid=65532,gid=65532 \
    --mount=type=cache,id=sigstore-cache,target=/home/nonroot/.cache/sigstore-rust,uid=65532,gid=65532 \
    <<EOF
set -euo pipefail
cat > "${HOME}/.config/mise/conf.d/30-node.toml" <<CONFIG
[tools]
node = "${NODE_VERSION}"
pnpm = "${PNPM_VERSION}"
CONFIG
mise install
rm -rf "${HOME}/.local/share/mise/installs/.mise-installs.toml" "${HOME}/.local/share/mise/shims"
EOF


FROM node AS npm-tools
RUN --mount=type=cache,id=mise-cache,target=/home/nonroot/.cache/mise,uid=65532,gid=65532 \
    --mount=type=cache,id=mise-downloads-cache,target=/home/nonroot/.local/share/mise/downloads,uid=65532,gid=65532 \
    --mount=type=cache,id=npm-cache,target=/home/nonroot/.npm,uid=65532,gid=65532 \
    <<EOF
set -euo pipefail
# typescript 7 is the Go-native build without tsserver.js; typescript-language-server resolves
# typescript from its own node_modules, so postinstall links it to typescript 6.
cat > "${HOME}/.config/mise/conf.d/40-npm-tools.toml" <<'CONFIG'
[tools]
"npm:typescript" = "6"
"npm:typescript-language-server" = { version = "latest", depends = ["npm:typescript"], postinstall = 'ln -sfn "$HOME/.local/share/mise/installs/npm-typescript/6/node_modules/typescript" "$MISE_TOOL_INSTALL_PATH/node_modules/typescript"' }
"npm:@getpaseo/cli" = "latest"
"npm:openskills" = "latest"
"npm:firecrawl-cli" = "latest"
"npm:playwright-core" = "latest"
"npm:oxlint" = "latest"
"npm:oxfmt" = "latest"
CONFIG
mise install
# paseo depends on @anthropic-ai/claude-agent-sdk, whose platform package ships its own claude
# (~240M). paseo passes the claude on PATH to the SDK anyway, so point the bundled one at the
# claude installed by the claude stage instead of carrying a second copy.
find "${HOME}/.local/share/mise/installs/npm-getpaseo-cli" -type f -name claude \
        -path '*/@anthropic-ai/claude-agent-sdk-linux-*/claude' \
    -exec ln -sfn "${HOME}/.local/share/mise/installs/claude-code/latest/claude" {} \;
EOF


# The headless shell cannot load extensions, so install only full Chromium.
FROM npm-tools AS browsers
RUN playwright-core install --no-shell chromium


# Python dependencies: shared plugin venv and the parser for system-Python hooks.
# Python 3.13 matches the base image /usr/bin/python3.13.
# The [env] entry in config.toml points mise at the plugin venv.
FROM mise AS venv
ENV CLAUDE_PLUGINS_VENV="${HOME}/.local/share/claude-plugins-venv"
COPY --link --from=uv-bin /uv /usr/local/bin/
RUN --mount=type=cache,id=uv-cache,target=/home/nonroot/.cache/uv,uid=65532,gid=65532 \
    <<EOF
set -euo pipefail
export UV_LINK_MODE=copy
uv venv --python /usr/bin/python3.13 "${CLAUDE_PLUGINS_VENV}"
uv pip install --python "${CLAUDE_PLUGINS_VENV}/bin/python" \
    pyyaml pyright readability-lxml html2text
# Hooks use the image Python outside the persisted home.
uv pip install --python /usr/bin/python3.13 --target /tmp/runtime-python-deps bashlex==0.18
chmod -R a+rX /tmp/runtime-python-deps
EOF


# Plugins and skills are fetched from their default branches. The claude binary here only runs
# `claude plugin` and is not the pinned CLAUDE_CODE_VERSION, so a Claude Code bump does not
# refetch every plugin and skill. gh and ripwire come from the cli stage.
FROM npm-tools AS agent-config
COPY --link --from=cli /home/ /home/
RUN --mount=type=cache,id=mise-cache,target=/home/nonroot/.cache/mise,uid=65532,gid=65532 \
    --mount=type=cache,id=mise-downloads-cache,target=/home/nonroot/.local/share/mise/downloads,uid=65532,gid=65532 \
    --mount=type=cache,id=npm-cache,target=/home/nonroot/.npm,uid=65532,gid=65532 \
    --mount=type=cache,id=sigstore-cache,target=/home/nonroot/.cache/sigstore-rust,uid=65532,gid=65532 \
    <<EOF
set -euo pipefail
echo '[tools]' > "${HOME}/.config/mise/conf.d/50-installer.toml"
echo 'claude-code = "latest"' >> "${HOME}/.config/mise/conf.d/50-installer.toml"
mise install claude-code
# shims are not reliable before the final reshim, so put every tool directory on PATH
export PATH="$(mise bin-paths | paste -sd:):${PATH}"

claude plugin marketplace add anthropics/claude-plugins-official
claude plugin marketplace add anthropics/skills
claude plugin marketplace add https://github.com/nowledge-co/community.git
claude plugin marketplace add pydantic/skills
claude plugin marketplace add JetBrains/go-modern-guidelines
claude plugin marketplace add typesafe-ai/skills
claude plugin marketplace add entireio/skills
claude plugin marketplace add trailofbits/skills
claude plugin marketplace add IceCodeNew/the-elements-of-style
claude plugin marketplace add mksglu/context-mode
claude plugin marketplace add tw93/Waza
claude plugin marketplace add tw93/kami
claude plugin marketplace add slidevjs/slidev

for p in \
    claude-code-setup claude-md-management claude-security cloudflare \
    coderabbit commit-commands context7 feature-dev firecrawl \
    github gopls-lsp modern-web-guidance playground pyright-lsp \
    redis-development remember rust-analyzer-lsp \
    skill-creator telegram typescript-lsp
do
    claude plugin install "$p@claude-plugins-official" --scope user
done
claude plugin install nowledge-mem@nowledge-community --scope user
claude plugin install pydantic@pydantic-skills --scope user
claude plugin install modern-go-guidelines@goland-claude-marketplace --scope user
claude plugin install typesafe@typesafe-ai --scope user
claude plugin install entire@entire-skills --scope user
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

# Writing skills are installed once and enabled per ccr profile. Keep all four
# disabled for plain claude; ccr profiles enable only their role's combination.
for p in writing-tech writing-en writing-ja writing-zh; do
    claude plugin install "$p@elements-of-style" --scope user
    claude plugin disable "$p@elements-of-style" --scope user
done

# These stay disabled for plain claude; profiles or ad-hoc opt-in decide.
for p in redis-development modern-web-guidance; do
    claude plugin disable "$p@claude-plugins-official" --scope user
done

bash "${HOME}/.local/share/mise/installs/github-redhat-et-ripwire/latest/skills/install.sh"

for s in \
    IceCodeNew/skills/axiomatic-design-audit \
    IceCodeNew/skills/code-review-page \
    IceCodeNew/skills/devflow \
    IceCodeNew/skills/i-see-n \
    IceCodeNew/skills/team-onboarding \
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
    anthropics/skills/skills/doc-coauthoring \
    anthropics/skills/skills/internal-comms \
    Lakr233/Cookey/skills/website-login
do
    openskills install "$s" -g -y
done
gh extension install github/gh-stack

rm -rf "${HOME}/.codex/skills" "${HOME}/.pi" "${HOME}/.hermes" "${HOME}/.cache/gh"
mkdir -p "${HOME}/.agents/skills"
for s in "${HOME}"/.claude/skills/*; do
    ln -sfn "$s" "${HOME}/.agents/skills/${s##*/}"
done

# The renderer ships in a versioned plugin directory outside ~/.claude/skills.
walkthrough=$(claude plugin list --json | jq -er '
    .[] | select(.id == "review-walkthrough@trailofbits" and .scope == "user") | .installPath')
ln -s "${walkthrough}/skills/review-walkthrough" "${HOME}/.agents/skills/review-walkthrough"

curl -fsSL https://raw.githubusercontent.com/IceCodeNew/skills/master/system-prompt.md \
    -o "${HOME}/.claude/CLAUDE.md"
EOF


FROM mise AS claude
# renovate: datasource=npm packageName=@anthropic-ai/claude-code
ARG CLAUDE_CODE_VERSION=2.1.331
RUN --mount=type=cache,id=mise-cache,target=/home/nonroot/.cache/mise,uid=65532,gid=65532 \
    --mount=type=cache,id=mise-downloads-cache,target=/home/nonroot/.local/share/mise/downloads,uid=65532,gid=65532 \
    --mount=type=cache,id=sigstore-cache,target=/home/nonroot/.cache/sigstore-rust,uid=65532,gid=65532 \
    <<EOF
set -euo pipefail
printf '[tools]\nclaude-code = "%s"\n' "${CLAUDE_CODE_VERSION}" > "${HOME}/.config/mise/conf.d/60-claude.toml"
mise install
rm -rf "${HOME}/.local/share/mise/installs/.mise-installs.toml" "${HOME}/.local/share/mise/shims"
EOF


FROM node AS codex
# renovate: datasource=npm packageName=@openai/codex
ARG CODEX_VERSION=0.172.0
RUN --mount=type=cache,id=mise-cache,target=/home/nonroot/.cache/mise,uid=65532,gid=65532 \
    --mount=type=cache,id=mise-downloads-cache,target=/home/nonroot/.local/share/mise/downloads,uid=65532,gid=65532 \
    --mount=type=cache,id=npm-cache,target=/home/nonroot/.npm,uid=65532,gid=65532 \
    <<EOF
set -euo pipefail
printf '[tools]\n"npm:@openai/codex" = "%s"\n' "${CODEX_VERSION}" > "${HOME}/.config/mise/conf.d/61-codex.toml"
mise install
EOF


FROM node AS opencli
# renovate: datasource=npm packageName=@jackwener/opencli
ARG OPENCLI_VERSION=2.0.3
RUN --mount=type=cache,id=mise-cache,target=/home/nonroot/.cache/mise,uid=65532,gid=65532 \
    --mount=type=cache,id=mise-downloads-cache,target=/home/nonroot/.local/share/mise/downloads,uid=65532,gid=65532 \
    --mount=type=cache,id=npm-cache,target=/home/nonroot/.npm,uid=65532,gid=65532 \
    <<EOF
set -euo pipefail
printf '[tools]\n"npm:@jackwener/opencli" = "%s"\n' "${OPENCLI_VERSION}" > "${HOME}/.config/mise/conf.d/62-opencli.toml"
mise install
EOF


FROM node AS cf
# renovate: datasource=npm packageName=cf
ARG CF_VERSION=1.0.0-rc.4
RUN --mount=type=cache,id=mise-cache,target=/home/nonroot/.cache/mise,uid=65532,gid=65532 \
    --mount=type=cache,id=mise-downloads-cache,target=/home/nonroot/.local/share/mise/downloads,uid=65532,gid=65532 \
    --mount=type=cache,id=npm-cache,target=/home/nonroot/.npm,uid=65532,gid=65532 \
    <<EOF
set -euo pipefail
printf '[tools]\n"npm:cf" = "%s"\n' "${CF_VERSION}" > "${HOME}/.config/mise/conf.d/63-cf.toml"
mise install
EOF


FROM mise AS fff
RUN <<EOF
set -euo pipefail
# The upstream script pins the release and both Linux checksums. Review a new script before updating this pin.
curl -fsSL https://raw.githubusercontent.com/dmtrKovalenko/fff/c188e7a8f90e4ee4aabe18f93d5869dfb4289f12/install-mcp.sh -o /tmp/install-fff.sh
echo '510ecb5a5151ded8f08efedfc73898464a8470ed8c256853db31a19216a25546  /tmp/install-fff.sh' | sha256sum -c -
bash /tmp/install-fff.sh
rm /tmp/install-fff.sh
"${HOME}/.local/bin/fff-mcp" --version
EOF


FROM mise AS fff-skill
ARG FFF_SKILL_REVISION=6c2e4675ffe7635e02f5d4f9c6b4793b4863b151
RUN <<EOF
set -euo pipefail
checkout=$(mktemp -d /tmp/fff-skill.XXXXXXXX)
trap 'rm -rf "$checkout"' EXIT
git -C "$checkout" init -q
git -C "$checkout" fetch --depth 1 https://github.com/IceCodeNew/searching-with-fff.git "$FFF_SKILL_REVISION"
git -C "$checkout" checkout --detach -q FETCH_HEAD
test "$(git -C "$checkout" rev-parse HEAD)" = "$FFF_SKILL_REVISION"
mkdir -p "${HOME}/.claude/skills" "${HOME}/.agents/skills"
cp -R "$checkout/searching-with-fff" "${HOME}/.claude/skills/searching-with-fff"
# Amp's adapter lives outside the generic skill directory and must not enter this image.
test ! -e "${HOME}/.claude/skills/searching-with-fff/mcp.json"
ln -s "${HOME}/.claude/skills/searching-with-fff" "${HOME}/.agents/skills/searching-with-fff"
EOF


FROM mise AS runtime
USER root:root
# Codex's Linux sandbox runs the first bwrap on PATH; without one it warns and falls back to
# a bundled helper.
RUN install_packages bubblewrap
# Chromium's system libraries. playwright-core comes from a bind mount, so the image gets the
# apt packages without a second copy of node and playwright-core.
RUN --mount=type=bind,from=npm-tools,source=/home/nonroot/.local/share/mise/installs,target=/home/nonroot/.local/share/mise/installs \
    PATH="${HOME}/.local/share/mise/installs/node/latest/bin:${PATH}" \
    "${HOME}/.local/share/mise/installs/npm-playwright-core/latest/node_modules/.bin/playwright-core" install-deps chromium \
    && rm -rf /var/lib/apt/lists/*
USER nonroot:nonroot


FROM runtime AS final
COPY --link --from=venv /tmp/runtime-python-deps/ /usr/local/lib/python3.13/dist-packages/
COPY --link --chmod=755 build/hooks/ /opt/claude-safety/hooks/
ENV ENTIRE_TELEMETRY_OPTOUT=1
COPY --link --from=ghcr.io/astral-sh/ruff:0.16.9@sha256:fd4a00e8f586c07495822a1c93702737b9a98d826b76d460caa514df7794f259 /ruff /usr/local/bin/
COPY --link --from=ghcr.io/astral-sh/ty:0.0.84@sha256:bfbe9542ee3a7b7c644f0b470cf1bd99543a7598aeb9e539ef121f9a9b7b2784 /ty /usr/local/bin/
COPY --link --from=uv-bin /uv /uvx /usr/local/bin/
COPY --link --from=mikefarah/yq:4.54.3@sha256:7834187596ad56fd5a81436114e0b0b9dd54c91bb43946d1f7145b2be5f9c3d2 /usr/bin/yq /usr/local/bin/
COPY --link --from=ghcr.io/j178/prek:0.5.3@sha256:f27d17a6b21959c5ba7d65039d72e9502c6951e79cbbfae2c1a0498a4859a5cb /prek /usr/local/bin/
# COPY --link builds each layer as if copying into an empty image, so every directory the
# destination path creates is root:root 755 unless the copied entries include it. Copying
# /home/ (not /home/nonroot/), or naming paths from /./home with --parents, carries the source
# ownership of /home/nonroot and everything below it, and the stages install as nonroot, so no
# --chown is needed. Stages built FROM mise start with an empty home, so all of it is theirs;
# stages built FROM node or npm-tools also hold node, so only their own paths are listed.
# The stages copied whole delete two things after installing, since each copy would replace
# the previous stage's: .mise-installs.toml, which mise only writes to record installs and does
# not read for ls, which or reshim, and the shims, which the mise reshim below recreates.
COPY --link --from=toolchains /home/ /home/
COPY --link --from=cli /home/ /home/
COPY --link --from=node /home/ /home/
COPY --link --parents --from=npm-tools \
    /./home/nonroot/.local/share/mise/installs/npm-typescript \
    /./home/nonroot/.local/share/mise/installs/npm-typescript-language-server \
    /./home/nonroot/.local/share/mise/installs/npm-getpaseo-cli \
    /./home/nonroot/.local/share/mise/installs/npm-openskills \
    /./home/nonroot/.local/share/mise/installs/npm-firecrawl-cli \
    /./home/nonroot/.local/share/mise/installs/npm-playwright-core \
    /./home/nonroot/.local/share/mise/installs/npm-oxlint \
    /./home/nonroot/.local/share/mise/installs/npm-oxfmt \
    /./home/nonroot/.config/mise/conf.d/40-npm-tools.toml \
    /
COPY --link --parents --from=browsers /./home/nonroot/.cache/ms-playwright /
COPY --link --from=venv /home/ /home/
COPY --link --parents --from=agent-config \
    /./home/nonroot/.claude \
    /./home/nonroot/.claude.json \
    /./home/nonroot/.agents \
    /./home/nonroot/.local/share/gh \
    /
COPY --link --parents --from=opencli /./home/nonroot/.local/share/mise/installs/npm-jackwener-opencli /./home/nonroot/.config/mise/conf.d/62-opencli.toml /
COPY --link --parents --from=codex /./home/nonroot/.local/share/mise/installs/npm-openai-codex /./home/nonroot/.config/mise/conf.d/61-codex.toml /
COPY --link --parents --from=cf /./home/nonroot/.local/share/mise/installs/npm-cf /./home/nonroot/.config/mise/conf.d/63-cf.toml /
COPY --link --from=claude /home/ /home/
COPY --link --parents --from=fff /./home/nonroot/.local/bin/fff-mcp /
COPY --link --parents --from=fff-skill \
    /./home/nonroot/.claude/skills/searching-with-fff \
    /./home/nonroot/.agents/skills/searching-with-fff \
    /
COPY --link --chmod=755 build/entrypoint.sh /
# ccr profiles are generated from the manifest at build time and refreshed on
# startup, so a persisted home can pick up new plugins and skills.
COPY --link build/profiles/ /opt/cc-router/
COPY --link --chmod=755 build/ccr/ccr.py /usr/local/bin/ccr
# No user-scope MCP defaults: standalone MCP servers (fff, cloudflare-docs)
# are loaded per profile through --mcp-config, so unrelated sessions do not inherit them.
COPY --link <<'MCP' /usr/local/share/claude-dev/mcp.json
{"mcpServers":{}}
MCP
ENV PATH="${HOME}/.local/bin:${PATH}"
ENV CLAUDE_PLUGINS_VENV="${HOME}/.local/share/claude-plugins-venv"
# sshd sessions do not inherit ENV, so login shells activate mise (tools, venv, GITHUB_PERSONAL_ACCESS_TOKEN)
# before the non-interactive early return in ~/.bashrc.
RUN --mount=type=cache,id=mise-cache,target=/home/nonroot/.cache/mise,uid=65532,gid=65532 <<EOF
set -euo pipefail
cat > "${HOME}/.config/mise/config.toml" <<'CONFIG'
[env]
ENTIRE_TELEMETRY_OPTOUT = "1"
_.python.venv = { path = "{{ env.HOME }}/.local/share/claude-plugins-venv", create = true, python = "3.13" }
# github MCP; empty until `gh auth login`
GITHUB_PERSONAL_ACCESS_TOKEN = "{{ exec(command='for g in $HOME/.local/share/mise/installs/gh/latest/*/bin/gh; do $g auth token 2>/dev/null || true; done') }}"
CONFIG
mise reshim
/usr/bin/python3.13 -E -s /opt/claude-safety/hooks/configure-claude.py
/entrypoint.sh --init-mcp
mkdir -p "${HOME}/.codex"
ln -s "${HOME}/.claude/CLAUDE.md" "${HOME}/.codex/AGENTS.md"
ln -s "${HOME}/.claude/CLAUDE.md" "${HOME}/.agents/AGENTS.md"
/usr/local/bin/ccr refresh --strict
cat >> "${HOME}/.bashrc" <<'ALIASES'
alias rm='printf "%s\n" "Use trash-put -- <path>; trash-restore recovers files." >&2; false'
ALIASES
sed -i '1i eval "$(mise activate bash)"\nalias cr=coderabbit' "${HOME}/.bashrc"
EOF
EXPOSE 8964
ENTRYPOINT [ "catatonit", "-g", "--", "/entrypoint.sh" ]


# CI builds this target before pushing, so the checks run inside BuildKit on the image it is
# about to push, without loading or pulling it. It adds nothing to the default target below.
FROM final AS smoke
COPY --link --chmod=644 build/test-fff.py build/test-mcp-bootstrap.py build/test-entire.py build/test-safety-hooks.py build/test-profiles.py build/entrypoint.sh /tmp/
RUN <<EOF
set -euo pipefail
claude --version
plugins=$(claude plugin list --json)
for p in claude-security coderabbit feature-dev; do
    jq -e --arg id "$p@claude-plugins-official" \
        'any(.[]; .id == $id and .scope == "user" and .enabled and ((.errors // []) | length == 0))' \
        <<< "$plugins" >/dev/null
done
for p in redis-development modern-web-guidance; do
    jq -e --arg id "$p@claude-plugins-official" \
        'any(.[]; .id == $id and .scope == "user" and (.enabled | not) and ((.errors // []) | length == 0))' \
        <<< "$plugins" >/dev/null
done
for p in \
    context-mode@context-mode \
    playground@claude-plugins-official \
    typesafe@typesafe-ai \
    document-skills@anthropic-agent-skills \
    kami@kami \
    slidev@slidev-plugins \
    waza-check@waza waza-health@waza waza-hunt@waza waza-learn@waza \
    waza-read@waza waza-think@waza waza-ui@waza waza-write@waza
do
    jq -e --arg id "$p" \
        'any(.[]; .id == $id and .scope == "user" and .enabled and ((.errors // []) | length == 0))' \
        <<< "$plugins" >/dev/null
done
for p in \
    agentic-actions-auditor audit-context-building differential-review fp-check gh-cli \
    modern-python review-walkthrough rust-review \
    sharp-edges static-analysis supply-chain-risk-auditor variant-analysis
do
    jq -e --arg id "$p@trailofbits" \
        'any(.[]; .id == $id and .scope == "user" and .enabled and ((.errors // []) | length == 0))' \
        <<< "$plugins" >/dev/null
done
for p in writing-tech writing-en writing-ja writing-zh; do
    jq -e --arg id "$p@elements-of-style" \
        'any(.[]; .id == $id and .scope == "user" and (.enabled | not) and ((.errors // []) | length == 0))' \
        <<< "$plugins" >/dev/null
done
fff-mcp --version
trash-put --version
CLAUDE_HOOKS_DIR=/opt/claude-safety/hooks CLAUDE_DEV_BASHRC="${HOME}/.bashrc" python3 -B /tmp/test-safety-hooks.py
command -v git-remote-entire
python3 -B /tmp/test-entire.py
python3 -B /tmp/test-mcp-bootstrap.py
python3 -B /tmp/test-profiles.py
ccr doctor --strict
jq -e '.permissions.defaultMode == "auto"' "${HOME}/.local/state/cc-router/runtime/router-settings.json"
jq -e '.permissions.defaultMode == "auto"' "${HOME}/.local/state/cc-router/profiles/rust/settings.json"
jq -e '.permissions | has("ask") | not' "${HOME}/.local/state/cc-router/runtime/router-settings.json"
jq -e '.permissions | has("ask") | not' "${HOME}/.local/state/cc-router/profiles/rust/settings.json"
jq -e '.enabledPlugins["fp-check@trailofbits"] == true' "${HOME}/.local/state/cc-router/profiles/review/settings.json"
jq -e '.enabledPlugins["fp-check@trailofbits"] == false' "${HOME}/.local/state/cc-router/profiles/dev/settings.json"
jq -e '.enabledPlugins["fp-check@trailofbits"] == false' "${HOME}/.local/state/cc-router/profiles/rust/settings.json"
jq -e '.enabledPlugins["feature-dev@claude-plugins-official"] == true' "${HOME}/.local/state/cc-router/profiles/dev/settings.json"
jq -e '.enabledPlugins["feature-dev@claude-plugins-official"] == true' "${HOME}/.local/state/cc-router/profiles/oracle/settings.json"
jq -e '.enabledPlugins["feature-dev@claude-plugins-official"] == true' "${HOME}/.local/state/cc-router/profiles/review/settings.json"
jq -e '.enabledPlugins["feature-dev@claude-plugins-official"] == false' "${HOME}/.local/state/cc-router/runtime/router-settings.json"
jq -e '.enabledPlugins["writing-tech@elements-of-style"] == true and .enabledPlugins["writing-zh@elements-of-style"] == true and .enabledPlugins["writing-en@elements-of-style"] == true and .enabledPlugins["writing-ja@elements-of-style"] == false and .enabledPlugins["context-mode@context-mode"] == true' "${HOME}/.local/state/cc-router/profiles/dev/settings.json"
jq -e '.enabledPlugins["writing-tech@elements-of-style"] == false and .enabledPlugins["context-mode@context-mode"] == false' "${HOME}/.local/state/cc-router/profiles/quick/settings.json"
jq -e '.enabledPlugins["writing-ja@elements-of-style"] == true and .enabledPlugins["context-mode@context-mode"] == true' "${HOME}/.local/state/cc-router/profiles/librarian/settings.json"
jq -e '.enabledPlugins["writing-tech@elements-of-style"] == false' "${HOME}/.local/state/cc-router/runtime/router-settings.json"
jq -e '.skillOverrides["ux-writing"] == "on" and .skillOverrides["better-readme"] == "on" and .skillOverrides["i-see-n"] == "on"' "${HOME}/.local/state/cc-router/profiles/librarian/settings.json"
jq -e '.skillOverrides["i-see-n"] == "on"' "${HOME}/.local/state/cc-router/profiles/dev/settings.json"
jq -e '.skillOverrides["i-see-n"] == "on"' "${HOME}/.local/state/cc-router/profiles/review/settings.json"
jq -e '.mcpServers | has("fff") and has("cloudflare-docs") and (has("sosumi") | not)' "${HOME}/.local/state/cc-router/profiles/librarian/mcp.json"
jq -e '.mcpServers | has("fff") and has("cloudflare-docs")' "${HOME}/.local/state/cc-router/profiles/dev/mcp.json"
jq -e '.enabledPlugins["nowledge-mem@nowledge-community"] == true and .enabledPlugins["cloudflare@claude-plugins-official"] == true and .enabledPlugins["telegram@claude-plugins-official"] == true and .enabledPlugins["context-mode@context-mode"] == true and .enabledPlugins["fp-check@trailofbits"] == false' "${HOME}/.local/state/cc-router/runtime/router-settings.json"
jq -e '.enabledPlugins["rust-review@trailofbits"] == true' "${HOME}/.local/state/cc-router/profiles/review/settings.json"
jq -e '.enabledPlugins["rust-review@trailofbits"] == false' "${HOME}/.local/state/cc-router/profiles/rust/settings.json"
test -r "${HOME}/.claude/agents/ccr-router.md"
test -s "${HOME}/.claude/CLAUDE.md"
test "${HOME}/.local/state/cc-router/claude/CLAUDE.md" -ef "${HOME}/.claude/CLAUDE.md"
test "${HOME}/.agents/AGENTS.md" -ef "${HOME}/.claude/CLAUDE.md"
test "${HOME}/.codex/AGENTS.md" -ef "${HOME}/.claude/CLAUDE.md"
test ! -e "${HOME}/.claude/skills/tdd"
test ! -e "${HOME}/.claude/skills/piglet"
for skill in axiomatic-design-audit code-review-page devflow i-see-n team-onboarding testing-discipline; do
    dir="${HOME}/.claude/skills/$skill"
    test -s "$dir/SKILL.md"
    jq -e --arg skill "$skill" '.repoUrl == "https://github.com/IceCodeNew/skills" and .subpath == $skill' \
        "$dir/.openskills.json" >/dev/null
    test "${HOME}/.agents/skills/$skill" -ef "$dir"
done
for skill in fast-rust friendly-python modular-go; do
    dir="${HOME}/.claude/skills/$skill"
    test -s "$dir/SKILL.md"
    jq -e --arg skill "skills/$skill" '.repoUrl == "https://github.com/IceCodeNew/psiace-skills" and .subpath == $skill' \
        "$dir/.openskills.json" >/dev/null
    test "${HOME}/.agents/skills/$skill" -ef "$dir"
done
for skill in keel doc-coauthoring internal-comms website-login; do
    dir="${HOME}/.claude/skills/$skill"
    test -s "$dir/SKILL.md"
    test "${HOME}/.agents/skills/$skill" -ef "$dir"
done
test -r "${HOME}/.claude/skills/devflow/scripts/devflow.py"
for file in SKILL.md scripts/render_walkthrough.py template.html; do
    test -r "${HOME}/.agents/skills/review-walkthrough/$file"
done
test -r "${HOME}/.claude/skills/how-to-read-code/SKILL.md"
test -r "${HOME}/.claude/skills/how-to-read-code/templates/report-template.md"
test "$(readlink "${HOME}/.agents/skills/how-to-read-code")" = "${HOME}/.claude/skills/how-to-read-code"
jq -e '.skillOverrides["how-to-read-code"] == "on"' "${HOME}/.local/state/cc-router/profiles/dev/settings.json"
jq -e '.skillOverrides["how-to-read-code"] == "on"' "${HOME}/.local/state/cc-router/profiles/review/settings.json"
jq -e '.skillOverrides["how-to-read-code"] == "off"' "${HOME}/.local/state/cc-router/profiles/librarian/settings.json"
command -v oxlint
command -v oxfmt
python3 -B /tmp/test-fff.py
test -r "${HOME}/.claude/skills/searching-with-fff/SKILL.md"
test -r "${HOME}/.claude/skills/searching-with-fff/routing.md"
test ! -e "${HOME}/.claude/skills/searching-with-fff/mcp.json"
test ! -e "${HOME}/.claude/skills/searching-with-fff/amp"
test "$(readlink "${HOME}/.agents/skills/searching-with-fff")" = "${HOME}/.claude/skills/searching-with-fff"
test -r "${HOME}/.claude/skills/better-readme/SKILL.md"
test -r "${HOME}/.claude/skills/better-readme/references/art-of-readme.md"
test "$(readlink "${HOME}/.agents/skills/better-readme")" = "${HOME}/.claude/skills/better-readme"
test -z "$(mise ls 2>&1 >/dev/null)"
# COPY --link into a path below /home/nonroot would leave root-owned directories behind
test -z "$(find "${HOME}" -xdev ! -user nonroot -print -quit)"
# the SDK's bundled claude (paseo) must stay a symlink to the one installed by the claude stage
bundled=$(find "${HOME}/.local/share" -name claude -path '*claude[-_]agent[-_]sdk*')
test "$(wc -l <<< "${bundled}")" -eq 1
for c in ${bundled}; do
    test -L "${c}"
    "${c}" --version
done
codex --version
cf --version
coderabbit --version >/dev/null
paseo --version
node -e 'import("node:sqlite")'
vim --version >/dev/null
bwrap --version
yq --version
bash -lc 'python -c "import yaml" && claude plugin list && ls ~/.agents/skills'
EOF


FROM final
