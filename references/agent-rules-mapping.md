# AI 编码助手规则映射规范 (Agent Rules Mapping)

本规范定义主流 AI 编码助手的规则发现路径、格式要求与标记隔离契约。

---

## 1. 助手规则文件拓扑

| Agent / IDE 标识 | CLI Key | 规则发现路径 | 格式与 Frontmatter 特性 |
|---|---|---|---|
| **Antigravity / Codex / Kimi / 豆包工作 / 千问 Go / 通用** | `agents` | `AGENTS.md` | 跨平台标准规约，单一事实源（兼容别名：`kimi`、`doubao`、`doubao-work`、`qwen-go`、`qwengo`、`qwenwork`） |
| **Claude / Claude Code** | `claude` | `CLAUDE.md` | 项目根目录 Markdown |
| **GitHub Copilot** | `copilot` | `.github/copilot-instructions.md` | 仓库级说明文档 |
| **Google Gemini CLI** | `gemini` | `GEMINI.md` | 项目根目录 Markdown |
| **Cursor** | `cursor` | `.cursor/rules/project-rules.mdc` | 头部强制包含：`---\nalwaysApply: true\n---` |
| **Windsurf** | `windsurf` | `.windsurf/rules/project-rules.md` | IDE 规则目录 |
| **Trae** | `trae` | `.trae/rules/project_rules.md` | 字节跳动 Trae 规则目录 |
| **Cline / Roo Code** | `cline` | `.clinerules` | 项目根目录通用指令 |
| **Continue** | `continue` | `.continue/prompts/project-rules.md` | 提示词与规约目录 |
| **CodeBuddy / WorkBuddy** | `codebuddy` | `CODEBUDDY.md` | 腾讯 CodeBuddy / WorkBuddy 共享项目级指令（兼容别名：`workbuddy`） |
| **Qoder (阿里 Qoder)** | `qoder` | `.qoder/rules/project-rules.md` | 头部强制包含：`---\ntrigger: always_on\n---` |
| **Qwen Code CLI (通义千问 Code)** | `qwen` | `QWEN.md` | 项目根目录 Markdown |
| **通义灵码 (Tongyi Lingma)** | `lingma` | `.lingma/rules/project-rules.md` | 阿里云通义灵码规则目录 |
| **百度文心快码 (Baidu Comate / Zulu)** | `comate` | `.comate/rules/project-rules.mdr` | Comate 专用 `.mdr` 规则文件 |
| **iFlow CLI (心流)** | `iflow` | `IFLOW.md` | 阿里心流 CLI 项目根目录 Markdown |

> **别名归一化**：传入 `--agents workbuddy` 会自动映射至官方共享文件 `CODEBUDDY.md`（`codebuddy`）；传入 `doubao`、`doubao-work`、`qwen-go`、`qwengo`、`qwenwork`、`kimi` 会自动映射至开放标准入口 `AGENTS.md`（`agents`），不捏造非官方文件名。`ACTIVE_AGENT` / `CURRENT_AGENT` / `AGENT_TOOL` 环境变量覆盖同样支持上述别名。

---

## 2. 注入范围界定 (Target Selection)

上表是**能力边界，不是默认清单**。注入范围 MUST 是**用户确认过的工具子集**，禁止照表全量铺开 ——
用户没在用的工具，写进去的规则文件就是仓库里的垃圾。

| 步骤 | 动作 | 说明 |
|---|---|---|
| 1 | `scaffold_rules.py detect` | 自动识别当前环境正在使用的 Agent 工具，并扫描工程各工具落盘痕迹。**只读，不写任何文件**（默认退出码 0） |
| 2 | 向用户确认 | 优先推荐当前正在使用的 Agent，结合工程历史痕迹与用户确认注入范围 |
| 3 | `inject --agents "<子集>" --dry-run` | **先预览**：支持显式子集，或在用户确认范围后使用 `--agents current` / `--agents auto`，列出新建/更新与字节增量，不写文件（可选 `--mode pointer`） |
| 4 | `inject --agents "<子集>"` | 预览无误后真正落盘，只写确认过的键 |
| 5 | `scaffold_rules.py audit` | **只读审计**：检查上下文链接与 `@import` 可解析性、标记完整性、与宪法的同步漂移及体积预算 |
| 6 | `eject --agents "<子集>"` | **一键清理**：剥离指定工具标记块（`--agents current` 仅清理当前活跃 Agent，不隐式剥离 `AGENTS.md`）；若文件无用户手写内容则直接安全回收 |

> `inject` 会改写仓库里已存在的文件，因此 `--dry-run` 是默认动作而非可选项。
> 预览与写入共用同一段代码路径，二者不可能不一致。回滚：运行 `eject` 或删除 `<!-- RULES START/END -->` 之间的整段。

- **证据与智能推荐 ≠ 越权授权**：识别到当前 Agent 或落盘痕迹只作为推荐证据，仍须问过用户确认。
- **探测为空时更要问**：全新工程且无活跃 Agent 标记时，不存在任何可以替用户作答的依据。
- **默认例外**：`AGENTS.md` 是跨平台通用入口，`init` 本身即创建（内置 L0 路由表），可作默认随附项；其余目标逐个确认。
- **`--agents` 无默认值**：省略即报错退出（退出码 `2`）。只有在用户明确同意采用 `detect` 展示的范围后，才可使用 `--agents current` 或 `--agents auto` 作为快捷参数。


---

## 3. 标记隔离注入标准 (Boundary Markers)

自动化同步通过生命周期标记实现无侵入更新，严格保护标记外的用户私有内容：

```markdown
<!-- RULES START -->
## 项目治理与核心原则（自动生成）
规则事实源： `.specify/memory/constitution.md`
[规则条目自动注入区域]
<!-- RULES END -->
```

> 若宪法原文为英文，注入标题与标签自动切换为英文（`## Project Governance & Principles (Automated)` / `Rules Source of Truth: ...`）。

- **注入原则**：存在成对标记时就地替换；存在单边损坏标记、反转或重复标记时自动归一化为单一有效块；不存在标记时追加到末尾。
- **安全红线**：目标路径与内部符号链接强制限制在项目根目录内，严禁 `..` 越权路径穿越；统一 UTF-8 无 BOM 编码与 `\n` 换行。

---

## 4. 注入模式：Inline 与 Pointer (`--mode`)

| 模式 | `AGENTS.md` 写入内容 | 其他目标写入内容 | 适用场景 |
|---|---|---|---|
| `inline`（默认） | 完整规则摘要 | 完整规则摘要 | 单工具独立使用或追求自包含阅读 |
| `pointer` | 完整规则摘要（L0 单点事实源） | Claude 写 `@AGENTS.md`、Gemini 写 `@./AGENTS.md`，其余目标写指向 `AGENTS.md` 与宪法的相对链接 | 多工具协作，减少重复副本与同步漂移 |

- **Pointer 前置约束**：使用 `--mode pointer` 时，MUST 将 `agents` 一并加入 `--agents`（或目标项目已存在带有效 `<!-- RULES START/END -->` 块的 `AGENTS.md`）。若 `AGENTS.md` 缺失或尚未纳管，`--strict` 会以退出码 `1` 中止。
