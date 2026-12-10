---
name: project-architect
description: "用于新项目立项、技术选型对比、存量仓库规则收敛与上下文审计。分析业务需求与非功能指标（或盘点既有工程代码与文档），确立核心工程规则（分层隔离、单测保障、依赖控制），通过 L0 路由与非侵入标记同步至 Cursor、Claude Code、GitHub Copilot、Gemini CLI 及 Trae、CodeBuddy/WorkBuddy、Qoder、通义灵码、Qwen Code、百度 Comate、iFlow 等国内外工具。当用户需要新项目立项、技术选型权衡、存量项目补全/重构 AI 规则或防止脚手架过度设计时使用。"
compatibility: "需要本地已安装 Python 3.9+ 环境（仅使用标准库）。"
allowed-tools: read edit glob grep bash
metadata:
  version: "1.4.1"
  author: jnnmia
  agent_created: true
  tags:
    - architecture
    - tech-stack
    - ground-rules
    - checkpoints
---


# Project Architect (项目架构与规则搭建师)

面向新项目立项（Greenfield）与存量仓库收敛（Brownfield）的工程规范脚手架。先判断规模是否值得建架，再确立分层、单测与依赖控制底线，避免后续 AI 辅助编码随意膨胀依赖或偏离既定架构。

> **定位边界**：本技能服务**软件工程研发项目**（代码库、CLI/API/Web 应用等）。若任务属于非工程领域（行业调研、长文写作、客户方案交付或知识库沉淀），请改用姊妹技能 **[workspace-architect](https://github.com/jnnmia/workspace-architect)**。

---

## 模式选择与防过度脚手架守卫 (Mode Selection & Escalation Guard)

> 存量接入细则: `references/brownfield-adoption-guide.md`

并非所有工程都需要完整的 `.specify/` 与三模板目录。动手前先用只读盘点判断当前属于哪种档位（`inventory --dir <项目路径>`）：

| 模式 | 适用场景 | 执行路径 |
|---|---|---|
| **轻量模式 (`lightweight`)** | 1~2 个独立脚本或一次性原型、无依赖清单、无测试套件 | 直接在对话中明确关键边界，**禁止**为一次性脚本强行铺设 `.specify/` 与全套模板 |
| **新建模式 (`greenfield`)** | 空目录或尚无核心代码与工具配置 | 走完整 `阶段 1 -> 阶段 5` 立项与选型流 |
| **存量接入 (`brownfield`)** | 已有源码、构建清单、测试或既有 Agent 上下文文件 | 跳过“从零选型”，先只读 `inventory` + `detect`，将现有文档/规则分类为 `live` / `leftover` / `ghost`：代码与通过的 CI 为事实源，**不把未落地的 `ghost` 愿景写入宪法**，**未经确认不删除 `leftover`（如 `.cursorrules`）**；向用户确认收敛提案后再 `init` / `inject` |

---

## 核心工作流 (Core Workflow)

```text
[阶段 1: 需求澄清/存量盘点] -> [阶段 2: 技术选型/资产分类] -> [阶段 3: 确立核心规则] -> [阶段 4: 生成脚手架] -> [阶段 5: 冷启动自检]
```

### 阶段 1：需求澄清与场景分析 (Requirements Clarification)
沿决策树逐项梳理，**一次只问一个核心问题并附带推荐选项与权衡**（存量仓库则先运行 `inventory` 跳过从零追问，核实实际运行约束）：
1. **业务目标**：系统服务对象与核心交互方式（CLI / API / Web）。
2. **量化约束**：冷启动时延、内存占用上限、网络依赖（纯离线 / 云端服务 / 私有内网）。
3. **交付基线**：开发周期与后续维护预期。

### 阶段 2：技术选型与分层设计 (Architecture & Tech Stack)
> 参考文档: `references/tech-stack-decision-matrix.md`

1. **单体优先原则**：能用模块化单体解决的不引入微服务；三层单向依赖（Presentation -> Domain/Service -> Infrastructure）。
2. **输出选型对比**：提供 1 种首选方案与 1 种备选方案（含语言版本、核心框架、存储选型、测试方案），说明具体的选型理由（Rationale）。存量接入场景则改为输出 `live / leftover / ghost` 资产分类与收敛方案供用户确认。

### 阶段 3：提炼核心工程规则 (Ground Rules Definition)
> 参考文档: `references/constitution-guide.md`

1. **确立 4~5 条核心工程原则**：
   - 分层单向解耦（高层不反向依赖底层具体实现）。
   - 测试保障基线（核心业务逻辑编写自动化测试）。
   - 依赖与资源节约（克制引入重型第三方包，显式释放资源）。
   - 凭证与数据安全（严禁代码内硬编码密钥与内部私有资产）。
2. **规范性约束**：采用明确的 **MUST / MUST NOT**，避免模糊用词。

### 阶段 4：规则脚手架与上下文注入 (Scaffolding & Context Injection)
> 参考文档: `references/agent-rules-mapping.md`

**先确认目标工具，再注入。禁止全量注入。**

注入是**往用户仓库里写文件**。给一个只用 Cursor 的工程塞进 `.trae/rules/`、`.windsurf/rules/`、`GEMINI.md`，
不是「顺手多做了点」，而是污染用户的代码库。因此注入目标 MUST 是**用户确认过的子集**，顺序固定为三步：

1. **先探测**：执行 `detect`（存量项目先跑 `inventory`），自动识别**当前正在使用的 Agent 工具**（基于环境变量、终端与进程特征），并扫描「工程里已有哪些工具痕迹」。此步只读，不写任何文件。
2. **再确认**：结合自动识别出的当前 Agent 工具与工程痕迹向用户确认。三点必须守住：
   - 自动识别到当前正在使用的 Agent 时（如 Cursor / Claude Code / Gemini 等），**优先推荐当前工具**进行注入，无需让用户从空白列表中盲选。
   - 探测结果是**客观证据与智能推荐，不是越权授权**。扫到了/识别到了仍要跟用户确认。
   - 探测为空且未检测到活跃环境标志时**更要问**。
3. **只注入已确认的**：`--agents` 只填用户确认的键（只有在用户明确同意采用 `detect` 展示的范围后，才可使用 `auto` 或 `current` 作为快捷参数；不可借此跳过确认）。用户没提到的工具，即使探测到了也不注入。

> **`agents` 的例外与 7 个官方标准别名**：`AGENTS.md` 是跨工具通用的规则入口（`init` 本身就会创建它），可视作默认随附项；
> 其余 14 个标准目标（`claude` / `copilot` / `gemini` / `cursor` / `windsurf` / `trae` / `cline` / `continue` / `codebuddy` / `qoder` / `qwen` / `lingma` / `comate` / `iflow`）MUST 逐个确认。
> 另外支持 7 个官方规范别名（`workbuddy` -> `codebuddy`；`doubao`、`doubao-work`、`qwen-go`、`qwengo`、`qwenwork`、`kimi` -> `agents`），均归一化至对应官方文件且同样需经用户确认。

> **执行位置**：以下命令一律在**本 skill 根目录**（即同时含 `scripts/` 与 `assets/templates/` 的那一层）下运行。脚本以自身位置定位模板资源，`--dir` 才指向目标工程；写死任何安装前缀（如 `skills/project-architect/...`）在不同安装方式下都会失效。

```bash
# 0. 只读盘点工程规模与既有上下文（要求 --dir 已存在，否则返回退出码 2；新目录可先 mkdir 或直接执行 init）
python scripts/scaffold_rules.py inventory \
  --dir <项目路径>
python scripts/scaffold_rules.py detect \
  --dir <项目路径>

# 1. 初始化底线规则文件、L0 路由入口与需求规划模板（英文项目可加 --lang en，默认 zh）
python scripts/scaffold_rules.py init \
  --dir <项目路径> --name "<项目名>" --purpose "<定位陈述>"

# 2. 检查规则文本合规度（占位符替换、MUST/必须强断言约束、Rationale/架构理由、版本标注）
python scripts/scaffold_rules.py validate \
  --dir <项目路径>

# 3. 先预览：确认改动范围与体积，不写任何文件（可选 --mode pointer 仅在 AGENTS.md 写摘要，其余写轻量指针）
python scripts/scaffold_rules.py inject \
  --dir <项目路径> --agents "<确认后的子集>" --strict --dry-run

# 4. 预览无误后再真正落盘（去掉 --dry-run）
python scripts/scaffold_rules.py inject \
  --dir <项目路径> --agents "<确认后的子集>" --strict

# 5. 上下文审计：只读校验链接解析、标记完整性、规则同步漂移与上下文体积预算
#    可选：--agents "<子集>"、--max-entry-lines 120、--max-tokens 4000、--max-rule-len 200、--strict
python scripts/scaffold_rules.py audit \
  --dir <项目路径>

# 6. 如需移除指定工具的规则或回滚注入（支持 --dry-run 预览）
python scripts/scaffold_rules.py eject \
  --dir <项目路径> --agents "<待清理子集>"
```

> **两种注入模式（`--mode`）**：
> - `inline`（默认）：在每个确认的目标文件内完整写入规则摘要，适合独立运行单工具。
> - `pointer`（推荐多工具协作）：仅在根目录 `AGENTS.md`（L0 路由入口）写入完整摘要；其余目标只写入轻量指针（`CLAUDE.md` 写 `@AGENTS.md`、`GEMINI.md` 写 `@./AGENTS.md`，其他工具写相对链接），避免多份副本随宪法修订而漂移。使用 `--mode pointer` 时，MUST 将 `agents` 包含在 `--agents` 中（或项目根目录已存在带成对标记的 `AGENTS.md`）；若缺失或未纳管，`--strict` 下将直接中止（退出码 `1`）。

> **`--agents current` 在不同子命令中的行为差异**：`inject --agents current` 会绑定 `agents` + 当前活跃运行时 Agent（保障 `AGENTS.md` 同步）；而 `eject --agents current` 与 `audit --agents current` 仅作用于当前活跃运行时 Agent，不会隐式包含 `agents`，防止误删跨工具共用入口 `AGENTS.md`。

> **`inject` 会改写用户仓库里已存在的文件**，因此先跑 `--dry-run` 是默认动作，不是可选项：
> 它会列出每个目标文件是新建还是更新、以及字节增量，且**一个字节都不写**。
> 预览与写入走同一段代码，所以预览不会和实际结果不一致。回滚方式：执行 `eject` 或删掉 `<!-- RULES START/END -->` 之间的整段即可。

> **规则注入块的语言随宪法走**：宪法是中文，生成的标题与卡点就用中文（默认模板即中文）；英文宪法则保持英文（可用 `init --lang en` 初始化）。

**`--agents` 没有默认值**：省略会直接报错退出（退出码 `2`）。这是刻意的 —— 默认值会让人不假思索地
注入一整套规则文件，正是本阶段要防的行为。

**退出码契约**（脚本化调用 MUST 判退出码，禁止只匹配输出文本）：

| 码 | 含义 |
|---|---|
| `0` | 成功（包含 `detect`、`inventory` 探测完成，即使痕迹为空也默认返回 0） |
| `1` | 规则层失败：校验不通过、`audit` 发现断链/漂移/标记损坏/Cursor `.mdc` 缺少 `alwaysApply: true`/Qoder 缺少 `trigger: always_on`/空 `--agents`（或 `--strict` 下触发上下文体积、缺失目标或 0 原则告警）、`inject --strict` 下未提取到任何原则或 `--mode pointer` 缺少已纳管的 `AGENTS.md`、`--agents` 中出现无法识别的键（原子拒绝、不写任何文件）、`detect --fail-if-empty` 未发现任何落盘痕迹且未检测到活跃 Agent（或附带 `--active-only` 时未检测到活跃 Agent） |
| `2` | I/O 或参数失败：目标 `--dir` 不存在或为普通文件、宪法/目标文件不可读或不可写（含路径为目录、非 UTF-8 编码、权限不足）、模板资源缺失、`--constitution-path` 或符号链接逃出项目根目录（含空字节或 Windows 盘符路径）、缺少必填 `--agents` 或数值参数为负 |


> **`--constitution-path` 被强制限制在项目根目录内**：绝对路径与含 `..` 的路径一律拒绝。
> pathlib 自身不做这层约束 —— `Path(项目根) / 绝对路径` 会直接丢弃项目根，导致把外部文件内容注入进工程。

所有生成文件统一为 **UTF-8 无 BOM + LF 换行**，同一输入在 Windows 与 Linux 上产出字节一致。

### 阶段 5：规则交接与冷启动自检 (Cold-Start Walk Test)
向开发者交付已生成的规则文件结构，并在交接前按无记忆冷启动场景完成 Walk Test 四项验收：
1. **审计通过**：运行 `audit` 确认所有上下文链接、`@import` 与规则事实源路径解析通过，且与 `constitution.md` 同步无漂移。
2. **两跳定位**：打开根目录 `AGENTS.md`（L0 路由入口），能在两跳内定位到 `.specify/memory/constitution.md` 与 `templates/` 模板。
3. **体积受控**：`AGENTS.md` 与各上下文入口保持精简，未将大段设计正文或历史过程塞入入口文件。
4. **状态落盘可读**：不依赖历史对话即可从磁盘文件判断现行规则与下一步开发卡点：
   `需求规格 (spec.md) -> 方案设计与规则自检 (plan.md) -> 任务拆解与测试前置 (tasks.md) -> 代码实现`。

---

## 典型实战交互演练 (Interactive Walkthrough)

以下展示一次从零立项 CLI 离线工具的标准人机协作全流程：

### 轮次 1：意图捕捉与单步追问
- **用户**：我想做一个能把 Markdown 批量导出为 PDF 的小工具，帮我立项。
- **Agent**：
  > 明白。在选型和定规矩前，我们先澄清一个核心技术指标：
  > 该工具是否需要支持复杂的 CSS 页面排版（如分页页眉、复杂表格、自定义字体），还是以轻量纯文本转换为主？
  > - **选项 A (推荐)**：使用轻量无头渲染引擎（如基于 WeasyPrint 或 Go 单二进制工具），冷启动快、无浏览器依赖。
  > - **选项 B**：使用完整无头浏览器（如 Playwright / Puppeteer），排版能力强但依赖体积大（>150MB）。

### 轮次 2：技术选型与架构分层
- **用户**：选 A，我希望单文件快速分发，不要装几百兆的浏览器。
- **Agent**：
  > 根据无外部浏览器、秒级启动与轻量分发要求，给出选型权衡矩阵：
  > 
  > | 维度 | 首选方案 (Go 单二进制) | 备选方案 (Python + WeasyPrint) |
  > |---|---|---|
  > | **核心技术** | Go 1.22 + 纯 Go 渲染库（如 maroto / gofpdf） | Python 3.10 + WeasyPrint + GTK 库 |
  > | **分发体积** | 单个二进制文件 (< 25MB) | 需打包 Python 解释器与 C 依赖库 (> 60MB) |
  > | **冷启动** | < 30ms | 300ms ~ 800ms |
  > | **架构理由** | 满足单文件极简分发的强诉求，无需目标系统预装运行环境。 | 适合需要完整 CSS 排版且可接受打包运行时与 C 依赖的场景。 |

### 轮次 3：确认目标工具、确立底线规则并执行脚手架
- **用户**：方案合适，就按 Go 方案立规矩并生成脚手架。
- **Agent**：
  > 生成前先确认注入范围。已自动识别到当前环境正在使用 Cursor，且工程尚未有其他 AI 工具痕迹：
  > 是否确认为当前 Cursor（以及跨工具通用入口 AGENTS.md）注入规则？如平时还会配合其他工具（如 Claude Code），可一并确认。
  > - **推荐：优先注入当前正在使用的 Cursor。**没在用的工具不注入 —— 避免在你仓库里平白多出 `.trae/`、`.windsurf/` 这类目录。
  > - `AGENTS.md` 是跨工具通用入口，会照常生成，不用单独选。
- **用户**：好的，确认注入 Cursor 和 Claude Code。
- **Agent**：
  1. 调用 `python scripts/scaffold_rules.py init --dir ./md2pdf --name "md2pdf" --purpose "轻量离线 Markdown 转 PDF 命令行工具"`
  2. 生成不可违背的底线规则并通过 `python scripts/scaffold_rules.py validate --dir ./md2pdf` 校验：
     - `I. 单二进制交付`：核心业务逻辑 MUST 编译为无动态链接 C 库依赖的静态可执行程序。
     - `II. 分层解耦`：Parser 层与 Renderer 层 MUST 保持接口级解耦，核心数据模型禁止导入 CLI 参数解析包。
     - `III. 错误处理`：文件读写与转换失败 MUST 输出包含行号的结构化错误，禁止 panic 退出。
  3. 先执行 `python scripts/scaffold_rules.py inject --dir ./md2pdf --agents "agents,claude,cursor" --strict --dry-run` 预览增量，再执行 `python scripts/scaffold_rules.py inject --dir ./md2pdf --agents "agents,claude,cursor" --strict` 落盘 —— 只含用户确认的两项，外加通用入口。
  4. 执行 `python scripts/scaffold_rules.py audit --dir ./md2pdf --strict` 完成冷启动自检。

### 轮次 4：规则注入产物验证
Agent 汇报生成的规约树与注入状态：
```text
md2pdf/
├── .specify/memory/constitution.md   # 核心底线规则（事实源）
├── AGENTS.md                         # 跨 Agent 统一规则入口（已注入）
├── CLAUDE.md                         # Claude Code 上下文（已注入标记包裹）
├── .cursor/rules/project-rules.mdc   # Cursor 专用规则（含 frontmatter）
└── templates/                        # 需求规划与检查卡点模板
```

---

## 反例与黑名单 (Anti-Patterns & Blacklist)

在执行本技能时，严格禁止以下行为：
1. **禁止越权直接编码**：用户要求“架构设计”或“定规矩”时，严禁擅自跳过选型分析直接生成业务源码。
2. **禁止空泛大词堆砌**：禁止在底线规则中出现“性能极致”、“代码优雅”、“易于扩展”等不可量化、不可断言的形容词。
3. **禁止全量文件覆盖**：更新规则时必须定位成对标记（`<!-- RULES START/END -->`），严禁冲掉开发者在上下文文件顶部写下的个人私有指令。
4. **禁止未经确认的全量注入**：不得在未问清用户实际使用哪些 AI 工具的情况下执行 `inject`，也不得把 `--agents` 填成支持的全部 15 项（或未经确认擅自传入 `--agents auto`）。用户没提到的工具，一个都不许写进他的仓库。
5. **禁止微服务过度设计**：对于初期工具或团队规模未达到拆分标准的工程，禁止推荐分布式、消息队列或多仓设计。
6. **禁止盲目脚手架与强行覆盖**：不得为 1~2 个文件的一次性脚本强行生成全套 `.specify/` 模板；接入存量仓库时，严禁把未落地的 `ghost` 愿景写入宪法，也严禁在未经 `inventory` 盘点与用户确认前覆盖或删除既有规则文件。
