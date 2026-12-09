<!--
SYNC IMPACT REPORT
==================
Version change: 0.0.0 -> 1.0.0
Bump rationale: Initial baseline of project ground rules.

Principles defined:
  I.   Architectural Separation & Single Responsibility
  II.  Test-Backed Quality Gate (NON-NEGOTIABLE)
  III. Dependency & Resource Discipline
  IV.  Security, Privacy & Environmental Compatibility

Templates reviewed for alignment:
  [x] plan-template.md: Rules Check configured
  [x] spec-template.md: Requirements trace to principles
  [x] tasks-template.md: Testing and quality tasks included
-->

# [PROJECT_NAME] Constitution

## Overview
[PROJECT_NAME] is [PROJECT_PURPOSE_SUMMARY]. This document defines the non-negotiable engineering ground rules and quality baselines shared by design, implementation, and automated checks.

---

## Core Principles

### 1. Architectural Separation & Single Responsibility
- Layers MUST maintain strict one-way dependencies; reverse cross-layer imports and circular dependencies are forbidden.
- Core business logic MUST stay decoupled from transport protocols and presentation layers (CLI/Web/GUI) so it remains independently testable.
- Public contracts and internal modules MUST be explicitly separated; private internals MUST NOT be imported across package boundaries.

*Rationale:* Clear layering boundaries keep core logic independent of delivery mechanisms and make isolated testing and replacement straightforward.

### 2. Test-Backed Quality Gate (NON-NEGOTIABLE)
- All behavioral changes MUST include automated test coverage; a passing test suite is mandatory before merging.
- Critical workflows and contract changes MUST follow a test-first cycle: state expectation -> write failing test -> implement -> pass -> refactor.
- Unit and integration tests MUST isolate external network dependencies via mocks or stubs for deterministic offline execution.

*Rationale:* Automated tests protect core invariants and prevent silent regressions across iterations.

### 3. Dependency & Resource Discipline
- Any new third-party dependency MUST carry an explicit architectural rationale; standard library or existing dependencies MUST be preferred.
- Resource handles (files, database connections, network sockets) MUST be explicitly released and operations kept idempotent.
- Core latency and memory usage MUST respect project baselines; unbounded in-memory retention is forbidden.

*Rationale:* Limiting external dependencies reduces supply-chain and packaging overhead; disciplined cleanup prevents leaks in long-running processes.

### 4. Security, Privacy & Environmental Compatibility
- Source code and config files MUST NOT contain plaintext secrets (passwords, tokens, private keys, or internal credentials).
- File system and external input handling MUST guard against path traversal, command/template injection, and privilege escalation.
- Core tools and scripts MUST stay cross-platform and MUST NOT hardcode non-portable OS-specific assumptions.

*Rationale:* Preventing secret leaks and path escapes protects environments and keeps tooling reliable across platforms.

---

## Development Workflow & Checkpoints

Follow this staged workflow for all changes:
1. **Spec Phase**: Define user requirements and acceptance scenarios with clear `MUST` / `SHOULD` boundaries.
2. **Plan Phase**: Design the architecture and complete the Rules Check gate against Core Principles.
3. **Tasks Phase**: Decompose architectural invariants, test-first cases, and measurable indicators into discrete tasks.
4. **Implement Phase**: Deliver each task with tests; avoid unrelated out-of-scope edits.
5. **Verify Phase**: Pass the full test suite and context audit before handoff.

---

## Rules Maintenance

1. **Compliance**: New designs and code MUST obey established principles. If a rule conflicts with new needs, explicitly amend the constitution before bypassing it.
2. **Versioning (SemVer)**:
   - **MAJOR**: Remove, deprecate, or incompatibly change existing principles.
   - **MINOR**: Add principles, checkpoints, or substantial guidance.
   - **PATCH**: Clarifications, typo fixes, or formatting adjustments.
3. **Change Log**: Record rationale and summary in the Sync Impact Report whenever principles change.
