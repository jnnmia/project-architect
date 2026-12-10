#!/usr/bin/env python3
"""Unit test suite for Project Architect scaffolder and rule injector."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# Add scripts directory to path for direct import
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import scaffold_rules

SKILL_ROOT = Path(__file__).resolve().parent.parent


class TestScaffoldRules(unittest.TestCase):
    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_init_creates_all_expected_files(self):
        """Verify init creates constitution, templates and baseline AGENTS.md."""
        exit_code = scaffold_rules.main([
            "init",
            "--dir", str(self.test_dir),
            "--name", "demo-cli",
            "--purpose", "Test CLI Utility"
        ])
        self.assertEqual(exit_code, 0)

        const_file = self.test_dir / ".specify" / "memory" / "constitution.md"
        self.assertTrue(const_file.exists())
        content = const_file.read_text(encoding="utf-8")
        self.assertIn("# demo-cli Constitution", content)
        self.assertIn("Test CLI Utility", content)
        self.assertNotIn("[PROJECT_NAME]", content)

        self.assertTrue((self.test_dir / "templates" / "plan-template.md").exists())
        self.assertTrue((self.test_dir / "templates" / "spec-template.md").exists())
        self.assertTrue((self.test_dir / "templates" / "tasks-template.md").exists())
        self.assertTrue((self.test_dir / "AGENTS.md").exists())

    def test_init_idempotency_preserves_modifications_unless_forced(self):
        """Verify init does not overwrite modified constitution without --force."""
        scaffold_rules.main(["init", "--dir", str(self.test_dir), "--name", "my-app"])
        const_file = self.test_dir / ".specify" / "memory" / "constitution.md"

        custom_text = "# Custom Edited Constitution Content"
        const_file.write_text(custom_text, encoding="utf-8")

        # Run init again without force
        scaffold_rules.main(["init", "--dir", str(self.test_dir), "--name", "my-app"])
        self.assertEqual(const_file.read_text(encoding="utf-8"), custom_text)

        # Run init with --force
        scaffold_rules.main(["init", "--dir", str(self.test_dir), "--name", "my-app", "--force"])
        self.assertNotEqual(const_file.read_text(encoding="utf-8"), custom_text)

    def test_inject_preserves_external_user_content(self):
        """Verify inject updates only content between boundary markers."""
        scaffold_rules.main(["init", "--dir", str(self.test_dir), "--name", "tool-x"])

        claude_file = self.test_dir / "CLAUDE.md"
        pre_existing = "# User Custom Commands\n- run: pytest -v\n"
        claude_file.write_text(pre_existing, encoding="utf-8")

        exit_code = scaffold_rules.main([
            "inject",
            "--dir", str(self.test_dir),
            "--agents", "claude,cursor"
        ])
        self.assertEqual(exit_code, 0)

        updated_claude = claude_file.read_text(encoding="utf-8")
        self.assertTrue(updated_claude.startswith("# User Custom Commands"))
        self.assertIn(scaffold_rules.DEFAULT_START_MARKER, updated_claude)
        self.assertIn(scaffold_rules.DEFAULT_END_MARKER, updated_claude)
        # The default constitution template is Chinese, so the generated block
        # must frame itself in Chinese rather than in English boilerplate.
        self.assertIn("## 项目治理与核心原则（自动生成）", updated_claude)

        # Ensure Cursor MDC has frontmatter
        cursor_file = self.test_dir / ".cursor" / "rules" / "project-rules.mdc"
        self.assertTrue(cursor_file.exists())
        cursor_content = cursor_file.read_text(encoding="utf-8")
        self.assertIn("alwaysApply: true", cursor_content)

    def test_marker_single_sided_recovery(self):
        """Verify injector losslessly recovers when only start marker or only end marker exists."""
        target_file = self.test_dir / "TEST_RULES.md"

        # Case: Only start marker exists -> preserves Prefix and existing prose losslessly
        target_file.write_text("Prefix\n<!-- RULES START -->\nOld content\n", encoding="utf-8")
        scaffold_rules._upsert_marker_section(
            target_file,
            "<!-- RULES START -->",
            "<!-- RULES END -->",
            "New Valid Rules",
        )
        content = target_file.read_text(encoding="utf-8")
        self.assertIn("Prefix", content)
        self.assertIn("Old content", content)
        self.assertEqual(content.count("<!-- RULES START -->"), 1)
        self.assertEqual(content.count("<!-- RULES END -->"), 1)
        self.assertIn("New Valid Rules", content)

        # Case: Only end marker exists -> preserves Old Header and Trailing suffix losslessly
        target_file.write_text("Old Header\n<!-- RULES END -->\nTrailing suffix", encoding="utf-8")
        scaffold_rules._upsert_marker_section(
            target_file,
            "<!-- RULES START -->",
            "<!-- RULES END -->",
            "Replacement Block",
        )
        content2 = target_file.read_text(encoding="utf-8")
        self.assertIn("Old Header", content2)
        self.assertIn("Trailing suffix", content2)
        self.assertEqual(content2.count("<!-- RULES START -->"), 1)
        self.assertEqual(content2.count("<!-- RULES END -->"), 1)
        self.assertIn("Replacement Block", content2)

    def test_validate_detects_unresolved_placeholders(self):
        """Verify validate fails when unresolved placeholders remain."""
        scaffold_rules.main(["init", "--dir", str(self.test_dir)])
        const_file = self.test_dir / ".specify" / "memory" / "constitution.md"

        # Inject an unresolved placeholder
        content = const_file.read_text(encoding="utf-8")
        content += "\n- Rule: [UNRESOLVED_PLACEHOLDER] must be set."
        const_file.write_text(content, encoding="utf-8")

        exit_code = scaffold_rules.main(["validate", "--dir", str(self.test_dir)])
        self.assertEqual(exit_code, 1)

    def test_validate_passes_for_initialized_constitution(self):
        """Verify default initialized constitution passes validation."""
        scaffold_rules.main([
            "init",
            "--dir", str(self.test_dir),
            "--name", "valid-proj",
            "--purpose", "Valid Test Project"
        ])
        exit_code = scaffold_rules.main(["validate", "--dir", str(self.test_dir)])
        self.assertEqual(exit_code, 0)

    def test_inject_adversarial_arabic_numerals(self):
        """Adversarial Test: Principles numbered with Arabic numerals (1., 2.)."""
        mem_dir = self.test_dir / ".specify" / "memory"
        mem_dir.mkdir(parents=True, exist_ok=True)
        const_file = mem_dir / "constitution.md"
        const_file.write_text(
            "# Custom Constitution\n\n"
            "## Core Principles\n\n"
            "### 1. 架构分层设计\n"
            "- 业务逻辑 MUST 与展示层严格解耦。\n"
            "### 2. 自动化测试底线\n"
            "- 核心接口变更 必须 具备自动化单测覆盖。\n",
            encoding="utf-8"
        )
        exit_code = scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", "claude"])
        self.assertEqual(exit_code, 0)

        claude_content = (self.test_dir / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("#### 1. 架构分层设计", claude_content)
        self.assertIn("业务逻辑 MUST 与展示层严格解耦。", claude_content)
        self.assertIn("#### 2. 自动化测试底线", claude_content)
        self.assertIn("核心接口变更 必须 具备自动化单测覆盖。", claude_content)
        self.assertNotIn("Refer to rules document for binding MUST/SHOULD principles", claude_content)

    def test_inject_adversarial_chinese_numerals(self):
        """Adversarial Test: Principles numbered with Chinese characters (原则一, 原则二)."""
        mem_dir = self.test_dir / ".specify" / "memory"
        mem_dir.mkdir(parents=True, exist_ok=True)
        const_file = mem_dir / "constitution.md"
        const_file.write_text(
            "# 宪法规范\n\n"
            "## 核心原则\n\n"
            "### 原则一：零第三方依赖\n"
            "- 优先使用 Python 3 标准库。\n"
            "### 原则二：零内网信息外泄\n"
            "- 严禁 在公开代码中包含内网域名。\n",
            encoding="utf-8"
        )
        exit_code = scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", "agents"])
        self.assertEqual(exit_code, 0)

        agents_content = (self.test_dir / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("#### 原则一：零第三方依赖", agents_content)
        self.assertIn("优先使用 Python 3 标准库。", agents_content)
        self.assertIn("#### 原则二：零内网信息外泄", agents_content)
        self.assertIn("严禁 在公开代码中包含内网域名。", agents_content)

    def test_inject_adversarial_roman_beyond_five(self):
        """Adversarial Test: Principles with Roman numerals > V (VI., X.)."""
        mem_dir = self.test_dir / ".specify" / "memory"
        mem_dir.mkdir(parents=True, exist_ok=True)
        const_file = mem_dir / "constitution.md"
        const_file.write_text(
            "# Scaled Constitution\n\n"
            "## Core Principles\n\n"
            "### VI. 性能指标基线\n"
            "- P99 接口耗时 MUST 小于 100ms。\n"
            "### X. 容灾熔断策略\n"
            "- 服务调用 MUST 具备重试上限与超时控制。\n",
            encoding="utf-8"
        )
        exit_code = scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", "claude"])
        self.assertEqual(exit_code, 0)

        claude_content = (self.test_dir / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("#### VI. 性能指标基线", claude_content)
        self.assertIn("P99 接口耗时 MUST 小于 100ms。", claude_content)
        self.assertIn("#### X. 容灾熔断策略", claude_content)
        self.assertIn("服务调用 MUST 具备重试上限与超时控制。", claude_content)

    def test_inject_adversarial_unnumbered_titles(self):
        """Adversarial Test: Principles with unnumbered plain headings."""
        mem_dir = self.test_dir / ".specify" / "memory"
        mem_dir.mkdir(parents=True, exist_ok=True)
        const_file = mem_dir / "constitution.md"
        const_file.write_text(
            "# Constitution\n\n"
            "## Core Principles\n\n"
            "### Architectural Decoupling\n"
            "- Components MUST expose clear public contracts.\n"
            "### Fail Fast and Gracefully\n"
            "- Unknown inputs SHOULD be rejected immediately.\n",
            encoding="utf-8"
        )
        exit_code = scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", "claude"])
        self.assertEqual(exit_code, 0)

        claude_content = (self.test_dir / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("#### Architectural Decoupling", claude_content)
        self.assertIn("Components MUST expose clear public contracts.", claude_content)
        self.assertIn("#### Fail Fast and Gracefully", claude_content)
        self.assertIn("Unknown inputs SHOULD be rejected immediately.", claude_content)

    def test_inject_adversarial_scope_isolation(self):
        """Adversarial Test: Does not extract subsections from Overview or Workflow."""
        mem_dir = self.test_dir / ".specify" / "memory"
        mem_dir.mkdir(parents=True, exist_ok=True)
        const_file = mem_dir / "constitution.md"
        const_file.write_text(
            "# Constitution\n\n"
            "## Overview\n\n"
            "### Project Goals\n"
            "- We MUST finish by end of week.\n\n"
            "## Core Principles\n\n"
            "### 1. True Principle\n"
            "- Production code MUST have unit tests.\n\n"
            "## Development Workflow & Checkpoints\n\n"
            "### Review Gate\n"
            "- PR MUST be reviewed.\n",
            encoding="utf-8"
        )
        exit_code = scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", "claude"])
        self.assertEqual(exit_code, 0)

        claude_content = (self.test_dir / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("#### 1. True Principle", claude_content)
        self.assertIn("Production code MUST have unit tests.", claude_content)
        # Verify non-principles sections are NOT extracted
        self.assertNotIn("Project Goals", claude_content)
        self.assertNotIn("Review Gate", claude_content)

    def test_inject_adversarial_filters_rationales(self):
        """Adversarial Test: Rationale paragraphs are excluded from rule list."""
        mem_dir = self.test_dir / ".specify" / "memory"
        mem_dir.mkdir(parents=True, exist_ok=True)
        const_file = mem_dir / "constitution.md"
        const_file.write_text(
            "# Constitution\n\n"
            "## Core Principles\n\n"
            "### 1. Minimal Complexity\n"
            "- YAGNI: Do not implement unrequested features.\n"
            "*Rationale:* Premature abstraction increases maintenance burden.\n"
            "- Keep code simple.\n",
            encoding="utf-8"
        )
        exit_code = scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", "claude"])
        self.assertEqual(exit_code, 0)

        claude_content = (self.test_dir / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("YAGNI: Do not implement unrequested features.", claude_content)
        self.assertIn("Keep code simple.", claude_content)
        self.assertNotIn("Premature abstraction", claude_content)

    def test_inject_adversarial_strict_mode(self):
        """Adversarial Test: --strict flag halts with exit code 1 when 0 principles found."""
        mem_dir = self.test_dir / ".specify" / "memory"
        mem_dir.mkdir(parents=True, exist_ok=True)
        const_file = mem_dir / "constitution.md"
        # Constitution without any principles
        const_file.write_text("# Empty Constitution\n## Overview\nNo principles here.\n", encoding="utf-8")

        # Without strict, injects fallback and exits 0
        exit_code_normal = scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", "claude"])
        self.assertEqual(exit_code_normal, 0)

        # With strict, fails with exit code 1
        exit_code_strict = scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", "claude", "--strict"])
        self.assertEqual(exit_code_strict, 1)


class QuietResult:
    """Run a callable with stdout/stderr captured and report (exit_code, out, err)."""

    @staticmethod
    def run(func, *args, **kwargs):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = func(*args, **kwargs)
        return code, out.getvalue(), err.getvalue()


class TestDeterministicOutput(unittest.TestCase):
    """Generated files must be byte-identical across platforms (UTF-8, LF only)."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _init_project(self):
        scaffold_rules.main(["init", "--dir", str(self.test_dir), "--name", "demo", "--purpose", "p"])

    def _inject(self, agents):
        return scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", agents])

    GENERATED = [
        ".specify/memory/constitution.md",
        "templates/plan-template.md",
        "templates/spec-template.md",
        "templates/tasks-template.md",
        "AGENTS.md",
        "CLAUDE.md",
        ".cursor/rules/project-rules.mdc",
    ]

    def test_generated_files_contain_no_carriage_returns(self):
        """Regression: Windows text-mode writes used to emit CRLF everywhere."""
        self._init_project()
        self._inject("agents,claude,cursor")

        for rel in self.GENERATED:
            with self.subTest(file=rel):
                raw = (self.test_dir / rel).read_bytes()
                self.assertNotIn(b"\r", raw, f"{rel} contains CR bytes; output is not LF-only")

    def test_preexisting_crlf_content_is_normalised(self):
        """A hand-edited CRLF context file is rewritten with LF, keeping user text."""
        self._init_project()
        self.test_dir.joinpath("CLAUDE.md").write_bytes(
            "# User Notes\r\n- keep me\r\n".encode("utf-8")
        )
        code = self._inject("claude")
        self.assertEqual(code, 0)

        raw = (self.test_dir / "CLAUDE.md").read_bytes()
        self.assertNotIn(b"\r", raw)
        text = raw.decode("utf-8")
        self.assertIn("# User Notes", text)
        self.assertIn("- keep me", text)

    def test_leading_bom_is_stripped(self):
        """A BOM written by a Windows editor must not survive into generated output."""
        self._init_project()
        self.test_dir.joinpath("CLAUDE.md").write_bytes(
            "\ufeff# User Notes\n".encode("utf-8")
        )
        code = self._inject("claude")
        self.assertEqual(code, 0)

        text = (self.test_dir / "CLAUDE.md").read_bytes().decode("utf-8")
        self.assertNotIn("\ufeff", text)
        self.assertTrue(text.startswith("# User Notes"))

    def test_non_utf8_target_reports_exit_code_2(self):
        """Legacy CP936 content yields a clean exit code, never a traceback."""
        self._init_project()
        self.test_dir.joinpath("CLAUDE.md").write_bytes("中文说明".encode("gbk"))

        code, _out, err = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(code, 2)
        self.assertIn("not valid UTF-8", err)

    def test_missing_asset_template_reports_actionable_error(self):
        """A partially copied skill must explain itself instead of raising FileNotFoundError."""
        with self.assertRaises(scaffold_rules.RuleIOError) as ctx:
            scaffold_rules._load_asset_template("does-not-exist.md")
        self.assertIn("assets/templates", str(ctx.exception))
        self.assertIn("skills add", str(ctx.exception))

    def test_shared_helpers_round_trip(self):
        """write_text/read_text normalise newlines and emit UTF-8 without a BOM."""
        target = self.test_dir / "nested" / "deep" / "out.md"
        scaffold_rules.write_text(target, "a\r\nb\rc\n")
        raw = target.read_bytes()
        self.assertEqual(raw, b"a\nb\nc\n")
        self.assertEqual(scaffold_rules.read_text(target), "a\nb\nc\n")


class TestAgentKeyValidation(unittest.TestCase):
    """A rejected agent target must be an error signal, not a silent warning."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))
        scaffold_rules.main(["init", "--dir", str(self.test_dir), "--name", "demo", "--purpose", "p"])

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_typo_in_agent_list_fails_atomically_and_writes_nothing(self):
        code, _out, err = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "claude,curor"]
        )
        self.assertEqual(code, 1)
        self.assertIn("Unknown agent key: 'curor'", err)
        self.assertIn("aliases:", err)
        # Atomic validation: a typo next to a valid key must write nothing.
        self.assertFalse((self.test_dir / "CLAUDE.md").exists())
        self.assertFalse((self.test_dir / ".cursor" / "rules" / "project-rules.mdc").exists())

    def test_all_unknown_agent_keys_fail_and_write_nothing(self):
        code, _out, err = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "bogus"]
        )
        self.assertEqual(code, 1)
        self.assertIn("nothing was written", err)
        self.assertIn("aliases:", err)
        self.assertFalse((self.test_dir / "CLAUDE.md").exists())

    def test_empty_agent_list_fails(self):
        code, _out, err = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "  ,  "]
        )
        self.assertEqual(code, 1)
        self.assertIn("No agent targets specified", err)


class TestDocumentationContract(unittest.TestCase):
    """Guard the class of bug where docs drift away from the on-disk layout."""

    def test_skill_md_has_no_collection_layout_path(self):
        """SKILL.md must not hardcode an install prefix such as skills/<name>/scripts/."""
        text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("skills/project-architect/scripts/", text)

    def test_skill_md_documented_script_path_exists(self):
        """Every scripts/scaffold_rules.py reference must resolve from the skill root."""
        text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("scripts/scaffold_rules.py", text)
        self.assertTrue((SKILL_ROOT / "scripts" / "scaffold_rules.py").is_file())

    def test_skill_md_documents_the_exit_code_contract(self):
        text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("退出码契约", text)

    def test_shipped_templates_do_not_reference_the_skill_script(self):
        """Templates are copied into user projects, where this script does not exist."""
        for template in sorted((SKILL_ROOT / "assets" / "templates").glob("*.md")):
            with self.subTest(template=template.name):
                self.assertNotIn("scaffold_rules.py", template.read_text(encoding="utf-8"))


    def test_readme_trees_only_name_files_that_exist(self):
        """Every README named in directory-tree blocks must resolve to an existing file."""
        self.assertFalse((SKILL_ROOT / "README.zh-CN.md").exists())
        name_pattern = re.compile(r"\bREADME(?:\.zh-CN|\.en)?\.md\b")
        docs = [d for d in ("README.md", "README.en.md") if (SKILL_ROOT / d).is_file()]
        self.assertEqual(docs, ["README.md", "README.en.md"])
        for doc in docs:
            text = (SKILL_ROOT / doc).read_text(encoding="utf-8")
            # Inspect only the directory-tree block; prose links are not file claims.
            blocks = text.split("```text")
            tree = blocks[-1].split("```", 1)[0] if len(blocks) > 1 else ""
            for name in sorted(set(name_pattern.findall(tree))):
                with self.subTest(doc=doc, name=name):
                    self.assertTrue(
                        (SKILL_ROOT / name).is_file(),
                        f"{doc} tree lists {name}, which does not exist",
                    )


    def test_pyproject_declares_no_console_script(self):
        """Regression: a 'project-architect' entry point was declared but could never install."""
        text = (SKILL_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertNotIn("[project.scripts]", text)
        self.assertNotIn("scripts.scaffold_rules:main", text)

    def test_declared_version_matches_skill_metadata(self):
        """A release must bump pyproject.toml and SKILL.md metadata.version together."""
        pyproject = (SKILL_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")

        fm_match = re.match(r"^---\n(.*?)\n---\n", skill_md, re.DOTALL)
        self.assertIsNotNone(fm_match, "SKILL.md is missing YAML frontmatter")
        frontmatter = fm_match.group(1)

        for key in ("version", "author", "agent_created", "tags"):
            self.assertIsNone(
                re.search(rf"(?m)^{key}\s*:", frontmatter),
                f"{key} must be nested under metadata:, not at top level of frontmatter",
            )

        meta_match = re.search(r"(?m)^metadata:\s*\n((?:[ \t]+.*\n?)+)", frontmatter)
        self.assertIsNotNone(meta_match, "SKILL.md frontmatter must include a metadata: block")
        metadata_block = meta_match.group(1)
        for key in ("version", "author", "agent_created", "tags"):
            self.assertIsNotNone(
                re.search(rf"(?m)^[ \t]+{key}\s*:", metadata_block),
                f"{key} is missing from SKILL.md metadata block",
            )

        pyproject_version = re.search(r'(?m)^version\s*=\s*"([^"]+)"', pyproject)
        skill_version = re.search(r'(?m)^[ \t]+version\s*:\s*"([^"]+)"', metadata_block)
        self.assertIsNotNone(pyproject_version, "no version found in pyproject.toml")
        self.assertIsNotNone(skill_version, "no version found in SKILL.md metadata")

        self.assertEqual(pyproject_version.group(1), skill_version.group(1))

    def test_brownfield_guide_and_skill_contract_are_aligned(self):
        """Brownfield guide, escalation guard, and Walk Test must be aligned across docs."""
        guide = SKILL_ROOT / "references" / "brownfield-adoption-guide.md"
        self.assertTrue(guide.is_file(), "references/brownfield-adoption-guide.md is missing")

        guide_text = guide.read_text(encoding="utf-8")
        for token in ("live", "leftover", "ghost", "Walk Test"):
            self.assertIn(token, guide_text)

        skill_text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        for token in ("brownfield-adoption-guide.md", "存量接入", "防过度脚手架", "live", "leftover", "ghost", "Walk Test"):
            self.assertIn(token, skill_text)

        for doc_name in ("README.md", "README.en.md"):
            doc_text = (SKILL_ROOT / doc_name).read_text(encoding="utf-8")
            self.assertIn("brownfield-adoption-guide.md", doc_text)
            self.assertIn("inventory", doc_text)

    @staticmethod
    def _strip_fences(text: str) -> str:
        return scaffold_rules._strip_fenced_code_blocks(text)

    def test_readme_toc_anchors_resolve_to_headings(self):
        """Every anchor link in README TOC sections must resolve to an actual heading."""
        for doc_name, toc_heading in (("README.md", "## 目录"), ("README.en.md", "## Table of Contents")):
            text = (SKILL_ROOT / doc_name).read_text(encoding="utf-8")
            self.assertIn(toc_heading, text)
            after_toc = text.split(toc_heading, 1)[1]
            toc_body = after_toc.split("\n---", 1)[0]
            anchors = re.findall(r"\[[^\]]+\]\(#([^)]+)\)", toc_body)
            self.assertGreater(len(anchors), 5, f"{doc_name} TOC matched too few anchors")

            no_fences = self._strip_fences(text)
            headings = re.findall(r"(?m)^#{1,6}\s+(.+?)\s*$", no_fences)
            slugs = {
                re.sub(r"[^\w\s-]", "", h.strip().lower()).replace(" ", "-")
                for h in headings
            }
            for anchor in anchors:
                with self.subTest(doc=doc_name, anchor=anchor):
                    self.assertIn(anchor, slugs, f"{doc_name} TOC anchor '#{anchor}' has no matching heading")

    def test_readme_trees_match_assets_and_references(self):
        """README topology trees must list existing assets/templates and references files accurately."""
        expected_templates = {p.name for p in (SKILL_ROOT / "assets" / "templates").glob("*.md")}
        expected_refs = {p.name for p in (SKILL_ROOT / "references").glob("*.md")}
        for doc_name in ("README.md", "README.en.md"):
            text = (SKILL_ROOT / doc_name).read_text(encoding="utf-8")
            blocks = text.split("```text")
            tree = blocks[-1].split("```", 1)[0] if len(blocks) > 1 else ""
            for tmpl in sorted(expected_templates):
                with self.subTest(doc=doc_name, template=tmpl):
                    self.assertIn(tmpl, tree)
            for ref in sorted(expected_refs):
                with self.subTest(doc=doc_name, reference=ref):
                    self.assertIn(ref, tree)

            current_section = ""
            for line in tree.splitlines():
                if "references/" in line:
                    current_section = "references"
                    continue
                if "assets/templates/" in line:
                    current_section = "templates"
                    continue
                if line.strip().startswith("├── ") and "/" in line:
                    current_section = ""
                    continue
                if line.strip().startswith("└── ") and "/" in line:
                    current_section = ""
                    continue
                m = re.search(r"([A-Za-z0-9_.-]+\.md)\b", line)
                if m and current_section in ("references", "templates"):
                    fname = m.group(1)
                    if current_section == "references":
                        self.assertTrue((SKILL_ROOT / "references" / fname).is_file(), f"{doc_name} lists missing ref {fname}")
                    else:
                        self.assertTrue((SKILL_ROOT / "assets" / "templates" / fname).is_file(), f"{doc_name} lists missing template {fname}")

    def test_minimal_cli_example_passes_validate_and_audit_strict(self):
        """Shipped minimal-cli example must pass validate and strict audit out of the box."""
        example_dir = SKILL_ROOT / "examples" / "minimal-cli"
        code_val, _o1, err1 = QuietResult.run(
            scaffold_rules.main, ["validate", "--dir", str(example_dir)]
        )
        self.assertEqual(code_val, 0, err1)
        code_aud, _o2, err2 = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(example_dir), "--strict"]
        )
        self.assertEqual(code_aud, 0, err2)


class TestDetectCommand(unittest.TestCase):
    """detect gathers evidence about which tools a project uses; it must never write."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))
        env_patcher = mock.patch.dict(os.environ, {}, clear=True)
        proc_patcher = mock.patch.object(
            scaffold_rules, "_detect_ancestor_process_names", return_value=[]
        )
        env_patcher.start()
        proc_patcher.start()
        self.addCleanup(env_patcher.stop)
        self.addCleanup(proc_patcher.stop)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    @staticmethod
    def _snapshot(root: Path):
        return sorted(str(p.relative_to(root)) for p in root.rglob("*"))

    def test_empty_project_reports_nothing_and_succeeds(self):
        """A brand-new project has no traces, but exits 0 with notice to avoid breaking pipelines."""
        code, out, err = QuietResult.run(
            scaffold_rules.main, ["detect", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 0)
        self.assertNotIn("[FAIL]", err)
        self.assertIn("[NOTICE]", err)
        self.assertIn("ask the user which tools they use", err)
        for agent in scaffold_rules.AGENT_TARGET_MAP:
            self.assertIn(agent, out)

    def test_empty_project_fails_with_fail_if_empty_flag(self):
        code, _out, err = QuietResult.run(
            scaffold_rules.main, ["detect", "--dir", str(self.test_dir), "--fail-if-empty"]
        )
        self.assertEqual(code, 1)
        self.assertIn("[NOTICE]", err)


    def test_missing_directory_is_an_io_error(self):
        code, _out, err = QuietResult.run(
            scaffold_rules.main, ["detect", "--dir", str(self.test_dir / "nope")]
        )
        self.assertEqual(code, 2)
        self.assertIn("does not exist", err)

    def test_detects_only_tools_with_evidence(self):
        self.test_dir.joinpath(".cursor", "rules").mkdir(parents=True)
        self.test_dir.joinpath("CLAUDE.md").write_text("# x\n", encoding="utf-8")

        code, out, err = QuietResult.run(
            scaffold_rules.main, ["detect", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 0)
        detected = scaffold_rules.detect_agent_signatures(self.test_dir)
        self.assertEqual(sorted(detected), ["claude", "cursor"])
        # Tools with no on-disk trace must not be reported as present.
        self.assertNotIn("windsurf", detected)
        self.assertIn("windsurf", out)  # still listed, as "no trace"
        self.assertIn("[no trace]", out)

    def test_detect_writes_nothing(self):
        self.test_dir.joinpath(".cursor", "rules").mkdir(parents=True)
        before = self._snapshot(self.test_dir)
        scaffold_rules.main(["detect", "--dir", str(self.test_dir)])
        self.assertEqual(before, self._snapshot(self.test_dir))

    def test_deep_directory_hit_is_reported(self):
        """A nested project keeps its signatures relative to the scanned root."""
        nested = self.test_dir / "service"
        nested.joinpath(".windsurf").mkdir(parents=True)
        detected = scaffold_rules.detect_agent_signatures(nested)
        self.assertEqual(sorted(detected), ["windsurf"])


class TestActiveAgentDetection(unittest.TestCase):
    """Active agent detection from environment variables and process markers."""

    def test_active_agent_indicators_table_matches_targets(self):
        """All keys in indicator and process-pattern tables must be known agents."""
        for agent in scaffold_rules.ACTIVE_AGENT_INDICATORS:
            self.assertIn(agent, scaffold_rules.AGENT_TARGET_MAP)
        for agent in scaffold_rules.ACTIVE_AGENT_PROCESS_PATTERNS:
            self.assertIn(agent, scaffold_rules.AGENT_TARGET_MAP)

    def test_detect_claude_environment(self):
        env = {"CLAUDE_CODE": "1"}
        agent, reason = scaffold_rules.detect_active_agent(env)
        self.assertEqual(agent, "claude")
        self.assertIn("CLAUDE_CODE", reason)

    def test_detect_cursor_environment(self):
        env = {"CURSOR_AGENT": "1"}
        agent, reason = scaffold_rules.detect_active_agent(env)
        self.assertEqual(agent, "cursor")
        self.assertIn("CURSOR_AGENT", reason)

    def test_detect_cursor_terminal_emulator(self):
        env = {"TERMINAL_EMULATOR": "Cursor"}
        agent, reason = scaffold_rules.detect_active_agent(env)
        self.assertEqual(agent, "cursor")
        self.assertIn("Cursor", reason)

    def test_detect_gemini_and_antigravity_environment(self):
        env_gemini = {"GEMINI_CLI": "1"}
        agent, _ = scaffold_rules.detect_active_agent(env_gemini)
        self.assertEqual(agent, "gemini")

        env_antigravity = {"ANTIGRAVITY_AGENT": "1"}
        agent2, _ = scaffold_rules.detect_active_agent(env_antigravity)
        self.assertEqual(agent2, "agents")

    def test_detect_windsurf_environment(self):
        env = {"WINDSURF_VERSION": "1.0.0"}
        agent, _ = scaffold_rules.detect_active_agent(env)
        self.assertEqual(agent, "windsurf")

    def test_detect_trae_environment(self):
        env = {"TRAE_VERSION": "1.0.0"}
        agent, _ = scaffold_rules.detect_active_agent(env)
        self.assertEqual(agent, "trae")

    def test_detect_cline_environment(self):
        env = {"CLINE_AGENT": "1"}
        agent, _ = scaffold_rules.detect_active_agent(env)
        self.assertEqual(agent, "cline")

    def test_detect_continue_environment(self):
        env = {"CONTINUE_AGENT": "1"}
        agent, _ = scaffold_rules.detect_active_agent(env)
        self.assertEqual(agent, "continue")

    def test_detect_copilot_environment(self):
        env = {"GITHUB_COPILOT": "1"}
        agent, _ = scaffold_rules.detect_active_agent(env)
        self.assertEqual(agent, "copilot")

    def test_detect_explicit_override_precedence(self):
        env = {
            "CLAUDE_CODE": "1",
            "ACTIVE_AGENT": "trae",
        }
        agent, reason = scaffold_rules.detect_active_agent(env)
        self.assertEqual(agent, "trae")
        self.assertIn("override", reason)

    def test_detect_explicit_override_short_circuits_other_markers(self):
        env = {
            "ACTIVE_AGENT": "trae",
            "CLAUDE_CODE": "1",
            "CURSOR_AGENT": "1",
        }
        agents = scaffold_rules.detect_active_agents(env)
        self.assertEqual(len(agents), 1)
        self.assertEqual(agents[0][0], "trae")

        with tempfile.TemporaryDirectory() as tmp:
            (selected, unknown), _out, _err = QuietResult.run(
                scaffold_rules.resolve_target_agents, "current", Path(tmp), env=env
            )
            self.assertEqual(unknown, [])
            self.assertEqual(selected, ["agents", "trae"])

    def test_detect_explicit_override_none_disables_detection(self):
        env = {
            "ACTIVE_AGENT": "none",
            "CLAUDE_CODE": "1",
        }
        self.assertEqual(scaffold_rules.detect_active_agents(env), [])

    def test_static_config_and_generic_cursor_env_vars_do_not_false_positive(self):
        env = {
            "CURSOR_THEME": "Adwaita",
            "CURSOR_SHAPE": "",
            "CURSOR_SIZE": "24",
            "CLAUDE_CODE": "",
            "CLAUDE_CODE_ENTRYPOINT": "0",
            "CURSOR_AGENT": "false",
            "CODEIUM_API_KEY": "secret",
            "CLINE_API_KEY": "secret",
            "CLINE_DIR": "/tmp/cline",
            "CONTINUE_GLOBAL_DIR": "/tmp/continue",
            "GITHUB_COPILOT_API_KEY": "secret",
        }
        self.assertEqual(scaffold_rules.detect_active_agents(env), [])

    def test_no_active_agent_when_environment_is_empty(self):
        agent, reason = scaffold_rules.detect_active_agent({})
        self.assertIsNone(agent)
        self.assertIn("no active agent", reason)

    def test_explicit_env_does_not_leak_host_ancestor_processes(self):
        with mock.patch.object(
            scaffold_rules, "_detect_ancestor_process_names", return_value=["claude"]
        ):
            self.assertEqual(scaffold_rules.detect_active_agents({}), [])

    def test_ancestor_process_matching_avoids_substring_false_positives(self):
        self.assertEqual(
            scaffold_rules.detect_active_agents(
                {},
                proc_names=["python3", "bash", "decline", "extrae", "continue-runner", "subagents"],
            ),
            [],
        )
        self.assertEqual(
            [a for a, _ in scaffold_rules.detect_active_agents({}, proc_names=["bash", "claude-code"])],
            ["claude"],
        )
        self.assertEqual(
            [a for a, _ in scaffold_rules.detect_active_agents({}, proc_names=["bash", "antigravity"])],
            ["agents"],
        )
        self.assertEqual(
            [a for a, _ in scaffold_rules.detect_active_agents({}, proc_names=["bash", "Cursor Helper"])],
            ["cursor"],
        )

    def test_resolve_target_agents_auto_expansion(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            tmp_path.joinpath(".cursor", "rules").mkdir(parents=True)
            env = {"CLAUDE_CODE": "1"}
            (selected, unknown), _out, _err = QuietResult.run(
                scaffold_rules.resolve_target_agents, "auto", tmp_path, env=env
            )
            self.assertEqual(unknown, [])
            self.assertIn("agents", selected)
            self.assertIn("claude", selected)
            self.assertIn("cursor", selected)

    def test_resolve_target_agents_current_expansion(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            env = {"WINDSURF_AGENT": "1"}
            (selected, unknown), _out, _err = QuietResult.run(
                scaffold_rules.resolve_target_agents, "current", tmp_path, env=env
            )
            self.assertEqual(unknown, [])
            self.assertEqual(selected, ["agents", "windsurf"])

    def test_resolve_target_agents_current_skips_disk_scan_and_handles_unknowns(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            tmp_path.joinpath(".cursor", "rules").mkdir(parents=True)
            env = {"CLAUDE_CODE": "1"}
            with mock.patch.object(
                scaffold_rules, "detect_agent_signatures", wraps=scaffold_rules.detect_agent_signatures
            ) as spy_detect:
                (selected, unknown), out, _err = QuietResult.run(
                    scaffold_rules.resolve_target_agents, "current,bogus", tmp_path, env=env
                )
            spy_detect.assert_not_called()
            self.assertEqual(selected, ["agents", "claude", "bogus"])
            self.assertEqual(unknown, ["bogus"])
            self.assertIn("Expanded '--agents current' to: agents, claude", out)
            self.assertNotIn("bogus", out)

    def test_detect_active_only_flag_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(
                scaffold_rules, "_detect_ancestor_process_names", return_value=[]
            ):
                code, out, _err = QuietResult.run(
                    scaffold_rules.main, ["detect", "--dir", str(tmp_path), "--active-only"]
                )
                self.assertEqual(code, 0)
                self.assertEqual(out.strip(), "none")

                code2, out2, _err2 = QuietResult.run(
                    scaffold_rules.main,
                    ["detect", "--dir", str(tmp_path), "--active-only", "--fail-if-empty"],
                )
                self.assertEqual(code2, 1)
                self.assertEqual(out2.strip(), "none")

            with mock.patch.dict(os.environ, {"CLAUDE_CODE": "1"}, clear=True), mock.patch.object(
                scaffold_rules, "_detect_ancestor_process_names", return_value=[]
            ):
                code3, out3, _err3 = QuietResult.run(
                    scaffold_rules.main,
                    ["detect", "--dir", str(tmp_path), "--active-only", "--fail-if-empty"],
                )
                self.assertEqual(code3, 0)
                self.assertEqual(out3.strip(), "claude")

    def test_detect_active_agents_dedupes_agents_and_handles_multiple(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with mock.patch.dict(os.environ, {"ACTIVE_AGENT": "agents"}, clear=True), mock.patch.object(
                scaffold_rules, "_detect_ancestor_process_names", return_value=[]
            ):
                code, out, err = QuietResult.run(
                    scaffold_rules.main, ["detect", "--dir", str(tmp_path)]
                )
                self.assertEqual(code, 0)
                self.assertIn('--agents "agents"', out)
                self.assertNotIn("agents,agents", out)
                self.assertNotIn("Nothing here to base a decision on", err)

            with mock.patch.dict(
                os.environ, {"CLAUDE_CODE": "1", "CURSOR_AGENT": "1"}, clear=True
            ), mock.patch.object(
                scaffold_rules, "_detect_ancestor_process_names", return_value=[]
            ):
                code2, out2, _err2 = QuietResult.run(
                    scaffold_rules.main, ["detect", "--dir", str(tmp_path)]
                )
                self.assertEqual(code2, 0)
                self.assertIn("Active runtime agent : claude", out2)
                self.assertIn("Additional runtime   : cursor", out2)
                self.assertIn('--agents "agents,claude,cursor"', out2)

    def test_cli_inject_and_eject_with_current_and_auto(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            scaffold_rules.main(
                ["init", "--dir", str(tmp_path), "--name", "demo", "--purpose", "p"]
            )
            tmp_path.joinpath(".cursor", "rules").mkdir(parents=True)

            with mock.patch.dict(os.environ, {"CLAUDE_CODE": "1"}, clear=True), mock.patch.object(
                scaffold_rules, "_detect_ancestor_process_names", return_value=[]
            ):
                code_dry, out_dry, _err = QuietResult.run(
                    scaffold_rules.main,
                    ["inject", "--dir", str(tmp_path), "--agents", "current", "--dry-run"],
                )
                self.assertEqual(code_dry, 0)
                self.assertIn("[DRY-RUN]", out_dry)
                self.assertFalse((tmp_path / "CLAUDE.md").exists())

                code_cur, _out, _err = QuietResult.run(
                    scaffold_rules.main,
                    ["inject", "--dir", str(tmp_path), "--agents", "current"],
                )
                self.assertEqual(code_cur, 0)
                self.assertTrue((tmp_path / "AGENTS.md").is_file())
                self.assertTrue((tmp_path / "CLAUDE.md").is_file())
                self.assertFalse((tmp_path / ".cursor" / "rules" / "project-rules.mdc").exists())

                code_auto, _out, _err = QuietResult.run(
                    scaffold_rules.main,
                    ["inject", "--dir", str(tmp_path), "--agents", "auto"],
                )
                self.assertEqual(code_auto, 0)
                self.assertTrue((tmp_path / ".cursor" / "rules" / "project-rules.mdc").is_file())

            with mock.patch.dict(os.environ, {"CURSOR_AGENT": "1"}, clear=True), mock.patch.object(
                scaffold_rules, "_detect_ancestor_process_names", return_value=[]
            ):
                code_ej_cur, _out, _err = QuietResult.run(
                    scaffold_rules.main,
                    ["eject", "--dir", str(tmp_path), "--agents", "current"],
                )
                self.assertEqual(code_ej_cur, 0)
                self.assertFalse((tmp_path / ".cursor" / "rules" / "project-rules.mdc").exists())
                self.assertIn(
                    scaffold_rules.DEFAULT_START_MARKER,
                    (tmp_path / "AGENTS.md").read_text(encoding="utf-8"),
                )
                self.assertTrue((tmp_path / "CLAUDE.md").is_file())

            with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(
                scaffold_rules, "_detect_ancestor_process_names", return_value=[]
            ):
                code_ej_empty, _out, err_empty = QuietResult.run(
                    scaffold_rules.main,
                    ["eject", "--dir", str(tmp_path), "--agents", "current"],
                )
                self.assertEqual(code_ej_empty, 0)
                self.assertIn("No active runtime agent detected", err_empty)
                self.assertIn(
                    scaffold_rules.DEFAULT_START_MARKER,
                    (tmp_path / "AGENTS.md").read_text(encoding="utf-8"),
                )

            with mock.patch.dict(os.environ, {"CLAUDE_CODE": "1"}, clear=True), mock.patch.object(
                scaffold_rules, "_detect_ancestor_process_names", return_value=[]
            ):
                code_ej_auto, _out, _err = QuietResult.run(
                    scaffold_rules.main,
                    ["eject", "--dir", str(tmp_path), "--agents", "auto"],
                )
                self.assertEqual(code_ej_auto, 0)
                self.assertFalse((tmp_path / "CLAUDE.md").exists())
                self.assertNotIn(
                    scaffold_rules.DEFAULT_START_MARKER,
                    (tmp_path / "AGENTS.md").read_text(encoding="utf-8"),
                )


class TestAgentTargetSelection(unittest.TestCase):
    """The injected target set must be an explicit, confirmed subset."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))
        scaffold_rules.main(["init", "--dir", str(self.test_dir), "--name", "demo", "--purpose", "p"])

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_inject_without_agents_is_a_usage_error(self):
        """Regression: --agents used to default to 'agents,claude,cursor'."""
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                scaffold_rules.main(["inject", "--dir", str(self.test_dir)])
        self.assertEqual(ctx.exception.code, 2)

    def test_unconfirmed_tools_are_never_written(self):
        """Regression: all supported tools used to be injected in one go."""
        code = scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", "agents,claude"])
        self.assertEqual(code, 0)

        self.assertTrue((self.test_dir / "AGENTS.md").exists())
        self.assertTrue((self.test_dir / "CLAUDE.md").exists())
        for agent, rel in scaffold_rules.AGENT_TARGET_MAP.items():
            if agent in ("agents", "claude"):
                continue
            top_rel = rel.split("/")[0]
            with self.subTest(agent=agent, path=top_rel):
                self.assertFalse(
                    (self.test_dir / rel).exists(),
                    f"{rel} was created for a tool the caller did not ask for",
                )
                self.assertFalse(
                    (self.test_dir / top_rel).exists(),
                    f"{top_rel} was created for a tool the caller did not ask for",
                )

    def test_injecting_every_supported_tool_is_not_the_default_path(self):
        """The full set stays reachable, but only when spelled out explicitly."""
        everything = ",".join(scaffold_rules.AGENT_TARGET_MAP)
        code = scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", everything])
        self.assertEqual(code, 0)
        for agent, rel in scaffold_rules.AGENT_TARGET_MAP.items():
            with self.subTest(agent=agent):
                self.assertTrue((self.test_dir / rel).exists())


    def test_skill_md_gates_injection_on_tool_confirmation(self):
        """The contract must require detect-then-confirm instead of blanket injection."""
        text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("detect", text)
        self.assertIn("禁止全量注入", text)
        self.assertIn("没有默认值", text)

    def test_documented_agent_sets_stay_narrow(self):
        """No doc should demonstrate a blanket injection of every supported target."""
        pattern = re.compile(
            r'--agents(?:\s+|=)(?:"([^"]+)"|\'([^\']+)\'|([a-zA-Z0-9_,-]+))'
        )
        docs = [
            "SKILL.md",
            "README.md",
            "README.en.md",
            "references/agent-rules-mapping.md",
            "references/brownfield-adoption-guide.md",
        ]
        matched = 0
        for doc in docs:
            path = SKILL_ROOT / doc
            self.assertTrue(path.is_file(), f"Missing documented file: {doc}")
            text = path.read_text(encoding="utf-8")
            for groups in pattern.findall(text):
                value = next(g for g in groups if g)
                keys = [k.strip() for k in value.split(",") if k.strip()]
                matched += 1
                with self.subTest(doc=doc, value=value):
                    self.assertLessEqual(
                        len(keys),
                        3,
                        f"{doc} demonstrates injecting {len(keys)} targets; "
                        "documented examples must stay a confirmed subset",
                    )
        self.assertGreater(matched, 0, "Expected at least one --agents example in docs")


class TestAdversarialHardening(unittest.TestCase):
    """Defects surfaced by the adversarial audit; each test is a live scoreboard."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))

    def tearDown(self):
        for root, _dirs, files in os.walk(self.test_dir):
            for name in files:
                try:
                    os.chmod(os.path.join(root, name), 0o644)
                except OSError:
                    pass
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _write_constitution(self, body: str) -> Path:
        mem = self.test_dir / ".specify" / "memory"
        mem.mkdir(parents=True, exist_ok=True)
        const = mem / "constitution.md"
        const.write_text(body, encoding="utf-8")
        return const

    # -- determinism -------------------------------------------------------
    def test_placeholder_message_is_deterministic(self):
        """Regression: the dedupe iterated a set, so order followed PYTHONHASHSEED."""
        const = self.test_dir / ".specify" / "memory" / "constitution.md"
        self.test_dir.joinpath(".specify", "memory").mkdir(parents=True)
        const.write_text(
            "# C\n\n## Overview\n\n1.0.0\n\n## Core Principles\n\n### P\n"
            "- A MUST [AAA_TOKEN]\n- B MUST [BBB_TOKEN]\n- C MUST [CCC_TOKEN]\n"
            "- D MUST [DDD_TOKEN]\n- E MUST [AAA_TOKEN]\n",
            encoding="utf-8",
        )
        runs = set()
        for _ in range(5):
            code, out, _err = QuietResult.run(
                scaffold_rules.main, ["validate", "--dir", str(self.test_dir)]
            )
            line = [l for l in out.splitlines() if "Unresolved" in l]
            self.assertTrue(line, "expected a placeholder error line")
            if code != 1:
                # A wrong validate outcome would make the ordering check moot.
                self.fail(f"validate unexpectedly returned {code}")
            runs.add(line[0])
        self.assertEqual(len(runs), 1, f"message is not deterministic: {runs}")

        # strip() drops validate's own "  - " bullet prefix from the report.
        message = runs.pop().strip().lstrip("-").strip()
        expected = "Unresolved placeholders found: [AAA_TOKEN], [BBB_TOKEN], [CCC_TOKEN], [DDD_TOKEN]"
        self.assertEqual(message, expected)

    # -- validate false positives -----------------------------------------
    def test_common_bracket_words_are_not_placeholders(self):
        """Regression: [TODO]/[NOTE] in prose failed validation as unfilled slots."""
        const = self.test_dir / ".specify" / "memory" / "constitution.md"
        self.test_dir.joinpath(".specify", "memory").mkdir(parents=True)
        const.write_text(
            "# C\n\n## Overview\n1.0.0\n\n## Core Principles\n\n### P\n"
            "- 状态参见 [TODO] 与 [NOTE] 表，标记见 [IMPORTANT]。\n"
            "- 所有变更 MUST 伴随自动化验证。\n"
            "- Rationale: 这些是普通排版标记。\n",
            encoding="utf-8",
        )
        code, out, err = QuietResult.run(
            scaffold_rules.main, ["validate", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 0, out + err)

    def test_real_unfilled_placeholders_are_still_caught(self):
        """The relaxation must not let genuinely unfilled template slots through."""
        self._write_constitution(
            "# C\n\n## Overview\n1.0.0\n\n## Core Principles\n\n### P\n"
            "- 参见 [PROJECT_NAME] 与 [FEATURE_BRANCH]。\n"
        )
        code, _out, _err = QuietResult.run(
            scaffold_rules.main, ["validate", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 1)

    # -- path containment --------------------------------------------------
    def test_constitution_path_cannot_escape_project_root(self):
        """Regression: --constitution-path accepted '..' and absolute paths."""
        outside = self.test_dir.parent / f"secret_{self.test_dir.name}.md"
        outside.write_text(
            "# Secret\n\n## Core Principles\n\n### 外部\n- EXFIL MUST NOT appear.\n",
            encoding="utf-8",
        )
        try:
            for label, path in [
                ("relative", "../" + outside.name),
                ("absolute", str(outside)),
            ]:
                with self.subTest(kind=label):
                    code, _out, err = QuietResult.run(
                        scaffold_rules.main,
                        ["inject", "--dir", str(self.test_dir), "--agents", "claude",
                         "--constitution-path", path],
                    )
                    self.assertEqual(code, 2)
                    self.assertIn("must stay inside the project root", err)
                    claude = self.test_dir / "CLAUDE.md"
                    self.assertFalse(claude.exists(), "wrote a file from an escaped path")
        finally:
            outside.unlink(missing_ok=True)

    # -- principle extraction ----------------------------------------------
    def test_level_two_section_principles_are_extracted(self):
        """Regression: '## I. Layering' style constitutions yielded zero principles."""
        body = (
            "# C\n\n## I. 分层隔离\n- 高层 MUST NOT 反向依赖底层实现。\n"
            "- 接口 MUST 显式声明。\n\n## II. 测试底线\n- 核心逻辑 MUST 有自动化测试。\n"
        )
        self._write_constitution(body)
        extracted = scaffold_rules.extract_principles(body)
        self.assertEqual(len(extracted), 2)

        code, _out, _err = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "claude", "--strict"]
        )
        self.assertEqual(code, 0)
        claude = (self.test_dir / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("#### I. 分层隔离", claude)
        self.assertIn("高层 MUST NOT 反向依赖底层实现。", claude)
        self.assertNotIn("Refer to rules document", claude)

    def test_bullets_directly_under_core_principles_are_extracted(self):
        """Regression: bullets with no '###' sub-heading between them were dropped."""
        body = (
            "# C\n\n## Core Principles\n- 规则甲 MUST 成立。\n- 规则乙 MUST 成立。\n"
        )
        self._write_constitution(body)
        extracted = scaffold_rules.extract_principles(body)
        self.assertEqual(len(extracted), 1)
        self.assertEqual(extracted[0][0], "Core Principles")
        self.assertEqual(len(extracted[0][1]), 2)

    def test_loose_parse_does_not_over_grab_metadata(self):
        """The fallback must not promote an Overview section into a principle."""
        body = "# Empty Constitution\n\n## Overview\n\nNo principles here.\n"
        self.assertEqual(scaffold_rules.extract_principles(body), [])

    # -- injection behaviour -------------------------------------------------
    def test_repeated_agent_keys_inject_once(self):
        scaffold_rules.main(["init", "--dir", str(self.test_dir), "--name", "demo", "--purpose", "p"])
        code, out, _err = QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "claude,claude,CLAUDE"],
        )
        self.assertEqual(code, 0)
        written = out.count("[CREATED]") + out.count("[UPDATED]")
        self.assertEqual(written, 1)
        claude = (self.test_dir / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertEqual(claude.count(scaffold_rules.DEFAULT_START_MARKER), 1)

    def test_long_rule_truncation_is_announced(self):
        """Regression: rules over 200 chars were cut down silently."""
        self._write_constitution(
            "# C\n\n## Core Principles\n\n### 长规则\n- " + "X" * 260 + "\n"
        )
        _code, _out, err = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertIn("exceeds 200 characters", err)

    def test_unwritable_target_reports_exit_code_2(self):
        """Regression: a read-only context file raised a bare PermissionError."""
        scaffold_rules.main(["init", "--dir", str(self.test_dir), "--name", "demo", "--purpose", "p"])
        target = self.test_dir / "CLAUDE.md"
        target.write_text("# existing\n", encoding="utf-8")
        try:
            os.chmod(target, 0o444)
        except OSError as exc:  # pragma: no cover - platform dependent
            self.skipTest(f"cannot make file read-only here: {exc}")

        code, _out, err, exc = None, "", "", None
        try:
            code, _out, err = QuietResult.run(
                scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "claude"]
            )
        except OSError as raised:  # pragma: no cover - the regression itself
            exc = raised

        self.assertIsNone(exc, "uncaughed OSError escaped the exit-code contract")
        self.assertEqual(code, 2)
        self.assertIn("Cannot write", err)

    # -- structural invariants ----------------------------------------------
    def test_signature_table_covers_every_agent_target(self):
        """A new target forgotten in AGENT_SIGNATURES would never be detected."""
        self.assertEqual(
            set(scaffold_rules.AGENT_SIGNATURES),
            set(scaffold_rules.AGENT_TARGET_MAP),
        )

    def test_init_reports_a_newly_created_directory(self):
        target = self.test_dir / "fresh" / "nested"
        code, out, _err = QuietResult.run(
            scaffold_rules.main, ["init", "--dir", str(target), "--name", "demo"]
        )
        self.assertEqual(code, 0)
        self.assertIn("Target directory did not exist", out)


class TestUsabilityAndPreview(unittest.TestCase):
    """Usability findings: preview, honest verbs, language, actionable errors."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))
        scaffold_rules.main(["init", "--dir", str(self.test_dir), "--name", "demo", "--purpose", "p"])

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    # -- dry run -----------------------------------------------------------
    def test_dry_run_writes_nothing(self):
        """Regression: inject rewrote files with no way to preview the change."""
        code, out, _err = QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "claude,cursor", "--dry-run"],
        )
        self.assertEqual(code, 0)
        self.assertIn("[DRY-RUN]", out)
        self.assertFalse((self.test_dir / "CLAUDE.md").exists())
        self.assertFalse((self.test_dir / ".cursor").exists())

    def test_dry_run_reports_size_delta(self):
        (self.test_dir / "CLAUDE.md").write_text("# custom header\n", encoding="utf-8")
        code, out, _err = QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "claude", "--dry-run"],
        )
        self.assertEqual(code, 0)
        line = [l for l in out.splitlines() if "CLAUDE.md" in l and "bytes" in l]
        self.assertTrue(line, f"no size delta reported: {out}")
        self.assertIn("->", line[0])
        # Existing file is untouched, so the delta must be positive.
        self.assertIn("+", line[0])

    def test_dry_run_mentions_how_to_roll_back(self):
        _code, out, _err = QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "claude", "--dry-run"],
        )
        self.assertIn("Nothing was written", out)
        self.assertIn("roll back", out)

    def test_preview_and_write_share_one_code_path(self):
        """A preview that disagrees with the real run is worse than no preview."""
        previewed = self.test_dir / "previewed"
        direct = self.test_dir / "direct"
        for d in (previewed, direct):
            scaffold_rules.main(["init", "--dir", str(d), "--name", "demo", "--purpose", "p"])

        QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(previewed), "--agents", "agents,claude,cursor", "--dry-run"],
        )
        scaffold_rules.main(["inject", "--dir", str(previewed), "--agents", "agents,claude,cursor"])
        scaffold_rules.main(["inject", "--dir", str(direct), "--agents", "agents,claude,cursor"])

        for rel in ["AGENTS.md", "CLAUDE.md", ".cursor/rules/project-rules.mdc"]:
            with self.subTest(file=rel):
                self.assertEqual(
                    (previewed / rel).read_bytes(),
                    (direct / rel).read_bytes(),
                )

    # -- honest verbs --------------------------------------------------------
    def test_created_and_updated_are_distinguished(self):
        """Regression: a re-run that updated an existing file still said INJECTED."""
        _code, first, _err = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        _code, second, _err = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertIn("[CREATED]", first)
        self.assertIn("[UPDATED]", second)
        self.assertNotIn("[CREATED]", second)

    # -- language ------------------------------------------------------------
    def test_summary_language_follows_the_constitution(self):
        const = self.test_dir / ".specify" / "memory" / "constitution.md"
        const.write_text(
            "# Constitution\n\n## Core Principles\n\n### Layering\n"
            "- Core logic MUST stay isolated from transports.\n",
            encoding="utf-8",
        )
        scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", "claude"])
        claude = (self.test_dir / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("## Project Governance & Principles (Automated)", claude)
        self.assertNotIn("项目治理与核心原则", claude)

    def test_chinese_constitution_gets_chinese_labels(self):
        const = self.test_dir / ".specify" / "memory" / "constitution.md"
        const.write_text(
            "# 宪法\n\n## 核心原则\n\n### 分层隔离\n- 核心逻辑 MUST 与传输层解耦。\n",
            encoding="utf-8",
        )
        scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", "claude"])
        claude = (self.test_dir / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("## 项目治理与核心原则（自动生成）", claude)
        self.assertIn("### 工程卡点：", claude)
        self.assertNotIn("Engineering Checkpoints", claude)

    # -- error messages ------------------------------------------------------
    def test_directory_target_is_not_reported_as_permission_denied(self):
        """Windows reports opening a directory as [Errno 13], which misleads."""
        (self.test_dir / "CLAUDE.md").mkdir()
        code, _out, err = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(code, 2)
        self.assertIn("it is a directory", err)
        self.assertNotIn("Permission denied", err)

    # -- detect hands over the next step -------------------------------------
    def test_detect_shows_a_copyable_next_command(self):
        (self.test_dir / ".cursor").mkdir()
        code, out, _err = QuietResult.run(
            scaffold_rules.main, ["detect", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 0)
        self.assertIn("scaffold_rules.py inject", out)
        self.assertIn("--strict", out)
        self.assertIn("--dry-run", out)

    # -- performance guard ----------------------------------------------------
    def test_target_dir_is_resolved_once_not_per_target(self):
        """On a network share every resolve() is several round-trips."""
        calls = {"n": 0}
        original = Path.resolve

        def counted(self, *a, **kw):
            calls["n"] += 1
            return original(self, *a, **kw)

        Path.resolve = counted
        try:
            scaffold_rules.main(
                ["inject", "--dir", str(self.test_dir), "--agents", ",".join(scaffold_rules.AGENT_TARGET_MAP)]
            )
        finally:
            Path.resolve = original
        # One resolve for the target root plus one containment check.
        self.assertLessEqual(calls["n"], 3, f"resolve() called {calls['n']} times")


class TestChineseNormativeValidation(unittest.TestCase):
    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))
        self.mem_dir = self.test_dir / ".specify" / "memory"
        self.mem_dir.mkdir(parents=True)
        self.const_file = self.mem_dir / "constitution.md"

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_validate_passes_with_chinese_normative_keywords(self):
        """A constitution written purely in Chinese with '必须' / '严禁' passes validate."""
        content = (
            "# 项目宪法\n\n"
            "## 核心原则\n\n"
            "### 1. 架构分层\n"
            "- 核心业务逻辑必须保持接口隔离，严禁循环依赖。\n"
            "*架构理由:* 保持单向依赖与可维护性。\n\n"
            "### 版本控制\n"
            "SemVer: 1.0.0\n"
        )
        self.const_file.write_text(content, encoding="utf-8")
        code, out, err = QuietResult.run(
            scaffold_rules.main, ["validate", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 0, f"Validation failed on Chinese constitution: {err}")
        self.assertIn("[PASS]", out)


class TestEjectCommand(unittest.TestCase):
    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))
        scaffold_rules.main(["init", "--dir", str(self.test_dir), "--name", "eject-demo", "--purpose", "testing eject"])
        scaffold_rules.main(["inject", "--dir", str(self.test_dir), "--agents", "claude,cursor,cline"])

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_eject_removes_rules_and_deletes_empty_files(self):
        """Eject on files that only have generated rules deletes them."""
        cursor_file = self.test_dir / ".cursor" / "rules" / "project-rules.mdc"
        cline_file = self.test_dir / ".clinerules"
        self.assertTrue(cursor_file.is_file())
        self.assertTrue(cline_file.is_file())

        code, out, _err = QuietResult.run(
            scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "cursor,cline"]
        )
        self.assertEqual(code, 0)
        self.assertFalse(cursor_file.exists(), "Empty .cursor file should be deleted")
        self.assertFalse(cline_file.exists(), "Empty .clinerules should be deleted")
        self.assertIn("[DELETED]", out)

    def test_eject_preserves_user_custom_instructions(self):
        """Eject strips only the marker block and keeps user custom instructions intact."""
        claude_file = self.test_dir / "CLAUDE.md"
        existing = claude_file.read_text(encoding="utf-8")
        user_header = "# My Custom Instructions\n- test: pytest -v\n\n"
        claude_file.write_text(user_header + existing, encoding="utf-8")

        code, out, _err = QuietResult.run(
            scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(code, 0)
        self.assertTrue(claude_file.is_file())
        cleaned = claude_file.read_text(encoding="utf-8")
        self.assertIn("# My Custom Instructions", cleaned)
        self.assertIn("- test: pytest -v", cleaned)
        self.assertNotIn("<!-- RULES START -->", cleaned)
        self.assertNotIn("<!-- RULES END -->", cleaned)
        self.assertIn("[UPDATED]", out)

    def test_eject_dry_run_writes_nothing(self):
        """Eject --dry-run previews removals without modifying disk."""
        claude_file = self.test_dir / "CLAUDE.md"
        before = claude_file.read_text(encoding="utf-8")
        code, out, _err = QuietResult.run(
            scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "claude", "--dry-run"]
        )
        self.assertEqual(code, 0)
        self.assertIn("[DRY-RUN]", out)
        after = claude_file.read_text(encoding="utf-8")
        self.assertEqual(before, after)

    def test_eject_skips_missing_or_unmarked_files(self):
        unmarked = self.test_dir / "GEMINI.md"
        unmarked.write_text("# Unmarked file\n", encoding="utf-8")
        code, out, _err = QuietResult.run(
            scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "gemini,windsurf"]
        )
        self.assertEqual(code, 0)
        self.assertIn("[SKIP] target file does not exist", out)
        self.assertIn("[SKIP] no rules markers found", out)


class TestMaxRuleLenControl(unittest.TestCase):
    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))
        scaffold_rules.main(["init", "--dir", str(self.test_dir), "--name", "len-demo", "--purpose", "testing len"])

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_max_rule_len_zero_disables_truncation(self):
        """Passing --max-rule-len 0 preserves rules exceeding 200 chars in full."""
        long_rule = "A" * 300
        const = self.test_dir / ".specify" / "memory" / "constitution.md"
        const.write_text(
            f"# Test\n\n## Core Principles\n\n### 1. Long Rule\n- {long_rule}\n\n*Rationale:* needed.\n\nSemVer: 1.0.0\n",
            encoding="utf-8",
        )
        code, _out, err = QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "claude", "--max-rule-len", "0"],
        )
        self.assertEqual(code, 0)
        self.assertNotIn("exceeds", err)
        claude_text = (self.test_dir / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn(long_rule, claude_text)


class TestL0RouterAgentsTemplate(unittest.TestCase):
    """Baseline AGENTS.md generated by init acts as a concise L0 router."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_init_generates_l0_router_agents_md_with_valid_links(self):
        code, _out, _err = QuietResult.run(
            scaffold_rules.main,
            [
                "init",
                "--dir",
                str(self.test_dir),
                "--name",
                "router-app",
                "--purpose",
                "轻量本地路由测试项目",
            ],
        )
        self.assertEqual(code, 0)
        agents_file = self.test_dir / "AGENTS.md"
        text = agents_file.read_text(encoding="utf-8")

        self.assertIn("# router-app - Agent Governance", text)
        self.assertIn("轻量本地路由测试项目", text)
        self.assertIn("## Where Things Live", text)
        self.assertIn("## Route by Task", text)
        self.assertIn("## The One Rule", text)
        self.assertLessEqual(len(text.splitlines()), 40)
        self.assertNotIn("[PROJECT_NAME]", text)
        self.assertNotIn("[PROJECT_PURPOSE_SUMMARY]", text)

        errors = scaffold_rules._check_context_links(agents_file, text, self.test_dir.resolve())
        self.assertEqual(errors, [])

    def test_init_preserves_existing_agents_md(self):
        QuietResult.run(
            scaffold_rules.main,
            ["init", "--dir", str(self.test_dir), "--name", "demo", "--purpose", "p"],
        )
        agents_file = self.test_dir / "AGENTS.md"
        custom = "# Custom AGENTS\n- keep me\n"
        agents_file.write_text(custom, encoding="utf-8")

        code, out, _err = QuietResult.run(
            scaffold_rules.main,
            ["init", "--dir", str(self.test_dir), "--name", "demo", "--purpose", "p", "--force"],
        )
        self.assertEqual(code, 0)
        self.assertIn("[SKIP] Baseline AGENTS.md already exists", out)
        self.assertEqual(agents_file.read_text(encoding="utf-8"), custom)


class TestPointerModeInjection(unittest.TestCase):
    """Pointer mode keeps full rules in AGENTS.md and lightweight pointers elsewhere."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))
        QuietResult.run(
            scaffold_rules.main,
            ["init", "--dir", str(self.test_dir), "--name", "ptr-demo", "--purpose", "p"],
        )

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_pointer_mode_writes_summary_to_agents_and_pointers_elsewhere(self):
        code, _out, err = QuietResult.run(
            scaffold_rules.main,
            [
                "inject",
                "--dir",
                str(self.test_dir),
                "--agents",
                "agents,claude,gemini,cursor",
                "--mode",
                "pointer",
            ],
        )
        self.assertEqual(code, 0, err)

        agents_text = (self.test_dir / "AGENTS.md").read_text(encoding="utf-8")
        claude_text = (self.test_dir / "CLAUDE.md").read_text(encoding="utf-8")
        gemini_text = (self.test_dir / "GEMINI.md").read_text(encoding="utf-8")
        cursor_text = (
            self.test_dir / ".cursor" / "rules" / "project-rules.mdc"
        ).read_text(encoding="utf-8")

        self.assertIn("## 项目治理与核心原则（自动生成）", agents_text)
        self.assertIn("<!-- RULES START -->\n@AGENTS.md\n<!-- RULES END -->", claude_text)
        self.assertIn("<!-- RULES START -->\n@./AGENTS.md\n<!-- RULES END -->", gemini_text)
        self.assertIn("alwaysApply: true", cursor_text)
        self.assertIn("../../AGENTS.md", cursor_text)
        self.assertIn("../../.specify/memory/constitution.md", cursor_text)
        self.assertNotIn("#### 1.", claude_text)
        self.assertNotIn("#### 1.", cursor_text)

    def test_pointer_mode_respects_english_constitution(self):
        const = self.test_dir / ".specify" / "memory" / "constitution.md"
        const.write_text(
            "# Demo\n\n## Core Principles\n\n### 1. Layering\n"
            "- Modules MUST stay decoupled.\n",
            encoding="utf-8",
        )
        code, _out, err = QuietResult.run(
            scaffold_rules.main,
            [
                "inject",
                "--dir",
                str(self.test_dir),
                "--agents",
                "agents,copilot,cursor,cline",
                "--mode",
                "pointer",
            ],
        )
        self.assertEqual(code, 0, err)
        copilot_text = (
            self.test_dir / ".github" / "copilot-instructions.md"
        ).read_text(encoding="utf-8")
        cursor_text = (
            self.test_dir / ".cursor" / "rules" / "project-rules.mdc"
        ).read_text(encoding="utf-8")
        cline_text = (self.test_dir / ".clinerules").read_text(encoding="utf-8")

        self.assertIn("## Project Governance Entry (Pointer Mode)", copilot_text)
        self.assertIn("../AGENTS.md", copilot_text)
        self.assertIn("../.specify/memory/constitution.md", copilot_text)
        self.assertIn("## Project Governance Entry (Pointer Mode)", cursor_text)
        self.assertIn("AGENTS.md", cline_text)

    def test_switching_inline_to_pointer_and_back_preserves_custom_header(self):
        claude = self.test_dir / "CLAUDE.md"
        header = "# User Notes\n- pytest -v\n\n"
        claude.write_text(header, encoding="utf-8")

        QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "agents,claude", "--mode", "inline"],
        )
        self.assertIn("#### 1.", claude.read_text(encoding="utf-8"))

        QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "agents,claude", "--mode", "pointer"],
        )
        ptr_text = claude.read_text(encoding="utf-8")
        self.assertTrue(ptr_text.startswith("# User Notes"))
        self.assertIn("@AGENTS.md", ptr_text)
        self.assertNotIn("#### 1.", ptr_text)

        QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "agents,claude", "--mode", "inline"],
        )
        inline_text = claude.read_text(encoding="utf-8")
        self.assertTrue(inline_text.startswith("# User Notes"))
        self.assertIn("#### 1.", inline_text)
        self.assertNotIn("@AGENTS.md", inline_text)

    def test_eject_removes_pointer_only_files_and_keeps_custom_content(self):
        claude = self.test_dir / "CLAUDE.md"
        claude.write_text("# Private Header\n- custom: true\n\n", encoding="utf-8")

        QuietResult.run(
            scaffold_rules.main,
            [
                "inject",
                "--dir",
                str(self.test_dir),
                "--agents",
                "agents,claude,cursor",
                "--mode",
                "pointer",
            ],
        )
        code, _out, _err = QuietResult.run(
            scaffold_rules.main,
            ["eject", "--dir", str(self.test_dir), "--agents", "claude,cursor"],
        )
        self.assertEqual(code, 0)
        self.assertFalse((self.test_dir / ".cursor" / "rules" / "project-rules.mdc").exists())
        self.assertTrue(claude.is_file())
        cleaned = claude.read_text(encoding="utf-8")
        self.assertIn("# Private Header", cleaned)
        self.assertNotIn("@AGENTS.md", cleaned)
        self.assertNotIn(scaffold_rules.DEFAULT_START_MARKER, cleaned)

    def test_pointer_mode_dry_run_writes_nothing_and_matches_real_byte_count(self):
        code, out, _err = QuietResult.run(
            scaffold_rules.main,
            [
                "inject",
                "--dir",
                str(self.test_dir),
                "--agents",
                "agents,claude,cursor",
                "--mode",
                "pointer",
                "--dry-run",
            ],
        )
        self.assertEqual(code, 0)
        self.assertIn("[DRY-RUN]", out)
        self.assertFalse((self.test_dir / "CLAUDE.md").exists())
        self.assertFalse((self.test_dir / ".cursor").exists())

        match = re.search(r"CLAUDE\.md \(0 -> (\d+) bytes", out)
        self.assertIsNotNone(match)
        expected_bytes = int(match.group(1))

        QuietResult.run(
            scaffold_rules.main,
            [
                "inject",
                "--dir",
                str(self.test_dir),
                "--agents",
                "agents,claude,cursor",
                "--mode",
                "pointer",
            ],
        )
        self.assertEqual((self.test_dir / "CLAUDE.md").stat().st_size, expected_bytes)

    def test_pointer_mode_without_agents_warns_without_modifying_agents_md(self):
        agents_file = self.test_dir / "AGENTS.md"
        before_agents = agents_file.read_text(encoding="utf-8")
        code, _out, err = QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "claude", "--mode", "pointer"],
        )
        self.assertEqual(code, 0)
        self.assertIn("no injected rules block yet", err)
        self.assertEqual(agents_file.read_text(encoding="utf-8"), before_agents)

        agents_file.unlink()
        code2, _out2, err2 = QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "claude", "--mode", "pointer"],
        )
        self.assertEqual(code2, 0)
        self.assertIn("does not exist yet", err2)
        self.assertFalse(agents_file.exists())

    def test_pointer_mode_resolves_target_dir_once(self):
        calls = {"n": 0}
        original = Path.resolve

        def counted(self, *a, **kw):
            calls["n"] += 1
            return original(self, *a, **kw)

        Path.resolve = counted
        try:
            QuietResult.run(
                scaffold_rules.main,
                [
                    "inject",
                    "--dir",
                    str(self.test_dir),
                    "--agents",
                    ",".join(scaffold_rules.AGENT_TARGET_MAP),
                    "--mode",
                    "pointer",
                ],
            )
        finally:
            Path.resolve = original
        self.assertLessEqual(calls["n"], 3, f"resolve() called {calls['n']} times")


class TestAuditCommand(unittest.TestCase):
    """Read-only context audit for links, markers, drift, and token/line budget."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))
        QuietResult.run(
            scaffold_rules.main,
            ["init", "--dir", str(self.test_dir), "--name", "audit-demo", "--purpose", "p"],
        )

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    @staticmethod
    def _snapshot(root: Path):
        return sorted(
            (str(p.relative_to(root)), p.read_bytes() if p.is_file() else None)
            for p in root.rglob("*")
        )

    def test_audit_passes_for_inline_and_pointer_projects(self):
        for mode in ("inline", "pointer"):
            with self.subTest(mode=mode):
                QuietResult.run(
                    scaffold_rules.main,
                    [
                        "inject",
                        "--dir",
                        str(self.test_dir),
                        "--agents",
                        "agents,claude,gemini,cursor",
                        "--mode",
                        mode,
                    ],
                )
                before = self._snapshot(self.test_dir)
                code, out, err = QuietResult.run(
                    scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
                )
                self.assertEqual(code, 0, out + err)
                self.assertIn("[PASS]", out)
                self.assertEqual(before, self._snapshot(self.test_dir))

    def test_audit_catches_broken_markdown_link(self):
        QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "agents"],
        )
        agents_file = self.test_dir / "AGENTS.md"
        agents_file.write_text(
            agents_file.read_text(encoding="utf-8") + "\nSee [missing](docs/missing.md)\n",
            encoding="utf-8",
        )
        code, out, _err = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 1)
        self.assertIn("broken link target 'docs/missing.md'", out)

    def test_audit_catches_broken_at_import_when_agents_md_missing(self):
        QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "agents,claude", "--mode", "pointer"],
        )
        (self.test_dir / "AGENTS.md").unlink()
        code, out, _err = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 1)
        self.assertIn("broken @import target 'AGENTS.md'", out)

    def test_audit_ignores_fenced_code_external_urls_and_anchors(self):
        QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "agents"],
        )
        agents_file = self.test_dir / "AGENTS.md"
        agents_file.write_text(
            agents_file.read_text(encoding="utf-8")
            + "\nSee [external](https://example.com/x) and [section](#where-things-live)\n"
            + "```markdown\n[ignored](does/not/exist.md)\n@NONEXISTENT.md\n```\n",
            encoding="utf-8",
        )
        code, out, err = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 0, out + err)

    def test_audit_rejects_escaping_and_absolute_links(self):
        outside = self.test_dir.parent / f"outside_{self.test_dir.name}.md"
        outside.write_text("# outside\n", encoding="utf-8")
        try:
            agents_file = self.test_dir / "AGENTS.md"
            base = agents_file.read_text(encoding="utf-8")
            for bad_link in (f"../{outside.name}", "/etc/passwd"):
                with self.subTest(bad_link=bad_link):
                    agents_file.write_text(
                        base + f"\n[bad]({bad_link})\n", encoding="utf-8"
                    )
                    code, out, _err = QuietResult.run(
                        scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
                    )
                    self.assertEqual(code, 1)
                    self.assertIn(bad_link, out)
        finally:
            outside.unlink(missing_ok=True)

    def test_audit_catches_corrupted_markers(self):
        (self.test_dir / "CLAUDE.md").write_text(
            "# Notes\n<!-- RULES START -->\nHalf edited\n", encoding="utf-8"
        )
        code, out, _err = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 1)
        self.assertIn("unpaired or corrupted boundary markers", out)

    def test_audit_detects_constitution_drift_and_recovers_after_reinject(self):
        QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "agents,claude", "--mode", "inline"],
        )
        const = self.test_dir / ".specify" / "memory" / "constitution.md"
        const_text = const.read_text(encoding="utf-8")
        marker = "## Development Workflow & Checkpoints"
        self.assertIn(marker, const_text)
        const.write_text(
            const_text.replace(
                marker,
                "### 5. 新增原则\n- 所有公开 API MUST 带版本号。\n\n" + marker,
                1,
            ),
            encoding="utf-8",
        )
        code, out, _err = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 1)
        self.assertIn("out of sync", out)

        QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "agents,claude", "--mode", "inline"],
        )
        code2, out2, err2 = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code2, 0, out2 + err2)

    def test_audit_detects_tampered_pointer_block(self):
        QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "agents,claude", "--mode", "pointer"],
        )
        claude = self.test_dir / "CLAUDE.md"
        claude.write_text(
            "<!-- RULES START -->\n@AGENTS.md\n# tampered\n<!-- RULES END -->\n",
            encoding="utf-8",
        )
        code, out, _err = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 1)
        self.assertIn("out of sync", out)

    def test_audit_warns_when_pointer_points_to_uninjected_agents_md(self):
        QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "claude", "--mode", "pointer"],
        )
        code, out, err = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 0)
        self.assertIn("[PASS]", out)
        self.assertIn("has no injected rules block yet", err)

        code_strict, _out_s, _err_s = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--strict"]
        )
        self.assertEqual(code_strict, 1)

    def test_audit_warns_on_context_budget_and_fails_with_strict(self):
        agents_file = self.test_dir / "AGENTS.md"
        base = agents_file.read_text(encoding="utf-8")
        agents_file.write_text(
            base + "\n" + "\n".join(f"- line {i}" for i in range(130)) + "\n",
            encoding="utf-8",
        )
        code, out, err = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 0)
        self.assertIn("[PASS]", out)
        self.assertIn("budget: 120", err)

        code_strict, out_s, _err_s = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--strict"]
        )
        self.assertEqual(code_strict, 1)
        self.assertIn("--strict", out_s)

    def test_audit_io_errors_return_exit_code_2(self):
        code_missing, _o, _e = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir / "nope")]
        )
        self.assertEqual(code_missing, 2)

        code_escape, _o2, _e2 = QuietResult.run(
            scaffold_rules.main,
            ["audit", "--dir", str(self.test_dir), "--constitution-path", "../secret.md"],
        )
        self.assertEqual(code_escape, 2)

        (self.test_dir / "CLAUDE.md").write_bytes("非UTF8".encode("gbk"))
        code_gbk, _o3, err3 = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code_gbk, 2)
        self.assertIn("not valid UTF-8", err3)


class TestInventoryCommand(unittest.TestCase):
    """Read-only brownfield inventory and mode/scale recommendation."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_"))
        env_patcher = mock.patch.dict(os.environ, {}, clear=True)
        proc_patcher = mock.patch.object(
            scaffold_rules, "_detect_ancestor_process_names", return_value=[]
        )
        env_patcher.start()
        proc_patcher.start()
        self.addCleanup(env_patcher.stop)
        self.addCleanup(proc_patcher.stop)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    @staticmethod
    def _snapshot(root: Path):
        return sorted(
            (str(p.relative_to(root)), p.read_bytes() if p.is_file() else None)
            for p in root.rglob("*")
        )

    def test_inventory_greenfield_empty_dir_writes_nothing(self):
        before = self._snapshot(self.test_dir)
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(
            scaffold_rules, "_detect_ancestor_process_names", return_value=[]
        ):
            code, out, err = QuietResult.run(
                scaffold_rules.main, ["inventory", "--dir", str(self.test_dir), "--json"]
            )
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["recommended_mode"], "greenfield")
        self.assertEqual(data["scale"], "greenfield")
        self.assertEqual(data["source_file_count"], 0)
        self.assertEqual(data["test_file_count"], 0)
        self.assertEqual(before, self._snapshot(self.test_dir))

    def test_inventory_trivial_script_recommends_lightweight(self):
        (self.test_dir / "helper.py").write_text("print('hi')\n", encoding="utf-8")
        code, out, err = QuietResult.run(
            scaffold_rules.main, ["inventory", "--dir", str(self.test_dir), "--json"]
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["recommended_mode"], "lightweight")
        self.assertEqual(data["scale"], "trivial")
        self.assertEqual(data["source_file_count"], 1)
        self.assertEqual(data["test_file_count"], 0)

    def test_inventory_brownfield_detects_stacks_unmanaged_rules_and_legacy(self):
        (self.test_dir / "pyproject.toml").write_text("[project]\nname = 'x'\n", encoding="utf-8")
        (self.test_dir / "src").mkdir()
        (self.test_dir / "src" / "app.py").write_text("def main(): pass\n", encoding="utf-8")
        (self.test_dir / "tests").mkdir()
        (self.test_dir / "tests" / "test_app.py").write_text("def test_ok(): pass\n", encoding="utf-8")
        (self.test_dir / "CLAUDE.md").write_text("# Handwritten rules\n", encoding="utf-8")
        (self.test_dir / ".cursorrules").write_text("legacy rule\n", encoding="utf-8")
        (self.test_dir / ".cursor" / "rules").mkdir(parents=True)
        (self.test_dir / ".cursor" / "rules" / "custom.mdc").write_text("---\n---\n", encoding="utf-8")
        (self.test_dir / "ARCHITECTURE.md").write_text("# Architecture\n", encoding="utf-8")
        (self.test_dir / "node_modules").mkdir()
        (self.test_dir / "node_modules" / "ignored.js").write_text("console.log(1)\n", encoding="utf-8")
        (self.test_dir / ".git").mkdir()
        (self.test_dir / ".git" / "config").write_text("[core]\n", encoding="utf-8")

        before = self._snapshot(self.test_dir)
        code, out, err = QuietResult.run(
            scaffold_rules.main, ["inventory", "--dir", str(self.test_dir), "--json"]
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(before, self._snapshot(self.test_dir))

        data = json.loads(out)
        self.assertEqual(data["recommended_mode"], "brownfield")
        self.assertEqual(data["scale"], "brownfield")
        self.assertIn("python", data["tech_stacks"])
        self.assertIn("pyproject.toml", data["manifests"])
        self.assertEqual(data["source_file_count"], 1)
        self.assertEqual(data["test_file_count"], 1)
        self.assertIn("ARCHITECTURE.md", data["governance_docs"])

        ctx_by_path = {entry["path"]: entry for entry in data["context_files"]}
        self.assertIn("CLAUDE.md", ctx_by_path)
        self.assertEqual(ctx_by_path["CLAUDE.md"]["status"], "unmanaged")

        legacy_by_path = {item["path"]: item for item in data["legacy_candidates"]}
        self.assertIn(".cursorrules", legacy_by_path)
        self.assertEqual(legacy_by_path[".cursorrules"]["note"], "legacy-alongside-new")

    def test_inventory_classifies_managed_and_corrupted_context_files(self):
        QuietResult.run(
            scaffold_rules.main,
            ["init", "--dir", str(self.test_dir), "--name", "inv-demo", "--purpose", "p"],
        )
        QuietResult.run(
            scaffold_rules.main,
            [
                "inject",
                "--dir",
                str(self.test_dir),
                "--agents",
                "agents,claude",
                "--mode",
                "pointer",
            ],
        )
        (self.test_dir / "GEMINI.md").write_text(
            "# Broken\n<!-- RULES START -->\nhalf edited\n", encoding="utf-8"
        )
        code, out, err = QuietResult.run(
            scaffold_rules.main, ["inventory", "--dir", str(self.test_dir), "--json"]
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        ctx_by_path = {entry["path"]: entry for entry in data["context_files"]}
        self.assertEqual(ctx_by_path["AGENTS.md"]["status"], "managed")
        self.assertEqual(ctx_by_path["CLAUDE.md"]["status"], "managed")
        self.assertEqual(ctx_by_path["GEMINI.md"]["status"], "corrupted-markers")

    def test_inventory_human_output_contains_summary_and_guardrail(self):
        (self.test_dir / "go.mod").write_text("module example.com/app\n", encoding="utf-8")
        (self.test_dir / "main.go").write_text("package main\n", encoding="utf-8")
        code, out, err = QuietResult.run(
            scaffold_rules.main, ["inventory", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Recommended mode", out)
        self.assertIn("brownfield", out)
        self.assertIn("Tech stack", out)
        self.assertIn("go", out)
        self.assertIn("live / leftover / ghost", out)

    def test_inventory_io_errors_return_exit_code_2(self):
        code_missing, _o, _e = QuietResult.run(
            scaffold_rules.main, ["inventory", "--dir", str(self.test_dir / "nope")]
        )
        self.assertEqual(code_missing, 2)

        (self.test_dir / "CLAUDE.md").write_bytes("非UTF8".encode("gbk"))
        code_gbk, _o2, err2 = QuietResult.run(
            scaffold_rules.main, ["inventory", "--dir", str(self.test_dir)]
        )
        self.assertEqual(code_gbk, 2)
        self.assertIn("not valid UTF-8", err2)


class TestAdversarialAuditFixes(unittest.TestCase):
    """Regression suite for every security, robustness, parser, and CLI issue."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_test_")).resolve()
        self.chmod_restore = []
        env_patcher = mock.patch.dict(os.environ, {}, clear=True)
        proc_patcher = mock.patch.object(
            scaffold_rules, "_detect_ancestor_process_names", return_value=[]
        )
        env_patcher.start()
        proc_patcher.start()
        self.addCleanup(env_patcher.stop)
        self.addCleanup(proc_patcher.stop)

    def tearDown(self):
        for path, mode in reversed(self.chmod_restore):
            try:
                os.chmod(path, mode)
            except OSError:
                pass
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _symlink(self, link_path: Path, target, target_is_directory: bool = False):
        try:
            os.symlink(target, link_path, target_is_directory=target_is_directory)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Symlinks unavailable in test environment: {exc}")

    def test_symlink_escapes_blocked_across_commands(self):
        outside = Path(tempfile.mkdtemp(prefix="proj_arch_outside_")).resolve()
        self.addCleanup(shutil.rmtree, outside, True)
        outside_file = outside / "outside_claude.md"
        outside_file.write_text("# Keep intact\n<!-- RULES START -->\nx\n<!-- RULES END -->\n", encoding="utf-8")

        # 1. init must reject escaping .specify symlink
        init_proj = self.test_dir / "init_escape"
        init_proj.mkdir()
        self._symlink(init_proj / ".specify", outside, target_is_directory=True)
        c_init, _o, e_init = QuietResult.run(
            scaffold_rules.main, ["init", "--dir", str(init_proj), "--name", "esc"]
        )
        self.assertEqual(c_init, 2)
        self.assertFalse((outside / "memory").exists())
        self.assertIn("outside", e_init)

        # Setup clean base project for inject/eject/audit/inventory
        proj = self.test_dir / "proj"
        QuietResult.run(scaffold_rules.main, ["init", "--dir", str(proj), "--name", "demo"])

        # 2. inject must reject broken symlink pointing outside project root
        self._symlink(proj / "GEMINI.md", os.path.join("..", "outside_secret.txt"))
        c_inj, _o2, e_inj = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(proj), "--agents", "gemini"]
        )
        self.assertEqual(c_inj, 2)
        self.assertFalse((self.test_dir / "outside_secret.txt").exists())
        self.assertIn("outside", e_inj)

        # 3. audit must reject broken escaping symlink even with implicit --agents None
        c_aud, _o3, e_aud = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(proj)]
        )
        self.assertEqual(c_aud, 2)
        self.assertIn("outside", e_aud)

        # 4. eject and inventory must reject escaping existing symlink
        (proj / "GEMINI.md").unlink()
        self._symlink(proj / "CLAUDE.md", outside_file)
        c_ej, _o4, e_ej = QuietResult.run(
            scaffold_rules.main, ["eject", "--dir", str(proj), "--agents", "claude"]
        )
        self.assertEqual(c_ej, 2)
        self.assertIn("Keep intact", outside_file.read_text(encoding="utf-8"))
        self.assertIn("outside", e_ej)

        c_inv, _o5, e_inv = QuietResult.run(
            scaffold_rules.main, ["inventory", "--dir", str(proj)]
        )
        self.assertEqual(c_inv, 2)
        self.assertIn("outside", e_inv)

    def test_symlink_loop_returns_clean_errors(self):
        QuietResult.run(scaffold_rules.main, ["init", "--dir", str(self.test_dir), "--name", "loop"])
        self._symlink(self.test_dir / "loop_a.md", "loop_b.md")
        self._symlink(self.test_dir / "loop_b.md", "loop_a.md")
        (self.test_dir / "CLAUDE.md").write_text("# Doc\n[loop](loop_a.md)\n", encoding="utf-8")

        c_aud, out_aud, _e_aud = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
        )
        self.assertEqual(c_aud, 1)
        self.assertIn("cannot resolve link", out_aud)

        self._symlink(self.test_dir / "GEMINI.md", "loop_a.md")
        c_inj, _o2, e_inj = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "gemini"]
        )
        self.assertEqual(c_inj, 2)
        self.assertIn("Cannot resolve path", e_inj)

        self._symlink(self.test_dir / "bad_dir_a", "bad_dir_b", target_is_directory=True)
        self._symlink(self.test_dir / "bad_dir_b", "bad_dir_a", target_is_directory=True)
        c_det, _o3, _e3 = QuietResult.run(
            scaffold_rules.main, ["detect", "--dir", str(self.test_dir / "bad_dir_a")]
        )
        self.assertEqual(c_det, 2)

    def test_internal_cursor_rules_symlink_pointer_round_trip(self):
        QuietResult.run(
            scaffold_rules.main,
            ["init", "--dir", str(self.test_dir), "--lang", "en", "--name", "ptr-sym"],
        )
        (self.test_dir / "cur").mkdir()
        (self.test_dir / ".cursor").mkdir()
        self._symlink(self.test_dir / ".cursor" / "rules", self.test_dir / "cur", target_is_directory=True)

        c_inj, _o, e_inj = QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "agents,cursor", "--mode", "pointer", "--strict"],
        )
        self.assertEqual(c_inj, 0, e_inj)

        mdc_text = (self.test_dir / "cur" / "project-rules.mdc").read_text(encoding="utf-8")
        self.assertIn("[AGENTS.md](../AGENTS.md)", mdc_text)
        self.assertNotIn("../../AGENTS.md", mdc_text)

        c_aud, out_aud, err_aud = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--strict"]
        )
        self.assertEqual(c_aud, 0, out_aud + err_aud)

    def test_eject_prunes_subdirs_without_removing_root(self):
        QuietResult.run(scaffold_rules.main, ["init", "--dir", str(self.test_dir), "--name", "prune"])
        QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "claude,cursor"]
        )
        c_ej, _o, err = QuietResult.run(
            scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "claude,cursor"]
        )
        self.assertEqual(c_ej, 0, err)
        self.assertFalse((self.test_dir / "CLAUDE.md").exists())
        self.assertFalse((self.test_dir / ".cursor").exists())
        self.assertTrue(self.test_dir.is_dir())
        self.assertTrue(self.test_dir.parent.is_dir())

    def test_file_as_dir_and_missing_dir_return_exit_2(self):
        not_a_dir = self.test_dir / "regular.txt"
        not_a_dir.write_text("hi\n", encoding="utf-8")
        missing_dir = self.test_dir / "does_not_exist"

        for subcmd_args in (
            ["init", "--dir", str(not_a_dir)],
            ["inject", "--dir", str(not_a_dir), "--agents", "agents"],
            ["validate", "--dir", str(not_a_dir)],
            ["detect", "--dir", str(not_a_dir)],
            ["audit", "--dir", str(not_a_dir)],
            ["eject", "--dir", str(not_a_dir), "--agents", "claude"],
            ["inventory", "--dir", str(not_a_dir)],
            ["inject", "--dir", str(missing_dir), "--agents", "agents"],
            ["validate", "--dir", str(missing_dir)],
        ):
            with self.subTest(cmd=subcmd_args):
                code, _o, _e = QuietResult.run(scaffold_rules.main, subcmd_args)
                self.assertEqual(code, 2)

    def test_directory_collisions_and_unwritable_eject_return_exit_2(self):
        QuietResult.run(scaffold_rules.main, ["init", "--dir", str(self.test_dir), "--name", "col"])
        (self.test_dir / "CLAUDE.md").mkdir()

        c_inj, _o1, e1 = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(c_inj, 2)
        self.assertIn("directory", e1)

        c_ej, _o2, e2 = QuietResult.run(
            scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(c_ej, 2)
        self.assertIn("directory", e2)

        c_aud, out_aud, _e3 = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(c_aud, 1)
        self.assertIn("found a directory", out_aud)

        if os.name == "posix" and os.geteuid() != 0:
            ro_proj = self.test_dir / "ro_proj"
            QuietResult.run(scaffold_rules.main, ["init", "--dir", str(ro_proj), "--name", "ro"])
            QuietResult.run(scaffold_rules.main, ["inject", "--dir", str(ro_proj), "--agents", "cursor"])
            rules_dir = ro_proj / ".cursor" / "rules"
            self.chmod_restore.append((rules_dir, 0o755))
            os.chmod(rules_dir, 0o555)
            c_ro, _o4, e4 = QuietResult.run(
                scaffold_rules.main, ["eject", "--dir", str(ro_proj), "--agents", "cursor"]
            )
            self.assertEqual(c_ro, 2)
            self.assertIn("Cannot delete", e4)

    def test_corrupted_markers_audit_eject_and_inject_normalization(self):
        cases = {
            "reversed": (
                "# Header\n<!-- RULES END -->\njunk\n<!-- RULES START -->\nstale\n# Footer\n"
            ),
            "duplicate": (
                "# Header\n<!-- RULES START -->\nold1\n<!-- RULES END -->\n"
                "# Middle\n<!-- RULES START -->\nold2\n<!-- RULES END -->\n# Footer\n"
            ),
            "trailing_unclosed": (
                "# Header\n<!-- RULES START -->\nold1\n<!-- RULES END -->\n"
                "# Middle\n<!-- RULES START -->\njunk without end\n"
            ),
        }
        for name, broken_text in cases.items():
            with self.subTest(case=name):
                proj = self.test_dir / f"case_{name}"
                QuietResult.run(scaffold_rules.main, ["init", "--dir", str(proj), "--name", "corrupt"])
                claude = proj / "CLAUDE.md"
                claude.write_text(broken_text, encoding="utf-8")

                c_aud, out_aud, _e_aud = QuietResult.run(
                    scaffold_rules.main, ["audit", "--dir", str(proj), "--agents", "claude"]
                )
                self.assertEqual(c_aud, 1)
                self.assertIn("corrupted", out_aud)

                c_ej, _o_ej, e_ej = QuietResult.run(
                    scaffold_rules.main, ["eject", "--dir", str(proj), "--agents", "claude"]
                )
                self.assertEqual(c_ej, 0)
                self.assertIn("[WARN]", e_ej)
                self.assertEqual(claude.read_text(encoding="utf-8"), broken_text)

                c_inj, _o_inj, e_inj = QuietResult.run(
                    scaffold_rules.main, ["inject", "--dir", str(proj), "--agents", "agents,claude"]
                )
                self.assertEqual(c_inj, 0, e_inj)

                fixed = claude.read_text(encoding="utf-8")
                self.assertEqual(fixed.count(scaffold_rules.DEFAULT_START_MARKER), 1)
                self.assertEqual(fixed.count(scaffold_rules.DEFAULT_END_MARKER), 1)
                self.assertLess(
                    fixed.find(scaffold_rules.DEFAULT_START_MARKER),
                    fixed.find(scaffold_rules.DEFAULT_END_MARKER),
                )
                self.assertIn("# Header", fixed)

                c_aud2, out2, err2 = QuietResult.run(
                    scaffold_rules.main, ["audit", "--dir", str(proj), "--strict"]
                )
                self.assertEqual(c_aud2, 0, out2 + err2)

    def test_audit_pointer_hub_drift_corruption_and_edge_cases(self):
        QuietResult.run(scaffold_rules.main, ["init", "--dir", str(self.test_dir), "--name", "hub"])

        # Right after init, AGENTS.md exists with no managed block yet
        c_init_aud, out_init_aud, _e = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
        )
        self.assertEqual(c_init_aud, 0)
        self.assertIn("no managed rules blocks found", out_init_aud)

        # Pointer mode setup
        QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "agents,claude", "--mode", "pointer", "--strict"],
        )

        # Drift AGENTS.md by editing constitution without re-injecting
        const_path = self.test_dir / ".specify" / "memory" / "constitution.md"
        orig_const = const_path.read_text(encoding="utf-8")
        const_path.write_text(
            orig_const.replace(
                "## Core Principles\n",
                "## Core Principles\n\n### 0. Added Rule\n- All callers MUST log request IDs.\n",
                1,
            ),
            encoding="utf-8",
        )
        c_drift, out_drift, _ed = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(c_drift, 1)
        self.assertIn("AGENTS.md", out_drift)
        self.assertIn("out of sync", out_drift)

        # Corrupt AGENTS.md markers -> audit --agents claude catches hub corruption
        (self.test_dir / "AGENTS.md").write_text("<!-- RULES START -->\nbroken\n", encoding="utf-8")
        c_corr, out_corr, _ec = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(c_corr, 1)
        self.assertIn("corrupted", out_corr)

        # Restore sync then test empty --agents, strict missing target, strict max-tokens
        const_path.write_text(orig_const, encoding="utf-8")
        (self.test_dir / "AGENTS.md").write_text("# Entry\n", encoding="utf-8")
        QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "agents,claude", "--mode", "pointer", "--strict"],
        )

        for empty_arg in ("", "   "):
            c_emp, out_emp, _ee = QuietResult.run(
                scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", empty_arg]
            )
            self.assertEqual(c_emp, 1)
            self.assertIn("No agent targets specified", out_emp)

        c_miss, out_miss, err_miss = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "gemini", "--strict"]
        )
        self.assertEqual(c_miss, 1)
        self.assertIn("does not exist", err_miss)

        c_tok, _ot, err_tok = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--max-tokens", "10", "--strict"]
        )
        self.assertEqual(c_tok, 1)
        self.assertIn("tokens", err_tok)

        # Escaping @../secret.md inside CLAUDE.md fails audit
        claude_text = (self.test_dir / "CLAUDE.md").read_text(encoding="utf-8")
        (self.test_dir / "CLAUDE.md").write_text(claude_text + "\n@../secret.md\n", encoding="utf-8")
        c_at, out_at, _ea = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(c_at, 1)
        self.assertIn("escapes project root", out_at)

        # Broken Rules Source of Truth reference in standalone AGENTS.md fails audit
        agents_text = (self.test_dir / "AGENTS.md").read_text(encoding="utf-8")
        (self.test_dir / "AGENTS.md").write_text(
            agents_text.replace(".specify/memory/constitution.md", ".specify/memory/MISSING.md"),
            encoding="utf-8",
        )
        c_src, out_src, _es = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "agents"]
        )
        self.assertEqual(c_src, 1)
        self.assertIn("broken source reference", out_src)

        # Strict 0-principle constitution warning fails audit; non-UTF-8 constitution returns exit 2 even with 0 context files
        empty_ctx_proj = self.test_dir / "empty_ctx"
        QuietResult.run(scaffold_rules.main, ["init", "--dir", str(empty_ctx_proj), "--name", "zero"])
        (empty_ctx_proj / "AGENTS.md").unlink()
        (empty_ctx_proj / ".specify" / "memory" / "constitution.md").write_text(
            "# Blank\nVersion: 1.0.0\n", encoding="utf-8"
        )
        c_zero, _oz, err_z = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(empty_ctx_proj), "--strict"]
        )
        self.assertEqual(c_zero, 1)
        self.assertIn("No principles extracted", err_z)

        (empty_ctx_proj / ".specify" / "memory" / "constitution.md").write_bytes("中文GBK".encode("gbk"))
        c_gbk, _og, err_g = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(empty_ctx_proj)]
        )
        self.assertEqual(c_gbk, 2)
        self.assertIn("not valid UTF-8", err_g)

    def test_markdown_link_fence_and_code_span_parsing(self):
        QuietResult.run(scaffold_rules.main, ["init", "--dir", str(self.test_dir), "--name", "mdparse"])
        docs = self.test_dir / "docs"
        docs.mkdir()
        (docs / "guide(v1).md").write_text("# v1\n", encoding="utf-8")
        (docs / "my guide.md").write_text("# space\n", encoding="utf-8")
        (docs / "ok.md").write_text("# ok\n", encoding="utf-8")

        (self.test_dir / "CLAUDE.md").write_text(
            "# Notes\n"
            "[parens](docs/guide(v1).md)\n"
            "[spaces](<docs/my guide.md>)\n"
            "[single quote](docs/ok.md 'single quoted title')\n"
            "Inline code `[fake](missing.md)` should be ignored.\n"
            "<!-- [commented](missing.md) should be ignored -->\n"
            "```inline [span](missing.md)``` is inline, not a code fence.\n",
            encoding="utf-8",
        )
        c_ok, out_ok, err_ok = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--strict"]
        )
        self.assertEqual(c_ok, 0, out_ok + err_ok)

        # After a single-line triple-backtick inline span, a real broken link must still be caught
        with (self.test_dir / "CLAUDE.md").open("a", encoding="utf-8") as fh:
            fh.write("[real](MISSING_AFTER_SPAN.md)\n")
        c_after, out_after, _ = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(c_after, 1)
        self.assertIn("MISSING_AFTER_SPAN.md", out_after)

        # Nested badge link wrapping a broken target and uppercase @MISSING.MD
        (self.test_dir / "CLAUDE.md").write_text(
            "[![badge](https://example.com/b.svg)](docs/missing_badge_target.md)\n"
            "@MISSING.MD\n",
            encoding="utf-8",
        )
        c_bad, out_bad, _ = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(c_bad, 1)
        self.assertIn("missing_badge_target.md", out_bad)
        self.assertIn("MISSING.MD", out_bad)

    def test_cli_normalization_truncation_rationale_and_validators(self):
        QuietResult.run(scaffold_rules.main, ["init", "--dir", str(self.test_dir), "--name", "norm"])
        const_path = self.test_dir / ".specify" / "memory" / "constitution.md"
        const_path.write_text(
            "# Demo Constitution\nSemVer: 1.0.0\n\n"
            "## Core Principles\n\n"
            "### I. Clarity\n"
            "- 核心代码 MUST 保持模块职责清晰。\n"
            "架构理由如下：为了控制长期维护成本。\n",
            encoding="utf-8",
        )

        # Chinese rationale without ASCII space passes validate and is excluded from summary
        c_val, out_v, err_v = QuietResult.run(
            scaffold_rules.main, ["validate", "--dir", str(self.test_dir)]
        )
        self.assertEqual(c_val, 0, out_v + err_v)
        summary, principles, _lang = scaffold_rules.build_summary_content(
            const_path.read_text(encoding="utf-8"), ".specify/memory/constitution.md"
        )
        self.assertEqual(len(principles), 1)
        self.assertNotIn("架构理由如下", summary)

        # Normalized ./ prefix in inject aligns with default path in audit
        c_inj, _oi, ei = QuietResult.run(
            scaffold_rules.main,
            [
                "inject",
                "--dir", str(self.test_dir),
                "--agents", "agents,claude",
                "--constitution-path", "./.specify/memory/constitution.md",
                "--strict",
            ],
        )
        self.assertEqual(c_inj, 0, ei)
        c_aud, oa, ea = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--strict"]
        )
        self.assertEqual(c_aud, 0, oa + ea)

        # --max-rule-len 1 and 2 must respect strict upper bound without negative slice
        for limit in (1, 2):
            _s, data, _l = scaffold_rules.build_summary_content(
                const_path.read_text(encoding="utf-8"),
                ".specify/memory/constitution.md",
                max_rule_len=limit,
                warn_on_truncate=False,
            )
            self.assertLessEqual(len(data[0][1][0]), limit)

        # Negative numeric CLI args rejected with exit 2
        for bad_cli in (
            ["inject", "--dir", str(self.test_dir), "--agents", "claude", "--max-rule-len", "-1"],
            ["audit", "--dir", str(self.test_dir), "--max-rule-len", "-1"],
            ["audit", "--dir", str(self.test_dir), "--max-entry-lines", "-1"],
            ["audit", "--dir", str(self.test_dir), "--max-tokens", "-1"],
        ):
            with self.subTest(args=bad_cli), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    scaffold_rules.main(bad_cli)
                self.assertEqual(ctx.exception.code, 2)

        # VSCODE_GIT_ASKPASS_MAIN boundary matching vs false positive substring
        self.assertEqual(
            scaffold_rules.detect_active_agents(
                env={
                    "CURSOR_THEME": "Adwaita",
                    "VSCODE_GIT_ASKPASS_MAIN": "/Users/traeger/.vscode/askpass.sh",
                }
            ),
            [],
        )
        detected_real = [
            a
            for a, _ in scaffold_rules.detect_active_agents(
                env={
                    "VSCODE_GIT_ASKPASS_MAIN": "/Applications/Trae.app/Contents/askpass.sh",
                    "VSCODE_GIT_ASKPASS_EXTRA_ARGS": "--helper=/opt/cursor/askpass.sh",
                }
            )
        ]
        self.assertIn("trae", detected_real)
        self.assertIn("cursor", detected_real)

        # FILE_ONLY_SIGNATURES must ignore directories named AGENTS.md or CLAUDE.md
        dir_sigs = self.test_dir / "dir_sigs"
        dir_sigs.mkdir()
        (dir_sigs / "AGENTS.md").mkdir()
        (dir_sigs / "CLAUDE.md").mkdir()
        self.assertEqual(scaffold_rules.detect_agent_signatures(dir_sigs), {})

    def test_inventory_tool_configs_arch_docs_truncation_and_closing_hints(self):
        # 1. Tool config only -> brownfield
        tool_repo = self.test_dir / "tool_only"
        (tool_repo / ".cursor").mkdir(parents=True)
        rep_tool = scaffold_rules.collect_project_inventory(tool_repo, env={})
        self.assertEqual(rep_tool["recommended_mode"], "brownfield")

        # 2. Architecture doc only -> brownfield
        arch_repo = self.test_dir / "arch_only"
        arch_repo.mkdir()
        (arch_repo / "ARCHITECTURE.md").write_text("# Arch\n", encoding="utf-8")
        rep_arch = scaffold_rules.collect_project_inventory(arch_repo, env={})
        self.assertEqual(rep_arch["recommended_mode"], "brownfield")

        # 3. Walk truncation at >5000 files escalates to brownfield and warns
        big_repo = self.test_dir / "big_repo"
        big_repo.mkdir()
        fake_walk = [(str(big_repo.resolve()), [], [f"asset_{i}.txt" for i in range(5005)])]
        with mock.patch.object(os, "walk", return_value=fake_walk):
            c_big, out_big, err_big = QuietResult.run(
                scaffold_rules.main, ["inventory", "--dir", str(big_repo), "--json"]
            )
        self.assertEqual(c_big, 0)
        self.assertIn("[WARN]", err_big)
        parsed = json.loads(out_big)
        self.assertTrue(parsed["walk_truncated"])
        self.assertEqual(parsed["recommended_mode"], "brownfield")

        # 4. Mode-specific closing reminders in human-readable inventory output
        green_repo = self.test_dir / "green_repo"
        green_repo.mkdir()
        c_g, out_g, _eg = QuietResult.run(
            scaffold_rules.main, ["inventory", "--dir", str(green_repo)]
        )
        self.assertEqual(c_g, 0)
        self.assertIn("greenfield workspace detected", out_g)
        self.assertNotIn("live / leftover / ghost", out_g)

        light_repo = self.test_dir / "light_repo"
        light_repo.mkdir()
        (light_repo / "app.py").write_text("print(1)\n", encoding="utf-8")
        c_l, out_l, _el = QuietResult.run(
            scaffold_rules.main, ["inventory", "--dir", str(light_repo)]
        )
        self.assertEqual(c_l, 0)
        self.assertIn("trivial footprint detected", out_l)
        self.assertNotIn("live / leftover / ghost", out_l)

    def test_init_lang_en_and_pointer_strict_unmanaged(self):
        en_proj = self.test_dir / "en_proj"
        c_init, _oi, ei = QuietResult.run(
            scaffold_rules.main,
            ["init", "--dir", str(en_proj), "--lang", "en", "--name", "en-tool"],
        )
        self.assertEqual(c_init, 0, ei)

        const_en = (en_proj / ".specify" / "memory" / "constitution.md").read_text(encoding="utf-8")
        agents_en = (en_proj / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("Engineered software project", const_en)
        self.assertIn("## Where Things Live", agents_en)
        self.assertIn("Engineered software project", agents_en)

        self.assertEqual(
            QuietResult.run(scaffold_rules.main, ["validate", "--dir", str(en_proj)])[0],
            0,
        )

        # inject --mode pointer --strict without 'agents' must abort while AGENTS.md is unmanaged
        c_ptr_fail, _op, ep = QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(en_proj), "--agents", "claude", "--mode", "pointer", "--strict"],
        )
        self.assertEqual(c_ptr_fail, 1)
        self.assertIn("Injection aborted due to --strict flag", ep)
        self.assertFalse((en_proj / "CLAUDE.md").exists())

        # Including 'agents' succeeds and passes strict audit
        c_ptr_ok, _ook, eok = QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(en_proj), "--agents", "agents,claude", "--mode", "pointer", "--strict"],
        )
        self.assertEqual(c_ptr_ok, 0, eok)
        c_aud, oa, ea = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(en_proj), "--strict"]
        )
        self.assertEqual(c_aud, 0, oa + ea)


class TestDomesticAgentsAndAliases(unittest.TestCase):
    """Coverage for domestic Chinese AI agents, friendly aliases, and Qoder frontmatter."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_cn_")).resolve()

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_alias_map_integrity_and_resolution(self):
        for alias, target in scaffold_rules.AGENT_ALIASES.items():
            self.assertIn(target, scaffold_rules.AGENT_TARGET_MAP)
            self.assertNotIn(alias, scaffold_rules.AGENT_TARGET_MAP)

        selected, unknown = scaffold_rules.resolve_target_agents(
            "workbuddy,doubao,doubao-work,qwen-go,qwengo,qwenwork,kimi",
            self.test_dir,
        )
        self.assertEqual(unknown, [])
        self.assertEqual(selected, ["codebuddy", "agents"])

    def test_domestic_canonical_targets_inline_pointer_audit_eject(self):
        domestic_targets = ("codebuddy", "qoder", "qwen", "lingma", "comate", "iflow")

        # 1. Inline round-trip across all 6 domestic canonical targets
        proj_inline = self.test_dir / "inline"
        c_init, _o, e = QuietResult.run(
            scaffold_rules.main, ["init", "--dir", str(proj_inline), "--name", "cn-inline"]
        )
        self.assertEqual(c_init, 0, e)

        c_inj, _o, e = QuietResult.run(
            scaffold_rules.main,
            [
                "inject",
                "--dir", str(proj_inline),
                "--agents", ",".join(("agents",) + domestic_targets),
                "--strict",
            ],
        )
        self.assertEqual(c_inj, 0, e)

        for key in domestic_targets:
            dest = proj_inline / scaffold_rules.AGENT_TARGET_MAP[key]
            self.assertTrue(dest.is_file(), f"missing target file for {key}: {dest}")
            text = dest.read_text(encoding="utf-8")
            self.assertIn(scaffold_rules.DEFAULT_START_MARKER, text)
            self.assertIn(scaffold_rules.DEFAULT_END_MARKER, text)

        c_aud, oa, ea = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(proj_inline), "--strict"]
        )
        self.assertEqual(c_aud, 0, oa + ea)

        c_ej, _oe, ee = QuietResult.run(
            scaffold_rules.main,
            ["eject", "--dir", str(proj_inline), "--agents", ",".join(domestic_targets)],
        )
        self.assertEqual(c_ej, 0, ee)
        for key in domestic_targets:
            self.assertFalse((proj_inline / scaffold_rules.AGENT_TARGET_MAP[key]).exists())
        for pruned_dir in (".qoder", ".lingma", ".comate"):
            self.assertFalse((proj_inline / pruned_dir).exists())

        # 2. Pointer mode round-trip across all 6 domestic canonical targets
        proj_ptr = self.test_dir / "pointer"
        QuietResult.run(
            scaffold_rules.main, ["init", "--dir", str(proj_ptr), "--lang", "en", "--name", "cn-ptr"]
        )
        c_ptr, _op, ep = QuietResult.run(
            scaffold_rules.main,
            [
                "inject",
                "--dir", str(proj_ptr),
                "--agents", ",".join(("agents",) + domestic_targets),
                "--mode", "pointer",
                "--strict",
            ],
        )
        self.assertEqual(c_ptr, 0, ep)

        self.assertIn("[AGENTS.md](AGENTS.md)", (proj_ptr / "CODEBUDDY.md").read_text(encoding="utf-8"))
        self.assertIn("[AGENTS.md](../../AGENTS.md)", (proj_ptr / ".qoder/rules/project-rules.md").read_text(encoding="utf-8"))
        self.assertIn("[AGENTS.md](../../AGENTS.md)", (proj_ptr / ".comate/rules/project-rules.mdr").read_text(encoding="utf-8"))

        c_aud_ptr, oap, eap = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(proj_ptr), "--strict"]
        )
        self.assertEqual(c_aud_ptr, 0, oap + eap)

    def test_qoder_frontmatter_lifecycle_and_audit(self):
        QuietResult.run(scaffold_rules.main, ["init", "--dir", str(self.test_dir), "--name", "qoder-fm"])
        qoder_file = self.test_dir / ".qoder" / "rules" / "project-rules.md"

        # Auto-add trigger: always_on on create
        c_inj, _o, e = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "qoder", "--strict"]
        )
        self.assertEqual(c_inj, 0, e)
        text = qoder_file.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\ntrigger: always_on\n---\n\n"))
        self.assertTrue(scaffold_rules._has_valid_qoder_frontmatter(text))

        # Upgrade trigger: manual while preserving extra YAML keys and user notes
        qoder_file.write_text(
            "---\ndescription: Keep me\ntrigger: manual\n---\n\n# User Notes\n",
            encoding="utf-8",
        )
        c_aud_fail, out_fail, _ef = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "qoder"]
        )
        self.assertEqual(c_aud_fail, 1)
        self.assertIn("trigger: always_on", out_fail)

        c_inj2, _o2, e2 = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "qoder", "--strict"]
        )
        self.assertEqual(c_inj2, 0, e2)
        updated = qoder_file.read_text(encoding="utf-8")
        self.assertIn("description: Keep me", updated)
        self.assertIn("trigger: always_on", updated)
        self.assertIn("# User Notes", updated)

        c_aud_ok, out_ok, err_ok = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "qoder", "--strict"]
        )
        self.assertEqual(c_aud_ok, 0, out_ok + err_ok)

        # Eject with user notes keeps file; eject pure-frontmatter deletes file & prunes .qoder/
        QuietResult.run(scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "qoder"])
        self.assertTrue(qoder_file.is_file())
        self.assertIn("# User Notes", qoder_file.read_text(encoding="utf-8"))

        qoder_file.unlink()
        QuietResult.run(scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "qoder"])
        QuietResult.run(scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "qoder"])
        self.assertFalse(qoder_file.exists())
        self.assertFalse((self.test_dir / ".qoder").exists())

    def test_aliases_work_in_inject_eject_and_active_override(self):
        QuietResult.run(scaffold_rules.main, ["init", "--dir", str(self.test_dir), "--name", "alias-e2e"])

        c_inj, _o, e = QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "workbuddy,doubao,qwen-go", "--strict"],
        )
        self.assertEqual(c_inj, 0, e)
        self.assertTrue((self.test_dir / "CODEBUDDY.md").is_file())
        self.assertTrue((self.test_dir / "AGENTS.md").is_file())
        # Must not invent nonexistent files
        self.assertFalse((self.test_dir / "WORKBUDDY.md").exists())
        self.assertFalse((self.test_dir / "DOUBAO.md").exists())

        # Explicit env overrides accept aliases and canonicalize cleanly
        for alias, expected in (
            ("workbuddy", "codebuddy"),
            ("doubao", "agents"),
            ("doubao-work", "agents"),
            ("qwen-go", "agents"),
            ("qwengo", "agents"),
            ("qwenwork", "agents"),
            ("kimi", "agents"),
        ):
            with self.subTest(alias=alias):
                detected = scaffold_rules.detect_active_agents({"ACTIVE_AGENT": alias})
                self.assertEqual(len(detected), 1)
                self.assertEqual(detected[0][0], expected)
                self.assertIn(alias, detected[0][1])

        c_ej, _oe, ee = QuietResult.run(
            scaffold_rules.main,
            ["eject", "--dir", str(self.test_dir), "--agents", "workbuddy"],
        )
        self.assertEqual(c_ej, 0, ee)
        self.assertFalse((self.test_dir / "CODEBUDDY.md").exists())

    def test_domestic_runtime_env_terminal_process_and_disk_detection(self):
        env_cases = (
            ({"WORKBUDDY_AGENT": "1"}, "codebuddy"),
            ({"CODEBUDDY_AGENT": "1"}, "codebuddy"),
            ({"QODER_AGENT": "1"}, "qoder"),
            ({"QWEN_CODE": "1"}, "qwen"),
            ({"LINGMA_AGENT": "1"}, "lingma"),
            ({"COMATE_AGENT": "1"}, "comate"),
            ({"BAIDU_COMATE": "1"}, "comate"),
            ({"IFLOW_CLI": "1"}, "iflow"),
            ({"KIMI_CODE": "1"}, "agents"),
            ({"DOUBAO_WORK": "1"}, "agents"),
            ({"QWEN_GO": "1"}, "agents"),
            ({"QWENWORK_AGENT": "1"}, "agents"),
        )
        for env_map, expected in env_cases:
            with self.subTest(env=env_map):
                found = [a for a, _ in scaffold_rules.detect_active_agents(env_map)]
                self.assertEqual(found, [expected])

        # Terminal and askpass IDE markers
        for term, expected in (
            ("qoder", "qoder"),
            ("codebuddy", "codebuddy"),
            ("workbuddy", "codebuddy"),
            ("lingma", "lingma"),
            ("comate", "comate"),
        ):
            with self.subTest(term=term):
                self.assertEqual(
                    [a for a, _ in scaffold_rules.detect_active_agents({"TERM_PROGRAM": term})],
                    [expected],
                )
                self.assertEqual(
                    [
                        a
                        for a, _ in scaffold_rules.detect_active_agents(
                            {"VSCODE_GIT_ASKPASS_MAIN": f"/Applications/{term}.app/Contents/askpass.sh"}
                        )
                    ],
                    [expected],
                )

        # Ancestor process names, including qwen vs qwen-go disambiguation
        proc_cases = (
            ("workbuddy-cli", ["codebuddy"]),
            ("codebuddy", ["codebuddy"]),
            ("qoder", ["qoder"]),
            ("qwen-code", ["qwen"]),
            ("qwen", ["qwen"]),
            ("qwen-go", ["agents"]),
            ("qwengo", ["agents"]),
            ("qwenwork", ["agents"]),
            ("lingma-helper", ["lingma"]),
            ("comate", ["comate"]),
            ("iflow", ["iflow"]),
            ("kimi-cli", ["agents"]),
            ("doubao-work", ["agents"]),
        )
        for proc_name, expected in proc_cases:
            with self.subTest(proc=proc_name):
                found = [a for a, _ in scaffold_rules.detect_active_agents({}, proc_names=["bash", proc_name])]
                self.assertEqual(found, expected)

        # On-disk signatures for domestic tools
        sig_cases = (
            (".workbuddy", "codebuddy"),
            (".qoder", "qoder"),
            (".qwen", "qwen"),
            (".lingma", "lingma"),
            (".comate", "comate"),
            (".iflow", "iflow"),
            (".kimi-code", "agents"),
            (".doubao", "agents"),
            (".qwenwork", "agents"),
        )
        for marker, expected in sig_cases:
            with self.subTest(disk_marker=marker):
                d = self.test_dir / f"disk_{marker.strip('.')}"
                (d / marker).mkdir(parents=True)
                sigs = scaffold_rules.detect_agent_signatures(d)
                self.assertIn(expected, sigs)


class TestAdversarialAuditHardening(unittest.TestCase):
    """Regression suite for the v1.4.1 adversarial audit fixes (P0-P3)."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="proj_arch_harden_")).resolve()
        self.chmod_restore: list[tuple[Path, int]] = []

    def tearDown(self):
        for p, mode in reversed(self.chmod_restore):
            try:
                os.chmod(p, mode)
            except OSError:
                pass
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _init_project(self, target: Path | None = None, lang: str = "en") -> Path:
        root = target or self.test_dir
        code, _o, err = QuietResult.run(
            scaffold_rules.main,
            ["init", "--dir", str(root), "--lang", lang, "--name", "demo", "--purpose", "test service"],
        )
        self.assertEqual(code, 0, err)
        return root

    def _make_symlink(self, link_path: Path, target: Path | str, target_is_directory: bool = False) -> None:
        try:
            os.symlink(target, link_path, target_is_directory=target_is_directory)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Symlinks unavailable in test environment: {exc}")

    def test_resolve_within_rejects_windows_drive_rooted_backslash_and_null_byte(self):
        for bad in (
            "/etc/passwd",
            "\\Windows\\System32",
            "C:\\Users\\secret.md",
            "C:relative\\secret.md",
            "..\\escape.md",
            "foo\\..\\..\\escape.md",
            "bad\x00path.md",
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(scaffold_rules.RuleIOError):
                    scaffold_rules.resolve_within(self.test_dir, bad, "--constitution-path")

    def test_eject_symlink_safety_never_deletes_target_or_prunes_through_symlink_parent(self):
        self._init_project()
        # Case 1: symlinked leaf file -> eject deletes symlink only, keeps real target intact
        real_doc = self.test_dir / "docs" / "real-claude.md"
        scaffold_rules.write_text(
            real_doc,
            "<!-- RULES START -->\ninjected only\n<!-- RULES END -->\n",
        )
        claude_link = self.test_dir / "CLAUDE.md"
        self._make_symlink(claude_link, real_doc)
        code, _o, err = QuietResult.run(
            scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(code, 0, err)
        self.assertFalse(claude_link.exists() or claude_link.is_symlink())
        self.assertTrue(real_doc.is_file())
        self.assertTrue((self.test_dir / "docs").is_dir())

        # Case 2: symlinked parent directory (.cursor -> realdir) -> never deletes through symlinked parent
        real_dir = self.test_dir / "realdir"
        victim = real_dir / "rules" / "project-rules.mdc"
        scaffold_rules.write_text(
            victim,
            "---\nalwaysApply: true\n---\n\n<!-- RULES START -->\ninjected only\n<!-- RULES END -->\n",
        )
        cursor_link = self.test_dir / ".cursor"
        self._make_symlink(cursor_link, real_dir, target_is_directory=True)
        code2, _o2, err2 = QuietResult.run(
            scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "cursor"]
        )
        self.assertEqual(code2, 0, err2)
        self.assertTrue(cursor_link.is_symlink())
        self.assertTrue(real_dir.is_dir())
        self.assertTrue((real_dir / "rules").is_dir())

    def test_fence_aware_markers_and_lossless_repair(self):
        self._init_project()
        claude = self.test_dir / "CLAUDE.md"
        # Markers inside a fenced code block must NOT be treated as live boundary markers
        fenced_doc = (
            "# Team Docs\n\n"
            "```markdown\n"
            "<!-- RULES START -->\n"
            "example snippet\n"
            "<!-- RULES END -->\n"
            "```\n"
        )
        scaffold_rules.write_text(claude, fenced_doc)
        state, _ = scaffold_rules._extract_marker_block(fenced_doc)
        self.assertEqual(state, "none")

        code, _o, err = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(code, 0, err)
        updated = scaffold_rules.read_text(claude)
        self.assertIn("example snippet", updated)
        state2, _ = scaffold_rules._extract_marker_block(updated)
        self.assertEqual(state2, "ok")

        # Audit passes even with fenced example markers present
        code_a, out_a, err_a = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(code_a, 0, out_a + err_a)

        # Eject strips only the real block and preserves the fenced example snippet
        code_e, _oe, err_e = QuietResult.run(
            scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(code_e, 0, err_e)
        ejected = scaffold_rules.read_text(claude)
        self.assertIn("example snippet", ejected)
        self.assertEqual(scaffold_rules._extract_marker_block(ejected)[0], "none")

    def test_audit_enforces_cursor_mdc_frontmatter(self):
        self._init_project()
        code, _o, err = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "cursor"]
        )
        self.assertEqual(code, 0, err)
        mdc = self.test_dir / ".cursor" / "rules" / "project-rules.mdc"
        original = scaffold_rules.read_text(mdc)
        # Strip frontmatter -> audit MUST fail with exit 1
        body_only = original.split("---", 2)[2].lstrip()
        scaffold_rules.write_text(mdc, body_only)
        c_fail, out_fail, _e = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "cursor"]
        )
        self.assertEqual(c_fail, 1, out_fail)
        self.assertIn("alwaysApply: true", out_fail)

        # Empty frontmatter + inline comment + duplicate keys edge cases
        fixed_empty = scaffold_rules._ensure_mdc_frontmatter("---\n---\nbody\n")
        self.assertTrue(scaffold_rules._has_valid_mdc_frontmatter(fixed_empty))
        fixed_comment = scaffold_rules._ensure_mdc_frontmatter("---\nalwaysApply: false # keep\n---\nbody\n")
        self.assertIn("# keep", fixed_comment)
        self.assertTrue(scaffold_rules._has_valid_mdc_frontmatter(fixed_comment))
        fixed_dup = scaffold_rules._ensure_mdc_frontmatter(
            "---\nalwaysApply: false\nalwaysApply: true\n---\nbody\n"
        )
        self.assertEqual(fixed_dup.count("alwaysApply:"), 1)
        self.assertTrue(scaffold_rules._has_valid_mdc_frontmatter(fixed_dup))

    def test_qoder_frontmatter_edge_cases_always_apply_empty_quoted_comments_and_custom_eject(self):
        self._init_project()
        qpath = self.test_dir / ".qoder" / "rules" / "project-rules.md"

        # Empty frontmatter, quoted trigger + comment, duplicate keys
        self.assertTrue(scaffold_rules._has_valid_qoder_frontmatter(
            scaffold_rules._ensure_qoder_frontmatter("---\n---\nbody\n")
        ))
        q_comment = scaffold_rules._ensure_qoder_frontmatter('---\ntrigger: "always_on" # keep\n---\nbody\n')
        self.assertIn("# keep", q_comment)
        self.assertTrue(scaffold_rules._has_valid_qoder_frontmatter(q_comment))
        q_dup = scaffold_rules._ensure_qoder_frontmatter("---\ntrigger: manual\ntrigger: always_on\n---\nbody\n")
        self.assertEqual(q_dup.count("trigger:"), 1)
        self.assertTrue(scaffold_rules._has_valid_qoder_frontmatter(q_dup))

        # Pure alwaysApply: true -> untouched by inject, valid in audit, cleanly deleted by eject
        scaffold_rules.write_text(qpath, "---\nalwaysApply: true\n---\n")
        c_inj, _o, err = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "qoder"]
        )
        self.assertEqual(c_inj, 0, err)
        self.assertIn("alwaysApply: true", scaffold_rules.read_text(qpath))
        c_aud, out_a, err_a = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "qoder", "--strict"]
        )
        self.assertEqual(c_aud, 0, out_a + err_a)
        c_ej, _oe, err_e = QuietResult.run(
            scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "qoder"]
        )
        self.assertEqual(c_ej, 0, err_e)
        self.assertFalse(qpath.exists())

        # Custom frontmatter only (description + trigger) -> preserved after eject
        scaffold_rules.write_text(qpath, "---\ndescription: Custom Qoder rule\ntrigger: always_on\n---\n")
        QuietResult.run(scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "qoder"])
        QuietResult.run(scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "qoder"])
        self.assertTrue(qpath.is_file())
        self.assertIn("Custom Qoder rule", scaffold_rules.read_text(qpath))

    def test_null_byte_and_permission_error_exit_2_cleanly(self):
        self._init_project()
        c_null, _o, e_null = QuietResult.run(
            scaffold_rules.main,
            ["validate", "--dir", str(self.test_dir), "--constitution-path", "bad\x00.md"],
        )
        self.assertEqual(c_null, 2)
        self.assertIn("null byte", e_null)

        if os.name == "posix" and os.geteuid() != 0:
            locked = self.test_dir / "locked_dir"
            locked.mkdir()
            (locked / "app.py").write_text("x = 1\n", encoding="utf-8")
            self.chmod_restore.append((locked, 0o755))
            os.chmod(locked, 0o000)
            c_inv, _oi, e_inv = QuietResult.run(
                scaffold_rules.main, ["inventory", "--dir", str(locked)]
            )
            self.assertEqual(c_inv, 2)
            self.assertTrue(e_inv.strip())

    def test_inject_and_eject_prevalidation_atomicity_and_empty_eject(self):
        self._init_project()
        # Regular file occupying .cursor ancestor -> injecting claude,cursor must fail BEFORE writing CLAUDE.md
        scaffold_rules.write_text(self.test_dir / ".cursor", "blocker file\n")
        c_inj, _o, err = QuietResult.run(
            scaffold_rules.main, ["inject", "--dir", str(self.test_dir), "--agents", "claude,cursor"]
        )
        self.assertEqual(c_inj, 2)
        self.assertIn("regular file", err)
        self.assertFalse((self.test_dir / "CLAUDE.md").exists())

        # Empty --agents on eject returns exit 1
        c_ej, _oe, ee = QuietResult.run(
            scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", " , "]
        )
        self.assertEqual(c_ej, 1)
        self.assertIn("No agent targets specified", ee)

        # Unknown key on eject lists aliases
        c_ej2, _oe2, ee2 = QuietResult.run(
            scaffold_rules.main, ["eject", "--dir", str(self.test_dir), "--agents", "bogus"]
        )
        self.assertEqual(c_ej2, 1)
        self.assertIn("aliases:", ee2)

    def test_multiline_html_comment_and_inline_code_link_audit(self):
        self._init_project()
        claude = self.test_dir / "CLAUDE.md"
        # Multi-line HTML comment + inline `<!--` must NOT swallow subsequent broken link
        scaffold_rules.write_text(
            claude,
            "# Notes\n\n<!-- multi\nline comment -->\n\nUse `<!--` syntax.\n\n[broken](missing.md)\n",
        )
        c1, out1, _e1 = QuietResult.run(
            scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "claude"]
        )
        self.assertEqual(c1, 1, out1)
        self.assertIn("missing.md", out1)

        # @john.doe is NOT an import; @rules/custom.mdr IS an import; backslash/drive/null rejected
        self.assertIsNone(scaffold_rules._AT_IMPORT_RE.search("@john.doe"))
        self.assertIsNotNone(scaffold_rules._AT_IMPORT_RE.search("@rules/custom.mdr"))
        for bad_line in (
            "[win](C:/Windows/win.ini)",
            "[bs](docs\\file.md)",
            "[nul](a%00b.md)",
            "@/etc/passwd",
            "@missing.mdr",
        ):
            with self.subTest(bad_line=bad_line):
                scaffold_rules.write_text(claude, f"# Notes\n\n{bad_line}\n")
                cb, ob, _eb = QuietResult.run(
                    scaffold_rules.main, ["audit", "--dir", str(self.test_dir), "--agents", "claude"]
                )
                self.assertEqual(cb, 1, f"{bad_line} should fail audit: {ob}")

    def test_askpass_positives_negatives_and_qwen_go_process_names(self):
        for bad in (
            "/home/cursor/vscode/askpass.sh",
            "/opt/cursor-theme/askpass.sh",
            "/users/alice-cursor.exe",
        ):
            self.assertEqual(
                scaffold_rules.detect_active_agents({"VSCODE_GIT_ASKPASS_MAIN": bad}, proc_names=[]),
                [],
                bad,
            )
        for var, good in (
            ("VSCODE_GIT_ASKPASS_MAIN", "/usr/share/cursor/resources/app/askpass.sh"),
            ("VSCODE_GIT_ASKPASS_MAIN", "/snap/cursor/current/resources/app/askpass.sh"),
            ("VSCODE_GIT_ASKPASS_MAIN", "C:\\Program Files\\Cursor\\Cursor.exe"),
            ("VSCODE_GIT_ASKPASS_NODE", "/Applications/Cursor.app/Contents/Frameworks/node"),
        ):
            found = [
                a for a, _ in scaffold_rules.detect_active_agents({var: good}, proc_names=[])
            ]
            self.assertEqual(found, ["cursor"], f"{var}={good}")

        for proc in ("qwen_go", "qwen-work", "qwen_work"):
            found = [a for a, _ in scaffold_rules.detect_active_agents({}, proc_names=[proc])]
            self.assertEqual(found, ["agents"], proc)

    def test_pointer_mode_computes_relative_path_and_strict_with_aliases(self):
        self._init_project()
        # Inject pointer mode with aliases workbuddy (-> codebuddy) and kimi (-> agents) + cursor (nested)
        c_inj, _o, err = QuietResult.run(
            scaffold_rules.main,
            [
                "inject",
                "--dir",
                str(self.test_dir),
                "--agents",
                "kimi,workbuddy,cursor",
                "--mode",
                "pointer",
                "--strict",
            ],
        )
        self.assertEqual(c_inj, 0, err)
        self.assertTrue((self.test_dir / "CODEBUDDY.md").is_file())
        cursor_text = scaffold_rules.read_text(self.test_dir / ".cursor" / "rules" / "project-rules.mdc")
        self.assertIn("../../AGENTS.md", cursor_text)

        # Audit using aliases must pass strictly
        c_aud, out_a, err_a = QuietResult.run(
            scaffold_rules.main,
            ["audit", "--dir", str(self.test_dir), "--agents", "workbuddy,kimi,cursor", "--strict"],
        )
        self.assertEqual(c_aud, 0, out_a + err_a)

    def test_detect_signatures_leaf_files_file_vs_dir_and_fail_if_empty_with_active_agent(self):
        # Leaf-file signatures detected for windsurf, trae, continue, lingma, comate
        for agent, rel in (
            ("windsurf", ".windsurf/rules/project-rules.md"),
            ("trae", ".trae/rules/project_rules.md"),
            ("continue", ".continue/prompts/project-rules.md"),
            ("lingma", ".lingma/rules/project-rules.md"),
            ("comate", ".comate/rules/project-rules.mdr"),
        ):
            sub = self.test_dir / f"leaf_{agent}"
            scaffold_rules.write_text(sub / rel, "# rule\n")
            sigs = scaffold_rules.detect_agent_signatures(sub)
            self.assertIn(agent, sigs)
            self.assertIn(rel, sigs[agent])

        # Negative file-vs-dir checks: directory named CLAUDE.md is NOT a claude file signature;
        # regular file named .cursor is NOT a cursor dir signature
        neg = self.test_dir / "neg_sig"
        (neg / "CLAUDE.md").mkdir(parents=True)
        scaffold_rules.write_text(neg / ".cursor", "not a dir\n")
        neg_sigs = scaffold_rules.detect_agent_signatures(neg)
        self.assertNotIn("claude", neg_sigs)
        self.assertNotIn("cursor", neg_sigs)

        # detect --fail-if-empty exits 0 when an active runtime agent is present
        empty_dir = self.test_dir / "empty_active"
        empty_dir.mkdir()
        with mock.patch.dict(os.environ, {"ACTIVE_AGENT": "workbuddy"}, clear=True):
            c_det, _od, _ed = QuietResult.run(
                scaffold_rules.main, ["detect", "--dir", str(empty_dir), "--fail-if-empty"]
            )
            self.assertEqual(c_det, 0)
            c_ao, o_ao, _ea = QuietResult.run(
                scaffold_rules.main, ["detect", "--dir", str(empty_dir), "--active-only"]
            )
            self.assertEqual(c_ao, 0)
            self.assertEqual(o_ao.strip(), "codebuddy")

    def test_audit_catches_escaping_parent_symlink_in_default_scan(self):
        self._init_project()
        outside = Path(tempfile.mkdtemp(prefix="proj_arch_outside_")).resolve()
        try:
            self._make_symlink(self.test_dir / ".cursor", outside, target_is_directory=True)
            c_aud, _o, err = QuietResult.run(
                scaffold_rules.main, ["audit", "--dir", str(self.test_dir)]
            )
            self.assertEqual(c_aud, 2)
            self.assertIn("outside", err)
        finally:
            shutil.rmtree(outside, ignore_errors=True)

    def test_validate_ignores_placeholders_in_code_blocks_inline_code_and_html_comments(self):
        self._init_project()
        const = self.test_dir / ".specify" / "memory" / "constitution.md"
        scaffold_rules.write_text(
            const,
            "# Constitution\n\n"
            "Version change: 1.0.0\n\n"
            "## Core Principles\n\n"
            "### Modular Architecture\n"
            "- Code MUST isolate domain logic.\n"
            "- Rationale: keeps tests fast.\n\n"
            "Ignore inline `[FAKE_INLINE_SLOT]` and comment <!-- [FAKE_COMMENT_SLOT] -->.\n\n"
            "```text\n[FAKE_FENCED_SLOT]\n```\n",
        )
        c_val, out_v, err_v = QuietResult.run(
            scaffold_rules.main, ["validate", "--dir", str(self.test_dir)]
        )
        self.assertEqual(c_val, 0, out_v + err_v)

    def test_init_single_pass_template_rendering_prevents_placeholder_chaining(self):
        c, _o, err = QuietResult.run(
            scaffold_rules.main,
            [
                "init",
                "--dir",
                str(self.test_dir),
                "--lang",
                "en",
                "--name",
                "[PROJECT_PURPOSE_SUMMARY]",
                "--purpose",
                "REAL_PURPOSE",
            ],
        )
        self.assertEqual(c, 0, err)
        const_text = scaffold_rules.read_text(self.test_dir / ".specify" / "memory" / "constitution.md")
        self.assertIn("[PROJECT_PURPOSE_SUMMARY]", const_text)
        self.assertEqual(const_text.count("REAL_PURPOSE"), 1)

    def test_dry_run_byte_accuracy_for_qoder_and_comate(self):
        self._init_project()
        c_dry, out_dry, err_dry = QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "qoder,comate", "--dry-run"],
        )
        self.assertEqual(c_dry, 0, err_dry)
        c_apply, _oa, err_a = QuietResult.run(
            scaffold_rules.main,
            ["inject", "--dir", str(self.test_dir), "--agents", "qoder,comate"],
        )
        self.assertEqual(c_apply, 0, err_a)
        qbytes = (self.test_dir / ".qoder" / "rules" / "project-rules.md").stat().st_size
        cbytes = (self.test_dir / ".comate" / "rules" / "project-rules.mdr").stat().st_size
        self.assertIn(f"(0 -> {qbytes} bytes", out_dry)
        self.assertIn(f"(0 -> {cbytes} bytes", out_dry)

    def test_inventory_recognizes_domestic_agent_files_and_dirs(self):
        self._init_project()
        for rel in (
            "CODEBUDDY.md",
            ".qoder/rules/project-rules.md",
            "QWEN.md",
            ".lingma/rules/project-rules.md",
            ".comate/rules/project-rules.mdr",
            "IFLOW.md",
        ):
            scaffold_rules.write_text(self.test_dir / rel, "# rule\n")
        for d in (".workbuddy", ".kimi-code", ".doubao", ".qwenwork"):
            (self.test_dir / d).mkdir(parents=True, exist_ok=True)
        c_inv, out_inv, err_inv = QuietResult.run(
            scaffold_rules.main, ["inventory", "--dir", str(self.test_dir), "--json"]
        )
        self.assertEqual(c_inv, 0, err_inv)
        report = json.loads(out_inv)
        ctx_agents = {entry["agent"] for entry in report["context_files"]}
        self.assertTrue({"codebuddy", "qoder", "qwen", "lingma", "comate", "iflow"}.issubset(ctx_agents))
        on_disk = report["on_disk_tools"]
        for expected in ("codebuddy", "qoder", "qwen", "lingma", "comate", "iflow", "agents"):
            self.assertIn(expected, on_disk)


if __name__ == "__main__":
    unittest.main()


