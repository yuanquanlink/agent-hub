"""Persistent local task queue and loopback dashboard."""

import argparse
import hashlib
import html
import json
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


SCHEMA = """
CREATE TABLE IF NOT EXISTS task (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL,
    level INTEGER NOT NULL CHECK (level BETWEEN 1 AND 5),
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    requires_approval INTEGER NOT NULL,
    approved_at REAL,
    attempt INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    ready_at REAL NOT NULL DEFAULT 0,
    lease_until REAL,
    worker TEXT,
    claim_token TEXT,
    result TEXT,
    error TEXT,
    created_at REAL NOT NULL,
    UNIQUE (source, external_id)
);
CREATE TABLE IF NOT EXISTS dependency (
    task_id INTEGER NOT NULL REFERENCES task(id),
    prerequisite INTEGER NOT NULL REFERENCES task(id),
    PRIMARY KEY(task_id, prerequisite)
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES task(id),
    event TEXT NOT NULL,
    detail TEXT NOT NULL,
    timestamp REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS claimable ON task(status, kind, ready_at);
CREATE INDEX IF NOT EXISTS task_audit ON audit(task_id, id);
"""


class Hub:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _connection(self, write=False):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _log(db, task_id, event, detail):
        db.execute(
            "INSERT INTO audit (task_id,event,detail,timestamp) VALUES (?,?,?,?)",
            (task_id, event, str(detail), time.time()),
        )

    def log(self, task_id, event, detail):
        with self._connection(write=True) as db:
            self._log(db, task_id, event, detail)

    def ingest(self, source, external_id, title, detail, *, level=1,
               kind="review", requires_approval=False, depends_on=()):
        if not all(isinstance(value, str) and value.strip()
                   for value in (source, external_id, title, kind)):
            raise ValueError("来源、来源标识、标题和类型不能为空")
        if type(level) is not int or not 1 <= level <= 5:
            raise ValueError("等级须为 L1 到 L5")
        requires_approval = bool(requires_approval or level == 4)
        status = "approval" if requires_approval else "queued"
        with self._connection(write=True) as db:
            existing = db.execute(
                "SELECT id FROM task WHERE source=? AND external_id=?",
                (source, external_id),
            ).fetchone()
            if existing:
                return existing["id"]
            prerequisites = sorted(set(depends_on))
            for prerequisite in prerequisites:
                if not db.execute("SELECT 1 FROM task WHERE id=?", (prerequisite,)).fetchone():
                    raise ValueError(f"依赖任务不存在：{prerequisite}")
            cursor = db.execute(
                """INSERT INTO task
                   (source,external_id,title,detail,level,kind,status,requires_approval,created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (source, external_id, title, str(detail), level, kind, status,
                 requires_approval, time.time()),
            )
            task_id = cursor.lastrowid
            db.executemany("INSERT INTO dependency VALUES (?,?)",
                           [(task_id, prerequisite) for prerequisite in prerequisites])
            self._log(db, task_id, "ingested", f"L{level} {kind} → {status}")
            return task_id

    def _recover(self, db, now):
        expired = db.execute(
            "SELECT id, attempt, max_attempts FROM task WHERE status='running' AND lease_until<=?",
            (now,),
        ).fetchall()
        for row in expired:
            self._record_failure(db, row, "执行租约已过期", now)

    def claim(self, worker, kinds, lease_seconds=600):
        if not worker or lease_seconds <= 0 or not kinds:
            return None
        kinds = tuple(kinds)
        placeholders = ",".join("?" for _ in kinds)
        with self._connection(write=True) as db:
            now = time.time()
            self._recover(db, now)
            row = db.execute(
                f"""SELECT id FROM task AS t
                    WHERE status IN ('queued','retry_wait') AND ready_at<=?
                    AND (requires_approval=0 OR approved_at IS NOT NULL)
                    AND kind IN ({placeholders})
                    AND NOT EXISTS (
                        SELECT 1 FROM dependency AS d JOIN task AS p ON p.id=d.prerequisite
                        WHERE d.task_id=t.id AND p.status!='done'
                    )
                    ORDER BY created_at,id LIMIT 1""",
                (now, *kinds),
            ).fetchone()
            if row is None:
                return None
            task_id = row["id"]
            claim_token = secrets.token_urlsafe(24)
            db.execute(
                """UPDATE task SET status='running',attempt=attempt+1,worker=?,
                   claim_token=?,lease_until=? WHERE id=?""",
                (worker, claim_token, now + lease_seconds, task_id),
            )
            self._log(db, task_id, "claimed", worker)
            return dict(db.execute("SELECT * FROM task WHERE id=?", (task_id,)).fetchone())

    @staticmethod
    def _active_claim(db, task_id, claim_token, now):
        row = db.execute(
            """SELECT * FROM task
               WHERE id=? AND status='running' AND claim_token=? AND lease_until>?""",
            (task_id, claim_token, now),
        ).fetchone()
        if row is None:
            raise ValueError("执行租约无效或已过期")
        return row

    def renew(self, task_id, claim_token, lease_seconds=600):
        if lease_seconds <= 0:
            raise ValueError("续租时长必须为正数")
        with self._connection(write=True) as db:
            now = time.time()
            self._active_claim(db, task_id, claim_token, now)
            db.execute("UPDATE task SET lease_until=? WHERE id=?", (now + lease_seconds, task_id))

    def finish(self, task_id, claim_token, result):
        with self._connection(write=True) as db:
            self._active_claim(db, task_id, claim_token, time.time())
            db.execute(
                """UPDATE task SET status='done',result=?,error=NULL,
                   claim_token=NULL,lease_until=NULL WHERE id=?""",
                (str(result), task_id),
            )
            self._log(db, task_id, "finished", result)

    def _record_failure(self, db, row, error, now):
        task_id = row["id"]
        status = "failed" if row["attempt"] >= row["max_attempts"] else "retry_wait"
        ready_at = now + 30 * 2 ** (row["attempt"] - 1)
        db.execute(
            """UPDATE task SET status=?,error=?,ready_at=?,claim_token=NULL,lease_until=NULL
               WHERE id=?""",
            (status, str(error), ready_at, task_id),
        )
        self._log(db, task_id, status, error)

    def fail(self, task_id, claim_token, error):
        with self._connection(write=True) as db:
            now = time.time()
            row = self._active_claim(db, task_id, claim_token, now)
            self._record_failure(db, row, error, now)

    def _transition(self, task_id, allowed, event, sql, params=()):
        with self._connection(write=True) as db:
            row = db.execute("SELECT status FROM task WHERE id=?", (task_id,)).fetchone()
            if row is None or row["status"] not in allowed:
                raise ValueError("任务不存在，或其当前状态不支持该操作")
            db.execute(sql, (*params, task_id))
            self._log(db, task_id, event, f"from {row['status']}")

    def approve(self, task_id):
        self._transition(task_id, ("approval",), "approved",
                         "UPDATE task SET status='queued',approved_at=? WHERE id=?", (time.time(),))

    def reject(self, task_id):
        self._transition(task_id, ("approval",), "rejected",
                         "UPDATE task SET status='rejected' WHERE id=?")

    def retry(self, task_id):
        self._transition(task_id, ("failed", "retry_wait"), "manual_retry",
                         """UPDATE task SET status='queued',ready_at=0,attempt=0
                            WHERE id=?""")

    def tasks(self):
        with self._connection() as db:
            records = db.execute(
                """SELECT id,source,external_id,title,detail,level,kind,status,requires_approval,
                   approved_at,attempt,max_attempts,ready_at,lease_until,worker,result,error,created_at,
                   (SELECT group_concat(p.id || ':' || p.status, ', ')
                    FROM dependency d JOIN task p ON p.id=d.prerequisite
                    WHERE d.task_id=t.id) AS prerequisites
                   FROM task t ORDER BY id DESC"""
            )
            return [dict(row) for row in records]

    def events(self, limit=200):
        with self._connection() as db:
            rows = db.execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))
            return [dict(row) for row in rows]

    def preview(self, task_id):
        with self._connection() as db:
            task = db.execute(
                "SELECT kind,status,detail,result FROM task WHERE id=?", (task_id,)
            ).fetchone()
            if task is None:
                return None
            if task["kind"] == "archive_review" and task["status"] == "approval":
                drafts = db.execute(
                    """SELECT p.result FROM dependency d JOIN task p ON p.id=d.prerequisite
                       WHERE d.task_id=? AND p.kind='release_review' AND p.status='done'""",
                    (task_id,),
                ).fetchall()
                if len(drafts) != 1:
                    return None
                result = drafts[0]["result"]
                folders = ("artifacts",)
            elif task["status"] == "done" and task["kind"] in ("release_review", "archive_review"):
                result = task["result"]
                folders = ("artifacts",) if task["kind"] == "release_review" else ("delivery",)
            else:
                return None
        if not result:
            return None
        try:
            path = Path(result).resolve(strict=True)
            allowed = {self.path.parent / folder for folder in folders}
            if path.parent not in allowed or path.suffix.lower() != ".md" or not path.is_file():
                return None
            with path.open("rb") as source:
                raw = source.read(65537)
            if len(raw) > 65536:
                return None
            if task["status"] == "approval":
                approval = json.loads(task["detail"])
                if (approval["draft"] != path.name
                        or approval["sha256"] != hashlib.sha256(raw).hexdigest()):
                    return None
            return raw.decode("utf-8")
        except (OSError, RuntimeError, ValueError, KeyError, TypeError):
            return None


STATUS = {
    "approval": "待确认", "queued": "待处理", "running": "执行中", "retry_wait": "等待重试",
    "failed": "失败", "rejected": "已拒绝", "done": "已交付",
}


def dashboard(hub, csrf):
    def escape(value):
        return html.escape("" if value is None else str(value), quote=True)

    def action(task_id, operation, label):
        return (
            f'<form method="post" action="/action">'
            f'<input type="hidden" name="csrf" value="{csrf}">'
            f'<input type="hidden" name="id" value="{task_id}">'
            f'<button name="operation" value="{operation}">{label}</button></form>'
        )

    def row(task):
        task_id = task["id"]
        status = task["status"]
        actions = ""
        if status == "approval":
            actions = action(task_id, "approve", "批准执行") + action(task_id, "reject", "拒绝")
        elif status in ("failed", "retry_wait"):
            actions = action(task_id, "retry", "立即重试")
        content = f'<details><summary>查看输入和交付</summary><pre>{escape(task["detail"])}</pre>'
        if task["result"]:
            content += f'<p>交付结果</p><pre>{escape(task["result"])}</pre>'
        if task["error"]:
            content += f'<p>最近异常</p><pre>{escape(task["error"])}</pre>'
        content += "</details>"
        if task["prerequisites"]:
            content += f'<small>依赖 {escape(task["prerequisites"])}</small>'
        if (task["kind"] == "archive_review" and status == "approval") or (
            task["kind"] in ("release_review", "archive_review") and status == "done"
        ):
            content += f'<p><a href="/preview/{task_id}" target="_blank" rel="noopener">打开报告预览</a></p>'
        return (
            f'<article><header><strong>#{task_id} {escape(task["title"])}</strong>'
            f'<span>L{task["level"]} · {escape(STATUS.get(status, status))}</span></header>'
            f'<p class="muted">{escape(task["source"])} / {escape(task["kind"])} · '
            f'尝试 {task["attempt"]}/{task["max_attempts"]} · {escape(task["worker"] or "未领取")}</p>'
            f'{content}{actions}</article>'
        )

    groups = {"Outbox · 待确认": [], "Inbox · 待处理": [], "执行与历史": []}
    for task in hub.tasks():
        status = task["status"]
        if status == "approval":
            groups["Outbox · 待确认"].append(task)
        elif status == "queued":
            groups["Inbox · 待处理"].append(task)
        else:
            groups["执行与历史"].append(task)
    panels = []
    for name, tasks in groups.items():
        rows = "".join(map(row, tasks)) or '<p class="muted">暂无事项</p>'
        panels.append(f'<section><h2>{name} <span>{len(tasks)}</span></h2>{rows}</section>')
    history = []
    for event in hub.events():
        stamp = datetime.fromtimestamp(event["timestamp"]).astimezone().isoformat(timespec="seconds")
        history.append(
            f'<li><time>{escape(stamp)}</time> · #{event["task_id"]} · '
            f'{escape(event["event"])}<pre>{escape(event["detail"])}</pre></li>'
        )
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>本地 Agent 任务中心</title>
<style>
:root {{color-scheme:light dark;font:16px/1.6 system-ui,sans-serif}}
body {{max-width:1050px;margin:32px auto;padding:0 18px}} h1 {{letter-spacing:-.04em}}
header {{display:flex;gap:12px;justify-content:space-between;flex-wrap:wrap}}
section {{margin:32px 0}} article {{border:1px solid #8887;border-radius:10px;padding:12px 16px;margin:10px 0}}
pre {{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;background:#8881;padding:8px}}
.muted,small,time {{opacity:.75}} form {{display:inline-block;margin:8px 8px 0 0}}
button {{font:inherit;padding:3px 10px}} h2 span {{font-size:.8em;opacity:.7}}
</style>
<main><h1>本地 Agent 任务中心</h1><p class="muted">刷新页面查看进度。批准后，已配置的执行器可以领取该事项。</p>
{"".join(panels)}<section><h2>最近 200 条审计记录</h2><ol>{"".join(history)}</ol></section></main></html>"""


def serve(hub, port):
    csrf = secrets.token_urlsafe(32)
    operations = {"approve": hub.approve, "reject": hub.reject, "retry": hub.retry}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            import sys
            if sys.stderr is not None:
                super().log_message(format, *args)

        def _origin_valid(self):
            expected_host = f"127.0.0.1:{self.server.server_port}"
            return self.headers.get("Host") == expected_host

        def _send(self, status, value, content_type="text/plain", location=None):
            data = value.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; "
                             "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            if location:
                self.send_header("Location", location)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self._origin_valid():
                self._send(403, "仅允许本机访问")
            elif urlsplit(self.path).path == "/":
                self._send(200, dashboard(hub, csrf), "text/html")
            elif self.path == "/health":
                self._send(200, json.dumps({"ok": True, "tasks": len(hub.tasks())}), "application/json")
            elif self.path.startswith("/preview/"):
                task_id = self.path.removeprefix("/preview/")
                preview = None
                if task_id.isascii() and task_id.isdecimal() and len(task_id) < 19:
                    preview = hub.preview(int(task_id))
                if preview is None:
                    self._send(404, "预览不可用")
                else:
                    self._send(200, preview)
            else:
                self._send(404, "页面不存在")

        def do_POST(self):
            if not self._origin_valid():
                self._send(403, "仅允许本机访问")
                return
            if self.path != "/action":
                self._send(404, "页面不存在")
                return
            origin = self.headers.get("Origin")
            if origin and origin != f"http://127.0.0.1:{self.server.server_port}":
                self._send(403, "来源无效")
                return
            if self.headers.get_content_type() != "application/x-www-form-urlencoded":
                self._send(415, "表单格式无效")
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    raise ValueError
                data = parse_qs(self.rfile.read(length).decode("ascii"), max_num_fields=3)
                token = data.get("csrf", [""])[0]
                if not token.isascii() or not secrets.compare_digest(token, csrf):
                    self._send(403, "确认令牌无效")
                    return
                task_id = int(data["id"][0])
                operation = operations[data["operation"][0]]
            except (KeyError, ValueError):
                self._send(400, "表单无效")
                return
            try:
                operation(task_id)
            except ValueError as exc:
                self._send(409, str(exc))
                return
            self._send(303, "", location="/")

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    web = commands.add_parser("serve")
    web.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    serve(Hub(args.db), args.port)


if __name__ == "__main__":
    main()

