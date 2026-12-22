"""Live read-only GitHub -> Pi -> HTTP approval -> hash-verified delivery."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.request import urlopen, Request
from urllib.parse import urlencode
from uuid import uuid4

from hub import Hub
from sources import github_release
from runner import run_once
from delivery import enqueue_reviews, deliver_approved

root = Path(__file__).resolve().parent
directory = root / "state" / f"e2e-{uuid4().hex[:8]}"
directory.mkdir(parents=True)
db = directory / "test.sqlite3"
hub = Hub(db)
signal = github_release("earendil-works/pi")
task_id = hub.ingest("github_release", signal["key"], signal["title"],
                     json.dumps(signal["payload"], ensure_ascii=False),
                     level=5, kind="release_review")
assert run_once(hub, directory / "artifacts", engine="pi", workers=1) == 1
assert hub.tasks()[0]["status"] == "done", hub.tasks()[0]["error"]
enqueue_reviews(hub, directory / "artifacts")
approval = hub.tasks()[0]
assert approval["status"] == "approval"
assert hub.claim("probe", ["archive_review"]) is None

port = 18765
base = f"http://127.0.0.1:{port}"
server = subprocess.Popen(
    [sys.executable, str(root / "hub.py"), "--db", str(db), "serve", "--port", str(port)],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
try:
    for _ in range(30):
        if server.poll() is not None:
            raise RuntimeError("Isolated dashboard exited")
        try:
            with urlopen(base, timeout=2) as response:
                page = response.read().decode()
            break
        except OSError:
            time.sleep(0.2)
    else:
        raise RuntimeError("Isolated dashboard did not start")
    csrf = re.search(r'name="csrf" value="([^"]+)"', page).group(1)
    data = urlencode(dict(csrf=csrf, id=approval["id"], operation="approve")).encode()
    request = Request(base + "/action", data=data, headers={"Origin": base})
    with urlopen(request, timeout=5) as response:
        assert response.status == 200
    deliver_approved(hub, directory / "artifacts", directory / "delivery")
    result = hub.tasks()[0]
    assert result["status"] == "done", result["error"]
    path = Path(result["result"])
    digest = sha256(path.read_bytes()).hexdigest()
    assert digest == json.loads(approval["detail"])["sha256"]
    print(json.dumps({"release": signal["url"], "engine": "Pi / DeepSeek Flash",
                      "draft_task": task_id, "approval_task": approval["id"],
                      "events": [event["event"] for event in reversed(hub.events())],
                      "sha256": digest, "artifact": str(path)}, ensure_ascii=False))
finally:
    server.terminate()
    server.wait(timeout=5)
