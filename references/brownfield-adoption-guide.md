# 存量仓库接入指南 (Brownfield Adoption & Guardrails)

当目标仓库已有源码、测试、历史规约或残留 Agent 规则文件时，禁止直接套用从零立项模板强行推倒重来，也禁止在不清点现状的情况下直接覆盖或删除旧规则。请遵循本指南完成**盘点 -> 分类 -> 确认 -> 收敛 -> 审计**闭环。

---

## 1. 模式选择与防过度脚手架守卫 (Escalation Ladder / Don't Over-Structure)

并非所有任务都需要完整的 `.specify/` 与多模板脚手架。启动前优先执行只读盘点：

```bash
python scripts/scaffold_rules.py inventory --dir <项目路径>
```

| 档位 / 模式 | 触发条件 | 推荐动作 | 禁止动作 |
|---|---|---|---|
| **轻量模式 (`lightweight`)** | 1~2 个独立脚本或一次性原型、无构建清单、无测试套件 | 直接在对话中约定关键边界即可（必要时仅保留最小代码约束） | 禁止为一次性小脚本生成 `.specify/` 与全套模板目录 |
| **新建模式 (`greenfield`)** | 空目录或尚无核心代码与工具配置 | 走完整 5 阶段立项流（需求澄清 -> 技术选型 -> 底线规则 -> 脚手架 -> 冷启动自检） | 禁止跳过选型直接编码，禁止未确认全量注入 |
| **存量接入 (`brownfield`)** | 已有源码、依赖清单（`pyproject.toml`/`package.json`/`go.mod` 等）、测试或已有 Agent 上下文文件 | 跳过“从零选型”，从实际代码与测试中提炼现行架构纪律并做增量收敛 | 禁止覆盖已有用户指令，禁止未经确认清理旧文件 |

---

## 2. 存量资产三维分类法 (`live` / `leftover` / `ghost`)

在提取项目规则和整理旧文档前，必须先把现有文件与规则声明分入以下三类：

| 分类 | 定义 | 典型软件仓库实例 | 处理原则 |
|---|---|---|---|
| **`live`**（现行有效） | 正在生效、被实际代码与 CI 执行验证的约束与事实 | 正在运行的 `ci.yml` 检查、当前包管理清单、代码中实际遵循的分层边界与测试框架 | **事实源所在**：代码与通过的 CI 优先于过时文档；提炼进 `.specify/memory/constitution.md` 并附带代码/配置依据 |
| **`leftover`**（历史遗留） | 仍留在磁盘上、曾被使用但已非主路径或已被新格式替代的文件 | 旧版 `.cursorrules`（同时已有 `.cursor/rules/`）、未迁移到标记块的零散手写提示词 | **未确认不删除**：先检查是否仍有脚本/外部配置/CI 引用；保留并提示用户是否手动迁移或归档，绝不静默删文件 |
| **`ghost`**（幽灵占位） | 仅存在于早期文档、TODO、空壳占位或愿望清单中，但代码里从未真正落地或接线 | `README`/`DESIGN.md` 里写的“支持分布式插件市场”“全链路微服务”但仓库实际为单进程脚本 | **严禁当成现行规则**：不得把 `ghost` 愿景直接写成 `constitution.md` 的 MUST 约束，必须标出差异并向用户澄清是补实现还是剔除 |

> **冲突裁决铁律**：当注释、历史文档与源码/测试行为不一致时，以**源码实现与通过的测试/CI** 为准，并在收敛提案中显式向用户标注该冲突。

---

## 3. 存量项目 5 步收敛流程 (Brownfield 5-Step Convergence)

1. **只读盘点（Zero Write）**：运行 `inventory --dir <路径>` 与 `detect --dir <路径>`，掌握技术栈清单、代码规模、现有 `managed` / `unmanaged` / `corrupted-markers` 上下文文件以及 `.cursorrules` 等遗留项。
2. **资产分类与外部依赖排查**：
   - 将既有文档和上下文文件逐条标注为 `live` / `leftover` / `ghost`。
   - 核查仓库外消费者是否硬编码了某个路径（如公司统一 CI 脚本、monorepo 根配置、定时任务或外部 Wiki 链接），存在未知引用时主动询问开发者。
3. **提出收敛方案并请求用户确认（Approval Gate）**：
   - 向用户展示拟写入 `.specify/memory/constitution.md` 的 `live` 原则草案；
   - 列出受影响的上下文文件（已有手写内容将保留在 `<!-- RULES START/END -->` 之外）、遗留文件处置建议（如 `.cursorrules`），并确认目标 `--agents` 子集与 `--mode`（多工具优先推荐 `pointer`）。
   - **未获明确同意前，不写入、不移动、不删除任何文件。**
4. **非侵入落地（Non-Invasive Execution）**：
   - `init`：若工程已有 `AGENTS.md`，脚本会 `[SKIP]` 保留用户原内容，不覆盖；
   - 写入确认后的 `constitution.md`，执行 `validate` 通过检查；
   - 先运行 `inject --agents "agents,<确认工具>" --mode pointer --dry-run` 预览字节增量（使用 `pointer` 模式时必须包含 `agents`，或保证项目已存在纳管的 `AGENTS.md`），确认无误后再真正落盘。
5. **只读审计与冷启动验收（Audit & Walk Test）**：
   - 运行 `audit --dir <路径>`，确认所有相对路径、`@import` 指针、成对标记块、规则同步状态及上下文体积预算均正常。

---

## 4. 冷启动 Walk Test 清单 (Cold-Start Verification)

假设下一轮对话打开仓库的 Agent **没有任何历史聊天记忆**，交接前逐项核对：

1. **两跳定位**：打开根目录 `AGENTS.md`，能否直接看清“我在哪”“规则事实源在哪”“提需求/写方案/拆任务该去哪个文件”，无需翻遍全仓。
2. **单点事实源无漂移**：若使用多工具（如同时用 Claude Code + Cursor + Gemini CLI），是否已通过 `--mode pointer` 将完整摘要收敛在 `AGENTS.md`，其余文件仅保留轻量指针。
3. **零断链与同步一致**：`python scripts/scaffold_rules.py audit --dir <路径>` 返回退出码 `0`。
4. **上下文体积受控**：`AGENTS.md` 是否保持精简 L0 路由角色（建议 <= 120 行、单上下文文件 <= 4000 估算 tokens），未把大段设计正文塞进入口文件。
5. **状态落盘可读**：仅凭磁盘上的 `.specify/memory/constitution.md`、`AGENTS.md` 与 `templates/`（或特性规格目录），新会话 Agent 即可判断当前约束与下一步卡点，无需翻找聊天记录。
