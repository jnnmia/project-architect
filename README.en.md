# Project Architect

[English](./README.en.md) | [简体中文](./README.md)

[![skills.sh](https://skills.sh/b/jnnmia/project-architect)](https://skills.sh/jnnmia/project-architect)

Project Architect is an engineering governance and architecture scaffolding tool designed for AI-assisted software development. It guides technology stack selection through quantified decision trees, establishes non-negotiable project ground rules as hard constraints, and synchronizes rules across Cursor, Claude Code, GitHub Copilot, Gemini CLI, Windsurf, Trae, Cline, Continue, CodeBuddy/WorkBuddy, Qoder, Qwen Code, Tongyi Lingma, Baidu Comate, and iFlow using non-invasive boundary markers.

> **Sister Skill**: For non-engineering knowledge workflows (research, long-form writing, client delivery, and curated knowledge bases), use **[workspace-architect](https://github.com/jnnmia/workspace-architect)**; both skills use orthogonal boundary markers and can safely coexist in hybrid repositories.

---

## Table of Contents

- [Why Project Architect](#why-project-architect)
- [Core Mechanics](#core-mechanics)
- [Supported AI Agents](#supported-ai-agents)
- [Installation & Activation](#installation--activation)
- [Usage Guide](#usage-guide)
  - [Mode 1: Interactive AI Dialogue (Skill Mode, Recommended)](#mode-1-interactive-ai-dialogue-skill-mode-recommended)
  - [Mode 2: Standalone Terminal Execution (CLI Mode)](#mode-2-standalone-terminal-execution-cli-mode)
- [Project Topology](#project-topology)
- [Automated Testing](#automated-testing)
- [Contributing](#contributing)
- [Changelog](#changelog)
- [License](#license)

---

## Why Project Architect

When developing software alongside AI agents, developers frequently face three failure modes:

1. **Stack Bloat**: When asked to build a simple utility, AI models often pull in heavyweight runtimes, web frameworks, and unverified third-party libraries.
2. **Context Drift**: Layering separation and test-first constraints agreed upon at turn 1 are often discarded after turn 5, resulting in circular imports and ungated code changes.
3. **Prompt Overwrites**: Primitive rule sync scripts blindly overwrite target files, destroying custom prompt additions, aliases, and developer preferences in `CLAUDE.md` or `.cursor/rules/`.

Project Architect formalizes architectural constraints into a single source of truth (`constitution.md`), enforces verifiable implementation evidence in task plans, and performs marker-bounded rule injection so projects retain their architectural boundaries over extended agent sessions.

---

## Core Mechanics

### 1. Ground Rules as Hard Constraints
Project ground rules reside at `.specify/memory/constitution.md` using declarative RFC 2119 keywords (`MUST` / `MUST NOT`). Any proposed plan or code change that breaches ground rules is flagged as a critical blocker and must be revised.

### 2. Zero-Invasive Marker Isolation
All injected rules are wrapped inside paired boundary markers (`<!-- RULES START -->` and `<!-- RULES END -->`). Only content between the markers is managed by Project Architect; developer configurations outside the markers (such as custom build scripts, test aliases, or prompt tuning) remain untouched.

### 3. Data-Driven Tradeoffs & Checkpoints
Subjective statements are rejected. Technology choices must cite measurable metrics: cold-start latency, memory overhead, binary footprint, or dependency count. Planning templates require concrete implementation evidence before proceeding to code generation.

### 4. Dual-Mode Adoption & Walk Test
Supports both **Greenfield** and **Brownfield** workflows with an explicit escalation guard against over-scaffolding trivial scripts. Existing repositories run read-only `inventory` first, classify assets as `live / leftover / ghost` before confirmation, and finish with `audit` to guarantee valid links, zero drift, and a lean L0 entry point.

---

## Supported AI Agents

Project Architect distributes rules to 15 major international and Chinese AI programming environments:

| Tool | CLI Key | Target Context File | Injection Strategy |
|---|---|---|---|
| **Universal Agents / Kimi / Doubao Work / Qwen Go** | `agents` | `AGENTS.md` | Marker-wrapped single entry point (aliases: `kimi`, `doubao`, `doubao-work`, `qwen-go`, `qwengo`, `qwenwork`) |
| **Claude Code** | `claude` | `CLAUDE.md` | Marker-wrapped, preserving user header commands |
| **Cursor IDE** | `cursor` | `.cursor/rules/project-rules.mdc` | Automatically injects YAML frontmatter (`alwaysApply: true`) |
| **GitHub Copilot** | `copilot` | `.github/copilot-instructions.md` | Marker-wrapped repository-wide guidelines |
| **Google Gemini CLI** | `gemini` | `GEMINI.md` | Marker-wrapped global and project rules |
| **Windsurf** | `windsurf` | `.windsurf/rules/project-rules.md` | Marker-wrapped Cascade engine rule directory |
| **Trae** | `trae` | `.trae/rules/project_rules.md` | Marker-wrapped ByteDance Trae context |
| **Cline / Roo Code** | `cline` | `.clinerules` | Marker-wrapped VS Code Cline extension |
| **Continue** | `continue` | `.continue/prompts/project-rules.md` | Marker-wrapped Continue rule prompt path |
| **CodeBuddy / WorkBuddy** | `codebuddy` | `CODEBUDDY.md` | Marker-wrapped Tencent CodeBuddy & WorkBuddy shared instructions (alias: `workbuddy`) |
| **Qoder (Alibaba Qoder)** | `qoder` | `.qoder/rules/project-rules.md` | Automatically injects YAML frontmatter (`trigger: always_on`) |
| **Qwen Code CLI** | `qwen` | `QWEN.md` | Marker-wrapped Alibaba Qwen Code CLI root instructions |
| **Tongyi Lingma** | `lingma` | `.lingma/rules/project-rules.md` | Marker-wrapped Alibaba Tongyi Lingma rule directory |
| **Baidu Comate / Zulu** | `comate` | `.comate/rules/project-rules.mdr` | Marker-wrapped Baidu Comate `.mdr` rule file |
| **iFlow CLI** | `iflow` | `IFLOW.md` | Marker-wrapped Alibaba iFlow CLI root instructions |

> **Friendly Aliases, Explicit Overrides & Zero Repo Pollution**: Clients that follow the official `CODEBUDDY.md` or `AGENTS.md` standard (WorkBuddy, Doubao Work, QwenWork / Qwen Go, Kimi Code CLI) can be passed directly by name (for example `--agents workbuddy` or `--agents doubao`); the CLI normalizes them to their official target file without inventing non-standard filenames. Runtime auto-detection also honors `ACTIVE_AGENT` / `CURRENT_AGENT` / `AGENT_TOOL` environment overrides (including all aliases).

### Inject Only What You Use

The table above lists *capabilities*, not defaults. Writing rule files is a change to
someone else's repository: handing a Cursor-only project a `.trae/rules/` directory, a
`.windsurf/rules/` directory and a `GEMINI.md` is repository pollution, not thoroughness.

So the target set is always a confirmed subset, in three steps:

1. **Detect** — `scaffold_rules.py detect` automatically recognizes the active agent tool
   in the current runtime and scans the project for on-disk traces of each tool.
   It is strictly read-only and writes nothing.
2. **Confirm** — the agent highlights the detected active tool and asks which tools you
   actually use. The scan and active detection are evidence and recommendations, not consent:
   finding a trace never authorises writing to it, and a brand-new project (no traces at all)
   is exactly when asking matters most.
3. **Inject** — `--agents` carries only the keys you confirmed (or `--agents current` /
   `--agents auto` as explicit shortcuts only after the user confirms the detected scope).
   A tool you did not mention is never touched, even if it was detected.

`AGENTS.md` is the exception: it is the tool-agnostic entry point that `init` creates
anyway, so it can ride along as a default. The other fourteen targets must each be confirmed.

`--agents` has **no default value** for this reason. Omitting it is an error
(exit code `2`) rather than a silent injection of a whole rule set. `--agents current`
and `--agents auto` are explicit shortcuts to use only after confirming the scope with the user.

---

## Installation & Activation

Project Architect is published as a standard Agent Skill. You can install it directly into any compatible agent runtime (Claude Code, Cursor, Gemini CLI, etc.) using the `npx skills` package manager:

### 1. Skills CLI One-Line Install (Recommended)

```bash
# Install to current project (local workspace only)
npx skills add jnnmia/project-architect

# Or install globally (available across all compatible agents on the machine)
npx skills add jnnmia/project-architect -g -y

# Or install via full GitHub repository URL
npx skills add https://github.com/jnnmia/project-architect.git -g -y
```

### 2. Ask Your AI Agent to Install

Send the following instruction to your AI assistant:

```text
Please install the project-architect Skill for me.
Repository: https://github.com/jnnmia/project-architect
If you support skills CLI, run: npx skills add jnnmia/project-architect
Otherwise, please clone or copy the repository into your skills directory with directory name 'project-architect', ensuring SKILL.md is at the root.
```

### 3. Manual Git Clone

Clone into your runtime's skills directory (replace `<SKILLS_DIR>` with your agent's skills path, e.g. `~/.gemini/config/skills` or `~/.agents/skills`):

```bash
git clone https://github.com/jnnmia/project-architect.git <SKILLS_DIR>/project-architect
```

---

## Usage Guide

Project Architect supports two operating modes: interactively within AI chat sessions (recommended, zero CLI commands needed), or as a standalone CLI tool in your terminal.

### Mode 1: Interactive AI Dialogue (Skill Mode, Recommended)

With the skill installed (via `npx skills add jnnmia/project-architect`), you do not need to memorize or run any Python commands. Simply paste one of the prompt templates into your conversation with Cursor, Claude, or Gemini:

#### Prompt Templates

```text
# Scenario A: Scaffold a new project and define ground rules
Please use project-architect to help me bootstrap a new project: I want to build a local audio slicer utility. Please guide me through non-functional metrics, evaluate technology options, and establish ground rules.

# Scenario B: Extract architecture invariants from an existing repository
Please use project-architect to inspect the current project, extract core layering boundaries and non-negotiable constraints, and inject them into CLAUDE.md and .cursor/rules/.

# Scenario C: Pre-commit checkpoint review on an implementation plan
Please use project-architect to review my current plan (plan.md), checking implementation evidence against our ground rules and highlighting architectural risks.
```

#### Interactive Workflow Walkthrough

When you trigger project initialization, the agent follows a structured decision tree:

```text
[Developer]
I want to build a CLI utility to batch-convert Markdown files into PDFs. Help me scaffold the project.

[Agent questions NFRs along the decision tree]
Understood. Before fixing architecture rules, let us clarify one key constraint:
Does the tool require complex print styling (custom headers/footers, dynamic page numbers, CSS paged media), or is it focused on fast, plain document conversion?
- Option A (Recommended): Lightweight single-binary renderer (cold-start < 30ms, binary < 20MB, zero browser runtime dependencies).
- Option B: Headless browser renderer (supports full CSS, but requires Chromium runtime, distribution size > 150MB).

[Developer]
Let us go with Option A. It must be a self-contained single binary with zero external dependencies.

[Agent asks which tools to configure, after scanning the project for existing traces]
One more decision before I write anything: which AI tools do you use with this repository?
- Option A (Recommended): Cursor and Claude Code — the two you are working in now.
- Option B: also configure GitHub Copilot, Gemini CLI, Windsurf or Trae.
Rule files are written only for the tools you name. I will not drop .trae/ or .windsurf/ directories into a repository that does not use them.

[Developer]
Just Cursor and Claude Code.

[Agent locks stack, generates ground rules, and executes scaffolding in background]
Stack locked: Go 1.22 + pure Go document renderer.
Establishing 3 non-negotiable ground rules:
1. Static Compilation: Core logic MUST compile into a single static binary with zero dynamic C-runtime dependencies.
2. Layer Decoupling: Parser and Renderer modules MUST maintain strict interface-level isolation.
3. Structured Errors: File I/O errors MUST return line-numbered structured diagnostics. Panic calls are forbidden.

[Agent finishes file generation and reports status]
Scaffolded .specify/memory/constitution.md and distributed rules to AGENTS.md, CLAUDE.md, and .cursor/rules/.
```

#### Rule Injection Demonstration (Example: CLAUDE.md)

Before injection, developer-defined commands exist at the top of the file:
```markdown
# My Developer Setup
- test: go test -v ./...
- lint: golangci-lint run
```

After injection, user configurations are fully preserved, and project rules are neatly enclosed within markers:
```markdown
# My Developer Setup
- test: go test -v ./...
- lint: golangci-lint run

<!-- RULES START -->
## Project Governance & Principles (Automated)
Rules Source of Truth: `.specify/memory/constitution.md`

### Core Architectural & Quality Invariants:
#### 1. Static Compilation
- Core logic MUST compile into a single static binary with zero dynamic C-runtime dependencies.
#### 2. Layer Decoupling
- Parser and Renderer modules MUST maintain strict interface-level isolation.
#### 3. Structured Errors
- File I/O errors MUST return line-numbered structured diagnostics. Panic calls are forbidden.

### Engineering Checkpoints:
1. Verify proposed plans against core project rules.
2. Maintain automated test coverage for critical business logic.
3. Keep rule updates within boundary markers without overwriting custom configurations.
<!-- RULES END -->
```

---

### Mode 2: Standalone Terminal Execution (CLI Mode)

Suitable for CI/CD pipelines, headless environments, or developers who prefer command-line automation.

#### Prerequisites
- Python 3.9+ (standard library only; zero external pip dependencies).
- Git.

> **Run every command from the skill root.** `scaffold_rules.py` locates its templates
> relative to its own location, so execute it from the directory that holds both
> `scripts/` and `assets/templates/`. Only `--dir` points at your target project.

> **Not a pip package.** This repository is distributed as an Agent Skill, not as an
> installable Python distribution. Templates live in `assets/templates/` next to the
> script, so `pip install` / `pipx install` are not supported — clone the repository
> (or install it as a skill) and invoke the script in place.

#### 7-Step Pipeline
 
```bash
# Step 1: Read-only inventory & tool detection (inventory + detect)
# For existing repositories run inventory first (--json supported) to classify scale, stacks, and context state; detect checks active runtime agent and tool traces.
python scripts/scaffold_rules.py inventory \
  --dir /path/to/project
python scripts/scaffold_rules.py detect \
  --dir /path/to/project

# Step 2: Initialize ground rules, L0 router AGENTS.md, and planning templates (init)
# Generates .specify/memory/constitution.md, spec/plan/tasks templates, and L0 router AGENTS.md (pass --lang en for English templates; default zh)
python scripts/scaffold_rules.py init \
  --dir /path/to/project \
  --name "my-service" \
  --purpose "High-throughput log parser"

# Step 3: Verify governance compliance (validate)
# Ensures no unresolved placeholders remain, MUST/RFC 2119 (or Chinese normative) keywords exist, and rationales are provided.
# Validating before the first injection keeps an unvetted constitution from being
# spread across every context file.
python scripts/scaffold_rules.py validate \
  --dir /path/to/project

# Step 4: Preview the injection (inject --dry-run)
# Reports whether each target would be created or updated, with the size delta.
# --agents is REQUIRED: list only the tools the user confirmed (or --agents current / --agents auto after confirming scope;
# pass --mode pointer for lightweight pointers — include 'agents' in --agents or keep a managed AGENTS.md).
python scripts/scaffold_rules.py inject \
  --dir /path/to/project \
  --agents "agents,claude,cursor" \
  --strict --dry-run

# Step 5: Apply for real, once the preview looks right (optionally pass --max-rule-len or --mode pointer to keep full summary only in AGENTS.md)
python scripts/scaffold_rules.py inject \
  --dir /path/to/project \
  --agents "agents,claude,cursor" \
  --strict

# Step 6: Context audit (audit, read-only)
# Checks relative links and @imports resolve within root, boundary markers are intact, injected blocks match constitution, and context budgets hold
# Optional: --agents "<subset>", --max-entry-lines 120, --max-tokens 4000, --max-rule-len 200, --strict
python scripts/scaffold_rules.py audit \
  --dir /path/to/project

# Step 7: Rollback and clean up injected rules (eject, supports --dry-run and --agents current / --agents auto)
# Strips lifecycle marker blocks safely; removes pure generated files and cleans empty parent directories.
python scripts/scaffold_rules.py eject \
  --dir /path/to/project \
  --agents "agents,claude,cursor"
```

> `--dry-run` writes nothing: it reports whether each target would be created or
> updated, with the size delta. Preview and write share one code path, so the
> preview cannot disagree with the real run. To roll back an applied change safely,
> run the `eject` subcommand.

#### Exit Codes

Scripted callers must branch on the exit code rather than matching output text.

| Code | Meaning |
|---|---|
| `0` | Success (including `detect` and `inventory` when no traces exist) |
| `1` | Rule-level failure: validation errors, `audit` failures (broken links, drift, marker corruption, missing `alwaysApply: true` in Cursor `.mdc` or `trigger: always_on` in Qoder rules, empty `--agents`, or `--strict` alerts for context budgets / missing targets / zero principles), `inject --strict` errors (no principles extracted or `--mode pointer` missing a managed `AGENTS.md`), an unrecognised `--agents` key (atomic rejection — nothing written), or `detect --fail-if-empty` finding neither on-disk traces nor an active runtime agent (or no active agent under `--active-only`) |
| `2` | I/O or argument failure: missing or non-directory `--dir`, unreadable or unwritable constitution/target file (directory collision, permission error, or non-UTF-8 encoding), missing asset template, `--constitution-path` or symlink escaping the project root (including null bytes or Windows drive paths), missing required `--agents`, or negative integer flags |

All generated files are written as **UTF-8 without BOM, LF line endings**, so the same
input produces byte-identical output on Windows and Linux.

#### Terminal Execution Sample Output

```bash
$ python scripts/scaffold_rules.py init --dir ./md2pdf --lang en --name "md2pdf" --purpose "Lightweight conversion CLI"
[CREATED] Constitution initialized at: ./md2pdf/.specify/memory/constitution.md
[CREATED] Template copied to: ./md2pdf/templates/plan-template.md
[CREATED] Template copied to: ./md2pdf/templates/spec-template.md
[CREATED] Template copied to: ./md2pdf/templates/tasks-template.md
[CREATED] Baseline AGENTS.md created at: ./md2pdf/AGENTS.md
[SUCCESS] Project rule scaffolding complete.

$ python scripts/scaffold_rules.py validate --dir ./md2pdf
[PASS] Constitution './md2pdf/.specify/memory/constitution.md' meets all governance criteria.

$ python scripts/scaffold_rules.py inject --dir ./md2pdf --agents "agents,claude,cursor" --strict --dry-run
[DRY-RUN] would update ./md2pdf/AGENTS.md (1752 -> 3915 bytes, +2163)
[DRY-RUN] would create ./md2pdf/CLAUDE.md (0 -> 2162 bytes, +2162)
[DRY-RUN] would create ./md2pdf/.cursor/rules/project-rules.mdc (0 -> 2189 bytes, +2189)
[SUCCESS] Preview complete: 3 agent file(s) would be affected.
[DRY-RUN] Nothing was written. Re-run without --dry-run to apply.

$ python scripts/scaffold_rules.py inject --dir ./md2pdf --agents "agents,claude,cursor" --strict
[UPDATED] agent context: ./md2pdf/AGENTS.md
[CREATED] agent context: ./md2pdf/CLAUDE.md
[CREATED] agent context: ./md2pdf/.cursor/rules/project-rules.mdc
[SUCCESS] Successfully injected rules into 3 agent file(s).

$ python scripts/scaffold_rules.py audit --dir ./md2pdf
[PASS] Audited 3 agent context file(s): links valid, 3 managed rules block(s) in sync.
```

---

## Project Topology

```text
project-architect/
├── SKILL.md                          # Skill metadata and core workflow
├── README.md                         # Chinese documentation
├── README.en.md                      # English documentation
├── LICENSE                           # MIT License
├── CONTRIBUTING.md                   # Collaboration and contributing guidelines
├── pyproject.toml                    # Project metadata and pytest parameters (not a pip package)
├── .gitignore                        # Git ignore patterns
├── .github/workflows/ci.yml          # GitHub Actions CI workflow
├── scripts/
│   └── scaffold_rules.py             # Scaffolding and marker injection engine
├── references/
│   ├── agent-rules-mapping.md        # AI context file mapping details
│   ├── brownfield-adoption-guide.md  # Brownfield inventory, classification, and convergence guide
│   ├── constitution-guide.md         # Ground rules authoring guide
│   └── tech-stack-decision-matrix.md # Quantified tech stack selection matrix
├── assets/templates/
│   ├── agents-template.en.md         # English L0 router entry AGENTS.md template
│   ├── agents-template.md            # L0 router entry AGENTS.md template
│   ├── constitution-template.en.md   # English baseline ground rules template
│   ├── constitution-template.md      # Baseline ground rules template
│   ├── plan-template.md              # Plan template with evidence checks
│   ├── spec-template.md              # Specification template
│   └── tasks-template.md             # Task breakdown with test gates
├── tests/
│   └── test_scaffold_rules.py        # Automated test suite (init/detect/inventory/inject/audit/eject/validate)
└── examples/minimal-cli/             # Complete sample project demonstration
```

---

## Automated Testing

Project Architect includes a test suite covering initialization, idempotency, marker recovery, frontmatter handling, and error detection.

```bash
# Run with Python standard unittest
python -m unittest discover -s tests -p "test_*.py" -v

# Or run with pytest
pytest -v
```

---

## Contributing

Issues and Merge Requests are welcome. Before contributing, please review the development baseline:
- Strictly maintain zero external runtime dependencies (Python standard library only).
- Strictly adhere to the zero-emoji policy.
- Follow the concise commit message guidelines.
- Add unit tests for any new features or bug fixes.

---

## Changelog

| Version | Release Date | Description |
|---|---|---|
| **v1.4.1** | 2026-12-09 | Adversarial-audit hardening: strengthens `resolve_within` (rejects Windows drive prefixes, backslashes, and null bytes), makes `eject` symlink-safe (never deletes symlink targets or prunes through symlinked parents), and adds fence-aware lossless marker recovery; `audit` now enforces Cursor `.mdc` `alwaysApply: true` frontmatter and catches escaping parent symlinks; upgrades Cursor/Qoder frontmatter parsing (empty blocks, duplicate keys, inline comments, `alwaysApply: true`), enforces atomic `inject`/`eject` pre-validation, fixes multi-line HTML comment vs inline-code stripping order, and maps `PermissionError`/`ValueError` cleanly to exit `2`; tightens askpass matching and `qwen_go`/`qwen-work` process regexes, adds leaf-file signature detection and relative pointer paths, ignores code/comment placeholders in `validate`, and switches `init` to single-pass template rendering. Test suite: 138 -> 154 cases. |
| **v1.4.0** | 2026-12-09 | Expands domestic Chinese AI coding & agent ecosystem support (15 canonical targets + 7 official standard aliases): adds Tencent CodeBuddy / WorkBuddy (`CODEBUDDY.md`), Alibaba Qoder (`.qoder/rules/project-rules.md` with automatic `trigger: always_on` YAML frontmatter injection and audit validation), Qwen Code CLI (`QWEN.md`), Tongyi Lingma (`.lingma/rules/project-rules.md`), Baidu Comate / Zulu (`.comate/rules/project-rules.mdr`), and iFlow CLI (`IFLOW.md`); adds `workbuddy`, `doubao`, `doubao-work`, `qwen-go`, `qwengo`, `qwenwork`, and `kimi` friendly aliases with full runtime environment, terminal/askpass, ancestor-process, and on-disk auto-detection. Test suite: 133 -> 138 cases. |
| **v1.3.0** | 2026-12-09 | Introduces L0 router entry templates (`AGENTS.md`) and bilingual initialization (`init --lang zh/en`); adds `--mode pointer` single-hub sync, read-only `audit` (link resolution, marker integrity, sync drift, context budgets), and read-only `inventory` with brownfield adoption guardrails (`greenfield` / `lightweight` / `brownfield` and `live / leftover / ghost` classification); hardens symlink containment, marker normalization, Markdown link parsing, and exit code 2 I/O handling; drops duplicate `README.zh-CN.md`, refreshes `examples/minimal-cli`, and requires Python 3.9+. Test suite: 83 -> 133 cases. |
| **v1.2.1** | 2026-10-15 | Adds automatic recognition of active agent tools from runtime environment (`CLAUDE_CODE`, `CURSOR_AGENT`, `ANTIGRAVITY_AGENT`, `GEMINI_CLI`, `WINDSURF_AGENT`, `TRAE_AGENT`, etc.); adds `--active-only` flag to `detect`; natively supports `--agents auto` (resolves active agent + on-disk traces) and `--agents current` in `inject` and `eject`. |
| **v1.2.0** | 2026-09-18 | Adds reverse rollback and cleanup subcommand `eject` (with marker stripping, pure generated file removal, and `--dry-run`); expands agent ecosystem with native Cline (`.clinerules`) and Continue (`.continue/prompts/project-rules.md`) support; adjusts `detect` default exit code to 0 on empty project (adds `--fail-if-empty` for strict CI); validates Chinese normative assertions (必须/严禁/不得/禁止) and rationale terms; adds `--max-rule-len` (default 200, 0 disables). Test suite: 61 → 68 cases. |
| **v1.1.0** | 2026-09-18 | Adds a read-only `detect` subcommand and a `--dry-run` preview for injection. `inject` now requires an explicit `--agents` list instead of defaulting to a broad set, so rule files are never written for tools a project does not use. Fixes platform-dependent output (UTF-8/LF, byte-identical on Windows and Linux), blocks `--constitution-path` from escaping the project root, and parses constitutions written as level-2 sections. `pip install` is no longer declared as a supported channel. Test suite: 13 → 61 cases. |
| **v1.0.1** | 2026-09-15 | Refined wording in core descriptions and templates to eliminate AI buzzwords, streamlined rule injection prompts, and updated verification checklists. |
| **v1.0.0** | 2026-09-15 | Baseline release. Features five-stage architectural workflow, ground rules scaffolding, multi-agent marker injection, automated test suite, open-source documentation, and working CLI example. |

---

## License

Released under the [MIT License](./LICENSE).
