"""Local source polling, Gmail metadata bridge, and long-running supervisor."""
import argparse
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import re
import threading
import sys
import time

from hub import Hub, serve
from runner import run_once
from delivery import enqueue_reviews, deliver_approved
from sources import poll
from notify import notify_outbox

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "state"
DATABASE = STATE / "hub.sqlite3"
LOGGER = logging.getLogger("agent-hub")


def collect(hub):
    config = json.loads((ROOT / "sources.json").read_text(encoding="utf-8-sig"))
    for source, signals, error in poll(config):
        if error:
            LOGGER.warning("%s %s", source, error)
            continue
        for item in signals:
            if source == "github_release":
                hub.ingest(source, item["key"], item["title"],
                           json.dumps(item["payload"], ensure_ascii=False),
                           level=5, kind="release_review")
            else:
                hub.ingest(source, item["key"], item["title"], item["body"])
        LOGGER.info("%s: %d signals", source, len(signals))


def ingest_gmail(hub):
    records = json.loads(sys.stdin.read(16384))
    if not isinstance(records, list) or len(records) > 30:
        raise ValueError("Expected up to 30 Gmail message IDs")
    if any(not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,128}", value)
           for value in records):
        raise ValueError("Invalid Gmail ID")
    for value in records:
        hub.ingest("gmail", value, "核查 Gmail 来信",
                   f"https://mail.google.com/mail/u/0/#all/{value}")
    print(f"Read-only Gmail signals processed: {len(records)}")


def supervise(hub):
    config = json.loads((ROOT / "sources.json").read_text(encoding="utf-8-sig"))
    engine = config.get("release_engine", "local")

    def web():
        try:
            serve(hub, 8765)
        except Exception:
            LOGGER.exception("Dashboard failed")

    dashboard = threading.Thread(target=web, daemon=True, name="dashboard")
    dashboard.start()
    next_poll = 0
    while dashboard.is_alive():
        if time.monotonic() >= next_poll:
            try:
                collect(hub)
            except Exception:
                LOGGER.exception("Polling failed")
            next_poll = time.monotonic() + 900
        try:
            artifacts = STATE / "artifacts"
            run_once(hub, artifacts, engine=engine)
            enqueue_reviews(hub, artifacts)
            deliver_approved(hub, artifacts, STATE / "delivery")
        except Exception:
            LOGGER.exception("Worker cycle failed")
        try:
            count = notify_outbox(hub, STATE)
            if count:
                LOGGER.info("Windows accepted Outbox alert for %d tasks", count)
        except Exception:
            LOGGER.exception("Outbox notification failed")
        time.sleep(10)
    raise RuntimeError("Dashboard stopped")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("collect", "gmail", "serve"))
    args = parser.parse_args()
    STATE.mkdir(exist_ok=True)
    handler = RotatingFileHandler(STATE / "service.log", maxBytes=262144,
                                  backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOGGER.addHandler(handler)
    LOGGER.setLevel(logging.INFO)
    hub = Hub(DATABASE)
    {"collect": collect, "gmail": ingest_gmail, "serve": supervise}[args.action](hub)


if __name__ == "__main__":
    main()




