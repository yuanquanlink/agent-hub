# Pi 执行环境

依赖锁定为官方 `@earendil-works/pi-coding-agent@1.5.0`，要求 Node.js 22.19.0 及以上。

从本目录恢复依赖。

```powershell
npm.cmd ci --ignore-scripts
.\node_modules\.bin\pi.cmd --version
```

后台执行器采用 DeepSeek Flash，读取当前用户环境中已有的 `DEEPSEEK_API_KEY`。Pi 以无工具、无扩展、无用户上下文、无持久会话的模式处理公开 GitHub 发布说明。工作目录和 Pi 配置目录按执行隔离。模型摘要进入本地 Markdown 审阅稿，兼容性仍须按稿件中的步骤验证。

从项目根目录手动运行一次。

```powershell
python runner.py --db state/hub.sqlite3 --output-dir state/artifacts --engine pi --once
```

恢复后可先用 `--engine local` 验证本地读取与报告产出。
