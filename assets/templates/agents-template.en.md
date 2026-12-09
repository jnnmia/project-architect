# [PROJECT_NAME] - Agent Governance

> [PROJECT_NAME]: [PROJECT_PURPOSE_SUMMARY]. This file is the cross-agent L0 routing entry: it points to core rules and stage templates without duplicating details.

## Where Things Live

| Path | Responsibility |
|---|---|
| [`.specify/memory/constitution.md`](./.specify/memory/constitution.md) | Core engineering standards and non-negotiable ground rules (Single Source of Truth) |
| [`templates/spec-template.md`](./templates/spec-template.md) | Feature specification template (scope guard and acceptance scenarios) |
| [`templates/plan-template.md`](./templates/plan-template.md) | Architecture and implementation plan template (includes Rules Check gate) |
| [`templates/tasks-template.md`](./templates/tasks-template.md) | Task breakdown and test-first checklist template |

## Route by Task

| Scenario | Read / Copy First | Required Gate (Check) Before Proceeding |
|---|---|---|
| Propose new feature or scope change | [`templates/spec-template.md`](./templates/spec-template.md) | Explicit In/Out-of-Scope and testable acceptance criteria |
| Design architecture or APIs | [`templates/plan-template.md`](./templates/plan-template.md) + [`.specify/memory/constitution.md`](./.specify/memory/constitution.md) | All Rules Check rows `PASS`, zero layering/dependency violations |
| Break down implementation & tests | [`templates/tasks-template.md`](./templates/tasks-template.md) | Write failing tests before implementation (Red -> Green -> Refactor) |
| Amend ground rules | [`.specify/memory/constitution.md`](./.specify/memory/constitution.md) | Bump SemVer + changelog, pass `validate`, and re-sync context files |

## The One Rule

You MUST NOT proceed to implementation until the preceding stage's check has passed.
