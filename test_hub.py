"""Queue state, approval boundary and restart recovery regressions."""

import os
import hashlib
import json
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from hub import Hub, dashboard


class HubTests(unittest.TestCase):
    def setUp(self):
        test_root = Path(os.environ.get("HUB_TEST_ROOT", "local-data/tests"))
        self.path = test_root / f"{uuid.uuid4()}.sqlite"
        self.hub = Hub(self.path)

    def test_dedup_and_approval_gate(self):
        task = self.hub.ingest("github", "release-1", "release", "notes", level=4)
        duplicate = self.hub.ingest("github", "release-1", "revised", "other", level=5)
        self.assertEqual(task, duplicate)
        self.assertIsNone(self.hub.claim("worker", ["review"]))
        self.hub.approve(task)
        active = self.hub.claim("worker", ["review"])
        self.assertEqual(active["id"], task)
        self.assertEqual(active["detail"], "notes")
        with self.assertRaises(ValueError):
            self.hub.finish(task, "bad-token", "pretend")
        self.hub.finish(task, active["claim_token"], "artifact")
        reopened = Hub(self.path)
        self.assertEqual(reopened.tasks()[0]["result"], "artifact")
        self.assertNotIn("claim_token", reopened.tasks()[0])
        self.assertEqual([row["event"] for row in reopened.events()],
                         ["finished", "claimed", "approved", "ingested"])

    def test_exclusive_claim_and_dependencies(self):
        prerequisite = self.hub.ingest("local", "1", "first", "", kind="first")
        dependent = self.hub.ingest("local", "2", "second", "", kind="second",
                                    depends_on=[prerequisite, prerequisite])
        self.assertIsNone(self.hub.claim("worker", ["second"]))
        with ThreadPoolExecutor(max_workers=8) as pool:
            claims = list(pool.map(lambda n: self.hub.claim(f"w{n}", ["first"]), range(8)))
        winner, = [claim for claim in claims if claim is not None]
        self.hub.finish(prerequisite, winner["claim_token"], "first result")
        self.assertEqual(self.hub.claim("worker", ["second"])["id"], dependent)

    @patch("hub.time.time")
    def test_expiry_backoff_attempt_limit_and_manual_retry(self, clock):
        clock.return_value = 100
        task = self.hub.ingest("local", "1", "test", "", level=5)
        claim = self.hub.claim("old", ["review"], lease_seconds=1)
        clock.return_value = 102
        with self.assertRaises(ValueError):
            self.hub.finish(task, claim["claim_token"], "late result")
        restarted = Hub(self.path)
        self.assertIsNone(restarted.claim("next", ["review"]))
        self.assertEqual(restarted.tasks()[0]["status"], "retry_wait")
        clock.return_value = 132
        second = restarted.claim("next", ["review"])
        restarted.fail(task, second["claim_token"], "second error")
        clock.return_value = 192
        third = restarted.claim("next", ["review"])
        restarted.fail(task, third["claim_token"], "third error")
        self.assertIsNone(restarted.claim("next", ["review"]))
        self.assertEqual(restarted.tasks()[0]["status"], "failed")
        restarted.retry(task)
        self.assertEqual(restarted.claim("next", ["review"])["attempt"], 1)

    def test_dashboard_escapes_input_and_rejection_is_terminal(self):
        task = self.hub.ingest("local", "1", "<script>", "<img onerror=x>",
                               requires_approval=True)
        page = dashboard(self.hub, "token")
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<img", page)
        self.assertIn("批准执行", page)
        self.hub.reject(task)
        self.assertIsNone(self.hub.claim("worker", ["review"]))
        with self.assertRaises(ValueError):
            self.hub.retry(task)

    def test_preview_checks_dependency_digest_directory_and_size(self):
        hub = Hub(self.path.with_suffix("") / "state" / "hub.sqlite3")
        artifacts = hub.path.parent / "artifacts"
        artifacts.mkdir()
        draft = artifacts / "review.md"
        original = b"# Draft"
        draft.write_bytes(original)
        task = hub.ingest("github", "release", "release", "", kind="release_review")
        claim = hub.claim("worker", ["release_review"])
        hub.finish(task, claim["claim_token"], str(draft))
        approval = hub.ingest(
            "local_review", "release", "approval",
            json.dumps({"draft": draft.name, "sha256": hashlib.sha256(original).hexdigest()}),
            kind="archive_review", level=4, depends_on=[task],
        )
        self.assertIn(f"/preview/{approval}", dashboard(hub, "token"))
        self.assertEqual(hub.preview(approval), "# Draft")
        draft.write_bytes(b"# Modified")
        self.assertIsNone(hub.preview(approval))
        draft.write_bytes(b"x" * 65537)
        self.assertIsNone(hub.preview(task))
        outside = hub.path.parent / "outside.md"
        outside.write_bytes(original)
        task = hub.ingest("github", "other", "other", "", kind="release_review")
        claim = hub.claim("worker", ["release_review"])
        hub.finish(task, claim["claim_token"], str(outside))
        self.assertIsNone(hub.preview(task))


if __name__ == "__main__":
    unittest.main()
