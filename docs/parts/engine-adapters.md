# 引擎适配：Pi、DSH 与 Super-Agent

## 三个执行端

| 引擎 | 角色 | 验证方式 |
| --- | --- | --- |
| Pi 1.5.0 | 生产默认，生成公开 GitHub 发布说明的审阅稿 | 真实 GitHub 输入和真实模型 |
| DSH 0.2.2-rc.1 | 独立诊断路径，只用只读模式测试 | `engines/dsh/verify_dsh.py` |
| Super-Agent CLI 0.0.94 | 隔离验证环境 | `engines/super-agent/probe.py`，固定合成输入 |

## 为什么生产用 Pi

- Pi 说明写明：后台执行器以无工具、无扩展、无用户上下文、无持久会话的模式处理公开 GitHub 发布说明，工作目录和配置目录按执行隔离。
- Super-Agent 说明写明：该版本的无界面处理会启用自动确认所有操作；工具轮数上限设为 0 会回落到 400。因此保留为隔离验证环境，常驻任务由具备禁用工具模式的 Pi 处理。
- DSH 说明（README）：DSH 是候选版，Windows 安装须显式补齐运行时依赖，锁文件已保存。

## 可替换

`sources.json` 的 `release_engine` 选择发布审阅引擎；迁移说明提到希望纯本地生成时可以改为 local。
