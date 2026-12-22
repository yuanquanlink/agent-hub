# Super-Agent CLI 验证记录

- 上游：involvex/super-agent-cli
- 依赖：`@involvex/super-agent-cli@0.0.94`，通过 npm 锁文件固定
- 运行器：Bun。上游入口 `dist/super-agent.js` 的 shebang 明确要求 Bun
- 模型：DeepSeek Flash，OpenAI-compatible 基础地址 `https://api.deepseek.com`
- 验证：在项目内独立 HOME 和工作目录，通过子进程环境传入凭据。固定短提示返回单条预期助手消息，退出码 0，工具调用 0

在本目录恢复依赖。

```powershell
npm.cmd ci --ignore-scripts --legacy-peer-deps
bun .\node_modules\@involvex\super-agent-cli\dist\super-agent.js --version
```

该版本的 `processPromptHeadless` 会启用 `allOperations` 自动确认。`--max-tool-rounds 0` 会回落到 400。保留为隔离验证环境，常驻任务由具备禁用工具模式的 Pi 处理。

安装后可运行固定输入的实测探针。该脚本只打印退出状态、回复是否命中及工具调用状态。

```powershell
python probe.py
```
