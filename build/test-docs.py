"""Check runnable documentation entrypoints and repository-local navigation."""

import json
import re
import tomllib
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent


def anchors(text):
    result = set()
    counts = {}
    fenced = False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        if fenced or not re.match(r"^#{1,6} ", line):
            continue
        heading = re.sub(r"^#{1,6} +", "", line).strip().lower()
        slug = re.sub(r"[^\w\- ]", "", heading).replace(" ", "-")
        count = counts.get(slug, 0)
        counts[slug] = count + 1
        result.add(slug + (f"-{count}" if count else ""))
    return result


def parse_plugin_commands(text):
    """Extract installed and disabled plugin IDs from shell loops and direct installs."""
    installs, disabled = set(), set()
    lines = re.sub(r"\\\n", " ", text).splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        loop = re.match(r"^for p in (.+?)(?:;\s*do)?$", line)
        if loop:
            items = loop.group(1).split()
            cursor = index + 1
            while cursor < len(lines) and lines[cursor].strip() != "done":
                body = lines[cursor].strip()
                inst = re.search(r'claude plugin install "\$p@([^"]+)"', body)
                dis = re.search(r'claude plugin disable "\$p@([^"]+)"', body)
                if inst:
                    installs.update(f"{item}@{inst.group(1)}" for item in items)
                if dis:
                    disabled.update(f"{item}@{dis.group(1)}" for item in items)
                cursor += 1
            index = cursor + 1
            continue
        inst = re.search(r'claude plugin install ([^\s"$]+@[^\s"]+)', line)
        dis = re.search(r'claude plugin disable ([^\s"$]+@[^\s"]+)', line)
        if inst:
            installs.add(inst.group(1))
        if dis:
            disabled.add(dis.group(1))
        index += 1
    return installs, disabled


class UserDocumentation(unittest.TestCase):
    def test_user_local_document_links_resolve(self):
        """Given a documentation link / When followed / Then its file and heading exist."""
        for name in ("README.md", "claude-plugins-setup.md", "CONTRIBUTING.md"):
            document = ROOT / name
            for target in re.findall(r"\]\(([^\s)]+)\)", document.read_text()):
                if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", target):
                    continue
                path, _, anchor = unquote(target).partition("#")
                destination = document.parent / path if path else document
                with self.subTest(document=name, target=target):
                    self.assertTrue(destination.exists(), target)
                    if anchor:
                        self.assertTrue(destination.is_file(), target)
                        self.assertIn(anchor, anchors(destination.read_text()), target)

    def test_user_sees_runnable_image_usage_before_internal_details(self):
        """Given the README / When first opened / Then build and login precede internals."""
        text = (ROOT / "README.md").read_text()
        build = text.index("docker buildx build")
        login = text.index("ssh -p 8964")
        self.assertLess(build, login)
        self.assertLess(login, text.index("## 功能范围"))
        self.assertIn("claude-plugins-setup.md#5-登录与认证", text)

    def test_contributor_procedures_live_in_contributing(self):
        """Given the README / When a maintainer looks for checks / Then it points to CONTRIBUTING."""
        readme = (ROOT / "README.md").read_text()
        contributing = (ROOT / "CONTRIBUTING.md").read_text()
        self.assertIn("[CONTRIBUTING.md](CONTRIBUTING.md)", readme)
        self.assertIn("python3 -B build/test-profiles.py", contributing)
        self.assertIn("docker buildx build --target smoke", contributing)
        self.assertNotIn("python3 -B build/test-profiles.py", readme)

    def test_user_alias_instructions_match_the_image(self):
        """Given manual or image setup / When rm is configured / Then both use one reminder."""
        dockerfile = (ROOT / "build/Dockerfile").read_text()
        setup = (ROOT / "claude-plugins-setup.md").read_text()
        alias = dockerfile.split("<<'ALIASES'\n", 1)[1].split("\nALIASES", 1)[0]
        self.assertIn(alias, setup)
        self.assertIn("trash-put", alias)
        self.assertIn("false", alias)

    def test_manual_installs_every_required_waza_plugin(self):
        """Given the manual / When Waza is installed / Then all eight Waza plugins are installed."""
        setup = (ROOT / "claude-plugins-setup.md").read_text()
        self.assertIn("claude plugin marketplace add tw93/Waza", setup)
        self.assertIn(
            "for p in waza-check waza-health waza-hunt waza-learn waza-read waza-think waza-ui waza-write; do",
            setup,
        )
        self.assertIn('claude plugin install "$p@waza" --scope user', setup)

    def test_manual_installs_the_same_openskills_sources_as_the_image(self):
        def sources(path):
            block, install, _ = path.read_text().partition('openskills install "$s"')
            self.assertTrue(install, path)
            items = block.rsplit("for s in ", 1)[1].split("\ndo", 1)[0]
            return items.replace("\\\n", " ").split()

        manual = sources(ROOT / "claude-plugins-setup.md")
        self.assertEqual(manual, sources(ROOT / "build/Dockerfile"))

    def test_deleted_plugins_are_not_installed(self):
        """Given the image inventory / When a plugin is deleted / Then neither image nor docs re-add it."""
        dockerfile = (ROOT / "build/Dockerfile").read_text()
        inventory = (ROOT / "claude-plugins.tsv").read_text()
        setup = (ROOT / "claude-plugins-setup.md").read_text()
        df_installed, df_disabled = parse_plugin_commands(dockerfile)
        md_installed, md_disabled = parse_plugin_commands(setup)
        rows = [line.split("\t") for line in inventory.splitlines() if line.strip()]
        tsv_installed = {row[0] for row in rows}
        tsv_disabled = {row[0] for row in rows if row[3] == "false"}
        self.assertEqual(df_installed, tsv_installed)
        self.assertEqual(df_disabled, tsv_disabled)
        self.assertEqual(md_installed, tsv_installed)
        self.assertEqual(md_disabled, tsv_disabled)
        self.assertEqual(
            set(re.findall(r"claude plugin marketplace add (\S+)", dockerfile)),
            set(re.findall(r"claude plugin marketplace add (\S+)", setup)),
        )
        deleted = (
            "code-review",
            "code-simplifier",
            "pr-review-toolkit",
            "ralph-loop",
            "double-shot-latte",
            "claude-session-driver",
            "session-report",
            "superpowers",
            "linear",
            "hookify",
            "security-guidance",
            "insecure-defaults",
            "regression-hunt",
            "vulnerability-triage-brocards",
            "writing-personal",
        )
        for plugin in deleted:
            self.assertFalse(
                any(pid.startswith(f"{plugin}@") for pid in df_installed), plugin
            )
            self.assertFalse(
                any(pid.startswith(f"{plugin}@") for pid in md_installed), plugin
            )
            self.assertNotIn(f"{plugin}@", inventory)
        for plugin in (
            "coderabbit",
            "context-mode",
            "feature-dev",
            "redis-development",
            "skill-creator",
            "typesafe",
            "playground",
            "document-skills",
            "kami",
            "slidev",
            "waza-check",
        ):
            self.assertIn(f"{plugin}@", inventory)

    def test_manual_tools_cover_every_post_edit_linter(self):
        """Given the manual mise config / When a file is edited / Then its linter is installed."""
        setup = (ROOT / "claude-plugins-setup.md").read_text()
        block = setup.split(
            "cat > ~/.config/mise/config.toml <<'EOF'\n", 1
        )[1].split("\nEOF", 1)[0]
        tools = tomllib.loads(block)["tools"]
        for tool in ("ruff", "npm:oxlint", "rust", "go"):
            self.assertIn(tool, tools, tool)

    def test_manual_plugin_totals_match_the_inventory(self):
        """Given the manual / When it states totals and the disabled set / Then both match the inventory."""
        setup = (ROOT / "claude-plugins-setup.md").read_text()
        rows = [
            line.split("\t")
            for line in (ROOT / "claude-plugins.tsv").read_text().splitlines()
            if line.strip()
        ]
        enabled = sum(1 for row in rows if row[3] == "true")
        disabled = [row[0].split("@")[0] for row in rows if row[3] == "false"]
        self.assertIn(
            f"{len(rows)} 个插件（{enabled} 启用、{len(disabled)} 禁用）", setup
        )
        ownership = setup.split("### 3.1 插件归属", 1)[1].split("## 4.", 1)[0]
        for name in disabled:
            self.assertIn(f"`{name}`", ownership, name)

        manifest = json.loads((ROOT / "build/profiles/profiles.json").read_text())
        assigned: dict[str, set[str]] = {}
        for plugin in manifest["router"].get("plugins", []):
            assigned.setdefault(plugin, set()).add("router")
        for profile_name, profile in manifest["profiles"].items():
            for plugin in profile.get("plugins", []):
                assigned.setdefault(plugin, set()).add(profile_name)
        for row in rows:
            plugin_id, _, _, _, roles_col = row
            expected = (
                {"-"}
                if plugin_id in manifest["unassignedPlugins"]
                else assigned.get(plugin_id, set())
            )
            self.assertEqual(set(roles_col.split(",")), expected, plugin_id)


if __name__ == "__main__":
    unittest.main()
