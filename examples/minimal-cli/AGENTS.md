# AGENTS.md — audioclip

轻量无依赖音频切片与格式转换命令行工具

## Where Things Live

- [README.md](README.md) — 示例说明与校验命令
- [constitution.md](.specify/memory/constitution.md) — 核心治理原则与事实源（不可违反约束）
- [spec-template.md](templates/spec-template.md) — 功能规格与验收标准模板
- [plan-template.md](templates/plan-template.md) — 架构方案与实施计划模板
- [tasks-template.md](templates/tasks-template.md) — 任务拆解与验证卡点模板

## Route by Task

| 任务类型 | 先读 |
| --- | --- |
| 了解示例用途 | `README.md` |
| 设计新功能 / 重构方案 | `constitution.md` -> `plan-template.md` |
| 确认范围与验收标准 | `spec-template.md` -> `tasks-template.md` |

## The One Rule

改代码前对照下方注入原则与 `.specify/memory/constitution.md`，所有新约束优先沉淀到宪法后重新 `inject` 同步。


<!-- RULES START -->
## 项目治理与核心原则（自动生成）
规则事实源： `.specify/memory/constitution.md`

### 核心架构与质量不变量：
#### 1. 架构分离与单一职责 (Architectural Separation & Single Responsibility)
- 系统各层之间 MUST 保持单向依赖与解耦，严禁跨层反向调用或循环依赖。
- 业务逻辑 MUST 与传输协议、界面展现（CLI/Web/GUI）严格分离，保持核心逻辑独立可测。
- 公共接口与内部实现 MUST 明确区分，私有模块禁止跨包边界直接引用。
#### 2. 测试先行与质量保障 (Test-Backed Quality Gate - NON-NEGOTIABLE)
- 所有行为变更 MUST 附带自动化测试覆盖，测试套件执行通过作为功能合并的基础条件。
- 关键业务流程与接口变更 MUST 遵循测试先行流程：明确预期 -> 编写失败测试 -> 实现代码 -> 测试通过 -> 重构。
- 单元测试与端到端测试 MUST 隔离外部网络依赖，通过 Mock/Stub 实现确定性离线执行。
#### 3. 依赖与资源节约 (Dependency & Resource Discipline)
- 引入任何新第三方依赖 MUST 具备明确的架构论证（Rationale），优先使用标准库或既有依赖。
- 资源操作（文件句柄、数据库连接、网络套接字）MUST 严格保证释放与幂等性。
- 核心逻辑性能指标与内存占用 MUST 符合项目约束基线，严禁无上限的内存驻留。
#### 4. 安全合规与环境兼容 (Security, Privacy & Environmental Compatibility)
- 源码与配置文件中 MUST NOT 包含任何明文敏感信息（密码、Token、私钥、内部凭据）。
- 所有涉及文件系统与外部输入的操作 MUST 防御路径穿越、非法注入与权限越权。
- 核心能力与辅助脚本 MUST 保持跨平台兼容性，严禁硬编码特定平台独占的不可移植特性。

### 工程卡点：
1. 方案推进前 MUST 对照项目核心规则自检。
2. 核心业务逻辑 MUST 保持自动化测试覆盖。
3. 规则更新 MUST 只落在边界标记内，不得覆盖自定义配置。
<!-- RULES END -->
