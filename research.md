# 开源项目调研与选型

核对日期为 2026-11-06。以下 npm 版本来自本机的 `npm view`，文档指向上游，发行包与主分支功能可能不同。本机 Node.js 为 24.18.0，npm 为 12.0.2。版本与 CLI 帮助检查、模型真实调用、长期守护应分别验收。

## Agent 执行端

- **Pi**。原 `badlogic/pi-mono` 已重定向到 `earendil-works/pi`。npm 为 `@earendil-works/pi-coding-agent@1.5.0`，Node.js >=22.19.0，MIT。用 print/JSON 做短任务，用 RPC 做持续会话，或通过 TypeScript SDK 接入。上游明确强调通过扩展和技能组合能力。导入扩展前核对来源和版本，守护进程使用专用设置和工作区。 [上游仓库](https://github.com/earendil-works/pi) [CLI 文档](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/cli.md)
- **DeepSeek Harness（DSH）**。npm 为 `@deepseek-ai/dsh@0.2.2-rc.1`，Node.js >=24.9.0，MIT。headless profile 接收单次任务，可从 stdin 获取提示并用 `--json` 输出事件，`--session-id` 支持继续，`--permission-mode` 选预设。该 profile 默认关闭 GUI 的凭据消费者，需按模型配置专用凭据；Windows 的权限实施需独立验证。建议把 RC 当成可切换执行器并保留 Codex 路由。 [上游仓库](https://github.com/deepseek-ai/deepseek-harness) [Headless 文档](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/bundle/headless/README.md)
- **Super-Agent CLI**。同名项目较多，根据用户工作区名称选定 `involvex/super-agent-cli`，上游来自 `superagent-ai/grok-cli`。npm 为 `@involvex/super-agent-cli@0.0.94`，npm 元数据声明 Node.js >=18.0.0、MIT，主分支清单为 0.0.96。支持 `super-agent --prompt … --max-tool-rounds N` 和 MCP。用明确供应商、模型和专用 MCP 白名单，先接只读能力。该项目规模较小，保留在可替换适配层。 [上游仓库](https://github.com/involvex/super-agent-cli) [包清单](https://github.com/involvex/super-agent-cli/blob/main/package.json)
- **Codex**。先利用已经具备的会话能力与可用的 CLI，作为当前主执行器。短任务可用一次性命令配合结构化输出，持续执行与交互审批可适配 app-server。不要把交互会话中发现的权限隐式继承给后台工作进程。 [Codex CLI 仓库](https://github.com/openai/codex)

## 任务中心与主动感知参考

- **Multica**。源代码可查、支持自托管、Windows 桌面和 CLI runtime，已有 issue、活动、Inbox、Agent 运行管理。许可证以 Apache 2.0 为底并附托管服务、商用嵌入、品牌等额外条件。可以直接参考任务面板和跨运行端设计，未来如迁移到服务化应再次审阅条款。 [仓库](https://github.com/multica-ai/multica) [许可证](https://github.com/multica-ai/multica/blob/main/LICENSE)
- **Paperclip**。MIT，npm 为 `paperclipai@2026.1023.0`，要求 Node.js >=24.11.0。已有任务依赖、原子认领、Agent 周期唤醒、运行日志、预算和审批，支持本地 PostgreSQL 与文件存储。适合当任务中心候选。采用前在独立数据目录验证 Windows 持久化和本机执行器兼容，并通过 API 自定义个人来源巡检、L1–L5 和具体动作的 Outbox 门禁。 [仓库](https://github.com/paperclipai/paperclip) [安装文档](https://docs.paperclip.ing/)
- **OpenClaw**。MIT，聚焦个人助手、消息通道和周期触发。适合作为需要现成聊天渠道时的入口，保留单一任务数据库与审批所有权，避免同时部署多个可写的自治调度器。 [仓库](https://github.com/openclaw/openclaw)
- **OpenAI Symphony**。Apache 2.0，提供工单驱动、隔离工作区、重试与协调的设计参考，尤其适合代码库任务。个人邮件、日历、文档需要另外适配。 [仓库及规范](https://github.com/openai/symphony)

## 集成边界

任务中心拥有任务、依赖、执行记录和审批状态。采集器独立持有只读权限，按来源 ID 和版本幂等去重。模型只输出建议等级、类型、计划或草稿。执行器接收受限工作目录、超时、并发限制和专用凭据。用户审批与目标、动作、内容版本绑定，由固定处理程序消费。对于外部写操作，工具返回需要验证目标实际状态，失败重试前先按幂等键查询。源数据默认只留本地引用和必要摘要，外部模型按来源白名单接触脱敏数据。

L1–L5 表示可自主完成程度，风险与授权另行判定。即使模型有能力完成，外发、发布、重要决策、敏感写入、删除仍必须先审。成功必须有可检查产物或来源回执。日志记录运行与工具事件，并过滤凭据和私有正文。待审批提示可以先使用本地通知，接入消息渠道需要可用的账号和明确授权。

版本管理保留程序、迁移、锁文件、配置样例与运维文档。任务库、审批附件、令牌、模型会话日志和用户隐私文件独立存放，移机时分别处理。巡检优先覆盖已授权、可稳定重试的本地与 GitHub 来源，再按实际账号授权启用 Gmail、日历、协作工具。
