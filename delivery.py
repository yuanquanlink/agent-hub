"""Record approval and deliver exactly the draft that was reviewed."""
import hashlib
import json
from pathlib import Path


def enqueue_reviews(hub, artifacts):
    for task in hub.tasks():
        if task["kind"] != "release_review" or task["status"] != "done":
            continue
        draft = Path(task["result"]).resolve()
        if draft.parent != artifacts.resolve() or not draft.is_file():
            continue
        if draft.stat().st_size > 65536:
            continue
        digest = hashlib.sha256(draft.read_bytes()).hexdigest()
        hub.ingest("local_review", f"{task['id']}:{digest}",
                   f"确认归档 · {task['title']}",
                   json.dumps({"draft": draft.name, "sha256": digest}),
                   level=4, kind="archive_review", requires_approval=True,
                   depends_on=[task["id"]])


def deliver_approved(hub, artifacts, delivery):
    task = hub.claim("local-delivery", ["archive_review"], lease_seconds=30)
    if not task:
        return
    task_id, token = task["id"], task["claim_token"]
    try:
        payload = json.loads(task["detail"])
        draft = (artifacts / payload["draft"]).resolve()
        if draft.parent != artifacts.resolve() or draft.stat().st_size > 65536:
            raise ValueError("Draft outside authorized directory or too large")
        raw = draft.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != payload["sha256"]:
            raise ValueError("Draft changed since approval request")
        delivery.mkdir(exist_ok=True, parents=True)
        target = delivery / f"review-{task_id}-{digest[:12]}.md"
        if not target.exists():
            pending = delivery / f"review-{task_id}-{digest[:12]}.pending"
            pending.write_bytes(raw)
            pending.replace(target)
        if target.read_bytes() != raw:
            raise ValueError("Delivery differs from approved draft")
        hub.log(task_id, "delivery_verified", digest)
        hub.finish(task_id, token, str(target))
    except (OSError, ValueError, KeyError, TypeError) as error:
        hub.fail(task_id, token, str(error)[:240])
