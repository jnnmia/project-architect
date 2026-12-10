#!/usr/bin/env python3
"""Project Architect Scaffolder and Rule Injector.

Pure Python 3 standard library implementation for bootstrapping project rules,
managing the project constitution, and injecting rules into multi-agent context files.

Exit codes:
    0  Success.
    1  Rule-level failure: validation errors, missing constitution file, audit
       failures (broken links, marker corruption, missing alwaysApply: true in
       .mdc or trigger: always_on in Qoder rules, sync drift, invalid --agents,
       or --strict warnings), no principles extracted under --strict (or missing
       unmanaged AGENTS.md under --mode pointer --strict), an unknown agent key,
       or `detect --fail-if-empty` finding neither tool signatures nor an active
       runtime agent (or no active agent under `--active-only`).
    2  I/O or usage failure: missing/non-directory `--dir`, unreadable or
       unwritable file/directory, directory-where-file-expected collision on
       init/inject/eject, missing asset template, symlink loop or path escaping
       the project root (including null bytes / Windows drive prefixes),
       non-UTF-8 file, or invalid CLI flags / missing required `--agents`.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path
from typing import NamedTuple

DEFAULT_START_MARKER = "<!-- RULES START -->"
DEFAULT_END_MARKER = "<!-- RULES END -->"


class RuleIOError(Exception):
    """Raised when a context file cannot be read or written as UTF-8 text."""


def normalise_newlines(text: str) -> str:
    """Collapse CRLF and lone CR into LF so output is platform-independent."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _safe_resolve(path: Path) -> Path:
    """Resolve a path, converting OSError / symlink-loop RuntimeError / null bytes to RuleIOError."""
    try:
        return path.resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise RuleIOError(f"Cannot resolve path {path}: {exc}") from exc


def _safe_exists(path: Path) -> bool:
    """Check path existence, converting PermissionError / unexpected OSError to RuleIOError."""
    try:
        return path.exists()
    except (OSError, ValueError) as exc:
        raise RuleIOError(f"Cannot access {path}: {exc}") from exc


def _safe_is_file(path: Path) -> bool:
    """Check regular file, converting PermissionError / unexpected OSError to RuleIOError."""
    try:
        return path.is_file()
    except (OSError, ValueError) as exc:
        raise RuleIOError(f"Cannot inspect {path}: {exc}") from exc


def _safe_is_dir(path: Path) -> bool:
    """Check directory, converting PermissionError / unexpected OSError to RuleIOError."""
    try:
        return path.is_dir()
    except (OSError, ValueError) as exc:
        raise RuleIOError(f"Cannot inspect {path}: {exc}") from exc


def _safe_iterdir(path: Path) -> list[Path]:
    """List sorted directory entries, converting OSError / PermissionError to RuleIOError."""
    try:
        return sorted(path.iterdir(), key=lambda p: p.name)
    except OSError as exc:
        raise RuleIOError(f"Cannot list directory {path}: {exc}") from exc


def _safe_stat_size(path: Path) -> int:
    """Return byte size, converting OSError to RuleIOError."""
    try:
        return path.stat().st_size
    except OSError as exc:
        raise RuleIOError(f"Cannot stat {path}: {exc}") from exc


def _safe_mkdir(path: Path) -> None:
    """Create directory tree, converting OSError to RuleIOError."""
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise RuleIOError(f"Cannot create directory {path}: {exc}") from exc


def _safe_unlink(path: Path) -> None:
    """Unlink a file, converting OSError to RuleIOError."""
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        raise RuleIOError(f"Cannot delete {path}: {exc}") from exc


def _is_symlink_or_junction(path: Path) -> bool:
    """Return True if path is a symlink or Windows NTFS junction, raising RuleIOError on access errors."""
    try:
        if path.is_symlink():
            return True
    except OSError as exc:
        raise RuleIOError(f"Cannot inspect {path}: {exc}") from exc
    is_junction = getattr(os.path, "isjunction", None)
    if is_junction is not None:
        try:
            return bool(is_junction(path))
        except OSError as exc:
            raise RuleIOError(f"Cannot inspect {path}: {exc}") from exc
    return False


def read_text(source: Path | str) -> str:
    """Read a file as UTF-8 text, stripping any BOM, with LF-only newlines.

    Decoding is strict: a file that is not valid UTF-8 (for example a
    CP936-encoded file saved by a legacy Windows editor) raises RuleIOError
    instead of a bare UnicodeDecodeError traceback.
    """
    path = Path(source)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        # Windows reports opening a directory as [Errno 13] Permission denied,
        # which sends people hunting for ACLs instead of noticing the typo.
        if isinstance(exc, IsADirectoryError) or _safe_is_dir(path):
            raise RuleIOError(f"Cannot read {path}: it is a directory, not a file.") from None
        raise RuleIOError(f"Cannot read {path}: {exc}") from exc

    try:
        # utf-8-sig transparently drops a leading BOM and is a no-op without one.
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise RuleIOError(
            f"{path} is not valid UTF-8 (offending byte at offset {exc.start}). "
            "Re-save the file as UTF-8 and retry."
        ) from exc

    return normalise_newlines(text)


def write_text(destination: Path, text: str) -> None:
    """Write UTF-8 text with explicit LF newlines, never platform-native ones.

    Passing newline="\\n" is what keeps Windows output byte-identical to Linux
    output; without it Python rewrites every \\n as \\r\\n on Windows.
    """
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with open(destination, "w", encoding="utf-8", newline="\n") as f:
            f.write(normalise_newlines(text))
    except OSError as exc:
        # Read-only files, full disks and permissions must surface as a clean
        # error code, not an OSError traceback past the exit-code contract.
        if isinstance(exc, IsADirectoryError) or _safe_is_dir(destination):
            raise RuleIOError(f"Cannot write {destination}: it is a directory.") from exc
        raise RuleIOError(f"Cannot write {destination}: {exc}") from exc


def _chase_symlinks(path: Path) -> Path:
    """Resolve symlink chains including dangling targets (fixes Windows Python 3.9 Path.resolve)."""
    curr = Path(path.anchor) if path.anchor else Path(".")
    pending = list(path.parts[1:] if path.anchor else path.parts)
    hops = 0
    while pending:
        part = pending.pop(0)
        if part in ("", "."):
            continue
        if part == "..":
            curr = curr.parent
            continue
        nxt = curr / part
        if _is_symlink_or_junction(nxt):
            hops += 1
            if hops > 40:
                raise RuleIOError(f"Cannot resolve path {path}: symlink loop detected.")
            try:
                raw_target = os.readlink(nxt)
            except OSError as exc:
                raise RuleIOError(f"Cannot read symlink {nxt}: {exc}") from exc
            if raw_target.startswith("\\\\?\\UNC\\"):
                raw_target = "\\\\" + raw_target[8:]
            elif raw_target.startswith("\\\\?\\"):
                raw_target = raw_target[4:]
            target_path = Path(raw_target)
            if target_path.anchor:
                if target_path.drive or not curr.drive:
                    curr = Path(target_path.anchor)
                else:
                    curr = Path(curr.drive + target_path.anchor)
                pending = list(target_path.parts[1:]) + pending
            else:
                pending = list(target_path.parts) + pending
        else:
            curr = nxt
    return _safe_resolve(curr)


def _is_windows_or_absolute_relpath(raw: str) -> bool:
    """Return True if raw uses POSIX root, Windows drive/root prefixes, or native anchors."""
    if not raw:
        return False
    if "\x00" in raw:
        return True
    if raw.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", raw):
        return True
    candidate = Path(raw)
    return bool(
        candidate.is_absolute()
        or candidate.anchor
        or candidate.drive
        or candidate.root
    )


def _render_template(template: str, replacements: Mapping[str, str]) -> str:
    """Substitute template placeholders in a single pass so replacement values never chain."""
    if not replacements:
        return template
    pattern = re.compile("|".join(re.escape(k) for k in replacements))
    return pattern.sub(lambda match: replacements[match.group(0)], template)


def resolve_within(root: Path, relative: str, flag: str) -> Path:
    """Resolve a project-relative path, rejecting absolutes, drive prefixes, '..', and escaping symlinks.

    `root` must already be resolved by the caller: on a network share every
    resolve() costs several round-trips, and re-resolving a path we just
    resolved is pure waste.
    """
    if "\x00" in relative:
        raise RuleIOError(f"{flag} contains an invalid null byte in path '{relative!r}'.")

    if _is_windows_or_absolute_relpath(relative):
        raise RuleIOError(
            f"{flag} must stay inside the project root ({root}), "
            f"but '{relative}' is an absolute or rooted path."
        )

    parts = [p for p in relative.replace("\\", "/").split("/") if p not in ("", ".")]
    if ".." in parts:
        raise RuleIOError(
            f"{flag} must stay inside the project root ({root}), "
            f"but '{relative}' climbs out of it."
        )

    joined = root.joinpath(*parts) if parts else root
    curr = root
    has_symlink = False
    for part in parts:
        curr = curr / part
        if _is_symlink_or_junction(curr):
            has_symlink = True
            break

    if not has_symlink:
        return joined

    resolved = _chase_symlinks(joined)
    try:
        resolved.relative_to(root)
    except ValueError:
        raise RuleIOError(
            f"{flag} resolves to {resolved}, outside the project root {root}."
        ) from None
    return resolved


AGENT_TARGET_MAP: dict[str, str] = {
    "agents": "AGENTS.md",
    "claude": "CLAUDE.md",
    "copilot": ".github/copilot-instructions.md",
    "gemini": "GEMINI.md",
    "cursor": ".cursor/rules/project-rules.mdc",
    "windsurf": ".windsurf/rules/project-rules.md",
    "trae": ".trae/rules/project_rules.md",
    "cline": ".clinerules",
    "continue": ".continue/prompts/project-rules.md",
    "codebuddy": "CODEBUDDY.md",
    "qoder": ".qoder/rules/project-rules.md",
    "qwen": "QWEN.md",
    "lingma": ".lingma/rules/project-rules.md",
    "comate": ".comate/rules/project-rules.mdr",
    "iflow": "IFLOW.md",
}

# Friendly aliases for agents that share an official project instruction file
# (e.g. WorkBuddy shares CODEBUDDY.md; Doubao Work, QwenWork/Qwen Go, and Kimi Code CLI use AGENTS.md).
AGENT_ALIASES: dict[str, str] = {
    "workbuddy": "codebuddy",
    "doubao": "agents",
    "doubao-work": "agents",
    "qwen-go": "agents",
    "qwengo": "agents",
    "qwenwork": "agents",
    "kimi": "agents",
}

# On-disk evidence that a project actually uses a given tool. Used only by
# `detect`, which never writes anything: the scan is evidence to drive a
# question to the user, never a substitute for their consent. Most specific
# signatures come first so the reported evidence is the most telling one.
AGENT_SIGNATURES: dict[str, tuple[str, ...]] = {
    "agents": ("AGENTS.md", ".kimi-code", ".doubao", ".qwenwork"),
    "claude": ("CLAUDE.md", ".claude"),
    "copilot": (".github/copilot-instructions.md",),
    "gemini": ("GEMINI.md", ".gemini"),
    "cursor": (".cursor/rules/project-rules.mdc", ".cursor/rules", ".cursor", ".cursorrules"),
    "windsurf": (".windsurf/rules/project-rules.md", ".windsurf/rules", ".windsurf"),
    "trae": (".trae/rules/project_rules.md", ".trae/rules", ".trae"),
    "cline": (".clinerules", ".cline"),
    "continue": (".continue/prompts/project-rules.md", ".continue/prompts", ".continue"),
    "codebuddy": ("CODEBUDDY.md", ".codebuddy", ".workbuddy"),
    "qoder": (".qoder/rules/project-rules.md", ".qoder/rules", ".qoder"),
    "qwen": ("QWEN.md", ".qwen"),
    "lingma": (".lingma/rules/project-rules.md", ".lingma/rules", ".lingma"),
    "comate": (".comate/rules/project-rules.mdr", ".comate/rules", ".comate"),
    "iflow": ("IFLOW.md", ".iflow"),
}

FILE_ONLY_SIGNATURES: frozenset[str] = frozenset({
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    "CODEBUDDY.md",
    "QWEN.md",
    "IFLOW.md",
    ".clinerules",
    ".github/copilot-instructions.md",
    ".cursor/rules/project-rules.mdc",
    ".cursorrules",
    ".windsurf/rules/project-rules.md",
    ".trae/rules/project_rules.md",
    ".continue/prompts/project-rules.md",
    ".qoder/rules/project-rules.md",
    ".lingma/rules/project-rules.md",
    ".comate/rules/project-rules.mdr",
})

# Environment variable indicators for active runtime agents.
# Maps each agent key to environment variable names that indicate the agent
# is currently executing the process or session.
ACTIVE_AGENT_INDICATORS: dict[str, tuple[str, ...]] = {
    "agents": (
        "ANTIGRAVITY_AGENT",
        "ANTIGRAVITY_CLI",
        "ANTIGRAVITY_SESSION",
        "ANTIGRAVITY_TRACE_ID",
        "ANTIGRAVITY_APP_DATA_DIR",
        "ANTIGRAVITY_PROJECT_ID",
        "CODEX_SANDBOX",
        "CODEX_THREAD_ID",
        "CODEX_CLI",
        "CODEX_CI",
        "OPENAI_CODEX",
        "KIMI_CODE",
        "KIMI_CODE_HOME",
        "KIMI_CLI",
        "DOUBAO_WORK",
        "DOUBAO_AGENT",
        "DOUBAO_WORK_SESSION_ID",
        "QWEN_GO",
        "QWENGO_AGENT",
        "QWENWORK_AGENT",
        "QWENWORK_SESSION_ID",
        "QWENWORK_HOME",
    ),
    "claude": (
        "CLAUDE_CODE",
        "CLAUDECODE",
        "CLAUDE_PROJECT_DIR",
        "CLAUDE_SHELL",
        "CLAUDE_ENTRYPOINT",
        "CLAUDE_CODE_ENTRYPOINT",
        "CLAUDE_CODE_SESSION_ID",
        "ANTHROPIC_CLAUDE_CODE",
    ),
    "cursor": (
        "CURSOR_AGENT",
        "CURSOR_TRACE_ID",
        "CURSOR_VERSION",
        "CURSOR_CLI",
        "CURSOR_SESSION_ID",
    ),
    "gemini": (
        "GEMINI_CLI",
        "GEMINI_CODE_ASSIST",
        "GEMINI_PROJECT_DIR",
        "GEMINI_SYSTEM_MD",
        "GOOGLE_GEMINI_CLI",
    ),
    "windsurf": (
        "WINDSURF_AGENT",
        "WINDSURF_VERSION",
        "WINDSURF_SESSION_ID",
    ),
    "trae": (
        "TRAE_AGENT",
        "TRAE_VERSION",
        "TRAE_SESSION_ID",
    ),
    "cline": (
        "CLINE_AGENT",
        "ROO_CODE_AGENT",
    ),
    "continue": (
        "CONTINUE_AGENT",
        "CONTINUE_DEVELOPMENT",
    ),
    "copilot": (
        "GITHUB_COPILOT",
        "COPILOT_AGENT",
        "GH_COPILOT",
        "GITHUB_COPILOT_CLI",
        "COPILOT_CLI",
    ),
    "codebuddy": (
        "CODEBUDDY_AGENT",
        "CODEBUDDY_CODE",
        "CODEBUDDY_CLI",
        "CODEBUDDY_SESSION_ID",
        "CODEBUDDY_VERSION",
        "WORKBUDDY_AGENT",
        "WORKBUDDY_SESSION_ID",
        "WORKBUDDY_VERSION",
        "WORKBUDDY_CLI",
    ),
    "qoder": (
        "QODER_AGENT",
        "QODER_CLI",
        "QODER_VERSION",
        "QODER_SESSION_ID",
    ),
    "qwen": (
        "QWEN_CODE",
        "QWEN_CODE_CLI",
        "QWEN_CLI",
        "QWEN_CODE_SESSION_ID",
    ),
    "lingma": (
        "LINGMA_AGENT",
        "LINGMA_IDE",
        "LINGMA_VERSION",
        "LINGMA_SESSION_ID",
    ),
    "comate": (
        "COMATE_AGENT",
        "COMATE_IDE",
        "COMATE_VERSION",
        "COMATE_SESSION_ID",
        "BAIDU_COMATE",
    ),
    "iflow": (
        "IFLOW_CLI",
        "IFLOW_AGENT",
        "IFLOW_SESSION_ID",
        "IFLOW_HOME",
    ),
}

ACTIVE_AGENT_PROCESS_PATTERNS: dict[str, re.Pattern[str]] = {
    "agents": re.compile(r"^(?:antigravity|codex|kimi|doubao|qwen[-_.]?(?:go|work)|qianwen)(?:$|[-_.\s])"),
    "claude": re.compile(r"^claude(?:$|[-_.\s])"),
    "cursor": re.compile(r"^cursor(?:$|[-_.\s])"),
    "gemini": re.compile(r"^gemini(?:$|[-_.\s])"),
    "windsurf": re.compile(r"^windsurf(?:$|[-_.\s])"),
    "trae": re.compile(r"^trae(?:$|[-_.\s])"),
    "cline": re.compile(r"^cline(?:$|[-_.\s])"),
    "copilot": re.compile(r"^copilot(?:$|[-_.\s])"),
    "codebuddy": re.compile(r"^(?:codebuddy|workbuddy)(?:$|[-_.\s])"),
    "qoder": re.compile(r"^qoder(?:$|[-_.\s])"),
    "qwen": re.compile(r"^qwen(?![-_.]?(?:go|work)(?:$|[-_.\s]))(?:$|[-_.\s])"),
    "lingma": re.compile(r"^lingma(?:$|[-_.\s])"),
    "comate": re.compile(r"^comate(?:$|[-_.\s])"),
    "iflow": re.compile(r"^iflow(?:$|[-_.\s])"),
}

IDE_TERMINAL_TARGET_MAP: dict[str, str] = {
    "cursor": "cursor",
    "windsurf": "windsurf",
    "trae": "trae",
    "qoder": "qoder",
    "codebuddy": "codebuddy",
    "workbuddy": "codebuddy",
    "lingma": "lingma",
    "comate": "comate",
}


def _env_is_truthy(env: Mapping[str, str], var: str) -> bool:
    """Return True if an environment variable is set to an active non-falsey value."""
    val = env.get(var, "").strip()
    if not val:
        return False
    return val.lower() not in ("0", "false", "no", "off", "none")


def _detect_ancestor_process_names() -> list[str]:
    """Walk parent process chain on Linux /proc and return ancestor process names."""
    if not sys.platform.startswith("linux"):
        return []
    names: list[str] = []
    seen: set[int] = set()
    pid = os.getppid()
    while pid > 1 and pid not in seen and len(names) < 16:
        seen.add(pid)
        stat_path = Path(f"/proc/{pid}/stat")
        try:
            if not stat_path.is_file():
                break
            raw = stat_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            break
        rparen = raw.rfind(")")
        lparen = raw.find("(")
        if lparen == -1 or rparen == -1 or rparen <= lparen:
            break
        comm = raw[lparen + 1 : rparen].strip().lower()
        if comm:
            names.append(comm)
        rest = raw[rparen + 2 :].split()
        if len(rest) < 2:
            break
        try:
            pid = int(rest[1])
        except ValueError:
            break
    return names


def _askpass_matches_ide(lowered: str, ide: str) -> bool:
    """Return True if an askpass env string points to an IDE binary/installation rather than a username."""
    escaped = re.escape(ide)
    pattern = (
        rf"(?:^|[/\\\s])(?:\.{escaped}(?:-server)?\b|{escaped}\.app\b|{escaped}\.exe\b|{escaped}-helper\b)"
        rf"|(?:^|[/\\\s-])--?helper={escaped}\b"
        rf"|[/\\](?:applications|programs|program files(?: \(x86\))?|share|snap|opt|bin)[/\\]{escaped}(?:$|[/\\\s.])"
        rf"|[/\\]{escaped}[/\\]resources[/\\]app[/\\]"
    )
    return bool(re.search(pattern, lowered))


def detect_active_agents(
    env: Mapping[str, str] | None = None,
    *,
    inspect_processes: bool | None = None,
    proc_names: list[str] | None = None,
) -> list[tuple[str, str]]:
    """Detect AI agent tools currently active in the execution runtime.

    Returns a list of (agent_key, reason) tuples.
    Checks explicit environment overrides first (short-circuiting), then
    dedicated runtime environment variables, terminal/IDE markers, and
    ancestor processes.
    """
    use_live_env = env is None
    env_map: Mapping[str, str] = os.environ if use_live_env else env
    should_inspect_procs = use_live_env if inspect_processes is None else inspect_processes

    # 1. Explicit override environment variables (must short-circuit)
    for var in ("ACTIVE_AGENT", "CURRENT_AGENT", "AGENT_TOOL"):
        val = env_map.get(var, "").strip().lower()
        if val == "none":
            return []
        canonical = AGENT_ALIASES.get(val, val)
        if canonical in AGENT_TARGET_MAP:
            suffix = f" (alias '{val}')" if canonical != val else ""
            return [(canonical, f"explicit override via env '{var}'{suffix}")]

    results: list[tuple[str, str]] = []
    seen: set[str] = set()

    def _add(agent: str, reason: str) -> None:
        if agent in AGENT_TARGET_MAP and agent not in seen:
            seen.add(agent)
            results.append((agent, reason))

    # 2. Dedicated runtime environment variables
    for agent, vars_list in ACTIVE_AGENT_INDICATORS.items():
        for var in vars_list:
            if _env_is_truthy(env_map, var):
                _add(agent, f"environment variable '{var}'")
                break

    # 3. Terminal emulator and IDE markers
    for var in ("TERMINAL_EMULATOR", "TERM_PROGRAM"):
        raw_val = env_map.get(var, "").strip()
        lowered = raw_val.lower()
        target_agent = IDE_TERMINAL_TARGET_MAP.get(lowered)
        if target_agent:
            _add(target_agent, f"terminal emulator '{raw_val}'")

    for var in ("VSCODE_GIT_ASKPASS_EXTRA_ARGS", "VSCODE_GIT_ASKPASS_MAIN", "VSCODE_GIT_ASKPASS_NODE"):
        lowered = env_map.get(var, "").lower()
        if not lowered:
            continue
        for ide, target_agent in IDE_TERMINAL_TARGET_MAP.items():
            if _askpass_matches_ide(lowered, ide):
                _add(target_agent, f"IDE marker '{var}' containing '{ide}'")

    # 4. Ancestor process inspection (Linux /proc)
    candidate_procs = (
        proc_names
        if proc_names is not None
        else (_detect_ancestor_process_names() if should_inspect_procs else [])
    )
    for raw_proc_name in candidate_procs:
        proc_name = raw_proc_name.strip().lower()
        if not proc_name:
            continue
        for agent, pattern in ACTIVE_AGENT_PROCESS_PATTERNS.items():
            if pattern.match(proc_name):
                _add(agent, f"ancestor process '{proc_name}'")

    return results


def detect_active_agent(
    env: Mapping[str, str] | None = None,
    *,
    inspect_processes: bool | None = None,
    proc_names: list[str] | None = None,
) -> tuple[str | None, str]:
    """Return the primary active agent (agent_key, reason) or (None, reason)."""
    agents = detect_active_agents(
        env,
        inspect_processes=inspect_processes,
        proc_names=proc_names,
    )
    if agents:
        return agents[0]
    return (None, "no active agent environment detected")




def _split_yaml_value_and_comment(raw_rest: str) -> tuple[str, str]:
    """Split a YAML scalar suffix into (normalized_value, trailing_comment_suffix)."""
    m = re.match(r"^(.*?)([ \t]*#.*)$", raw_rest)
    if m:
        val_part, comment_part = m.group(1), m.group(2)
    else:
        val_part, comment_part = raw_rest, ""
    return val_part.strip().strip("\"'").lower(), comment_part


def _ensure_mdc_frontmatter(text: str) -> str:
    """Ensure Cursor .mdc files start with YAML frontmatter containing top-level alwaysApply: true."""
    trimmed = text.lstrip("\r\n")
    lines = trimmed.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                fm_lines = lines[1:i]
                updated_fm: list[str] = []
                last_apply_idx: int | None = None
                for idx, line in enumerate(fm_lines):
                    if re.match(r"^alwaysApply[ \t]*:", line):
                        last_apply_idx = idx
                for idx, line in enumerate(fm_lines):
                    m = re.match(r"^(alwaysApply[ \t]*:)(.*)$", line)
                    if m:
                        if idx != last_apply_idx:
                            continue
                        val, comment = _split_yaml_value_and_comment(m.group(2))
                        if val != "true":
                            updated_fm.append(f"{m.group(1).rstrip()} true{comment}")
                        else:
                            updated_fm.append(line)
                    else:
                        updated_fm.append(line)
                if last_apply_idx is None:
                    updated_fm.append("alwaysApply: true")
                trailing = "\n" if text.endswith("\n") else ""
                return "\n".join(["---", *updated_fm, *lines[i:]]) + trailing
    return f"---\nalwaysApply: true\n---\n\n{text.lstrip()}"


def _has_valid_mdc_frontmatter(text: str) -> bool:
    """Return True if .mdc text begins with valid YAML frontmatter enabling top-level alwaysApply: true."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            last_val: str | None = None
            for fm_line in lines[1:i]:
                m = re.match(r"^alwaysApply[ \t]*:(.*)$", fm_line)
                if m:
                    last_val, _ = _split_yaml_value_and_comment(m.group(1))
            return last_val == "true"
    return False


def _ensure_qoder_frontmatter(text: str) -> str:
    """Ensure Qoder .qoder/rules/*.md files start with YAML frontmatter enabling always-on loading."""
    trimmed = text.lstrip("\r\n")
    lines = trimmed.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                fm_lines = lines[1:i]
                last_trigger_idx: int | None = None
                last_apply_val: str | None = None
                for idx, line in enumerate(fm_lines):
                    if re.match(r"^trigger[ \t]*:", line):
                        last_trigger_idx = idx
                    m_aa = re.match(r"^alwaysApply[ \t]*:(.*)$", line)
                    if m_aa:
                        last_apply_val, _ = _split_yaml_value_and_comment(m_aa.group(1))
                if last_trigger_idx is None and last_apply_val == "true":
                    trailing = "\n" if text.endswith("\n") else ""
                    return "\n".join(lines) + trailing
                updated_fm: list[str] = []
                for idx, line in enumerate(fm_lines):
                    m = re.match(r"^(trigger[ \t]*:)(.*)$", line)
                    if m:
                        if idx != last_trigger_idx:
                            continue
                        val, comment = _split_yaml_value_and_comment(m.group(2))
                        if val != "always_on":
                            updated_fm.append(f"{m.group(1).rstrip()} always_on{comment}")
                        else:
                            updated_fm.append(line)
                    else:
                        updated_fm.append(line)
                if last_trigger_idx is None:
                    updated_fm.append("trigger: always_on")
                trailing = "\n" if text.endswith("\n") else ""
                return "\n".join(["---", *updated_fm, *lines[i:]]) + trailing
    return f"---\ntrigger: always_on\n---\n\n{text.lstrip()}"


def _has_valid_qoder_frontmatter(text: str) -> bool:
    """Return True if Qoder rule text begins with valid YAML frontmatter enabling always-on loading."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            last_trigger: str | None = None
            last_apply: str | None = None
            for fm_line in lines[1:i]:
                m_tr = re.match(r"^trigger[ \t]*:(.*)$", fm_line)
                if m_tr:
                    last_trigger, _ = _split_yaml_value_and_comment(m_tr.group(1))
                m_aa = re.match(r"^alwaysApply[ \t]*:(.*)$", fm_line)
                if m_aa:
                    last_apply, _ = _split_yaml_value_and_comment(m_aa.group(1))
            if last_trigger is not None:
                return last_trigger == "always_on"
            return last_apply == "true"
    return False


class _MarkerEvent(NamedTuple):
    kind: str  # "start" or "end"
    start_offset: int
    end_offset: int


def _find_marker_lines(
    text: str,
    start_marker: str,
    end_marker: str,
) -> list[_MarkerEvent]:
    """Find standalone marker lines outside fenced code blocks."""
    events: list[_MarkerEvent] = []
    offset = 0
    in_fence = False
    fence_char = ""
    fence_len = 0

    for line in text.splitlines(keepends=True):
        line_len = len(line)
        m = re.match(r"^[ \t]*(`{3,}|~{3,})(.*)$", line.rstrip("\r\n"))
        if m:
            marker, info = m.group(1), m.group(2)
            if not in_fence:
                if marker[0] not in info:
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len and not info.strip():
                in_fence = False
                fence_char = ""
                fence_len = 0
        if not in_fence:
            stripped = line.strip()
            if stripped == start_marker:
                events.append(_MarkerEvent("start", offset, offset + line_len))
            elif stripped == end_marker:
                events.append(_MarkerEvent("end", offset, offset + line_len))
        offset += line_len

    return events


def _append_block_with_sep(prefix: str, block: str) -> str:
    """Join content and block with at most one blank line between them."""
    sep = "" if (not prefix or prefix.endswith("\n\n")) else ("\n" if prefix.endswith("\n") else "\n\n")
    return prefix + sep + block


def _plan_marker_section(
    file_path: Path,
    start_marker: str,
    end_marker: str,
    section_content: str,
    is_mdc: bool = False,
    is_qoder: bool = False,
) -> tuple[str, str]:
    """Compute (action, new_content) for upserting a marker block losslessly."""
    block = f"{start_marker}\n{section_content.strip()}\n{end_marker}\n"
    action = "update"

    if _safe_exists(file_path):
        content = read_text(file_path)
        events = _find_marker_lines(content, start_marker, end_marker)

        if not events:
            new_content = _append_block_with_sep(content, block)
        elif len(events) == 2 and events[0].kind == "start" and events[1].kind == "end":
            new_content = content[: events[0].start_offset] + block + content[events[1].end_offset :]
        else:
            # Lossless repair: keep all prose outside complete marker pairs; strip stray markers only.
            open_starts: list[_MarkerEvent] = []
            complete_pairs: list[tuple[int, int]] = []
            stray_lines: list[tuple[int, int]] = []

            for ev in events:
                if ev.kind == "start":
                    open_starts.append(ev)
                else:
                    if open_starts:
                        st = open_starts.pop()
                        complete_pairs.append((st.start_offset, ev.end_offset))
                    else:
                        stray_lines.append((ev.start_offset, ev.end_offset))
            for st in open_starts:
                stray_lines.append((st.start_offset, st.end_offset))

            # Filter out nested ranges contained within an outer complete pair
            complete_pairs.sort()
            outer_pairs: list[tuple[int, int]] = []
            for s, e in complete_pairs:
                if outer_pairs and s >= outer_pairs[-1][0] and e <= outer_pairs[-1][1]:
                    continue
                outer_pairs.append((s, e))

            filtered_strays: list[tuple[int, int]] = [
                (s, e)
                for s, e in stray_lines
                if not any(ps <= s and e <= pe for ps, pe in outer_pairs)
            ]

            edits: list[tuple[int, int, str]] = []
            inserted = False
            for s, e in outer_pairs:
                if not inserted:
                    edits.append((s, e, block))
                    inserted = True
                else:
                    edits.append((s, e, ""))
            for s, e in filtered_strays:
                edits.append((s, e, ""))
            edits.sort(key=lambda item: item[0])

            pieces: list[str] = []
            cursor = 0
            for s, e, rep in edits:
                pieces.append(content[cursor:s])
                pieces.append(rep)
                cursor = e
            pieces.append(content[cursor:])
            rebuilt = "".join(pieces)

            new_content = rebuilt if inserted else _append_block_with_sep(rebuilt, block)
    else:
        new_content = block
        action = "create"

    if is_mdc:
        new_content = _ensure_mdc_frontmatter(new_content)
    elif is_qoder:
        new_content = _ensure_qoder_frontmatter(new_content)

    return action, new_content


def _upsert_marker_section(
    file_path: Path,
    start_marker: str,
    end_marker: str,
    section_content: str,
    is_mdc: bool = False,
    is_qoder: bool = False,
) -> str:
    """Insert or replace content between markers. Returns 'create' or 'update'."""
    action, new_content = _plan_marker_section(
        file_path, start_marker, end_marker, section_content, is_mdc, is_qoder
    )
    write_text(file_path, new_content)
    return action


def _plan_eject_marker_section(
    file_path: Path,
    start_marker: str,
    end_marker: str,
    is_mdc: bool = False,
    is_qoder: bool = False,
) -> tuple[str, str, bool]:
    """Compute (action, new_content, should_delete) for removing a standalone marker block."""
    if not _safe_is_file(file_path):
        return "skip", "", False

    content = read_text(file_path)
    events = _find_marker_lines(content, start_marker, end_marker)

    if not events:
        return "skip", content, False

    if not (len(events) == 2 and events[0].kind == "start" and events[1].kind == "end"):
        return "corrupted", content, False

    before = content[: events[0].start_offset].rstrip()
    after = content[events[1].end_offset :].lstrip()

    if before and after:
        new_content = before + "\n\n" + after
    elif before:
        new_content = before + "\n"
    elif after:
        new_content = after
    else:
        new_content = ""

    stripped_residual = new_content.strip()
    if is_mdc:
        fm_match = re.match(
            r"^---[ \t]*\r?\n[ \t]*alwaysApply[ \t]*:[ \t]*true[ \t]*(?:#.*)?\r?\n---[ \t]*$",
            stripped_residual,
        )
        if fm_match or not stripped_residual:
            return "delete", "", True
    elif is_qoder:
        fm_match = re.match(
            r"^---[ \t]*\r?\n[ \t]*(?:trigger[ \t]*:[ \t]*['\"]?always_on['\"]?|alwaysApply[ \t]*:[ \t]*['\"]?true['\"]?)[ \t]*(?:#.*)?\r?\n---[ \t]*$",
            stripped_residual,
        )
        if fm_match or not stripped_residual:
            return "delete", "", True

    if not stripped_residual:
        return "delete", "", True

    return "update", new_content, False


def _load_asset_template(template_name: str) -> str:
    """Load a template from the sibling assets/templates directory.

    Templates are resolved relative to this script, which works for every
    supported layout: the development checkout, an `npx skills` install, and a
    skillhub install (e.g. skills/project-architect__skillhub). A source tree
    that is missing assets/ is reported with actionable guidance rather than a
    bare FileNotFoundError.
    """
    script_dir = Path(__file__).resolve().parent
    template_path = script_dir.parent / "assets" / "templates" / template_name
    if not template_path.is_file():
        raise RuleIOError(
            f"Template not found: {template_path}. "
            "This tool must run from a skill directory that contains both "
            "'scripts/' and 'assets/templates/'. If the skill was copied "
            "partially, re-install it with 'npx skills add jnnmia/project-architect'."
        )
    return read_text(template_path)


def cmd_init(args: argparse.Namespace) -> int:
    """Initialize project constitution and specification templates."""
    target_dir = _safe_resolve(Path(args.dir))
    # A typo in --dir would otherwise scaffold into a brand new directory tree
    # without saying anything. Creating the target is legitimate; doing it
    # silently is not, so the action is always reported.
    created_root = not _safe_is_dir(target_dir)
    _safe_mkdir(target_dir)
    if created_root:
        print(f"[NOTICE] Target directory did not exist; created: {target_dir}")

    lang = getattr(args, "lang", "zh") or "zh"
    project_name = args.name or target_dir.name
    default_purpose = "Engineered software project" if lang == "en" else "工程化软件项目"
    purpose = args.purpose or default_purpose

    mem_dir = resolve_within(target_dir, ".specify/memory", "--dir")
    _safe_mkdir(mem_dir)
    constitution_file = resolve_within(target_dir, ".specify/memory/constitution.md", "--dir")
    if _safe_is_dir(constitution_file):
        raise RuleIOError(f"Cannot write {constitution_file}: it is a directory, not a file.")

    const_tmpl_name = "constitution-template.en.md" if lang == "en" else "constitution-template.md"
    if _safe_exists(constitution_file) and not args.force:
        print(f"[SKIP] Constitution file already exists: {constitution_file}")
    else:
        template = _load_asset_template(const_tmpl_name)
        rendered = _render_template(
            template,
            {"[PROJECT_NAME]": project_name, "[PROJECT_PURPOSE_SUMMARY]": purpose},
        )
        write_text(constitution_file, rendered)
        print(f"[CREATED] Constitution initialized at: {constitution_file}")

    templates_dir = resolve_within(target_dir, "templates", "--dir")
    _safe_mkdir(templates_dir)

    for tmpl in ["plan-template.md", "spec-template.md", "tasks-template.md"]:
        out_path = resolve_within(target_dir, f"templates/{tmpl}", "--dir")
        if _safe_is_dir(out_path):
            raise RuleIOError(f"Cannot write {out_path}: it is a directory, not a file.")
        if _safe_exists(out_path) and not args.force:
            print(f"[SKIP] Template already exists: {out_path}")
        else:
            content = _load_asset_template(tmpl)
            write_text(out_path, content)
            print(f"[CREATED] Template copied to: {out_path}")

    # Ensure baseline AGENTS.md exists (L0 router entry; never overwrites user edits)
    agents_file = resolve_within(target_dir, "AGENTS.md", "--dir")
    if _safe_is_dir(agents_file):
        raise RuleIOError(f"Cannot write {agents_file}: it is a directory, not a file.")
    agents_tmpl_name = "agents-template.en.md" if lang == "en" else "agents-template.md"
    if not _safe_exists(agents_file):
        agents_tmpl = _load_asset_template(agents_tmpl_name)
        baseline_agents = _render_template(
            agents_tmpl,
            {"[PROJECT_NAME]": project_name, "[PROJECT_PURPOSE_SUMMARY]": purpose},
        )
        write_text(agents_file, baseline_agents)
        print(f"[CREATED] Baseline AGENTS.md created at: {agents_file}")
    else:
        print(f"[SKIP] Baseline AGENTS.md already exists: {agents_file}")

    print("\n[SUCCESS] Project rule scaffolding complete.")
    return 0


PRINCIPLES_SECTION_PATTERN = re.compile(
    r"^##\s+.*(?:core\s+principles?|principles?|核心原则|核心规范|底线规则|ground\s+rules)",
    re.IGNORECASE,
)
METADATA_SECTION_PATTERN = re.compile(
    r"^##\s+.*(?:overview|workflow|checkpoint|impact\s+report|template|概览|简介|流程|卡点|模板|目录)",
    re.IGNORECASE,
)
RATIONALE_LINE_PATTERN = re.compile(
    r"^[*_~`#\s]*(?:rationale\b|架构理由|选型理由|设计理由|设计说明|说明|原因|背景)",
    re.IGNORECASE,
)


def extract_principles(
    content: str,
    max_rule_len: int = 200,
    *,
    warn_on_truncate: bool = True,
) -> list[tuple[str, list[str]]]:
    """Extract principles and their normative rules from markdown constitution content.

    Resiliently handles:
    - Roman numerals (I., II., VI., X., etc.)
    - Arabic numerals (1., 2., etc.)
    - Chinese numerals (原则一, 一、, etc.)
    - Plain titles without numbers
    - Scoped extraction to '## Core Principles' section if present
    - Filtering out rationales and non-principle metadata sections
    """
    lines = content.splitlines()

    # 1. Determine principle section scope
    start_idx = 0
    end_idx = len(lines)
    has_principles_header = False

    for i, raw_line in enumerate(lines):
        line = raw_line.strip()
        if PRINCIPLES_SECTION_PATTERN.match(line):
            start_idx = i + 1
            has_principles_header = True
            break

    if has_principles_header:
        for i in range(start_idx, len(lines)):
            line = lines[i].strip()
            # Stop at the next major section (level 1 or 2 heading)
            if re.match(r"^#{1,2}\s+", line) and not line.startswith("###"):
                end_idx = i
                break
        scoped_lines = lines[start_idx:end_idx]
    else:
        # If no explicit Principles section header, use lines excluding known metadata sections
        scoped_lines = []
        in_metadata_section = False
        for raw_line in lines:
            line = raw_line.strip()
            if METADATA_SECTION_PATTERN.match(line):
                in_metadata_section = True
            elif line.startswith("## "):
                in_metadata_section = False

            if not in_metadata_section:
                scoped_lines.append(raw_line)

    # 2. Extract subsections and rules
    principles_data: list[tuple[str, list[str]]] = []
    current_title: str | None = None
    current_rules: list[str] = []

    for raw_line in scoped_lines:
        line = raw_line.strip()
        # Detect principle heading (level 3 or level 4 heading)
        header_match = re.match(r"^(?:###|####)\s+(.+)$", line)
        if header_match:
            title_candidate = header_match.group(1).strip()
            if RATIONALE_LINE_PATTERN.match(title_candidate) or re.match(r"^(?:overview|workflow|checkpoint|概览|流程|卡点)", title_candidate, re.IGNORECASE):
                continue

            if current_title:
                principles_data.append((current_title, current_rules))
            current_title = title_candidate
            current_rules = []
            continue

        # Detect bullet rule under current principle
        if current_title:
            bullet_match = re.match(r"^(?:[-*+]|\d+\.)\s+(.+)$", line)
            if bullet_match:
                rule_text = bullet_match.group(1).strip()
                if RATIONALE_LINE_PATTERN.match(rule_text):
                    continue
                if max_rule_len > 0 and len(rule_text) > max_rule_len:
                    if warn_on_truncate:
                        truncated_at = current_title or "untitled"
                        print(
                            f"[WARN] A rule under '{truncated_at}' exceeds {max_rule_len} characters and "
                            "was truncated. Keep summary rules short; leave the detail in "
                            "the constitution itself.",
                            file=sys.stderr,
                        )
                    rule_text = rule_text[:max_rule_len] if max_rule_len <= 3 else rule_text[: max_rule_len - 3] + "..."
                current_rules.append(rule_text)

    if current_title:
        principles_data.append((current_title, current_rules))

    if not principles_data:
        principles_data = _extract_principles_loose(
            lines, max_rule_len=max_rule_len, warn_on_truncate=warn_on_truncate
        )

    return principles_data



def _extract_principles_loose(
    lines: list[str],
    max_rule_len: int = 200,
    *,
    warn_on_truncate: bool = True,
) -> list[tuple[str, list[str]]]:
    """Fallback pass for two authoring styles the strict parser cannot see.

    The strict parser requires '### <Title>' subsections. Real constitutions
    are also written as:

        ## Core Principles
        - Rule one MUST hold.

    (bullets sitting directly under the principles heading), or as

        ## I. Layering
        - ...
        ## II. Tests
        - ...

    (whole sections at level 2). Both used to yield zero principles, which in
    turn produced a stub rule summary instead of the actual rules. Level 2
    headings are used as the group titles; metadata sections are skipped, and
    groups without a single rule are dropped.
    """
    principles: list[tuple[str, list[str]]] = []
    current_title: str | None = None
    current_rules: list[str] = []

    for raw_line in lines:
        line = raw_line.strip()

        header_match = re.match(r"^##\s+(.+)$", line)
        if header_match:
            title_candidate = header_match.group(1).strip()
            if current_title is not None and current_rules:
                principles.append((current_title, current_rules))
            current_title = title_candidate
            current_rules = []
            if METADATA_SECTION_PATTERN.match(line) or RATIONALE_LINE_PATTERN.match(title_candidate):
                current_title = None
            continue

        if current_title is not None:
            bullet_match = re.match(r"^(?:[-*+]|\d+\.)\s+(.+)$", line)
            if bullet_match and not RATIONALE_LINE_PATTERN.match(bullet_match.group(1)):
                rule_text = bullet_match.group(1).strip()
                if max_rule_len > 0 and len(rule_text) > max_rule_len:
                    if warn_on_truncate:
                        truncated_at = current_title or "untitled"
                        print(
                            f"[WARN] A rule under '{truncated_at}' exceeds {max_rule_len} characters and "
                            "was truncated. Keep summary rules short; leave the detail in "
                            "the constitution itself.",
                            file=sys.stderr,
                        )
                    rule_text = rule_text[:max_rule_len] if max_rule_len <= 3 else rule_text[: max_rule_len - 3] + "..."
                current_rules.append(rule_text)

    if current_title is not None and current_rules:
        principles.append((current_title, current_rules))

    # The document title and any heading already consumed are not principles.
    return [(title, rules) for title, rules in principles if rules]



def detect_agent_signatures(target_dir: Path) -> dict[str, list[str]]:
    """Return {agent_key: [existing signature paths]} for the target project.

    Read-only by design. An empty result is a normal outcome, not a failure:
    a brand-new project carries no signatures at all, which is precisely when
    the caller must ask the user instead of guessing.
    """
    detected: dict[str, list[str]] = {}
    for agent, signatures in AGENT_SIGNATURES.items():
        hits: list[str] = []
        for sig in signatures:
            raw = target_dir / sig
            if _safe_exists(raw) or _is_symlink_or_junction(raw):
                resolved = resolve_within(target_dir, sig, "--dir")
                if sig in FILE_ONLY_SIGNATURES:
                    if _safe_is_file(resolved):
                        hits.append(sig)
                elif _safe_is_dir(resolved):
                    hits.append(sig)
        if hits:
            detected[agent] = hits
    return detected


def cmd_detect(args: argparse.Namespace) -> int:
    """Report which AI tools a project shows evidence of using. Writes nothing."""
    target_dir = _safe_resolve(Path(args.dir))
    if not _safe_is_dir(target_dir):
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    active_agents = detect_active_agents()
    active_keys = [agent for agent, _ in active_agents]
    primary_agent = active_agents[0][0] if active_agents else None

    if getattr(args, "active_only", False):
        if primary_agent:
            print(primary_agent)
            return 0
        print("none")
        return 1 if getattr(args, "fail_if_empty", False) else 0

    detected = detect_agent_signatures(target_dir)

    if active_agents:
        print(f"Active runtime agent : {active_agents[0][0]} ({active_agents[0][1]})")
        for extra_agent, extra_reason in active_agents[1:]:
            print(f"Additional runtime   : {extra_agent} ({extra_reason})")
    else:
        print("Active runtime agent : none (no active agent environment detected)")
    print(f"Scanning {target_dir} for AI tool signatures\n")
    agent_width = max(9, max(len(a) for a in AGENT_TARGET_MAP))
    for agent in AGENT_TARGET_MAP:
        hits = detected.get(agent)
        if hits:
            print(f"  [FOUND]     {agent:<{agent_width}} <- {', '.join(hits)}")
        else:
            print(f"  [no trace]  {agent:<{agent_width}} (nothing on disk)")

    if not detected:
        # Not a failure of the tool: a brand-new project legitimately has no
        # traces. Calling it [FAIL] told people something was broken when the
        # only correct action is to go and ask.
        if active_keys:
            print(
                f"\n[NOTICE] No supported AI tool signature found on disk, though active runtime "
                f"agent(s) detected: {', '.join(active_keys)}.\n"
                "         Evidence only, not consent - ask the user which tools "
                "they use, and do NOT inject into everything.",
                file=sys.stderr,
            )
        else:
            print(
                "\n[NOTICE] No supported AI tool signature found. This project is either "
                "brand new or uses tools this skill does not know about.\n"
                "         Nothing here to base a decision on - ask the user which tools "
                "they use, and do NOT inject into everything.",
                file=sys.stderr,
            )
        if getattr(args, "fail_if_empty", False) and not active_keys:
            return 1
        suggested_keys = list(dict.fromkeys(["agents"] + active_keys)) if active_keys else []
    else:
        print(
            f"\n[SUCCESS] Found traces of {len(detected)} tool(s): {', '.join(detected)}"
        )
        print(
            "Evidence only, not consent: confirm with the user which of these they actually\n"
            "use before injecting, and never add a tool they did not mention."
        )
        suggested_keys = list(dict.fromkeys(list(detected.keys()) + active_keys))

    # Hand the next command over instead of making people reconstruct it from
    # the README. --agents still has to be edited down to the confirmed subset;
    # that edit is the whole point of the confirm step.
    next_agents = ",".join(suggested_keys) if suggested_keys else "agents"
    print("\nNext step, once the user has confirmed the subset:")
    print(f"  python scripts/scaffold_rules.py inject \\")
    print(f"    --dir \"{target_dir}\" --agents \"{next_agents}\" --strict")
    print(
        "  Add --dry-run first to preview the change without writing anything."
    )
    return 0


SUMMARY_LABELS: dict[str, dict[str, object]] = {
    "en": {
        "heading": "## Project Governance & Principles (Automated)",
        "source": "Rules Source of Truth:",
        "invariants": "### Core Architectural & Quality Invariants:",
        "empty_rule": "- (Refer to constitution for detailed rules)",
        "fallback": "- Refer to rules document for binding MUST/SHOULD principles.",
        "checkpoints": "### Engineering Checkpoints:",
        "checkpoint_items": [
            "1. Verify proposed plans against core project rules.",
            "2. Maintain automated test coverage for critical business logic.",
            "3. Keep rule updates within boundary markers without overwriting custom configurations.",
        ],
    },
    "zh": {
        "heading": "## 项目治理与核心原则（自动生成）",
        "source": "规则事实源：",
        "invariants": "### 核心架构与质量不变量：",
        "empty_rule": "- （详细规则见宪法原文）",
        "fallback": "- 绑定性 MUST / SHOULD 原则见规则文档。",
        "checkpoints": "### 工程卡点：",
        "checkpoint_items": [
            "1. 方案推进前 MUST 对照项目核心规则自检。",
            "2. 核心业务逻辑 MUST 保持自动化测试覆盖。",
            "3. 规则更新 MUST 只落在边界标记内，不得覆盖自定义配置。",
        ],
    },
}


def contains_cjk(text: str) -> bool:
    return any("一" <= ch <= "鿿" for ch in text)


def summary_language(principles_data: list[tuple[str, list[str]]], content: str) -> str:
    """Match the generated block's language to the constitution's language.

    The rules themselves come from the user's constitution and are copied
    verbatim; only the surrounding labels are ours. Hardcoding English labels
    left a Chinese project with an English-framed block inside its own
    Chinese rules file.
    """
    if principles_data:
        sample = " ".join(title + " " + " ".join(rules) for title, rules in principles_data)
    else:
        sample = content
    return "zh" if contains_cjk(sample) else "en"


def resolve_target_agents(
    agents_arg: str,
    target_dir: Path,
    env: Mapping[str, str] | None = None,
    *,
    include_default_agents: bool = True,
) -> tuple[list[str], list[str]]:
    """Resolve comma-separated agent string, expanding 'auto' and 'current'.

    Returns (selected_agents, unknown_agents).
    """
    raw_keys = [
        AGENT_ALIASES.get(tok, tok)
        for tok in (a.strip().lower() for a in agents_arg.split(",") if a.strip())
    ]
    has_auto = "auto" in raw_keys
    has_current = "current" in raw_keys

    if has_auto or has_current:
        active_pairs = detect_active_agents(env=env)
        active_keys = [agent for agent, _ in active_pairs]
        disk_keys = list(detect_agent_signatures(target_dir).keys()) if has_auto else []
        default_prefix = ["agents"] if include_default_agents else []

        auto_targets = list(dict.fromkeys(default_prefix + active_keys + disk_keys))
        current_targets = list(dict.fromkeys(default_prefix + active_keys))

        if has_auto:
            if not active_keys and not disk_keys:
                if include_default_agents:
                    print(
                        "[WARN] No active runtime agent or on-disk tool signature detected; "
                        "'--agents auto' falls back to 'agents' only.",
                        file=sys.stderr,
                    )
                else:
                    print(
                        "[WARN] No active runtime agent or on-disk tool signature detected; "
                        "'--agents auto' resolved to no targets.",
                        file=sys.stderr,
                    )
            auto_display = ", ".join(auto_targets) if auto_targets else "(none)"
            print(f"[AUTO-DETECT] Expanded '--agents auto' to: {auto_display}")

        if has_current:
            if not active_keys:
                if include_default_agents:
                    print(
                        "[WARN] No active runtime agent detected; '--agents current' falls back to 'agents' only.",
                        file=sys.stderr,
                    )
                else:
                    print(
                        "[WARN] No active runtime agent detected; '--agents current' resolved to no targets.",
                        file=sys.stderr,
                    )
            current_display = ", ".join(current_targets) if current_targets else "(none)"
            print(f"[AUTO-DETECT] Expanded '--agents current' to: {current_display}")

        expanded_keys: list[str] = []
        for key in raw_keys:
            if key == "auto":
                expanded_keys.extend(auto_targets)
            elif key == "current":
                expanded_keys.extend(current_targets)
            else:
                expanded_keys.append(key)
        raw_keys = expanded_keys

    selected_agents = list(dict.fromkeys(raw_keys))
    unknown_agents = [a for a in selected_agents if a not in AGENT_TARGET_MAP]
    return selected_agents, unknown_agents


def build_summary_content(
    content: str,
    constitution_path: str,
    max_rule_len: int = 200,
    *,
    warn_on_truncate: bool = True,
) -> tuple[str, list[tuple[str, list[str]]], str]:
    """Render the automated governance summary block from constitution text.

    Returns (summary_content, principles_data, lang). Shared by inject and audit
    so drift detection compares against the exact bytes inject produces.
    """
    principles_data = extract_principles(
        content, max_rule_len=max_rule_len, warn_on_truncate=warn_on_truncate
    )
    lang = summary_language(principles_data, content)
    labels = SUMMARY_LABELS[lang]

    summary_lines = [
        str(labels["heading"]),
        f"{labels['source']} `{constitution_path}`",
        "",
        str(labels["invariants"]),
    ]

    if principles_data:
        for title, rules in principles_data:
            summary_lines.append(f"#### {title}")
            for r in rules:
                summary_lines.append(f"- {r}")
            if not rules:
                summary_lines.append(str(labels["empty_rule"]))
    else:
        summary_lines.append(str(labels["fallback"]))

    summary_lines.extend(["", str(labels["checkpoints"])])
    summary_lines.extend(str(item) for item in labels["checkpoint_items"])  # type: ignore[union-attr]

    return "\n".join(summary_lines), principles_data, lang


def _format_md_destination(dest: str) -> str:
    """Wrap a markdown link destination in <...> if it contains spaces, parens, or angles."""
    if any(ch.isspace() or ch in "()<>" for ch in dest):
        safe = dest.replace("<", "%3C").replace(">", "%3E")
        return f"<{safe}>"
    return dest


def build_pointer_content(
    agent: str,
    dest_file: Path,
    target_dir: Path,
    const_file: Path,
    constitution_path: str,
    lang: str,
) -> str:
    """Render a lightweight pointer block referencing AGENTS.md as L0 hub."""
    rel_agents_raw = os.path.relpath(
        target_dir / AGENT_TARGET_MAP["agents"], dest_file.parent
    ).replace("\\", "/")
    if agent == "claude":
        return f"@{rel_agents_raw}"
    if agent == "gemini":
        if "/" not in rel_agents_raw and not rel_agents_raw.startswith("."):
            return f"@./{rel_agents_raw}"
        return f"@{rel_agents_raw}"

    rel_agents = _format_md_destination(rel_agents_raw)
    rel_const = _format_md_destination(
        os.path.relpath(const_file, dest_file.parent).replace("\\", "/")
    )
    if lang == "zh":
        return (
            "## 项目治理入口（指针模式）\n"
            f"开始任何设计或编码前，MUST 先阅读根目录路由与规则入口：[AGENTS.md]({rel_agents})"
            f"（规则事实源：[`{constitution_path}`]({rel_const})）。"
        )
    return (
        "## Project Governance Entry (Pointer Mode)\n"
        "Before planning or coding, you MUST read the root routing and governance entry: "
        f"[AGENTS.md]({rel_agents}) (Rules Source of Truth: [`{constitution_path}`]({rel_const}))."
    )


def _validate_target_ancestors(target_dir: Path, rel_path: str) -> None:
    """Reject regular-file ancestor collisions cleanly before dry-run planning or writing."""
    parts = [p for p in rel_path.replace("\\", "/").split("/") if p]
    curr = target_dir
    for part in parts[:-1]:
        curr = curr / part
        if _safe_is_file(curr):
            raise RuleIOError(
                f"Cannot create parent directory {curr}: path exists as a regular file."
            )


def _print_unknown_agents(unknown_agents: list[str]) -> None:
    """Report every rejected agent key together with the full supported list and aliases."""
    for agent in unknown_agents:
        print(
            f"[ERROR] Unknown agent key: '{agent}'. "
            f"Supported: {', '.join(AGENT_TARGET_MAP)} (aliases: {', '.join(AGENT_ALIASES)})",
            file=sys.stderr,
        )


def cmd_inject(args: argparse.Namespace) -> int:
    """Inject constitution summary or L0 pointers into specified agent context files."""
    target_dir = _safe_resolve(Path(args.dir))
    if not _safe_is_dir(target_dir):
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    const_file = resolve_within(target_dir, args.constitution_path, "--constitution-path")

    if not _safe_exists(const_file):
        print(f"[ERROR] Constitution file not found: {const_file}", file=sys.stderr)
        return 1

    const_display = os.path.relpath(const_file, target_dir).replace("\\", "/")
    content = read_text(const_file)
    max_rule_len = getattr(args, "max_rule_len", 200)
    mode = getattr(args, "mode", "inline")
    strict = getattr(args, "strict", False)
    summary_content, principles_data, lang = build_summary_content(
        content, const_display, max_rule_len=max_rule_len
    )

    if not principles_data:
        warn_msg = f"[WARN] No principles extracted from {const_file}. Ensure principles are defined under '## Core Principles' with '### <Title>' headers."
        print(warn_msg, file=sys.stderr)
        if strict:
            print("[FAIL] Injection aborted due to --strict flag: 0 principles extracted.", file=sys.stderr)
            return 1

    if not any(tok.strip() for tok in args.agents.split(",")):
        print("[ERROR] No agent targets specified in --agents.", file=sys.stderr)
        return 1

    selected_agents, unknown_agents = resolve_target_agents(args.agents, target_dir)
    if unknown_agents:
        # Atomic: a typo next to valid keys must write nothing at all.
        _print_unknown_agents(unknown_agents)
        print(
            f"\n[FAIL] {len(unknown_agents)} agent key(s) were rejected; nothing was written.",
            file=sys.stderr,
        )
        return 1

    # Pre-validate every destination before touching disk so a collision on
    # the last target cannot leave earlier targets half-written.
    resolved_targets: list[tuple[str, str, Path]] = []
    for agent in selected_agents:
        rel_path = AGENT_TARGET_MAP[agent]
        _validate_target_ancestors(target_dir, rel_path)
        dest_file = resolve_within(target_dir, rel_path, "--agents")
        if _safe_is_dir(dest_file):
            raise RuleIOError(f"Cannot write {dest_file}: it is a directory, not a file.")
        resolved_targets.append((agent, rel_path, dest_file))

    if mode == "pointer" and "agents" not in selected_agents and any(
        a in AGENT_TARGET_MAP and a != "agents" for a in selected_agents
    ):
        agents_file = resolve_within(target_dir, AGENT_TARGET_MAP["agents"], "--agents")
        pointer_hub_issue: str | None = None
        if not _safe_is_file(agents_file):
            pointer_hub_issue = (
                "Pointer mode writes links to AGENTS.md, which does not exist yet; "
                "include 'agents' in --agents so pointer targets resolve."
            )
        else:
            agents_state, _ = _extract_marker_block(read_text(agents_file))
            if agents_state == "none":
                pointer_hub_issue = (
                    "Pointer mode writes links to AGENTS.md, which has no injected rules "
                    "block yet; include 'agents' in --agents to sync the L0 summary."
                )
            elif agents_state == "corrupted":
                pointer_hub_issue = (
                    "Pointer mode writes links to AGENTS.md, which has corrupted boundary "
                    "markers; include 'agents' in --agents to repair and sync the L0 summary."
                )
        if pointer_hub_issue:
            if strict:
                print(f"[FAIL] Injection aborted due to --strict flag: {pointer_hub_issue}", file=sys.stderr)
                return 1
            print(f"[WARN] {pointer_hub_issue}", file=sys.stderr)

    injected_count = 0

    for agent, rel_path, dest_file in resolved_targets:
        is_mdc = rel_path.endswith(".mdc")
        is_qoder = agent == "qoder"
        block_content = (
            summary_content
            if (mode == "inline" or agent == "agents")
            else build_pointer_content(
                agent, dest_file, target_dir, const_file, const_display, lang
            )
        )

        if getattr(args, "dry_run", False):
            action, planned = _plan_marker_section(
                dest_file,
                DEFAULT_START_MARKER,
                DEFAULT_END_MARKER,
                block_content,
                is_mdc,
                is_qoder,
            )
            before = _safe_stat_size(dest_file) if _safe_is_file(dest_file) else 0
            after = len(planned.encode("utf-8"))
            print(
                f"[DRY-RUN] would {action} {dest_file} "
                f"({before} -> {after} bytes, {after - before:+d})"
            )
        else:
            action = _upsert_marker_section(
                dest_file,
                DEFAULT_START_MARKER,
                DEFAULT_END_MARKER,
                block_content,
                is_mdc,
                is_qoder,
            )
            print(f"[{'CREATED' if action == 'create' else 'UPDATED'}] agent context: {dest_file}")
        injected_count += 1

    if injected_count == 0:
        print("[ERROR] No agent context file was updated.", file=sys.stderr)
        return 1

    if getattr(args, "dry_run", False):
        # Saying "Successfully injected" while nothing was written is a lie the
        # user has to read three more lines to discover.
        print(
            f"\n[SUCCESS] Preview complete: {injected_count} agent file(s) would be affected."
            "\n[DRY-RUN] Nothing was written. Re-run without --dry-run to apply.\n"
            "          To roll back an applied change, run `eject` or delete the block between\n"
            f"          {DEFAULT_START_MARKER} and {DEFAULT_END_MARKER}."
        )
    else:
        print(f"\n[SUCCESS] Successfully injected rules into {injected_count} agent file(s).")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    """Validate constitution file against governance standards."""
    target_dir = _safe_resolve(Path(args.dir))
    if not _safe_is_dir(target_dir):
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    const_file = resolve_within(target_dir, args.constitution_path, "--constitution-path")

    if not _safe_exists(const_file):
        print(f"[FAIL] Constitution file does not exist: {const_file}")
        return 1

    text = read_text(const_file)

    errors: list[str] = []

    # 1. Check placeholders. Strip code blocks, inline code, and HTML comments
    # first so documented examples do not trigger false positives; only
    # template-shaped tokens count (a bare [TODO] or [NOTE] is ordinary prose).
    prose_text = _strip_non_audited_prose(text)
    tokens = re.findall(r"\[([A-Z0-9_]{3,})\]", prose_text)
    unresolved = [t for t in tokens if "_" in t and len(t) >= 6]
    if unresolved:
        # dict.fromkeys keeps first-occurrence order, so this message is
        # byte-identical across runs. Iterating a set would reshuffle it by
        # PYTHONHASHSEED and break the determinism guarantee.
        errors.append(
            "Unresolved placeholders found: "
            + ", ".join(f"[{t}]" for t in dict.fromkeys(unresolved))
        )

    # 2. Check RFC 2119 keywords or Chinese normative keywords
    has_normative = bool(re.search(r"\bMUST\b", text)) or bool(re.search(r"(?:必须|严禁|不得|禁止)", text))
    if not has_normative:
        errors.append("Constitution lacks declarative 'MUST' or Chinese normative constraints (必须/严禁/不得/禁止).")

    # 3. Check Rationale
    has_rationale = (
        "Rationale" in text
        or bool(re.search(r"(?:架构理由|选型理由|设计理由|设计说明)", text))
    )
    if not has_rationale:
        errors.append("Principles should include architectural 'Rationale' justifications.")


    # 4. Check SemVer or Version change
    if (
        "Version change:" not in text
        and "SemVer" not in text
        and "1.0.0" not in text
        and "v1." not in text
        and "0.0.1" not in text
        and "v0." not in text
    ):
        errors.append("Constitution lacks explicit versioning indicator or Sync Impact Report.")

    if errors:
        print("[FAIL] Constitution validation errors:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print(f"[PASS] Constitution '{const_file}' meets all governance criteria.")
    return 0


def cmd_eject(args: argparse.Namespace) -> int:
    """Eject injected rules from agent context files (symlink-safe)."""
    target_dir = _safe_resolve(Path(args.dir))
    if not _safe_is_dir(target_dir):
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    if not any(tok.strip() for tok in args.agents.split(",")):
        print("[ERROR] No agent targets specified in --agents.", file=sys.stderr)
        return 1

    selected_agents, unknown_agents = resolve_target_agents(
        args.agents, target_dir, include_default_agents=False
    )
    if unknown_agents:
        _print_unknown_agents(unknown_agents)
        return 1

    # Pre-validate all targets before mutating any file
    resolved_targets: list[tuple[str, str, Path, Path]] = []
    for agent in selected_agents:
        rel_path = AGENT_TARGET_MAP[agent]
        logical_file = target_dir.joinpath(*rel_path.split("/"))
        dest_file = resolve_within(target_dir, rel_path, "--agents")
        if (_safe_exists(logical_file) or _is_symlink_or_junction(logical_file)) and _safe_is_dir(dest_file):
            raise RuleIOError(f"Cannot eject {dest_file}: it is a directory, not a file.")
        resolved_targets.append((agent, rel_path, logical_file, dest_file))

    dry_run = bool(getattr(args, "dry_run", False))
    ejected_count = 0
    for agent, rel_path, logical_file, dest_file in resolved_targets:
        is_mdc = rel_path.endswith(".mdc")
        is_qoder = agent == "qoder"

        if not _safe_exists(dest_file):
            print(f"[SKIP] target file does not exist: {logical_file}")
            continue

        action, cleaned_content, should_delete = _plan_eject_marker_section(
            dest_file,
            DEFAULT_START_MARKER,
            DEFAULT_END_MARKER,
            is_mdc,
            is_qoder,
        )

        if action == "skip":
            print(f"[SKIP] no rules markers found in: {logical_file}")
            continue

        if action == "corrupted":
            print(
                f"[WARN] Skipped {logical_file}: unpaired or corrupted boundary markers "
                f"({DEFAULT_START_MARKER} / {DEFAULT_END_MARKER}).",
                file=sys.stderr,
            )
            continue

        logical_is_symlink = _is_symlink_or_junction(logical_file)
        if dry_run:
            if should_delete:
                target_display = logical_file if logical_is_symlink else dest_file
                print(f"[DRY-RUN] would delete {target_display} (no user content remains)")
            else:
                before_size = _safe_stat_size(dest_file)
                after_size = len(cleaned_content.encode("utf-8"))
                print(
                    f"[DRY-RUN] would update {dest_file} "
                    f"({before_size} -> {after_size} bytes, {after_size - before_size:+d})"
                )
        else:
            if should_delete:
                if logical_is_symlink:
                    # Only remove the logical symlink itself; never delete its target.
                    _safe_unlink(logical_file)
                    print(f"[DELETED] symlinked agent context: {logical_file}")
                else:
                    _safe_unlink(dest_file)
                    print(f"[DELETED] empty agent context: {dest_file}")
                # Find the shallowest symlink ancestor top-down and never rmdir through or at any symlink
                parts = rel_path.split("/")[:-1]
                first_sym_idx = len(parts)
                for idx in range(len(parts)):
                    if _is_symlink_or_junction(target_dir.joinpath(*parts[: idx + 1])):
                        first_sym_idx = idx
                        break
                for depth in range(first_sym_idx, 0, -1):
                    ancestor = target_dir.joinpath(*parts[:depth])
                    if _is_symlink_or_junction(ancestor) or not _safe_is_dir(ancestor):
                        break
                    try:
                        ancestor.rmdir()
                    except OSError:
                        break
            else:
                write_text(dest_file, cleaned_content)
                print(f"[UPDATED] stripped rules from: {dest_file}")

        ejected_count += 1

    if dry_run:
        print(f"\n[SUCCESS] Preview complete: {ejected_count} agent file(s) would be cleaned.")
    else:
        print(f"\n[SUCCESS] Successfully ejected rules from {ejected_count} agent file(s).")
    return 0


_MD_LINK_RE = re.compile(
    r'\[(?:[^\[\]\n]|\[[^\[\]\n]*\])*\]\([ \t]*'
    r'(<[^<>\n]+>|(?:[^\s()<>]|\\.|(?:\((?:[^\s()<>]|\\.)*\)))+)'
    r'(?:[ \t]+(?:"[^"\n]*"|\'[^\'\n]*\'|\([^)\n]*\)))?[ \t]*\)'
)
_AT_IMPORT_RE = re.compile(
    r"(?m)^[ \t]*@((?:\.\.?/[^\s]+|[^\s]*[/\\][^\s]+|[^\s]+\.(?:md|mdc|mdr|txt|rst|yaml|yml|json|toml)))[ \t]*$",
    re.IGNORECASE,
)
_SOURCE_REF_RE = re.compile(
    r"(?m)^[ \t]*(?:Rules Source of Truth:|规则事实源：)[ \t]*`([^`\n]+)`[ \t]*$"
)
_MD_ESCAPE_RE = re.compile(r'\\([!"#$%&\'()*+,\-./:;<=>?@\[\\\]^_`{|}~])')


def _strip_html_comments_on_line(line: str, in_comment: bool) -> tuple[str, bool]:
    """Strip HTML comments on one line outside inline backtick code spans, tracking multi-line state."""
    out: list[str] = []
    pos = 0
    n = len(line)
    while pos < n:
        if in_comment:
            close_idx = line.find("-->", pos)
            if close_idx == -1:
                return "".join(out), True
            pos = close_idx + 3
            in_comment = False
            continue
        if line[pos] == "`":
            tick_end = pos
            while tick_end < n and line[tick_end] == "`":
                tick_end += 1
            tick_len = tick_end - pos
            scan = tick_end
            close_pos = -1
            while scan < n:
                idx = line.find("`", scan)
                if idx == -1:
                    break
                run_end = idx
                while run_end < n and line[run_end] == "`":
                    run_end += 1
                if run_end - idx == tick_len:
                    close_pos = run_end
                    break
                scan = run_end
            if close_pos != -1:
                out.append(line[pos:close_pos])
                pos = close_pos
            else:
                out.append(line[pos:tick_end])
                pos = tick_end
            continue
        if line.startswith("<!--", pos):
            close_idx = line.find("-->", pos + 4)
            if close_idx == -1:
                return "".join(out), True
            pos = close_idx + 3
            continue
        out.append(line[pos])
        pos += 1
    return "".join(out), False


def _strip_fenced_code_blocks(text: str) -> str:
    """Drop CommonMark fenced code block bodies and HTML comments outside inline code spans."""
    out: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    in_html_comment = False

    for line in text.splitlines():
        if not in_fence:
            if in_html_comment:
                cleaned_line, in_html_comment = _strip_html_comments_on_line(line, True)
                out.append(cleaned_line)
                continue

            m = re.match(r"^[ \t]*(`{3,}|~{3,})(.*)$", line)
            if m:
                marker, info = m.group(1), m.group(2)
                if not (marker[0] == "`" and "`" in info):
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
                    continue

            cleaned_line, in_html_comment = _strip_html_comments_on_line(line, False)
            out.append(cleaned_line)
        else:
            m = re.match(r"^[ \t]*(`{3,}|~{3,})(.*)$", line)
            if m:
                marker, info = m.group(1), m.group(2)
                if marker[0] == fence_char and len(marker) >= fence_len and not info.strip():
                    in_fence = False
                    fence_char = ""
                    fence_len = 0
                    continue
    return "\n".join(out)


def _strip_inline_code_spans(text: str) -> str:
    """Remove inline backtick code spans without crossing paragraph or heading boundaries."""
    chunks = re.split(r"(\r?\n[ \t]*\r?\n|\r?\n(?=#{1,6}[ \t]))", text)
    pattern = re.compile(r"(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.DOTALL)
    return "".join(
        part if i % 2 == 1 else pattern.sub("", part)
        for i, part in enumerate(chunks)
    )


def _strip_non_audited_prose(text: str) -> str:
    """Drop fenced code blocks, inline code spans, and HTML comments cleanly."""
    no_fences = _strip_fenced_code_blocks(text)
    no_inline = _strip_inline_code_spans(no_fences)
    return re.sub(r"<!--.*?-->", "", no_inline, flags=re.DOTALL)


def _estimate_tokens(text: str) -> int:
    """Estimate token count deterministically for mixed CJK and ASCII text."""
    cjk_chars = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other_chars = len(text) - cjk_chars
    return int(cjk_chars + other_chars / 4)


def _extract_marker_block(
    text: str,
    start_marker: str = DEFAULT_START_MARKER,
    end_marker: str = DEFAULT_END_MARKER,
) -> tuple[str, str]:
    """Extract content between standalone paired markers, returning ('none'|'corrupted'|'ok', body)."""
    events = _find_marker_lines(text, start_marker, end_marker)
    if not events:
        return "none", ""
    if len(events) == 2 and events[0].kind == "start" and events[1].kind == "end":
        return "ok", text[events[0].end_offset : events[1].start_offset].strip()
    return "corrupted", ""


def _validate_relative_dest(
    file_path: Path,
    raw_dest: str,
    target_dir: Path,
    rel_display: str,
    *,
    kind: str,
    require_file: bool = False,
) -> str | None:
    """Resolve one markdown link or @import destination within target_dir."""
    unescaped = _MD_ESCAPE_RE.sub(r"\1", raw_dest.strip())
    if kind == "link":
        unescaped = unescaped.split("#", 1)[0].split("?", 1)[0]
    decoded = urllib.parse.unquote(unescaped)
    if not decoded:
        return None
    label = f"@{raw_dest}" if kind == "import" else raw_dest
    if "\x00" in decoded:
        return f"{rel_display}: {kind} '{label}' contains an invalid null byte."
    if "\\" in decoded:
        return f"{rel_display}: {kind} '{label}' uses backslash '\\'; use POSIX '/'."
    if _is_windows_or_absolute_relpath(decoded):
        return f"{rel_display}: {kind} '{label}' must be project-relative, not absolute."

    try:
        resolved = (file_path.parent / decoded).resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        return f"{rel_display}: cannot resolve {kind} '{label}': {exc}"

    try:
        resolved.relative_to(target_dir)
    except ValueError:
        return f"{rel_display}: {kind} '{label}' escapes project root ({target_dir})."

    if require_file:
        if not _safe_is_file(resolved):
            return f"{rel_display}: broken @import target '{raw_dest}' (expected at {resolved})."
    else:
        if not _safe_exists(resolved):
            return f"{rel_display}: broken {kind} target '{raw_dest}' (expected at {resolved})."

    return None


def _check_context_links(file_path: Path, text: str, target_dir: Path) -> list[str]:
    """Verify markdown links, @import lines, and source-of-truth paths resolve within target_dir."""
    errors: list[str] = []
    # _strip_fenced_code_blocks drops fences + HTML comments outside backticks,
    # keeping backticked Rules Source of Truth paths intact before stripping inline code.
    cleaned = _strip_fenced_code_blocks(text)
    source_refs = _SOURCE_REF_RE.findall(cleaned)
    cleaned_links = re.sub(r"<!--.*?-->", "", _strip_inline_code_spans(cleaned), flags=re.DOTALL)
    rel_display = os.path.relpath(file_path, target_dir).replace("\\", "/")

    # 1. Markdown links
    for match in _MD_LINK_RE.finditer(cleaned_links):
        raw_target = match.group(1).strip()
        if raw_target.startswith("<") and raw_target.endswith(">"):
            raw_target = raw_target[1:-1].strip()
        if not raw_target or raw_target.startswith("#"):
            continue
        if any(ch in raw_target for ch in ("{", "}", "[", "]")):
            continue
        if re.match(r"^(?:https?|mailto|tel|data):", raw_target, re.IGNORECASE):
            continue

        err = _validate_relative_dest(
            file_path, raw_target, target_dir, rel_display, kind="link", require_file=False
        )
        if err:
            errors.append(err)

    # 2. Standalone @import lines (e.g. @AGENTS.md, @./AGENTS.md, @rules/custom.mdr)
    for raw_imp in _AT_IMPORT_RE.findall(cleaned_links):
        err = _validate_relative_dest(
            file_path, raw_imp.strip(), target_dir, rel_display, kind="import", require_file=True
        )
        if err:
            errors.append(err)

    # 3. Backticked Rules Source of Truth / 规则事实源 paths
    for ref_path in source_refs:
        try:
            resolved = resolve_within(target_dir, ref_path.strip(), "Rules Source of Truth")
        except RuleIOError as exc:
            errors.append(f"{rel_display}: {exc}")
            continue
        if not _safe_is_file(resolved):
            errors.append(
                f"{rel_display}: broken source reference '{ref_path}' (expected at {resolved})."
            )

    return errors


def cmd_audit(args: argparse.Namespace) -> int:
    """Audit agent context files for broken links, sync drift, and context budget (read-only)."""
    target_dir = _safe_resolve(Path(args.dir))
    if not _safe_is_dir(target_dir):
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    const_file = resolve_within(target_dir, args.constitution_path, "--constitution-path")
    const_display = os.path.relpath(const_file, target_dir).replace("\\", "/")
    errors: list[str] = []
    warnings: list[str] = []

    expected_inline: str | None = None
    lang = "en"
    if _safe_is_dir(const_file):
        raise RuleIOError(f"Cannot read {const_file}: it is a directory, not a file.")
    if _safe_exists(const_file):
        const_text = read_text(const_file)
        expected_inline, principles_data, lang = build_summary_content(
            const_text,
            const_display,
            max_rule_len=getattr(args, "max_rule_len", 200),
            warn_on_truncate=False,
        )
        if not principles_data:
            warnings.append(
                f"No principles extracted from '{const_display}'; inject will emit a generic fallback."
            )
    else:
        errors.append(f"Constitution file not found: {const_file}")

    agents_arg = getattr(args, "agents", None)
    target_entries: list[tuple[str, str, Path]] = []
    if agents_arg is not None:
        if not any(tok.strip() for tok in agents_arg.split(",")):
            msg = "No agent targets specified in --agents."
            print(f"[ERROR] {msg}", file=sys.stderr)
            errors.append(msg)
        else:
            selected_agents, unknown_agents = resolve_target_agents(
                agents_arg, target_dir, include_default_agents=False
            )
            for agent in unknown_agents:
                msg = (
                    f"Unknown agent key: '{agent}'. "
                    f"Supported: {', '.join(AGENT_TARGET_MAP)} (aliases: {', '.join(AGENT_ALIASES)})"
                )
                print(f"[ERROR] {msg}", file=sys.stderr)
                errors.append(msg)
            for agent in selected_agents:
                if agent not in AGENT_TARGET_MAP:
                    continue
                rel = AGENT_TARGET_MAP[agent]
                raw = target_dir / rel
                dest = resolve_within(target_dir, rel, "--agents")
                if _safe_is_dir(dest):
                    errors.append(f"{rel}: expected a file, found a directory.")
                elif _safe_exists(dest):
                    target_entries.append((agent, rel, dest))
                elif _is_symlink_or_junction(raw):
                    errors.append(f"{rel}: broken symlink target ({dest}).")
                else:
                    warnings.append(f"{rel}: requested agent context file does not exist.")
    else:
        for agent, rel in AGENT_TARGET_MAP.items():
            raw = target_dir / rel
            parts = rel.split("/")
            has_parent_sym = any(
                _is_symlink_or_junction(target_dir.joinpath(*parts[:d]))
                for d in range(1, len(parts))
            )
            if _safe_exists(raw) or _is_symlink_or_junction(raw) or has_parent_sym:
                dest = resolve_within(target_dir, rel, "--dir")
                if _safe_is_dir(dest):
                    errors.append(f"{rel}: expected a file, found a directory.")
                elif _safe_exists(dest):
                    target_entries.append((agent, rel, dest))
                elif _is_symlink_or_junction(raw):
                    errors.append(f"{rel}: broken symlink target ({dest}).")

    raw_agents_path = target_dir / AGENT_TARGET_MAP["agents"]
    agents_path: Path | None = None
    if _safe_exists(raw_agents_path) or _is_symlink_or_junction(raw_agents_path):
        agents_path = resolve_within(target_dir, AGENT_TARGET_MAP["agents"], "--dir")

    agents_marker_state = "none"
    agents_actual_block = ""
    if agents_path is not None and _safe_is_file(agents_path):
        agents_marker_state, agents_actual_block = _extract_marker_block(read_text(agents_path))

    agents_in_entries = any(agent == "agents" for agent, _, _ in target_entries)
    checked_pointer_hub = False
    managed_count = 0

    max_entry_lines = getattr(args, "max_entry_lines", 120)
    max_tokens = getattr(args, "max_tokens", 4000)

    for agent, rel_path, file_path in target_entries:
        text = read_text(file_path)
        errors.extend(_check_context_links(file_path, text, target_dir))
        if rel_path.endswith(".mdc") and not _has_valid_mdc_frontmatter(text):
            errors.append(
                f"{rel_path}: missing valid YAML frontmatter with 'alwaysApply: true'; re-run inject."
            )
        if agent == "qoder" and not _has_valid_qoder_frontmatter(text):
            errors.append(
                f"{rel_path}: missing valid YAML frontmatter with 'trigger: always_on'; re-run inject."
            )

        marker_state, actual_block = _extract_marker_block(text)
        if marker_state == "corrupted":
            errors.append(
                f"{rel_path}: unpaired or corrupted boundary markers "
                f"({DEFAULT_START_MARKER} / {DEFAULT_END_MARKER})."
            )
        elif marker_state == "ok":
            managed_count += 1
            if expected_inline is not None:
                if agent == "agents":
                    if actual_block != expected_inline.strip():
                        errors.append(
                            f"{rel_path}: injected rules block is out of sync with "
                            f"'{const_display}'; re-run inject."
                        )
                else:
                    expected_pointer = build_pointer_content(
                        agent, file_path, target_dir, const_file, const_display, lang
                    ).strip()
                    if actual_block == expected_pointer:
                        if not agents_in_entries and not checked_pointer_hub:
                            checked_pointer_hub = True
                            if agents_path is None or not _safe_is_file(agents_path):
                                warnings.append(
                                    f"{rel_path} uses pointer mode, but AGENTS.md has no injected rules "
                                    "block yet; run inject including 'agents'."
                                )
                            elif agents_marker_state == "corrupted":
                                errors.append(
                                    f"{AGENT_TARGET_MAP['agents']}: unpaired or corrupted boundary markers "
                                    f"({DEFAULT_START_MARKER} / {DEFAULT_END_MARKER})."
                                )
                            elif agents_marker_state == "none":
                                warnings.append(
                                    f"{rel_path} uses pointer mode, but AGENTS.md has no injected rules "
                                    "block yet; run inject including 'agents'."
                                )
                            elif agents_actual_block != expected_inline.strip():
                                errors.append(
                                    f"{AGENT_TARGET_MAP['agents']}: injected rules block is out of sync with "
                                    f"'{const_display}'; re-run inject."
                                )
                        elif agents_in_entries and agents_marker_state == "none":
                            warnings.append(
                                f"{rel_path} uses pointer mode, but AGENTS.md has no injected rules "
                                "block yet; run inject including 'agents'."
                            )
                    elif actual_block != expected_inline.strip():
                        errors.append(
                            f"{rel_path}: injected rules block is out of sync with "
                            f"'{const_display}'; re-run inject."
                        )

        line_count = len(text.splitlines())
        est_tokens = _estimate_tokens(text)
        if agent == "agents" and max_entry_lines > 0 and line_count > max_entry_lines:
            warnings.append(
                f"{rel_path} has {line_count} lines (budget: {max_entry_lines}); "
                "keep L0 entry lean and move details to docs or .specify/."
            )
        if max_tokens > 0 and est_tokens > max_tokens:
            warnings.append(
                f"{rel_path} estimated at ~{est_tokens} tokens (budget: {max_tokens})."
            )

    for warning in warnings:
        print(f"[WARN] {warning}", file=sys.stderr)

    strict = getattr(args, "strict", False)
    if errors or (strict and warnings):
        print("[FAIL] Context audit errors:")
        for err in errors:
            print(f"  - {err}")
        if strict and warnings:
            print("  - Audit failed under --strict due to warning(s) above.")
        return 1

    if not target_entries:
        print(f"[NOTICE] No agent context files found to audit in {target_dir}.")
        return 0

    if managed_count == 0:
        print(
            f"[PASS] Audited {len(target_entries)} agent context file(s): "
            "links valid, no managed rules blocks found."
        )
    else:
        print(
            f"[PASS] Audited {len(target_entries)} agent context file(s): "
            f"links valid, {managed_count} managed rules block(s) in sync."
        )
    return 0


INVENTORY_SKIP_DIRS: frozenset[str] = frozenset({
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    "target",
    ".tox",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".next",
    ".nuxt",
})

MANIFEST_STACK_MAP: dict[str, str] = {
    "pyproject.toml": "python",
    "requirements.txt": "python",
    "setup.py": "python",
    "Pipfile": "python",
    "package.json": "node",
    "tsconfig.json": "typescript",
    "go.mod": "go",
    "Cargo.toml": "rust",
    "pom.xml": "java",
    "build.gradle": "java",
    "build.gradle.kts": "kotlin",
    "CMakeLists.txt": "c/c++",
    "Makefile": "make",
    "Dockerfile": "docker",
    "docker-compose.yml": "docker",
    "docker-compose.yaml": "docker",
}

CODE_FILE_EXTENSIONS: frozenset[str] = frozenset({
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".c",
    ".cc",
    ".cpp",
    ".h",
    ".hpp",
    ".rb",
    ".php",
    ".cs",
    ".swift",
    ".sh",
})

GOVERNANCE_DOC_CANDIDATES: tuple[str, ...] = (
    ".specify/memory/constitution.md",
    "ARCHITECTURE.md",
    "CONTRIBUTING.md",
    "DESIGN.md",
    "README.en.md",
    "README.md",
    "docs",
    "templates",
)


def _is_test_code_file(rel_parts: tuple[str, ...], suffix: str) -> bool:
    """Return True if a relative code path belongs to tests."""
    lowered_dirs = [p.lower() for p in rel_parts[:-1]]
    if any(d in ("test", "tests", "__tests__") for d in lowered_dirs):
        return True
    fname = rel_parts[-1].lower()
    return (
        fname.startswith("test_")
        or fname.endswith(f"_test{suffix}")
        or fname.endswith(f".test{suffix}")
        or fname.endswith(f".spec{suffix}")
    )


def collect_project_inventory(
    target_dir: Path,
    env: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Collect a deterministic, read-only snapshot of an existing or empty project."""
    # Verify root directory is readable up front so chmod 000 raises RuleIOError cleanly
    _safe_iterdir(target_dir)

    source_file_count = 0
    test_file_count = 0
    walked = 0
    walk_truncated = False

    def _on_walk_error(exc: OSError) -> None:
        raise RuleIOError(f"Cannot traverse {exc.filename or target_dir}: {exc}") from exc

    for dirpath, dirnames, filenames in os.walk(target_dir, onerror=_on_walk_error):
        dirnames[:] = sorted(d for d in dirnames if d not in INVENTORY_SKIP_DIRS)
        rel_dir = Path(dirpath).relative_to(target_dir)
        for fname in sorted(filenames):
            walked += 1
            if walked > 5000:
                walk_truncated = True
                break
            suffix = Path(fname).suffix.lower()
            if suffix not in CODE_FILE_EXTENSIONS:
                continue
            rel_parts = rel_dir.parts + (fname,)
            if _is_test_code_file(rel_parts, suffix):
                test_file_count += 1
            else:
                source_file_count += 1
        if walk_truncated:
            break

    manifests: list[str] = []
    tech_stacks: list[str] = []
    for manifest_name, stack in MANIFEST_STACK_MAP.items():
        if _safe_is_file(target_dir / manifest_name):
            manifests.append(manifest_name)
            tech_stacks.append(stack)
    if _safe_is_dir(target_dir / ".github" / "workflows"):
        manifests.append(".github/workflows")

    manifests = sorted(set(manifests))
    tech_stacks = list(dict.fromkeys(tech_stacks))

    active_agents = [agent for agent, _ in detect_active_agents(env=env)]
    on_disk_tools = detect_agent_signatures(target_dir)

    context_files: list[dict[str, object]] = []
    for agent, rel_path in AGENT_TARGET_MAP.items():
        ctx_path = target_dir / rel_path
        if _safe_exists(ctx_path) or _is_symlink_or_junction(ctx_path):
            resolved_ctx = resolve_within(target_dir, rel_path, "--dir")
            if _safe_is_file(resolved_ctx):
                text = read_text(resolved_ctx)
                marker_state, _ = _extract_marker_block(text)
                if marker_state == "ok":
                    status = "managed"
                elif marker_state == "corrupted":
                    status = "corrupted-markers"
                else:
                    status = "unmanaged"
                context_files.append({
                    "agent": agent,
                    "path": rel_path,
                    "status": status,
                    "lines": len(text.splitlines()),
                })

    legacy_candidates: list[dict[str, str]] = []
    if _safe_exists(target_dir / ".cursorrules"):
        note = (
            "legacy-alongside-new"
            if _safe_is_dir(target_dir / ".cursor" / "rules")
            else "legacy-format"
        )
        legacy_candidates.append({"path": ".cursorrules", "note": note})

    governance_docs = [
        candidate for candidate in sorted(GOVERNANCE_DOC_CANDIDATES)
        if _safe_exists(target_dir / candidate)
    ]
    has_constitution = _safe_is_file(target_dir / ".specify" / "memory" / "constitution.md")
    has_context_files = bool(context_files)
    has_tool_configs = bool(on_disk_tools)
    arch_doc_names = {"ARCHITECTURE.md", "DESIGN.md", "docs", "templates"}
    has_arch_docs = any(doc in arch_doc_names for doc in governance_docs)
    total_code_files = source_file_count + test_file_count

    if (
        not walk_truncated
        and total_code_files == 0
        and not manifests
        and not has_context_files
        and not has_constitution
        and not legacy_candidates
        and not has_tool_configs
        and not has_arch_docs
    ):
        scale = "greenfield"
        recommended_mode = "greenfield"
        scaffold_advice = (
            "Empty or uninitialized project: follow the 5-stage greenfield workflow "
            "(clarify -> tech stack -> constitution -> scaffold -> audit)."
        )
    elif (
        not walk_truncated
        and total_code_files <= 2
        and test_file_count == 0
        and not manifests
        and not has_context_files
        and not has_constitution
        and not legacy_candidates
        and not has_tool_configs
        and not has_arch_docs
    ):
        scale = "trivial"
        recommended_mode = "lightweight"
        scaffold_advice = (
            "Small or prototype footprint (<=2 files, no manifest or tests): "
            "prefer lightweight dialogue constraints over full .specify/ + templates/ scaffolding "
            "unless long-term evolution is planned."
        )
    else:
        scale = "brownfield"
        recommended_mode = "brownfield"
        scaffold_advice = (
            "Existing project detected: skip from-scratch tech selection; "
            "classify existing docs and rules as live / leftover / ghost, confirm "
            "convergence plan with the user, then init/inject non-invasively."
        )

    return {
        "root": str(target_dir),
        "recommended_mode": recommended_mode,
        "scale": scale,
        "scaffold_advice": scaffold_advice,
        "manifests": manifests,
        "tech_stacks": tech_stacks,
        "source_file_count": source_file_count,
        "test_file_count": test_file_count,
        "walk_truncated": walk_truncated,
        "active_agents": active_agents,
        "on_disk_tools": on_disk_tools,
        "context_files": context_files,
        "legacy_candidates": legacy_candidates,
        "governance_docs": governance_docs,
        "has_constitution": has_constitution,
    }


def cmd_inventory(args: argparse.Namespace) -> int:
    """Inspect an existing repository for mode selection and brownfield adoption (read-only)."""
    target_dir = _safe_resolve(Path(args.dir))
    if not _safe_is_dir(target_dir):
        print(f"[ERROR] Target directory does not exist: {target_dir}", file=sys.stderr)
        return 2

    report = collect_project_inventory(target_dir)

    if report.get("walk_truncated"):
        print(
            "[WARN] Directory scan stopped at 5000 files; source/test counts are truncated "
            "and mode escalated to brownfield.",
            file=sys.stderr,
        )

    if getattr(args, "json", False):
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    active = report["active_agents"]
    stacks = report["tech_stacks"]
    manifests = report["manifests"]
    docs = report["governance_docs"]
    contexts = report["context_files"]
    legacy = report["legacy_candidates"]

    print(f"Project root          : {report['root']}")
    print(f"Recommended mode      : {report['recommended_mode']} (scale: {report['scale']})")
    print(f"Guidance              : {report['scaffold_advice']}")
    print(f"Active runtime agent  : {', '.join(active) if active else 'none'}")  # type: ignore[arg-type]
    print(f"Tech stack            : {', '.join(stacks) if stacks else 'none detected'}")  # type: ignore[arg-type]
    print(f"Manifests / CI        : {', '.join(manifests) if manifests else 'none detected'}")  # type: ignore[arg-type]
    print(
        f"Code footprint        : {report['source_file_count']} source file(s), "
        f"{report['test_file_count']} test file(s)"
        + (" [truncated at 5000 files]" if report.get("walk_truncated") else "")
    )
    print(f"Governance docs       : {', '.join(docs) if docs else 'none'}")  # type: ignore[arg-type]

    if contexts:
        print("Agent context files   :")
        for entry in contexts:  # type: ignore[attr-defined]
            print(f"  - [{entry['status']}] {entry['path']} ({entry['lines']} lines)")
    else:
        print("Agent context files   : none")

    if legacy:
        print("Legacy candidates     :")
        for item in legacy:  # type: ignore[attr-defined]
            print(f"  - {item['path']} ({item['note']})")

    recommended = report["recommended_mode"]
    if recommended == "greenfield":
        print(
            "\nRead-only inventory only: greenfield workspace detected — follow the 5-stage "
            "greenfield workflow (clarify -> tech stack -> constitution -> init -> inject) "
            "after confirming requirements with the user."
        )
    elif recommended == "lightweight":
        print(
            "\nRead-only inventory only: trivial footprint detected — align rules briefly "
            "in dialogue and avoid heavy .specify/ + templates/ scaffolding unless growth is planned."
        )
    else:
        print(
            "\nRead-only inventory only: classify findings as live / leftover / ghost and "
            "confirm a convergence plan with the user before writing any file."
        )
    return 0


def _non_negative_int(value: str) -> int:
    """Argparse type validator requiring an integer >= 0."""
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid int value: {value!r}") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError(f"must be a non-negative integer, got {parsed}")
    return parsed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="scaffold_rules.py",
        description="Project Architect: Scaffold rules and manage multi-agent context injection.",
    )
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    # Init
    p_init = subparsers.add_parser("init", help="Initialize project constitution and templates")
    p_init.add_argument("--dir", default=".", help="Target project root directory")
    p_init.add_argument("--name", default="", help="Project name")
    p_init.add_argument("--purpose", default="", help="Project purpose description")
    p_init.add_argument(
        "--lang",
        choices=("zh", "en"),
        default="zh",
        help="Language for initialized constitution and AGENTS.md templates: 'zh' (default) or 'en'",
    )
    p_init.add_argument("--force", action="store_true", help="Force overwrite existing files")

    # Detect
    p_detect = subparsers.add_parser(
        "detect",
        help="Report which AI tools this project already shows evidence of using (read-only)",
    )
    p_detect.add_argument("--dir", default=".", help="Target project root directory")
    p_detect.add_argument(
        "--fail-if-empty",
        action="store_true",
        help="Exit with code 1 if no tool signatures are detected (or no active agent under --active-only; default: exit 0 with notice)",
    )
    p_detect.add_argument(
        "--active-only",
        action="store_true",
        help="Print only the detected active runtime agent key or 'none'",
    )

    # Inventory
    p_inv = subparsers.add_parser(
        "inventory",
        help="Inspect an existing repository for mode selection and brownfield adoption (read-only)",
    )
    p_inv.add_argument("--dir", default=".", help="Target project root directory")
    p_inv.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON inventory",
    )

    # Inject
    p_inject = subparsers.add_parser("inject", help="Inject rules into agent context files")
    p_inject.add_argument("--dir", default=".", help="Target project root directory")
    p_inject.add_argument(
        "--agents",
        required=True,
        help="Comma-separated agent keys to inject into: "
             f"{', '.join(AGENT_TARGET_MAP)} "
             f"(aliases: {', '.join(AGENT_ALIASES)}), or 'auto' / 'current'. "
             "'auto' binds 'agents' + active runtime agent(s) + on-disk detected tools, "
             "and 'current' binds 'agents' + active runtime agent(s); use either shortcut "
             "only after confirming the detected scope with the user. "
             "Deliberately has no default: injecting into a tool the user does not "
             "use litters their repository, so the target set must be an explicit "
             "decision (run 'detect' first, then confirm with the user).",
    )
    p_inject.add_argument(
        "--constitution-path",
        default=".specify/memory/constitution.md",
        help="Project-relative path to constitution file",
    )
    p_inject.add_argument(
        "--mode",
        choices=("inline", "pointer"),
        default="inline",
        help="Injection mode: 'inline' (default) writes the rule summary into each target; "
             "'pointer' keeps the full summary in AGENTS.md and writes lightweight pointers "
             "(@AGENTS.md / @./AGENTS.md / relative links) to other confirmed targets "
             "(requires 'agents' in --agents or an existing managed AGENTS.md; enforced under --strict).",
    )
    p_inject.add_argument(
        "--strict",
        action="store_true",
        help="Fail with exit code 1 if zero principles are extracted from constitution or --mode pointer lacks a managed AGENTS.md",
    )
    p_inject.add_argument(
        "--dry-run",
        action="store_true",
        help="Show exactly which files would be created or updated, with their size "
             "delta, and write nothing. Preview and write share one code path, so "
             "the preview cannot disagree with the real run.",
    )
    p_inject.add_argument(
        "--max-rule-len",
        type=_non_negative_int,
        default=200,
        help="Maximum character length per extracted summary rule (default: 200, 0 to disable truncation)",
    )

    # Eject
    p_eject = subparsers.add_parser("eject", help="Eject injected rules from agent context files")
    p_eject.add_argument("--dir", default=".", help="Target project root directory")
    p_eject.add_argument(
        "--agents",
        required=True,
        help="Comma-separated agent keys to eject rules from: "
             f"{', '.join(AGENT_TARGET_MAP)} "
             f"(aliases: {', '.join(AGENT_ALIASES)}), or 'auto' / 'current'. "
             "'current' targets only the active runtime agent(s) without implicitly "
             "including 'agents'; 'auto' targets active runtime agent(s) + on-disk detected tools.",
    )
    p_eject.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview eject changes without modifying files",
    )

    # Validate
    p_val = subparsers.add_parser("validate", help="Validate constitution file quality")
    p_val.add_argument("--dir", default=".", help="Target project root directory")
    p_val.add_argument(
        "--constitution-path",
        default=".specify/memory/constitution.md",
        help="Project-relative path to constitution file",
    )

    # Audit
    p_audit = subparsers.add_parser(
        "audit",
        help="Audit agent context files for broken links, sync drift, and context budget (read-only)",
    )
    p_audit.add_argument("--dir", default=".", help="Target project root directory")
    p_audit.add_argument(
        "--constitution-path",
        default=".specify/memory/constitution.md",
        help="Project-relative path to constitution file",
    )
    p_audit.add_argument(
        "--agents",
        default=None,
        help=(
            "Optional comma-separated agent keys to audit "
            f"(e.g. 'agents,claude,cursor', 'auto', or 'current'; aliases: {', '.join(AGENT_ALIASES)}; "
            "default: all existing context files)"
        ),
    )
    p_audit.add_argument(
        "--max-rule-len",
        type=_non_negative_int,
        default=200,
        help="Maximum character length used when checking sync against constitution (default: 200, 0 disables)",
    )
    p_audit.add_argument(
        "--max-entry-lines",
        type=_non_negative_int,
        default=120,
        help="Line budget warning threshold for AGENTS.md (default: 120, 0 disables)",
    )
    p_audit.add_argument(
        "--max-tokens",
        type=_non_negative_int,
        default=4000,
        help="Estimated token budget warning threshold per context file (default: 4000, 0 disables)",
    )
    p_audit.add_argument(
        "--strict",
        action="store_true",
        help="Treat audit warnings (such as missing targets or context budget alerts) as exit code 1 failures",
    )

    args = parser.parse_args(argv)

    try:
        if args.subcommand == "init":
            return cmd_init(args)
        elif args.subcommand == "detect":
            return cmd_detect(args)
        elif args.subcommand == "inventory":
            return cmd_inventory(args)
        elif args.subcommand == "inject":
            return cmd_inject(args)
        elif args.subcommand == "eject":
            return cmd_eject(args)
        elif args.subcommand == "validate":
            return cmd_validate(args)
        elif args.subcommand == "audit":
            return cmd_audit(args)
    except RuleIOError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

