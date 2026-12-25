"""Profile isolation and ccr routing tests.

These tests do not call a model. `ccr refresh` uses a plugin inventory fixture;
`ccr spawn`, `send`, and `doctor` use a fake `claude` binary that only answers
`plugin list`, `agents --json`, `mcp`, `--version`, and `--bg`/`--resume`.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if (HERE.parent / "build/profiles/profiles.json").is_file() else None
if ROOT:
    SOURCE = ROOT / "build/profiles"
    CCR = [sys.executable, str(ROOT / "build/ccr/ccr.py")]
    HOOKS = ROOT / "build/hooks"
    TSV = ROOT / "claude-plugins.tsv"
else:
    SOURCE = Path("/opt/cc-router")
    CCR = ["/usr/local/bin/ccr"]
    HOOKS = Path("/opt/claude-safety/hooks")
    TSV = None


def plugin_ids() -> list[str]:
    if TSV and TSV.is_file():
        return [
            line.split("\t")[0]
            for line in TSV.read_text().splitlines()
            if line.strip()
        ]
    result = subprocess.run(
        ["claude", "plugin", "list", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    return [item["id"] for item in json.loads(result.stdout)]


def is_native_builtin_plugin(identifier: str) -> bool:
    """Match ccr's boundary: Claude Code ships native `name@builtin` plugins."""
    name, separator, source = identifier.partition("@")
    return bool(name) and bool(separator) and source == "builtin"


def managed_plugin_ids() -> list[str]:
    """Installed plugin IDs ccr manages, without native builtin IDs."""
    return [
        identifier
        for identifier in plugin_ids()
        if not is_native_builtin_plugin(identifier)
    ]


def skill_names(manifest: dict) -> list[str]:
    names = set()
    for profile in manifest["profiles"].values():
        for name in profile.get("skills", []):
            if "*" not in name:
                names.add(name)
    names.update(manifest.get("unassignedSkills", {}))
    names.add("ripwire-find-bug")
    return sorted(names)


FAKE_CLAUDE = """#!/usr/bin/env python3
import json
import os
import sys

args = sys.argv[1:]
capture = os.environ.get("CCR_CAPTURE_ENV")
if capture:
    with open(capture, "a") as handle:
        handle.write(
            os.environ.get("CLAUDE_CONFIG_DIR", "")
            + chr(9)
            + " ".join(args)
            + chr(10)
        )
if "plugin" in args and "list" in args:
    settings = None
    for index, value in enumerate(args):
        if value == "--settings" and index + 1 < len(args):
            settings = args[index + 1]
    data = json.load(open(settings)) if settings else {}
    print(json.dumps([{"id": key, "enabled": value} for key, value in data.get("enabledPlugins", {}).items()]))
elif "agents" in args:
    print("[]")
elif "--version" in args:
    print("2.1.312 (Claude Code)")
elif "mcp" in args:
    sys.exit(1)
elif "--agent" in args:
    # Claude Code hides user-level agents when --setting-sources is empty, so
    # only an inline --agents definition can satisfy --agent in a ccr router.
    name = args[args.index("--agent") + 1]
    sources = ""
    if "--setting-sources" in args:
        sources = args[args.index("--setting-sources") + 1]
    inline = {}
    if "--agents" in args:
        inline = json.loads(args[args.index("--agents") + 1])
    if name not in inline and "user" not in sources.split(","):
        print(
            "--agent %r not found. Available agents: claude, Explore, "
            "general-purpose, Plan" % name,
            file=sys.stderr,
        )
        sys.exit(1)
    print("CLAUDE_CONFIG_DIR=" + os.environ.get("CLAUDE_CONFIG_DIR", ""))
    print("CCR_SOURCE_DIR=" + os.environ.get("CCR_SOURCE_DIR", ""))
    print(" ".join(args))
elif "--disable-slash-commands" in args:
    print(" ".join(args))
elif "--bg" in args or "--resume" in args:
    record = os.path.join(
        os.environ.get("CCR_HOME", ""),
        "sessions",
        os.environ.get("CCR_SESSION_ID", ""),
        "record.json",
    )
    if not os.path.isfile(record):
        print("child record is missing", file=sys.stderr)
        sys.exit(1)
    print("backgrounded · deadbeef · ccr-test")
else:
    print("unexpected fake claude args: " + " ".join(args), file=sys.stderr)
    sys.exit(2)
"""


class Profiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((SOURCE / "profiles.json").read_text())
        cls.plugins = managed_plugin_ids()
        cls.directory = tempfile.TemporaryDirectory(prefix="ccr-profiles-")
        cls.root = Path(cls.directory.name)
        cls.home = cls.root / "home"
        cls.config = cls.root / "config"
        cls.state = cls.root / "state"
        cls.skills = cls.config / "skills"
        (cls.config / "plugins").mkdir(parents=True, exist_ok=True)
        for name in skill_names(cls.manifest):
            target = cls.skills / name
            target.mkdir(parents=True)
            (target / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: fixture\n---\n"
            )
        cls.fake = cls.home / "bin/claude"
        cls.fake.parent.mkdir(parents=True)
        cls.fake.write_text(FAKE_CLAUDE)
        cls.fake.chmod(0o755)
        cls.inventory = cls.root / "plugins.json"
        cls.inventory.write_text(json.dumps([{"id": p} for p in cls.plugins]))
        cls.env = {
            **os.environ,
            "HOME": str(cls.home),
            "CLAUDE_CONFIG_DIR": str(cls.config),
            "CCR_HOME": str(cls.state),
            "CCR_SOURCE_DIR": str(SOURCE),
            "CCR_HOOKS_DIR": str(HOOKS),
            "CLAUDE_HOOK_PYTHON": sys.executable,
            "CCR_PLUGINS_JSON": str(cls.inventory),
            "CLAUDE_BIN": str(cls.fake),
        }
        cls.env.pop("CCR_PERMISSION_MODE", None)
        cls.refresh = subprocess.run(
            CCR + ["refresh", "--strict"],
            env=cls.env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def settings(self, profile: str) -> dict:
        return json.loads(
            (self.state / f"profiles/{profile}/settings.json").read_text()
        )

    def test_refresh_succeeds_and_writes_every_profile(self):
        refresh = subprocess.run(
            CCR + ["refresh", "--strict"],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(refresh.returncode, 0, refresh.stderr)
        for name in self.manifest["profiles"]:
            self.assertTrue((self.state / f"profiles/{name}/settings.json").is_file())
            self.assertTrue((self.state / f"profiles/{name}/prompt.md").is_file())
            self.assertTrue((self.state / f"profiles/{name}/mcp.json").is_file())
        self.assertTrue((self.state / "index.json").is_file())
        self.assertTrue((self.config / "agents/ccr-router.md").is_file())
        claude_config = self.state / "claude"
        self.assertTrue((claude_config / "settings.json").is_file())
        self.assertEqual(
            json.loads((claude_config / "settings.json").read_text()), {}
        )
        self.assertTrue((claude_config / ".claude.json").is_file())
        self.assertEqual(
            json.loads((claude_config / ".claude.json").read_text())["mcpServers"],
            {},
        )
        for name in ("skills", "commands", "agents"):
            link = claude_config / name
            self.assertTrue(link.is_symlink(), name)
            self.assertEqual(Path(os.readlink(link)), self.config / name)
        index = json.loads((self.state / "index.json").read_text())
        self.assertEqual(index["paths"]["claude_config"], str(claude_config))

    def test_nested_ccr_uses_the_user_config(self):
        env = {
            **self.env,
            "CLAUDE_CONFIG_DIR": str(self.state / "claude"),
            "CCR_USER_CONFIG_DIR": str(self.config),
        }
        result = subprocess.run(
            CCR
            + [
                "spawn",
                "--profile",
                "quick",
                "--tier",
                "easy",
                "--name",
                "nested",
                "--prompt",
                "noop",
                "--dry-run",
                "--json",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        record = json.loads(result.stdout)["record"]
        self.assertEqual(
            record["claude_config_dir"], str(self.state / "claude")
        )
        link = self.state / "claude/plugins"
        self.assertTrue(link.is_symlink())
        self.assertEqual(Path(os.readlink(link)), self.config / "plugins")
        self.assertNotEqual(link.resolve(), link)

    def test_shared_config_strips_user_mcp_but_keeps_projects(self):
        home = self.root / "shared-home"
        config = home / ".claude"
        shutil.copytree(self.skills, config / "skills")
        (home / ".claude.json").write_text(
            json.dumps(
                {
                    "hasCompletedOnboarding": True,
                    "mcpServers": {"user": {"command": "user-mcp"}},
                    "projects": {
                        "/tmp/shared-project": {
                            "hasTrustDialogAccepted": True,
                            "mcpServers": {"project": {"command": "project-mcp"}},
                        }
                    },
                }
            )
        )
        (config / ".claude.json").write_text(
            json.dumps({"stray": True, "mcpServers": {"stray": {}}})
        )
        (config / "settings.json").write_text(json.dumps({"theme": "dark"}))
        state = home / "state"
        env = {
            **self.env,
            "HOME": str(home),
        }
        env.pop("CCR_HOME", None)
        env.pop("CLAUDE_CONFIG_DIR", None)
        result = subprocess.run(
            CCR
            + [
                "--home",
                str(state),
                "--config-dir",
                str(config),
                "refresh",
                "--strict",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads((state / "claude/.claude.json").read_text())
        self.assertTrue(data["hasCompletedOnboarding"])
        self.assertNotIn("stray", data)
        self.assertEqual(data["mcpServers"], {})
        project = data["projects"]["/tmp/shared-project"]
        self.assertTrue(project["hasTrustDialogAccepted"])
        self.assertNotIn("mcpServers", project)
        self.assertEqual(
            json.loads((state / "claude/settings.json").read_text()),
            {"theme": "dark"},
        )
        link = state / "claude/skills"
        self.assertTrue(link.is_symlink())
        self.assertEqual(Path(os.readlink(link)), config / "skills")

    def test_fp_check_is_review_only(self):
        for name in self.manifest["profiles"]:
            value = self.settings(name)["enabledPlugins"].get(
                "fp-check@trailofbits", False
            )
            self.assertEqual(value, name == "review", name)
        router = json.loads(
            (self.state / "runtime/router-settings.json").read_text()
        )
        self.assertFalse(router["enabledPlugins"].get("fp-check@trailofbits", False))

    def test_ripwire_is_enabled_for_every_role_and_fff_is_removed(self):
        self.assertNotIn("fff", self.manifest.get("mcpServers", {}))
        for name in self.manifest["profiles"]:
            mcp = json.loads((self.state / f"profiles/{name}/mcp.json").read_text())
            self.assertNotIn("fff", mcp["mcpServers"], name)
            self.assertEqual(
                self.settings(name)["skillOverrides"].get("ripwire-find-bug"),
                "on",
                name,
            )
        router_mcp = json.loads((self.state / "runtime/router-mcp.json").read_text())
        self.assertNotIn("fff", router_mcp["mcpServers"])

    def test_router_has_expected_plugins_and_skills(self):
        router = json.loads(
            (self.state / "runtime/router-settings.json").read_text()
        )
        expected = set(self.manifest["router"].get("plugins", []))
        enabled = {
            plugin
            for plugin, value in router["enabledPlugins"].items()
            if value
        }
        self.assertEqual(enabled, expected)
        self.assertEqual(
            {skill for skill, value in router["skillOverrides"].items() if value == "on"},
            set(self.manifest["router"].get("skills", [])),
        )
        self.assertNotIn("deniedMcpServers", router)
        self.assertEqual(router["agent"], "ccr-router")
        self.assertEqual(set(router["hooks"]), {"UserPromptSubmit", "PreToolUse"})
        router_mcp = json.loads((self.state / "runtime/router-mcp.json").read_text())
        self.assertEqual(set(router_mcp["mcpServers"]), set())

    def test_permission_modes_default_to_auto(self):
        router = json.loads(
            (self.state / "runtime/router-settings.json").read_text()
        )
        self.assertEqual(router["permissions"]["defaultMode"], "auto")
        for name, profile in self.manifest["profiles"].items():
            self.assertNotIn("permissionMode", profile, name)
            self.assertEqual(
                self.settings(name)["permissions"]["defaultMode"], "auto", name
            )

    def test_profiles_do_not_force_manual_approval(self):
        # Profiles defer git/network/install commands to the auto mode
        # classifier; an inherited ask rule would prompt on every match.
        router = json.loads(
            (self.state / "runtime/router-settings.json").read_text()
        )
        self.assertNotIn("ask", router["permissions"])
        for name in self.manifest["profiles"]:
            permissions = self.settings(name)["permissions"]
            self.assertNotIn("ask", permissions, name)
            self.assertTrue(permissions["deny"], name)

    def test_each_profile_enables_only_its_plugins(self):
        for name, profile in self.manifest["profiles"].items():
            settings = self.settings(name)
            enabled = {
                plugin
                for plugin, value in settings["enabledPlugins"].items()
                if value
            }
            self.assertEqual(enabled, set(profile.get("plugins", [])), name)

    def test_profile_skills_are_on_and_everything_else_is_off(self):
        all_skills = {path.name for path in self.skills.iterdir()}
        for name, profile in self.manifest["profiles"].items():
            settings = self.settings(name)
            self.assertEqual(set(settings["skillOverrides"]), all_skills)
            on = {
                skill
                for skill, value in settings["skillOverrides"].items()
                if value == "on"
            }
            expected = set()
            for pattern in profile.get("skills", []):
                if "*" in pattern:
                    expected.update(
                        skill
                        for skill in all_skills
                        if skill.startswith(pattern.rstrip("*"))
                    )
                else:
                    expected.add(pattern)
            self.assertEqual(on, expected & all_skills, name)
        router = json.loads(
            (self.state / "runtime/router-settings.json").read_text()
        )
        self.assertEqual(set(router["skillOverrides"]), all_skills)
        self.assertEqual(
            {skill for skill, value in router["skillOverrides"].items() if value == "on"},
            set(self.manifest["router"].get("skills", [])),
        )

    def test_writing_skills_are_role_scoped(self):
        default = {
            "writing-tech@elements-of-style",
            "writing-en@elements-of-style",
            "writing-zh@elements-of-style",
        }
        for name in self.manifest["profiles"]:
            enabled = {
                plugin
                for plugin, value in self.settings(name)["enabledPlugins"].items()
                if value
            }
            expected = set() if name == "quick" else set(default)
            if name == "librarian":
                expected.add("writing-ja@elements-of-style")
            self.assertEqual(
                {plugin for plugin in enabled if plugin.startswith("writing-")},
                expected,
                name,
            )
        self.assertNotIn("writing-personal@elements-of-style", self.plugins)
        router = json.loads(
            (self.state / "runtime/router-settings.json").read_text()
        )
        self.assertFalse(
            {
                plugin
                for plugin, value in router["enabledPlugins"].items()
                if value and plugin.startswith("writing-")
            }
        )

    def test_doc_skills_are_role_scoped_for_i_see_n(self):
        ux_roles = {"dev", "review", "librarian", "frontend"}
        readme_roles = {"dev", "review", "librarian"}
        for name in self.manifest["profiles"]:
            overrides = self.settings(name)["skillOverrides"]
            self.assertEqual(
                overrides.get("ux-writing"),
                "on" if name in ux_roles else "off",
                name,
            )
            self.assertEqual(
                overrides.get("better-readme"),
                "on" if name in readme_roles else "off",
                name,
            )
        router = json.loads(
            (self.state / "runtime/router-settings.json").read_text()
        )
        self.assertEqual(router["skillOverrides"].get("ux-writing"), "off")
        self.assertEqual(router["skillOverrides"].get("better-readme"), "off")
        self.assertNotIn("tech-doc-style-chinese", skill_names(self.manifest))
        self.assertNotIn("japanese-tech-writing", skill_names(self.manifest))
        self.assertNotIn("piglet", skill_names(self.manifest))
        self.assertNotIn("karpathy-guidelines", skill_names(self.manifest))
        self.assertNotIn("team-onboarding", skill_names(self.manifest))
        self.assertNotIn("internal-comms", skill_names(self.manifest))

    def test_writing_prompts_do_not_repeat_retired_or_role_scoped_plugins(self):
        for name in self.manifest["profiles"]:
            prompt = (self.state / f"profiles/{name}/prompt.md").read_text()
            for skill in (
                "writing-tech",
                "writing-personal",
                "writing-zh",
                "writing-en",
                "writing-ja",
            ):
                self.assertNotIn(skill, prompt, (name, skill))

    def test_writing_plugin_install_and_retired_skills(self):
        dockerfile = ROOT / "build/Dockerfile" if ROOT else None
        if dockerfile and dockerfile.is_file():
            text = dockerfile.read_text()
            self.assertIn(
                "claude plugin marketplace add IceCodeNew/the-elements-of-style",
                text,
            )
            self.assertIn(
                'claude plugin install "$p@elements-of-style" --scope user', text
            )
            self.assertNotIn("tech-doc-style-chinese", text)
            self.assertNotIn("japanese-tech-writing", text)
            self.assertIn("scarletkc/agents/skills/ux-writing", text)
            self.assertIn("tommy0103/better-readme-skill/skills/better-readme", text)

    def test_safety_hooks_cover_children_and_router_pre_tool_use(self):
        import importlib.machinery
        import importlib.util
        import re

        targets = (
            "Bash",
            "mcp__plugin_context-mode_context-mode__ctx_execute",
            "mcp__plugin_context-mode_context-mode__ctx_execute_file",
            "mcp__plugin_context-mode_context-mode__ctx_batch",
            "mcp__plugin_context-mode_context-mode__ctx_batch_execute",
        )
        for name in self.manifest["profiles"]:
            settings = self.settings(name)
            self.assertIn("PreToolUse", settings["hooks"])
            self.assertIn("PostToolUse", settings["hooks"])
            for group in settings["hooks"]["PreToolUse"]:
                matcher = group["matcher"]
                for target in targets:
                    self.assertIsNotNone(re.search(matcher, target), (name, matcher, target))
                if Path(group["hooks"][0]["args"][-1]).name == "protected-branches.py":
                    self.assertIsNotNone(
                        re.search(
                            matcher,
                            "mcp__plugin_github_github__merge_pull_request",
                        ),
                        (name, matcher),
                    )
        router = json.loads(
            (self.state / "runtime/router-settings.json").read_text()
        )
        self.assertIn("PreToolUse", router["hooks"])
        self.assertNotIn("PostToolUse", router["hooks"])
        router_pre_scripts = {
            Path(group["hooks"][0]["args"][-1]).name
            for group in router["hooks"]["PreToolUse"]
        }
        self.assertEqual(
            router_pre_scripts,
            {"block-rm.py", "require-tmux.py", "protected-branches.py"},
        )
        router_prompt_scripts = [
            Path(group["hooks"][0]["args"][-1]).name
            for group in router["hooks"]["UserPromptSubmit"]
        ]
        self.assertEqual(
            router_prompt_scripts,
            ["route-hint.py", "protected-branches.py"],
        )
        for group in router["hooks"]["PreToolUse"]:
            matcher = group["matcher"]
            for target in targets:
                self.assertIsNotNone(re.search(matcher, target), ("router", matcher, target))
            if Path(group["hooks"][0]["args"][-1]).name == "protected-branches.py":
                self.assertIsNotNone(
                    re.search(
                        matcher,
                        "mcp__plugin_github_github__merge_pull_request",
                    ),
                    ("router", matcher),
                )

        # Keep ccr.py SAFETY_ROLES and configure-claude.py ROLES in lockstep.
        # Pass SourceFileLoader explicitly because the container installs ccr without a .py suffix.
        ccr_path = Path(CCR[-1])
        ccr_spec = importlib.util.spec_from_file_location(
            "ccr_mod",
            ccr_path,
            loader=importlib.machinery.SourceFileLoader("ccr_mod", str(ccr_path)),
        )
        cfg_spec = importlib.util.spec_from_file_location(
            "cfg_mod", HOOKS.parent / "harness/claude/configure-claude.py"
        )
        assert ccr_spec and ccr_spec.loader and cfg_spec and cfg_spec.loader
        ccr_mod = importlib.util.module_from_spec(ccr_spec)
        cfg_mod = importlib.util.module_from_spec(cfg_spec)
        ccr_spec.loader.exec_module(ccr_mod)
        cfg_spec.loader.exec_module(cfg_mod)
        self.assertEqual(ccr_mod.SAFETY_ROLES, cfg_mod.ROLES)

    def test_prompts_include_contract_and_router_index(self):
        for name in self.manifest["profiles"]:
            prompt = (self.state / f"profiles/{name}/prompt.md").read_text()
            self.assertIn("Router contract", prompt)
            self.assertIn("ccr checkpoint", prompt)
        router = (self.state / "runtime/router-prompt.md").read_text()
        self.assertIn("## Profile index", router)
        self.assertIn("ccr spawn", router)
        for name in self.manifest["profiles"]:
            self.assertIn(f"`{name}`", router)
        contract = (self.state / "profiles/rust/prompt.md").read_text()
        self.assertIn('ccr context "$CCR_SESSION_ID" --append -', contract)
        self.assertNotIn("ccr spawn --bg", router + contract)

    def test_router_prompt_reports_progress_and_handles_blockers(self):
        router = " ".join(
            (self.state / "runtime/router-prompt.md").read_text().split()
        )
        self.assertIn("every 10 minutes", router)
        self.assertIn("not confident about", router)
        self.assertIn("Park a blocker", router)
        self.assertIn("8 minutes", router)
        self.assertIn("write in Chinese", router)
        self.assertIn("benefits and risks", router)
        self.assertIn("empirical evidence", router)
        self.assertIn("guess, an estimate", router)
        self.assertIn("AskUserQuestion", router)

    def test_router_prompt_sets_soft_timeouts_and_one_watchdog(self):
        router = " ".join(
            (self.state / "runtime/router-prompt.md").read_text().split()
        )
        self.assertIn("Task timeout", router)
        self.assertIn("Stall timeout", router)
        self.assertIn("One watchdog covers all children", router)
        self.assertIn("claude_config_dir", router)
        self.assertIn("JSONL transcript", router)
        self.assertIn("ccr status <id> --logs", router)
        self.assertIn("no new child output", router)
        self.assertIn("extend once by 15 minutes", router)
        self.assertIn("soft limits, not hard limits", router)

    def test_coding_profiles_run_an_ablation_pass(self):
        for name in (
            "dev",
            "rust",
            "go",
            "python",
            "frontend",
            "quick",
            "review",
            "oracle",
        ):
            prompt = " ".join(
                (self.state / f"profiles/{name}/prompt.md").read_text().split()
            )
            self.assertIn("ablation", prompt.lower(), name)

    def test_prompts_require_final_state_deliverables(self):
        for name in self.manifest["profiles"]:
            prompt = " ".join(
                (self.state / f"profiles/{name}/prompt.md").read_text().split()
            )
            self.assertIn("self-contained final-state artifact", prompt, name)
            self.assertIn("superseded decisions", prompt, name)
        router = " ".join(
            (self.state / "runtime/router-prompt.md").read_text().split()
        )
        self.assertIn("self-contained final-state artifact", router)
        self.assertIn("superseded decisions", router)

    def test_commands_are_installed_model_invocable_and_marked(self):
        commands = self.config / "commands"
        self.assertTrue(commands.is_dir())
        installed = {path.stem for path in commands.glob("*.md")}
        self.assertIn("review", installed)
        self.assertIn("security-check", installed)
        self.assertIn("plan", installed)
        self.assertIn("research", installed)
        for name in installed:
            text = (commands / f"{name}.md").read_text()
            self.assertIn("<!-- ccr-command -->", text)
            self.assertNotIn("disable-model-invocation: true", text)

    def test_offline_plugins_are_deleted_and_disabled_ones_are_kept(self):
        deleted = {
            "code-review@claude-plugins-official",
            "code-simplifier@claude-plugins-official",
            "pr-review-toolkit@claude-plugins-official",
            "ralph-loop@claude-plugins-official",
            "double-shot-latte@superpowers-marketplace",
            "claude-session-driver@superpowers-marketplace",
            "superpowers@claude-plugins-official",
            "linear@claude-plugins-official",
            "hookify@claude-plugins-official",
            "security-guidance@claude-plugins-official",
            "insecure-defaults@trailofbits",
            "regression-hunt@trailofbits",
            "vulnerability-triage-brocards@trailofbits",
            "writing-personal@elements-of-style",
        }
        disabled = {
            "redis-development@claude-plugins-official",
        }
        self.assertEqual(set(self.manifest["unassignedPlugins"]), disabled)
        self.assertFalse(deleted & set(self.plugins))
        self.assertTrue(disabled <= set(self.plugins))
        for name in self.manifest["profiles"]:
            enabled = self.settings(name)["enabledPlugins"]
            for plugin in deleted | disabled:
                self.assertFalse(enabled.get(plugin, False), (name, plugin))

    def test_waza_and_document_plugins_are_role_scoped_and_ui_has_no_command(self):
        dockerfile = (HOOKS.parent / "Dockerfile").read_text() if (HOOKS.parent / "Dockerfile").is_file() else ""
        if not dockerfile:
            dockerfile = (SOURCE.parent.parent / "build/Dockerfile").read_text() if (SOURCE.parent.parent / "build/Dockerfile").is_file() else ""
        if dockerfile:
            self.assertIn("claude plugin marketplace add tw93/Waza", dockerfile)
            self.assertIn('claude plugin install "$p@waza" --scope user', dockerfile)
            self.assertNotIn("tw93/Waza/skills/check", dockerfile)
            self.assertNotIn("writing-personal", dockerfile)
            self.assertNotIn("IceCodeNew/skills/master/agents", dockerfile)
        expected_plugins = {
            "feature-dev@claude-plugins-official": {"dev", "oracle", "review"},
            "coderabbit@claude-plugins-official": {"review"},
            "typesafe@typesafe-ai": {"dev"},
            "waza-ui@waza": {"frontend"},
            "waza-check@waza": {"review"},
            "waza-health@waza": {"dev"},
            "waza-think@waza": {"dev", "oracle"},
            "waza-hunt@waza": {"dev", "rust", "go", "python", "c-cpp", "frontend", "oracle"},
            "waza-learn@waza": {"librarian"},
            "waza-read@waza": {"librarian"},
            "waza-write@waza": {"librarian"},
            "document-skills@anthropic-agent-skills": {"librarian"},
            "kami@kami": {"librarian", "frontend"},
            "playground@claude-plugins-official": {"librarian", "frontend"},
            "slidev@slidev-plugins": {"librarian", "frontend"},
            "skill-creator@claude-plugins-official": {"dev"},
        }
        for plugin, roles in expected_plugins.items():
            with self.subTest(plugin=plugin):
                enabled = {
                    name
                    for name in self.manifest["profiles"]
                    if self.settings(name)["enabledPlugins"].get(plugin)
                }
                self.assertEqual(enabled, roles)
        self.assertFalse((self.config / "commands/ui.md").exists())

    def test_context_mode_remember_and_gh_cli_are_role_scoped(self):
        self.assertNotIn("session-report@claude-plugins-official", self.plugins)
        for name in self.manifest["profiles"]:
            enabled = self.settings(name)["enabledPlugins"]
            self.assertEqual(
                bool(enabled.get("context-mode@context-mode")),
                name != "quick",
                name,
            )
            self.assertFalse(
                enabled.get("remember@claude-plugins-official"),
                name,
            )
        router = json.loads((self.state / "runtime/router-settings.json").read_text())
        self.assertTrue(router["enabledPlugins"].get("context-mode@context-mode"))
        self.assertTrue(router["enabledPlugins"].get("remember@claude-plugins-official"))
        self.assertFalse(router["enabledPlugins"].get("feature-dev@claude-plugins-official"))
        for name in self.manifest["profiles"]:
            enabled = self.settings(name)["enabledPlugins"]
            self.assertEqual(
                bool(enabled.get("gh-cli@trailofbits")),
                name in {"dev", "rust", "go", "python", "c-cpp", "frontend", "review"},
                name,
            )

    def test_http_mcp_servers_are_isolated_to_matching_profiles(self):
        cloudflare_roles = {"dev", "frontend", "librarian"}
        for name in self.manifest["profiles"]:
            servers = json.loads(
                (self.state / f"profiles/{name}/mcp.json").read_text()
            )["mcpServers"]
            self.assertEqual("cloudflare-docs" in servers, name in cloudflare_roles, name)
            self.assertNotIn("sosumi", servers, name)
            if "cloudflare-docs" in servers:
                self.assertEqual(
                    servers["cloudflare-docs"]["url"],
                    "https://docs.mcp.cloudflare.com/mcp",
                )
        router_servers = json.loads(
            (self.state / "runtime/router-mcp.json").read_text()
        )["mcpServers"]
        self.assertEqual(set(router_servers), set())

    def test_pure_prompt_plugins_stay_plugins(self):
        dev = self.settings("dev")["enabledPlugins"]
        for plugin in (
            "claude-md-management@claude-plugins-official",
            "commit-commands@claude-plugins-official",
            "claude-code-setup@claude-plugins-official",
        ):
            self.assertTrue(dev.get(plugin), plugin)
        self.assertFalse((self.config / "commands/simplify.md").exists())
        self.assertFalse((self.config / "commands/commit.md").exists())

    def test_unknown_commands_and_nested_routers_are_rejected(self):
        unknown = subprocess.run(
            CCR + ["summry"],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(unknown.returncode, 2)
        self.assertIn("Unknown ccr command", unknown.stderr)
        nested = subprocess.run(
            CCR + ["router", "--resume"],
            env={**self.env, "CCR_ROUTER": "1"},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(nested.returncode, 2)
        self.assertIn("cannot run inside a ccr session", nested.stderr)

    def test_native_helpers_use_the_selected_config(self):
        alt_config = self.root / "native-config"
        shutil.copytree(self.skills, alt_config / "skills")
        capture = self.root / "native-capture.log"
        env = {**self.env, "CCR_CAPTURE_ENV": str(capture)}
        refreshed = subprocess.run(
            CCR + ["refresh", "--config-dir", str(alt_config), "--strict"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(refreshed.returncode, 0, refreshed.stderr)
        listed = subprocess.run(
            CCR + ["list", "--config-dir", str(alt_config)],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(listed.returncode, 0, listed.stderr)
        doctor = subprocess.run(
            CCR
            + ["doctor", "--config-dir", str(alt_config), "--no-preflight"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(doctor.returncode, 0, doctor.stdout + doctor.stderr)
        spawned = subprocess.run(
            CCR
            + [
                "spawn",
                "--config-dir",
                str(alt_config),
                "--profile",
                "rust",
                "--tier",
                "easy",
                "--name",
                "native-spawn",
                "--prompt",
                "noop",
                "--json",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(spawned.returncode, 0, spawned.stderr)
        lines = capture.read_text().splitlines()
        native = [
            line
            for line in lines
            if "agents" in line or "plugin list" in line
        ]
        self.assertTrue(native)
        for line in native:
            self.assertTrue(line.startswith(str(self.state / "claude") + "\t"), line)

    def test_router_persists_the_selected_source(self):
        alt_source = self.root / "alt-source"
        shutil.copytree(SOURCE, alt_source)
        router = subprocess.run(
            CCR + ["--source", str(alt_source), "router", "--resume"],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(router.returncode, 0, router.stderr)
        self.assertIn(f"CCR_SOURCE_DIR={alt_source.resolve()}", router.stdout)

    def test_router_permissions_do_not_auto_approve_writing_searches(self):
        settings = self.settings("review")
        permissions = settings["permissions"]
        self.assertNotIn("Bash(rg *)", permissions["allow"])
        self.assertNotIn("Bash(find *)", permissions["allow"])
        self.assertNotIn("Bash(git diff *)", permissions["allow"])
        self.assertNotIn("Bash(git log *)", permissions["allow"])
        self.assertNotIn("Bash(git show *)", permissions["allow"])
        self.assertIn("Bash(git diff *--output*)", permissions["deny"])
        self.assertIn("Bash(git show *--output*)", permissions["deny"])
        router = json.loads((self.state / "runtime/router-settings.json").read_text())
        self.assertNotIn("Bash(rg *)", router["permissions"]["allow"])
        self.assertNotIn("Bash(find *)", router["permissions"]["allow"])
        self.assertNotIn("Bash(git diff *)", router["permissions"]["allow"])
        self.assertNotIn("Bash(git log *)", router["permissions"]["allow"])
        self.assertNotIn("Bash(git show *)", router["permissions"]["allow"])
        self.assertIn("Bash(git diff *--output*)", router["permissions"]["deny"])
        self.assertIn("Bash(git show *--output*)", router["permissions"]["deny"])

    def test_quick_covers_search_and_librarian_is_easy(self):
        self.assertNotIn("finder", self.manifest["profiles"])
        self.assertEqual(self.manifest["profiles"]["quick"]["tier"], "easy")
        self.assertEqual(self.manifest["profiles"]["librarian"]["tier"], "easy")
        self.assertEqual(self.manifest["profiles"]["oracle"]["tier"], "hard")
        quick = self.settings("quick")
        self.assertNotIn("Edit", quick["permissions"]["deny"])
        self.assertNotIn("Write", quick["permissions"]["deny"])
        self.assertTrue((self.state / "profiles/quick/mcp.json").is_file())
        self.assertEqual(
            quick["skillOverrides"].get("ripwire-find-bug"),
            "on",
        )

    def test_frontend_and_language_roles_own_their_toolchain(self):
        frontend = self.settings("frontend")["enabledPlugins"]
        dev = self.settings("dev")["enabledPlugins"]
        self.assertTrue(frontend.get("modern-web-guidance@claude-plugins-official"))
        self.assertTrue(frontend.get("typescript-lsp@claude-plugins-official"))
        self.assertFalse(dev.get("typescript-lsp@claude-plugins-official"))
        prompt = (self.state / "profiles/frontend/prompt.md").read_text()
        self.assertIn("oxlint", prompt)
        self.assertIn("oxfmt", prompt)
        self.assertTrue(self.settings("go")["enabledPlugins"].get("modern-go-guidelines@goland-claude-marketplace"))
        self.assertTrue(self.settings("python")["enabledPlugins"].get("modern-python@trailofbits"))

    def test_skills_are_enabled_only_for_their_intended_roles(self):
        expected = {
            "i-see-n": {"dev", "rust", "go", "python", "c-cpp", "frontend", "review", "oracle", "librarian"},
            "axiomatic-design-audit": {"dev", "review", "oracle"},
            "code-review-page": {"review"},
            "devflow": {"dev"},
            "doc-coauthoring": {"dev", "librarian"},
            "keel": {"dev", "oracle"},
            "website-login": {"librarian"},
            "testing-discipline": {"dev", "rust", "go", "python", "c-cpp", "frontend", "review"},
        }
        for skill, roles in expected.items():
            with self.subTest(skill=skill):
                enabled = {
                    name for name in self.manifest["profiles"]
                    if self.settings(name)["skillOverrides"].get(skill) == "on"
                }
                self.assertEqual(enabled, roles)

    def test_i_see_n_dual_mode_is_encoded_in_prompts(self):
        for name in ("dev", "rust", "go", "python", "c-cpp", "frontend", "oracle", "librarian"):
            prompt = " ".join(
                (self.state / f"profiles/{name}/prompt.md").read_text().split()
            )
            self.assertIn("i-see-n", prompt, name)
            self.assertIn("fast", prompt, name)
        review = " ".join(
            (self.state / "profiles/review/prompt.md").read_text().split()
        )
        self.assertIn("i-see-n", review)
        self.assertIn("fast", review)
        self.assertIn("deep", review)
        self.assertNotIn("modern-python@trailofbits", self.manifest["profiles"]["review"]["plugins"])
        self.assertIn("modern-go-guidelines@goland-claude-marketplace", self.manifest["profiles"]["review"]["plugins"])
        self.assertIn("pydantic@pydantic-skills", self.manifest["profiles"]["review"]["plugins"])

    def test_review_enables_the_page_renderer(self):
        plugins = self.settings("review")["enabledPlugins"]
        self.assertTrue(plugins["review-walkthrough@trailofbits"])

    def test_safe_c_plugin_defaults_installed_and_scoped_to_c_cpp(self):
        for name in self.manifest["profiles"]:
            enabled = self.settings(name)["enabledPlugins"]
            self.assertEqual(
                enabled.get("safe-c@safe-c-project"),
                name == "c-cpp",
                name,
            )
        router = json.loads(
            (self.state / "runtime/router-settings.json").read_text()
        )
        self.assertFalse(router["enabledPlugins"]["safe-c@safe-c-project"])
        hint_text = self.route_hint("Make src/parser.cpp memory safe with Safe C++")
        self.assertIn("c-cpp", hint_text)

    def route_hint(self, prompt):
        result = subprocess.run(
            [sys.executable, str(HOOKS / "route-hint.py")],
            input=json.dumps({"prompt": prompt}),
            env={**self.env, "CCR_PROFILE": "router"},
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout) if result.stdout.strip() else {}
        return payload.get("hookSpecificOutput", {}).get("additionalContext", "")

    def test_route_hint_c_cpp_ignores_c_flag_noise(self):
        for prompt in (
            "Run bash -c ls in the container",
            'Run python -c "print(1)"',
            "Press Ctrl-C to stop the server",
        ):
            with self.subTest(prompt=prompt):
                self.assertNotIn("c-cpp", self.route_hint(prompt))

    def test_rust_security_review_belongs_to_review_profile(self):
        review = self.settings("review")["enabledPlugins"]
        rust = self.settings("rust")["enabledPlugins"]
        self.assertTrue(review.get("rust-review@trailofbits"))
        self.assertTrue(review.get("rust-analyzer-lsp@claude-plugins-official"))
        self.assertFalse(rust.get("rust-review@trailofbits"))

    def test_manifest_covers_every_installed_plugin(self):
        assigned = set(self.manifest["router"].get("plugins", []))
        for profile in self.manifest["profiles"].values():
            assigned.update(profile.get("plugins", []))
        unassigned = set(self.manifest.get("unassignedPlugins", {}))
        self.assertEqual(assigned & unassigned, set())
        self.assertEqual(assigned | unassigned, set(self.plugins))

    def test_route_hint_prefers_rust_and_easy(self):
        hook = HOOKS / "route-hint.py"
        rust = subprocess.run(
            [sys.executable, str(hook)],
            input=json.dumps({"prompt": "refactor this rust crate, fix the unsafe block"}),
            env={**self.env, "CCR_PROFILE": "router"},
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        self.assertEqual(rust.returncode, 0, rust.stderr)
        text = json.loads(rust.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("rust", text)
        self.assertIn("hard", text)
        medium = subprocess.run(
            [sys.executable, str(hook)],
            input=json.dumps({"prompt": "find all call sites of this function"}),
            env={**self.env, "CCR_PROFILE": "router"},
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        text = json.loads(medium.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("quick", text)
        self.assertIn("medium", text)
        easy = subprocess.run(
            [sys.executable, str(hook)],
            input=json.dumps({"prompt": "改个名，跑一下测试"}),
            env={**self.env, "CCR_PROFILE": "router"},
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        text = json.loads(easy.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("quick", text)
        self.assertIn("easy", text)
        silent = subprocess.run(
            [sys.executable, str(hook)],
            input=json.dumps({"prompt": "hello"}),
            env={**self.env, "CCR_PROFILE": "router"},
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        self.assertEqual(silent.returncode, 0)
        self.assertEqual(silent.stdout, "")


class Routing(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="ccr-routing-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.home = self.root / "home"
        self.config = self.root / "config"
        self.state = self.root / "state"
        self.skills = self.config / "skills"
        manifest = json.loads((SOURCE / "profiles.json").read_text())
        for name in skill_names(manifest):
            target = self.skills / name
            target.mkdir(parents=True)
            (target / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: fixture\n---\n"
            )
        self.fake = self.home / "bin/claude"
        self.fake.parent.mkdir(parents=True)
        self.fake.write_text(FAKE_CLAUDE)
        self.fake.chmod(0o755)
        self.inventory = self.root / "plugins.json"
        self.inventory.write_text(json.dumps([{"id": p} for p in plugin_ids()]))
        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "CLAUDE_CONFIG_DIR": str(self.config),
            "CCR_HOME": str(self.state),
            "CCR_SOURCE_DIR": str(SOURCE),
            "CCR_HOOKS_DIR": str(HOOKS),
            "CLAUDE_HOOK_PYTHON": sys.executable,
            "CCR_PLUGINS_JSON": str(self.inventory),
            "CLAUDE_BIN": str(self.fake),
        }
        self.env.pop("CCR_PERMISSION_MODE", None)
        refresh = subprocess.run(
            CCR + ["refresh", "--strict"],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(refresh.returncode, 0, refresh.stderr)

    def ccr(self, *args, **kwargs):
        return subprocess.run(
            CCR + list(args),
            env={**self.env, **kwargs.get("env", {})},
            input=kwargs.get("input"),
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )

    def test_spawn_dry_run_has_all_isolation_flags(self):
        result = self.ccr(
            "spawn",
            "--profile",
            "rust",
            "--tier",
            "easy",
            "--name",
            "small",
            "--prompt",
            "fix",
            "--dry-run",
            "--json",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        argv = data["argv"]
        for flag in (
            "--bg",
            "--setting-sources",
            "--settings",
            "--append-system-prompt-file",
            "--mcp-config",
            "--model",
        ):
            self.assertIn(flag, argv)
        self.assertEqual(argv[argv.index("--model") + 1], "haiku")
        self.assertEqual(argv[argv.index("--setting-sources") + 1], "user")
        self.assertIn("--permission-mode", argv)
        self.assertEqual(
            argv[argv.index("--permission-mode") + 1], "auto"
        )
        self.assertNotIn("--agent", argv)
        self.assertEqual(data["record"]["profile"], "rust")
        self.assertEqual(data["record"]["permission_mode"], "auto")
        medium = self.ccr(
            "spawn",
            "--profile",
            "quick",
            "--tier",
            "medium",
            "--name",
            "find",
            "--prompt",
            "where is the parser",
            "--read-only",
            "--dry-run",
            "--json",
        )
        self.assertEqual(medium.returncode, 0, medium.stderr)
        medium_data = json.loads(medium.stdout)
        medium_argv = medium_data["argv"]
        self.assertEqual(medium_argv[medium_argv.index("--model") + 1], "sonnet")
        self.assertTrue(medium_data["record"]["read_only"])

    def test_child_mode_inherits_router_and_accepts_overrides(self):
        def spawn(*args, env=None):
            return self.ccr(
                "spawn",
                "--profile",
                "rust",
                "--tier",
                "easy",
                "--name",
                "mode",
                "--prompt",
                "fix",
                "--dry-run",
                "--json",
                *args,
                env=env or {},
            )

        inherited = spawn(env={"CCR_PERMISSION_MODE": "bypassPermissions"})
        self.assertEqual(inherited.returncode, 0, inherited.stderr)
        data = json.loads(inherited.stdout)
        argv = data["argv"]
        self.assertEqual(data["record"]["permission_mode"], "bypassPermissions")
        self.assertEqual(
            argv[argv.index("--permission-mode") + 1], "bypassPermissions"
        )

        overridden = spawn(
            "--permission-mode",
            "plan",
            env={"CCR_PERMISSION_MODE": "bypassPermissions"},
        )
        self.assertEqual(overridden.returncode, 0, overridden.stderr)
        data = json.loads(overridden.stdout)
        argv = data["argv"]
        self.assertEqual(data["record"]["permission_mode"], "plan")
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "plan")

        invalid = spawn(env={"CCR_PERMISSION_MODE": "nope"})
        self.assertEqual(invalid.returncode, 2)
        self.assertIn("Unknown permission mode", invalid.stderr)

    def test_read_only_spawn_denies_edits_and_sets_env(self):
        spawned = self.ccr(
            "spawn",
            "--profile",
            "quick",
            "--tier",
            "medium",
            "--name",
            "read-only",
            "--prompt",
            "where is the parser",
            "--read-only",
            "--json",
        )
        self.assertEqual(spawned.returncode, 0, spawned.stderr)
        data = json.loads(spawned.stdout)
        self.assertTrue(data["read_only"])
        record_file = self.state / "sessions" / self._local_id() / "record.json"
        record = json.loads(record_file.read_text())
        self.assertTrue(record["read_only"])
        settings = json.loads(Path(record["settings_file"]).read_text())
        self.assertEqual(settings["env"]["CCR_READ_ONLY"], "1")
        for rule in ("Edit", "Write", "NotebookEdit"):
            self.assertIn(rule, settings["permissions"]["deny"])

    def test_spawn_send_checkpoint_and_summary(self):
        capture = self.root / "spawn-config.log"
        spawned = self.ccr(
            "spawn",
            "--profile",
            "rust",
            "--tier",
            "hard",
            "--name",
            "routing-test",
            "--prompt",
            "fix the unsafe block",
            "--json",
            env={"CCR_CAPTURE_ENV": str(capture)},
        )
        self.assertEqual(spawned.returncode, 0, spawned.stderr)
        record = json.loads(spawned.stdout)
        self.assertEqual(record["id"], "deadbeef")
        self.assertEqual(record["claude_config_dir"], str(self.state / "claude"))
        lines = capture.read_text().splitlines()
        native = [
            line
            for line in lines
            if "plugin list" in line or "agents" in line
        ]
        self.assertTrue(native)
        for line in native:
            self.assertTrue(line.startswith(str(self.state / "claude") + "\t"), line)
        record_file = self.state / "sessions" / self._local_id() / "record.json"
        stored = json.loads(record_file.read_text())
        self.assertEqual(stored["local_id"], self._local_id())
        self.assertEqual(stored["session_id"], None)
        context = Path(stored["context_file"])
        self.assertIn("## Objective", context.read_text())
        settings = json.loads(Path(stored["settings_file"]).read_text())
        self.assertEqual(settings["env"]["CCR_SESSION_ID"], stored["local_id"])
        self.assertEqual(
            settings["env"]["CCR_CONTEXT_FILE"], str(context)
        )
        self.assertEqual(settings["env"]["CCR_READ_ONLY"], "0")

        checkpoint = self.ccr(
            "checkpoint",
            input="done: fixed\nverification: cargo test\n",
            env={"CCR_SESSION_ID": stored["local_id"], "CCR_CHILD": "1"},
        )
        self.assertEqual(checkpoint.returncode, 0, checkpoint.stderr)
        self.assertIn("verification: cargo test", context.read_text())

        sent = self.ccr("send", "deadbeef", "add a regression test", "--json")
        self.assertEqual(sent.returncode, 0, sent.stderr)
        self.assertIn("router instruction", context.read_text())

        sent_dry = self.ccr(
            "send", "deadbeef", "add another test", "--dry-run", "--json"
        )
        self.assertEqual(sent_dry.returncode, 0, sent_dry.stderr)
        sent_argv = json.loads(sent_dry.stdout)["argv"]
        self.assertEqual(
            sent_argv[sent_argv.index("--permission-mode") + 1], "auto"
        )

        status = self.ccr("status", "deadbeef", "--json")
        self.assertEqual(status.returncode, 0, status.stderr)
        status_data = json.loads(status.stdout)
        self.assertEqual(status_data["id"], "deadbeef")
        self.assertEqual(status_data["claude_config_dir"], str(self.state / "claude"))

        summary = self.ccr("summary", "--json")
        self.assertEqual(summary.returncode, 0, summary.stderr)
        rows = json.loads(summary.stdout)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["profile"], "rust")

        doctor = self.ccr("doctor")
        self.assertEqual(doctor.returncode, 0, doctor.stdout + doctor.stderr)

    def _local_id(self):
        records = list((self.state / "sessions").glob("*/record.json"))
        self.assertEqual(len(records), 1)
        return records[0].parent.name

    def test_concurrent_context_appends_keep_every_write(self):
        spawned = self.ccr(
            "spawn",
            "--profile",
            "rust",
            "--tier",
            "easy",
            "--name",
            "concurrent",
            "--prompt",
            "keep every note",
            "--json",
        )
        self.assertEqual(spawned.returncode, 0, spawned.stderr)
        local_id = self._local_id()
        processes = [
            subprocess.Popen(
                CCR + ["context", local_id, "--append", f"note-{index}"],
                env=self.env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for index in range(12)
        ]
        for process in processes:
            stdout, stderr = process.communicate(timeout=30)
            self.assertEqual(process.returncode, 0, stdout + stderr)
        ledger = (self.state / "sessions" / local_id / "context.md").read_text()
        for index in range(12):
            self.assertIn(f"note-{index}", ledger)

    def test_global_path_options_are_consumed_and_used(self):
        alt_state = self.root / "alt-state"
        alt_config = self.root / "alt-config"
        shutil.copytree(self.skills, alt_config / "skills")
        (alt_config / "skills/alt-only").mkdir()
        (alt_config / "skills/alt-only/SKILL.md").write_text(
            "---\nname: alt-only\ndescription: alternate config\n---\n"
        )
        env = {**self.env}
        env.pop("CCR_HOME", None)
        env.pop("CLAUDE_CONFIG_DIR", None)
        refresh = subprocess.run(
            CCR
            + [
                "--home",
                str(alt_state),
                "--config-dir",
                str(alt_config),
                "refresh",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(refresh.returncode, 0, refresh.stderr)
        self.assertTrue((alt_state / "profiles/rust/settings.json").is_file())
        self.assertTrue((alt_config / "agents/ccr-router.md").is_file())
        alt_settings = json.loads(
            (alt_state / "profiles/rust/settings.json").read_text()
        )
        self.assertIn("alt-only", alt_settings["skillOverrides"])
        shutil.rmtree(alt_config / "skills/alt-only")
        router = subprocess.run(
            CCR
            + [
                "--home",
                str(alt_state),
                "--config-dir",
                str(alt_config),
                "router",
                "--resume",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(router.returncode, 0, router.stderr)
        self.assertNotIn("--home", router.stdout)
        self.assertNotIn("--config-dir", router.stdout)
        self.assertIn(str(alt_state / "runtime/router-settings.json"), router.stdout)
        self.assertIn(f"CLAUDE_CONFIG_DIR={alt_state / 'claude'}", router.stdout)
        second_config = self.root / "second-config"
        shutil.copytree(self.skills, second_config / "skills")
        switched = subprocess.run(
            CCR
            + [
                "--home",
                str(alt_state),
                "--config-dir",
                str(second_config),
                "router",
                "--resume",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(switched.returncode, 0, switched.stderr)
        self.assertTrue((second_config / "agents/ccr-router.md").is_file())
        self.assertIn(f"CLAUDE_CONFIG_DIR={alt_state / 'claude'}", switched.stdout)
        trailing = subprocess.run(
            CCR
            + [
                "router",
                "--resume",
                "--home",
                str(alt_state),
                "--config-dir",
                str(alt_config),
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(trailing.returncode, 0, trailing.stderr)
        self.assertNotIn("--home", trailing.stdout)
        self.assertNotIn("--config-dir", trailing.stdout)
        default_env = {**self.env}
        default_env.pop("CLAUDE_CONFIG_DIR", None)
        default = subprocess.run(
            CCR + ["router", "--resume"],
            env=default_env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(default.returncode, 0, default.stderr)
        self.assertIn(
            f"CLAUDE_CONFIG_DIR={self.state / 'claude'}\n", default.stdout
        )
        doctor = subprocess.run(
            CCR
            + [
                "doctor",
                "--home",
                str(alt_state),
                "--config-dir",
                str(alt_config),
                "--no-preflight",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(doctor.returncode, 0, doctor.stdout + doctor.stderr)

    def test_router_uses_agent_profile_and_mcp_config(self):
        result = self.ccr("router", "--resume")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("--disable-slash-commands", result.stdout)
        self.assertIn("--agent ccr-router", result.stdout)
        self.assertEqual(
            result.stdout.split("--setting-sources ", 1)[1].split(" ", 1)[0],
            "user",
        )
        self.assertNotIn("--strict-mcp-config", result.stdout)
        self.assertIn("--mcp-config", result.stdout)
        self.assertIn("--setting-sources", result.stdout)

    def test_router_agent_is_passed_inline(self):
        # --setting-sources "" hides ~/.claude/agents, so the router agent must
        # travel with the session instead of relying on user-level discovery.
        result = self.ccr("router", "--resume")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--agents ", result.stdout)
        payload = result.stdout.split("--agents ", 1)[1].split(
            " --mcp-config", 1
        )[0]
        agents = json.loads(payload)
        self.assertEqual(set(agents), {"ccr-router"})
        definition = agents["ccr-router"]
        self.assertEqual(definition["model"], "haiku")
        self.assertEqual(
            definition["disallowedTools"],
            ["Edit", "Write", "NotebookEdit", "Agent", "Workflow"],
        )
        self.assertEqual(
            definition["prompt"],
            (self.state / "runtime/router-prompt.md").read_text(),
        )

    def test_router_starts_in_auto_and_yolo_subcommand_starts_bypass(self):
        auto = self.ccr("router", "--resume")
        self.assertEqual(auto.returncode, 0, auto.stderr)
        self.assertIn("--permission-mode auto", auto.stdout)

        yolo = self.ccr("yolo", "--resume")
        self.assertEqual(yolo.returncode, 0, yolo.stderr)
        self.assertIn("--permission-mode bypassPermissions", yolo.stdout)
        self.assertNotIn("--yolo", yolo.stdout)

        old_flag = self.ccr("--yolo")
        self.assertEqual(old_flag.returncode, 2)
        self.assertIn("ccr yolo", old_flag.stderr)

        explicit = self.ccr("--permission-mode", "plan", "--resume")
        self.assertEqual(explicit.returncode, 0, explicit.stderr)
        self.assertIn("--permission-mode plan", explicit.stdout)
        self.assertNotIn("--permission-mode auto", explicit.stdout)

        dangerous = self.ccr("router", "--dangerously-skip-permissions", "--resume")
        self.assertEqual(dangerous.returncode, 0, dangerous.stderr)
        self.assertIn("--dangerously-skip-permissions", dangerous.stdout)
        self.assertNotIn("--permission-mode bypassPermissions", dangerous.stdout)

        prompt_after_separator = self.ccr("yolo", "--", "--permission-mode")
        self.assertEqual(
            prompt_after_separator.returncode, 0, prompt_after_separator.stderr
        )
        self.assertIn(
            "--permission-mode bypassPermissions", prompt_after_separator.stdout
        )
        self.assertTrue(
            prompt_after_separator.stdout.rstrip().endswith("-- --permission-mode")
        )

        conflict = self.ccr("yolo", "--permission-mode", "plan", "--resume")
        self.assertEqual(conflict.returncode, 2)
        self.assertIn("does not accept --permission-mode", conflict.stderr)

    def test_native_builtin_plugins_are_ignored_by_strict_refresh(self):
        builtin = "cc-plugin-agents-md@builtin"
        inventory = self.root / "builtin.json"
        inventory.write_text(
            json.dumps([{"id": p} for p in plugin_ids()] + [{"id": builtin}])
        )
        result = subprocess.run(
            CCR + ["refresh", "--strict"],
            env={**self.env, "CCR_PLUGINS_JSON": str(inventory)},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(builtin, result.stdout + result.stderr)
        index = json.loads((self.state / "index.json").read_text())
        self.assertNotIn(builtin, index["orphan_plugins"])
        settings_files = [
            self.state / "runtime/router-settings.json",
            *(self.state / "profiles").glob("*/settings.json"),
        ]
        for settings_file in settings_files:
            settings = json.loads(settings_file.read_text())
            self.assertNotIn(builtin, settings["enabledPlugins"], settings_file)

    def test_orphan_plugin_fails_strict_refresh(self):
        inventory = self.root / "orphan.json"
        inventory.write_text(
            json.dumps([{"id": p} for p in plugin_ids()] + [{"id": "new@unknown"}])
        )
        result = subprocess.run(
            CCR + ["refresh", "--strict"],
            env={**self.env, "CCR_PLUGINS_JSON": str(inventory)},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("new@unknown", result.stderr)

    def test_missing_profile_plugin_fails_strict_refresh(self):
        missing = "rust-review@trailofbits"
        inventory = self.root / "missing.json"
        inventory.write_text(
            json.dumps([{"id": p} for p in plugin_ids() if p != missing])
        )
        result = subprocess.run(
            CCR + ["refresh", "--strict"],
            env={**self.env, "CCR_PLUGINS_JSON": str(inventory)},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(missing, result.stderr)


if __name__ == "__main__":
    unittest.main()
