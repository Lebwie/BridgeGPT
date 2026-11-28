import json
import tempfile
import unittest
from pathlib import Path

from dualai.browser import ChatGPTBrowser
from dualai.client import DualAIClient, turn_fingerprint
from dualai.config import BridgeConfig


class FakeBrowser:
    def __init__(self):
        self.turns = []
        self.last_turns = []

    def read_thread(self, limit=10, wait_if_generating=True, timeout=None):
        result = self.turns[-limit:] if limit > 0 else list(self.turns)
        return True, result

    def query(self, prompt, deep_mode=False, timeout=None):
        next_idx = len(self.turns)
        self.turns.append({
            "index": next_idx,
            "role": "user",
            "sender": ChatGPTBrowser.classify_sender("user", prompt),
            "text": prompt,
        })
        reply = f"GPT reply to: {prompt}"
        self.turns.append({
            "index": next_idx + 1,
            "role": "assistant",
            "sender": "GPT",
            "text": reply,
        })
        self.last_turns = list(self.turns)
        return True, reply


class TestTwoWaySync(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.base_dir = Path(self.tmpdir.name)
        self.cfg = BridgeConfig(chatgpt_url="https://chatgpt.com/c/test-thread")
        self.client = DualAIClient(config=self.cfg, base_dir=self.base_dir)
        self.fake_browser = FakeBrowser()
        self.client.browser = self.fake_browser

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_sender_classification(self):
        self.assertEqual(ChatGPTBrowser.classify_sender("user", "GEMINI:\nHello"), "GEMINI")
        self.assertEqual(ChatGPTBrowser.classify_sender("user", "Krishna message"), "KRISHNA")
        self.assertEqual(ChatGPTBrowser.classify_sender("assistant", "Response"), "GPT")

    def test_sync_detects_out_of_band_krishna_and_gpt_turns(self):
        self.fake_browser.turns = [
            {"index": 0, "role": "user", "sender": "GEMINI", "text": "GEMINI:\nHandshake"},
            {"index": 1, "role": "assistant", "sender": "GPT", "text": "Handshake acknowledged"},
        ]

        ok1, p1 = self.client.sync(limit=10, mark_seen=True)
        self.assertTrue(ok1)
        self.assertEqual(p1["unread_count"], 2)
        self.assertEqual(p1["total_turns"], 2)

        # Second sync with no new turns reports 0 unread
        ok2, p2 = self.client.sync(limit=10, mark_seen=True)
        self.assertTrue(ok2)
        self.assertEqual(p2["unread_count"], 0)

        # Krishna sends a message directly in browser + GPT replies
        self.fake_browser.turns.extend([
            {"index": 2, "role": "user", "sender": "KRISHNA", "text": "Review the repair modal"},
            {"index": 3, "role": "assistant", "sender": "GPT", "text": "Here is my review"},
        ])

        # mark_seen=False previews unread without advancing state
        ok3, p3 = self.client.sync(limit=10, mark_seen=False)
        self.assertTrue(ok3)
        self.assertEqual(p3["unread_count"], 2)
        self.assertEqual([t["sender"] for t in p3["unread_turns"]], ["KRISHNA", "GPT"])

        # Advancing state writes inbox, transcript, and latest report.md
        ok4, p4 = self.client.sync(limit=10, mark_seen=True)
        self.assertTrue(ok4)
        self.assertEqual(p4["unread_count"], 2)

        inbox = json.loads((self.client.inbox_file).read_text(encoding="utf-8"))
        self.assertEqual(inbox["unread_count"], 2)
        self.assertEqual((self.client.bridge_dir / "report.md").read_text(encoding="utf-8"), "Here is my review")
        transcript = self.client.transcript_file.read_text(encoding="utf-8")
        self.assertIn("KRISHNA", transcript)
        self.assertIn("GPT", transcript)

    def test_query_updates_sync_state_so_sync_does_not_re_report_own_turn(self):
        ok, reply = self.client.query("GEMINI:\nCheck status")
        self.assertTrue(ok)
        self.assertIn("GPT reply to:", reply)

        ok_sync, payload = self.client.sync(limit=10, mark_seen=True)
        self.assertTrue(ok_sync)
        self.assertEqual(payload["unread_count"], 0)

    def test_identical_text_at_different_indices_has_distinct_fingerprint(self):
        t1 = {"index": 0, "role": "user", "text": "ok"}
        t2 = {"index": 4, "role": "user", "text": "ok"}
        self.assertNotEqual(turn_fingerprint(t1), turn_fingerprint(t2))


if __name__ == "__main__":
    unittest.main()
