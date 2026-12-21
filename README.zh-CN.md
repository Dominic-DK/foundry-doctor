<p align="center">
  <img src="./assets/banner.svg" alt="foundry-doctor v0.2.0 横幅" width="100%" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-0.2.0-10B981?style=flat-square" alt="Version 0.2.0" />
  <img src="https://img.shields.io/badge/python-3.9%2B%20zero--dep-38BDF8?style=flat-square" alt="Python 3.9+ Zero Dependencies" />
  <img src="https://img.shields.io/badge/license-MIT-64748B?style=flat-square" alt="MIT License" />
  <img src="https://img.shields.io/badge/runtimes-Claude%20%C2%B7%20Codex%20%C2%B7%20Antigravity%20%C2%B7%20Gemini-A78BFA?style=flat-square" alt="4 Runtimes" />
</p>

<p align="center">
  <a href="./README.md">English</a> ·
  <a href="./README.ko.md">한국어</a> ·
  <a href="./README.ja.md">日本語</a> ·
  <strong>简体中文</strong> ·
  <a href="https://dominic-dk.github.io/foundry-doctor/">在线 NDA 演示</a>
</p>

---

**`foundry-doctor`** 将 **[agent-foundry](https://github.com/Dominic-DK/agent-foundry)**（基于自然语言意图的多智能体团队拆解、可复用模块脚手架、启动前不变量门禁与跨模型家族交叉评审）和 **[agent-doctor](https://github.com/Dominic-DK/agent-doctor)**（五轴确定性静态与运行时审计、NDA 匿名 HTML 仪表板、加权修复处方）整合为一个**零外部依赖的多运行时统一插件**。

单一仓库同时内置 **Claude Code**、**OpenAI Codex**、**Google Antigravity（`agy`）** 和 **Gemini CLI** 四套原生清单，共享同一套 Python 3.9+ 标准库核心引擎、技能包以及自动识别协议的生命周期守护钩子。

## 为什么需要闭环一体化流水线

| 分离使用时的实际痛点 | `foundry-doctor` 的解决方案 |
| --- | --- |
| 刚生成的子智能体调用次数为 0，审计时会被归入 `archived_drafts`（`0.0 / D`）而无法评分 | `forge` 与 `audit` 默认开启草稿评分（`--include-drafts`），并诚实区分**设计就绪度（80分）**与**运行成熟度（20分）** |
| 脚手架缺少契约测试与卫生文件，刚创建就会触发审计告警 | `forge` 同步生成确定性 `unittest` 契约测试、`.env.example` 与缺失的 `README.md`，新建团队直接验证达到 **80.0 / 80.0** 设计满分 |
| 多阶段运行中途遇到 OAuth 令牌过期（`401`）导致整条流水线中断，必须手动修改蓝图 | `preflight` 负责运行前预检，`runner.py` 在保持跨模型家族不变量的前提下自动向健康后端**故障转移 1 次** |
| 只读沙箱评审因 `TMPDIR` 受限无法运行 `unittest`，或遇到 GPU `SIGSEGV（-11）` 连续空转 3 次 | 构建完成后立即在宿主机生成**预评审验证快照**（`host_verification.md`），并通过**熔断器**立即终止不可恢复的沙箱崩溃或零改动死循环 |
| 家庭与办公两台电脑上的智能体难以合并统计 | `foundry-doctor merge` 按 Git 根提交自动去重共享仓库，同时保留每台设备的 `LaunchAgents` 守护进程 |

## 架构流程

```mermaid
flowchart LR
    A["自然语言目标或蓝图"] --> B["01. FORGE (团队拆解 + 门禁 + 脚手架 + 契约测试)"]
    B --> C["02. AUDIT (五轴 80+20 评分 + NDA 仪表板 + 处方)"]
    C --> D{"设计分 >= 76/80?"}
    D -- "未达标" --> E["03. CURE (无损脚手架补全或修复蓝图)"]
    E --> C
    D -- "通过" --> F["04. SPAWN & MERGE (跨家族故障转移 + 宿主机验证 + 熔断器)"]
```

## 四大运行时安装

| 运行时 | 原生清单文件 | 一行安装方式 |
| --- | --- | --- |
| **Claude Code** | `.claude-plugin/plugin.json` + `marketplace.json` | `/plugin install foundry-doctor --marketplace Dominic-DK/foundry-doctor` |
| **OpenAI Codex** | `.codex-plugin/plugin.json` + `.agents/plugins/marketplace.json` | `foundry-doctor install --runtime codex` |
| **Google Antigravity（`agy`）** | `plugin.json` + 根目录 `hooks.json` + `rules/AGENTS.md` | `foundry-doctor install --runtime agy` |
| **Gemini CLI** | `gemini-extension.json` + `GEMINI.md` | `gemini extensions install https://github.com/Dominic-DK/foundry-doctor` |

### 本地一键安装（全部 4 个运行时 + CLI 软链）

```bash
git clone https://github.com/Dominic-DK/foundry-doctor.git
cd foundry-doctor
python3 -m foundry_doctor install --all
python3 -m foundry_doctor install --status
```

在 Claude Code 2.1.275 及以上版本中，也可直接通过市场命令一键安装：

```text
/plugin install foundry-doctor --marketplace Dominic-DK/foundry-doctor
```

安装完成后，斜杠命令 `/foundry-doctor:forge`、`/foundry-doctor:audit`、`/foundry-doctor:cure` 与 `PostToolUse` 静态守护钩子会自动生效。

## 快速开始

```bash
# 0. 预检本地 Claude、Codex、Antigravity CLI 与凭证状态
foundry-doctor preflight

# 1. 一站式构建：拆解 -> 门禁 -> 模块与契约测试生成 -> 五轴验收
foundry-doctor forge "将 PR 代码审查与安全审计拆分并进行跨模型交叉验证" --workspace ./my-project --offline

# 2. 对现有项目运行五轴审计（多仓库舰队模式可加 --fleet --include-home）
foundry-doctor audit --root ./my-project --out ./_workspace/audit

# 3. 无损自动修复并输出 Before -> After 分数变化
foundry-doctor cure --workspace ./my-project --mode scaffold

# 4. 合并多台设备的审计快照（例如家用 Mac + 办公 Mac）
foundry-doctor merge home-candidates.json work-candidates.json --out ./_workspace/merged-audit

# 5. 可选零依赖 JSON-RPC 2.0 stdio MCP 服务
foundry-doctor mcp
```

底层子命令同样可通过 `foundry-doctor foundry <参数>` 和 `foundry-doctor doctor <参数>` 直接调用。

## 五轴确定性评分体系与产物

所有智能体均在本地离线以**五个维度（每轴 20 分，总计 100 分）**进行确定性评分：

| 类别 | 评估维度 | 满分 | 核心检查项 |
| --- | --- | --- | --- |
| **设计就绪度** | 契约与确定性、控制与安全、可观测与恢复、框架模块化 | **80.0** | 输入输出模式、契约与单元测试、timeout/max_steps/预算上限、密钥卫生、结构化日志与 trace_id、异常恢复、规范深度（45 行及以上）、项目文档 |
| **运行成熟度** | 成熟度与真实使用 | **20.0** | 真实会话调用次数、持续 Git 提交历史、近期活跃度（新建智能体初始阶段如实记为 `0.0`） |

| 生成产物 | 用途 | 外部共享 |
| --- | --- | --- |
| `dashboard.html` | 包含真实仓库名、得分与处方的本地交互式仪表板 | 仅限本地 |
| `dashboard-nda.html` | 通过路径、仓库名与密钥零泄露校验的匿名 NDA 仪表板 | 可安全共享 |
| `audit-nda.json` | 面向静态网页查看器的匿名 JSON 数据 | 可安全共享 |
| `share-card.svg` | 通过 NDA 校验的矢量摘要卡片，适合文档与社区分享 | 可安全共享 |
| `prescriptions.md` | 按可恢复分数排序的修复清单及可直接使用的修复提示词 | 仅限本地 |
| `cure_report.md` | 逐智能体 `Before -> After` 确定性分数变化报告 | 仅限本地 |

## 生产级加固特性（v0.2.0）

- **跨模型家族认证故障转移**：当多模型运行中途出现 `401 OAuth` 过期或配额耗尽时，在严格满足构建者与评审者分属不同模型家族的前提下自动切换至健康后端重试 1 次。
- **宿主机预评审验证快照**：写入型构建者完成后立即在宿主机可写 `TMPDIR` 环境中执行安全测试命令，并将 `host_verification.md` 自动附加给只读评审者，避免沙箱临时目录限制导致测试失败。
- **沙箱崩溃与零进展熔断器**：检测到 GPU Metal `SIGSEGV（-11）` 等环境崩溃，或连续重试无文件变更且阻塞缺陷完全相同时，立即触发熔断并停止无效重试。
- **多协议生命周期守护钩子（150ms 以内）**：在编辑智能体规范、技能、蓝图或循环智能体代码时即时提示静态缺陷，并通过文件 SHA-256 哈希去重。设置 `FOUNDRY_DOCTOR_HOOK=0` 或创建 `~/.foundry-doctor/OFF` 可随时关闭。

## 测试与校验

```bash
python3 -m unittest discover -s tests -v
claude plugin validate --profile directory --strict .
```

## Dominic Harness Suite (HSO v2.0)

`foundry-doctor` 是基于 [Harness Standard Ontology (HSO v2.0)](https://github.com/Dominic-DK/harness-ontology) 的 **Dominic Harness Suite** 中的 **Stage 4（多模型铸造与 5 轴审计/修复）**。

| 阶段 | 仓库 | 职责 |
| --- | --- | --- |
| Stage 0 | [harness-ontology](https://github.com/Dominic-DK/harness-ontology) | HSO v2.0 标准词汇表 (`V1`-`V5` · `C1`-`C7` · `S1`-`S4` · `O1`-`O7`) 与本地 X-Ray 图谱 |
| Stage 1 | [harness-map](https://github.com/Dominic-DK/harness-map) | 目录(`--cwd`)与派生传播图谱(`P1`-`P4`)、跨运行时漂移诊断、6 维度成熟度评分 |
| Stage 2 | [harnist](https://github.com/Dominic-DK/harnist) | 基于实测日志的技能瘦身、`base`/`domain`/`project` 模块装配与 `roles:` 裁剪 |
| Stage 3 | [harnel](https://github.com/Dominic-DK/harnel) | 企业多机 7 层智能体部署架构 |
| **Stage 4** | **foundry-doctor** *(本仓库)* | 多模型团队铸造（`--owned-path` + 跨家族对抗评审）与 5 轴(80+20) 审计修复 |

## 许可证

MIT License — 详见 [LICENSE](./LICENSE)。Copyright (c) 2026 Dongkyu Lee (Dominic-DK).
