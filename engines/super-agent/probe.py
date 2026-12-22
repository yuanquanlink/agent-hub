"""Fixed-input smoke test for the optional Super-Agent CLI. Never runs live tasks."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4

ENGINE = Path(__file__).resolve().parent
STATE = ENGINE.parents[1] / "state"
EXPECTED = "SUPER_AGENT_READY"


def main():
    bun = shutil.which("bun")
    credential = os.environ.get("DEEPSEEK_API_KEY")
    if not bun or not credential:
        raise SystemExit("需要 Bun 和当前用户已有的 DeepSeek 凭据。")
    cli = (ENGINE / "node_modules" / "@involvex" / "super-agent-cli"
           / "dist" / "super-agent.js").resolve(strict=True)
    run_dir = STATE / f"super-agent-check-{uuid4().hex[:8]}"
    home = run_dir / "home"
    home.mkdir(parents=True)
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "COMSPEC",
               "HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "NO_PROXY"}
    env = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    env.update(
        HOME=str(home), USERPROFILE=str(home), APPDATA=str(home), LOCALAPPDATA=str(home),
        SUPER_AGENT_API_KEY=credential, SUPER_AGENT_BASE_URL="https://api.deepseek.com",
        SUPER_AGENT_MODEL="deepseek-flash",
    )
    prompt = f"Do not use any tool. Your entire response must be exactly {EXPECTED}."
    try:
        result = subprocess.run(
            [bun, str(cli), "--max-tool-rounds", "1", "--prompt", prompt],
            cwd=run_dir, env=env, stdin=subprocess.DEVNULL, capture_output=True,
            encoding="utf-8", errors="replace", timeout=75,
        )
    except subprocess.TimeoutExpired:
        raise SystemExit("Super-Agent 探针超时。") from None

    messages = []
    for line in result.stdout.splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if isinstance(message, dict):
            messages.append(message)
    replies = [item.get("content") for item in messages if item.get("role") == "assistant"]
    used_tool = any(item.get("role") == "tool" or item.get("tool_calls") for item in messages)
    exact_reply = len(replies) == 1 and isinstance(replies[0], str) and replies[0].strip() == EXPECTED
    print(json.dumps({"exit": result.returncode, "exact_reply": exact_reply, "tools": used_tool}))
    return int(bool(result.returncode or used_tool or not exact_reply))


if __name__ == "__main__":
    raise SystemExit(main())
