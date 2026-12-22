"""Run the pinned DSH executable against a fixed, tool-free DeepSeek probe."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import mkdtemp


ENGINE = Path(__file__).resolve().parent
STATE = ENGINE.parents[1] / "state"
ENTRY = ENGINE / "node_modules" / "@deepseek-ai" / "dsh" / "lib" / "bin.js"
PROMPT = "Reply with exactly DSH_OK. Do not invoke any tools."
ENV_KEYS = {
    "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "NODE_EXTRA_CA_CERTS",
    "DEEPSEEK_API_KEY",
}


def main():
    node = shutil.which("node")
    if not node or not ENTRY.is_file():
        print("需要 Node.js 和已安装的 DSH。请在脚本目录运行 npm ci --legacy-peer-deps --ignore-scripts。")
        return 1
    if not os.environ.get("DEEPSEEK_API_KEY", "").strip():
        print("当前进程缺少 DEEPSEEK_API_KEY。")
        return 1

    STATE.mkdir(exist_ok=True)
    probe = Path(mkdtemp(prefix="dsh-probe-", dir=STATE))
    workspace = probe / "workspace"
    workspace.mkdir()
    env = {key: value for key, value in os.environ.items() if key.upper() in ENV_KEYS}
    env.update(DSH_HOME=str(probe / "dsh"), DSH_AGENTS_HOME=str(probe / "agents"))
    try:
        result = subprocess.run(
            [node, str(ENTRY), "--profile", "headless", "--permission-mode", "read-only",
             "--approval-policy", "never", "--json", PROMPT],
            cwd=workspace, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            encoding="utf-8", errors="replace", timeout=75,
        )
        events = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    except (OSError, subprocess.TimeoutExpired, ValueError):
        print("DSH 未能在限时内生成可解析的事件。")
        return 1
    final = events[-1] if events else {}
    passed = (
        result.returncode == 0
        and final.get("type") == "final"
        and (final.get("reason") or {}).get("kind") == "completed"
        and final.get("text") == "DSH_OK"
        and not any(event.get("type") in ("tool_call", "tool_result") for event in events)
    )
    if not passed:
        print(f"DSH 探针未通过（退出码 {result.returncode}，事件数 {len(events)}）。")
        return 1
    print("DSH_OK（模型已完成，未调用工具）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
