# [PROJECT_NAME] - Agent Governance

> [PROJECT_NAME]：[PROJECT_PURPOSE_SUMMARY]。本文件为跨 Agent 统一 L0 路由入口，仅负责定位核心规则与阶段模板，不堆砌实现细节。

## Where Things Live

| 路径 | 职责 |
|---|---|
| [`.specify/memory/constitution.md`](./.specify/memory/constitution.md) | 项目核心工程规范与不可违背底线规则（单一事实源） |
| [`templates/spec-template.md`](./templates/spec-template.md) | 需求规格说明模板（范围守卫与验收场景） |
| [`templates/plan-template.md`](./templates/plan-template.md) | 架构与技术方案模板（含核心规则自检表） |
| [`templates/tasks-template.md`](./templates/tasks-template.md) | 任务拆解与测试先行清单模板 |

## Route by Task

| 场景 | 先读 / 复制 | 推进前必须通过的卡点 (Check) |
|---|---|---|
| 提出新需求或变更范围 | [`templates/spec-template.md`](./templates/spec-template.md) | 明确 In/Out-of-Scope 与可测验收场景 |
| 制定技术或接口方案 | [`templates/plan-template.md`](./templates/plan-template.md) + [`.specify/memory/constitution.md`](./.specify/memory/constitution.md) | 规则自检表全部 `PASS`，无架构分层/依赖违规 |
| 拆解开发与测试任务 | [`templates/tasks-template.md`](./templates/tasks-template.md) | 关键路径先写失败测试（Red -> Green -> Refactor） |
| 修订工程底线规则 | [`.specify/memory/constitution.md`](./.specify/memory/constitution.md) | 同步 SemVer 与变更说明，执行校验并刷新上下文 |

## The One Rule

前一步卡点（Check）未通过之前，MUST NOT 跳过进入编码实现。
