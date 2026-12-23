> **The One 系列**：本仓库为 The One 体系成员，相关仓库：[the-one-life](https://github.com/yuanquanlink/the-one-life) · [the-one-mobile](https://github.com/yuanquanlink/the-one-mobile) · [the-one-dsh-plugins](https://github.com/yuanquanlink/the-one-dsh-plugins) · [genesis-os](https://github.com/yuanquanlink/genesis-os)。

# Personal Agent Hub

[![CI](https://github.com/yuanquanlink/agent-hub/actions/workflows/ci.yml/badge.svg)](https://github.com/yuanquanlink/agent-hub/actions/workflows/ci.yml) [![Stars](https://img.shields.io/github/stars/yuanquanlink/agent-hub?style=flat-square&color=f59e0b)](https://github.com/yuanquanlink/agent-hub/stargazers) [![License: MIT](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)](LICENSE) [![Issues](https://img.shields.io/github/issues/yuanquanlink/agent-hub?style=flat-square&color=3b82f6)](https://github.com/yuanquanlink/agent-hub/issues) [![Local-First](https://img.shields.io/badge/Architecture-Local--First-0f766e?style=flat-square)]()

## Task Pipeline Architecture

```mermaid
flowchart LR
    S[GitHub Releases / Local Git / Markdown] --> I[(SQLite Inbox<br/>Dedup Key)]
    I --> R[Lease-based Parallel Review<br/>Pi / DSH / Super-Agent]
    R --> O[Outbox Approval Gate<br/>SHA-256 Verification]
    O -->|Approve| A[Local Archive + Audit Log]
    O -->|Reject| L[Audit History]
```


> A **local-first multi-engine AI Agent task hub** with SQLite Inbox/Outbox, lease-based parallel review, SHA-256 artifact approval gates, and a localhost dashboard (`127.0.0.1:8765`).

> **Sanitized Public Release**: Runtime state (`state/`, `local-data/`), private inputs/outputs, and machine-specific paths have been removed.

---

# 个人 Agent Hub

[打开 Windows 本机看板](http://127.0.0.1:8765/)

## 当前运行方式

- Windows 任务计划中的 `Personal Agent Hub` 在当前用户登录时启动，当前已启动。关机、休眠或退出登录时暂停。服务每 15 分钟读一次已配置的公开 GitHub 仓库最新发布，每轮最多并行启动 2 个发布审阅工作者。
- Codex 聊天自动化 `个人任务中心 · Gmail 只读巡检` 每 4 小时读一次 Gmail 近 24 小时收件箱，最多 20 条。只导入邮件编号及回看链接。首次手动调用真实 Gmail 并入库 5 条。自动化已创建，首个计划触发待观察。
- Outbox 的批准动作只归档选中的原稿。预览核对待批稿件的 SHA-256，归档再次校验并记入审计。拒绝会保留审计历史。Windows 弹窗只含待批总数和本机地址，持久去重且至少间隔 15 分钟。
- 当前生产默认 Pi / DeepSeek Flash，只接收公开 GitHub 发布说明。Pi 禁用工具、扩展、技能和自动上下文，工作目录独立。Codex 为手动可选路径。DSH 和 Super-Agent 安装并通过模型测试，留在独立诊断路径。
- `context.md` 是已整理的人工维护上下文。当前运行配置由 `sources.json` 显式选择范围，尚未实现对上下文的自动更新或语义优先级判断。

## 架构与权限

公开发布、允许列表内的本地 Git 和 Markdown → SQLite Inbox → 类型白名单和租约 → 并行审阅 → 产物复核 → 依赖任务进入 Outbox → 用户批准 → 本地归档。

L1 收集与核查。L2 分析和建议。L3 生成中间交付。L4 关键操作经人批准。L5 白名单内端到端验证和交付。级别是能力描述，实际权限由来源、类型、依赖、审批和执行器白名单共同约束。当前自动流水线覆盖 L5 发布稿生成与 L4 本地归档，Gmail 进入 L1。没有配置外部写入执行器。

SQLite 使用唯一来源键去重、事务领取、依赖与租约、失败退避和人工重试。服务异常和后台巡检写入轮转日志。任务执行动作与归档校验写入数据库。看板监听 127.0.0.1，核对 Host 和表单令牌。它面向单用户电脑，其他同机进程能够发起本地请求，不能视为多用户隔离。

## 已验证及待接入

| 来源或能力 | 当前状态 |
| --- | --- |
| GitHub 发布、Pi、审批、归档 | 真实 GitHub 和真实模型通过。隔离队列测试网页批准，正式 Outbox 仍由使用者决定。 |
| Gmail | 已连接，验证只读搜索与本地导入，定时执行待观察。邮件意图提取尚未接入。 |
| 本地 Git、Markdown 待办 | 已实现允许列表读取。默认列表为空，可在 sources.json 填绝对路径。 |
| 日历、云文档、即时消息、项目系统 | 当前未部署自动读取。发现了 Calendar、Drive、Linear 等可连接插件，需要相应账户及具体授权范围。 |
| 浏览器、OfficeCLI、Gemini、云 Agent | 已盘点。内置浏览器验证正式看板，OfficeCLI 和 Gemini 可作为后续能力，尚未接入后台任务。未启动托管云执行环境。 |
| Jev | TypeSafe 请求返回 HTTP 451。生产使用本地来源与类型规则。 |

Super-Agent 0.0.94 上游无界面实现默认许可所有工具操作，且 `--max-tool-rounds 0` 会回退为 400。当前仅跑固定合成输入的诊断。DSH 0.2.2-rc.1 是候选版，Windows npm 安装须显式补齐运行时 peer，锁文件已保存。DSH 只用只读模式测试。具体上游取舍见 research.md。

## 迁移和维护

1. 将 Git 工作目录恢复到目标 Windows 电脑。需要 Python 3.11、Node 24.18、npm，Super-Agent 独立诊断还需要 Bun。在各 engines 子目录运行 `npm ci --legacy-peer-deps --ignore-scripts`。
2. 由 Windows 用户为 Pi/DSH 提供现有 DeepSeek 凭据。凭据只走环境变量，勿放在 Git 或配置文件。希望纯本地生成时将 sources.json 的 release_engine 改为 local。
3. 运行 `python service.py collect` 测一次采集。可直接运行 `python service.py serve`，或执行 `./install-background.ps1 -Start` 注册当前用户登录任务。变更配置后重启 Windows 任务。正式实例只允许一份。
4. 迁移运行数据时，先停止 Windows 任务，再复制 state 整个目录。SQLite 库可能包含邮件链接，按私人数据处理。迁移后历史产物的绝对路径需要改为新位置，或重新生成。Gmail 的聊天自动化需重新指向新路径。
5. 检查 `/health`、state/service.log 与看板审计。运行 `python -m unittest -v test_hub` 复核状态机。运行 `python verify_live.py` 用公开 GitHub 输入和真实 Pi 模型重跑隔离审批链，可能消耗少量模型额度。
6. 暂停本机后台可运行 `Stop-ScheduledTask -TaskName 'Personal Agent Hub'`，并在 Codex 自动化里单独暂停 Gmail 巡检。

## 真实环境验收记录 · 2026-11-06

- 正式 Windows 登录后台抓取 Super-Agent CLI v0.0.96 的上游发布。Pi 生成任务 #10 审阅稿，后续 #11 进入 Outbox。看板健康检查显示 11 项，#11 的预览返回 HTTP 200。
- 隔离数据库使用 Pi 1.5.0 的真实上游发布。通过 HTTP 批准后归档，交付 SHA-256 为 `0f7e6ae78764985618a5a729f1122c5c7398d9f494c50dd213361cf7f26a9b0b`。审批前执行器无法领取归档任务。
- 5 项任务中心测试通过。DSH 与 Super-Agent 独立模型诊断成功，未产生工具调用。可从项目根目录执行 `python engines/dsh/verify_dsh.py` 与 `python engines/super-agent/probe.py` 复核。
- Windows 已接受正式 Outbox 的第一次通知请求。尚未验证使用者已看到通知。

# README 链接建议

> agent-hub 目前没有未合并的升级 PR。下面的内容可以加到现有 README 的「已验证及待接入」之后、「迁移和维护」之前。

```markdown
## 开发历程

个人 Agent Hub 在 2026-11-06 下午完成开源调研、实现和真实环境验收，当天标记为 v0.1.0。之后后台服务持续巡检公开 GitHub 发布，12-04 至 12-05 迁移到新的工作目录，2026-12-22 以脱敏形式公开发布并加上 CI。

- [逐阶段开发历程](docs/development-history.md)

**设计文档**

- [架构与权限](docs/design/architecture-and-permissions.md)
- [开源调研与选型摘要](docs/design/open-source-research.md)

**验证记录**

- [验证记录](docs/verification/verification-notes.md)

**有意思的小部分**

- [Inbox / Outbox 与 SHA-256 审批门](docs/parts/inbox-outbox-approval-gate.md)
- [租约式并行审阅](docs/parts/lease-based-parallel-review.md)
- [引擎适配：Pi、DSH 与 Super-Agent](docs/parts/engine-adapters.md)
- [待批通知](docs/parts/notifications.md)
```
