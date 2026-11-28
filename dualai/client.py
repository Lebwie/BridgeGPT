import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from datetime import datetime

from dualai.config import BridgeConfig
from dualai.browser import ChatGPTBrowser
from dualai.utils.logger import Logger


def turn_fingerprint(turn: Dict[str, Any]) -> str:
    """Computes a deterministic fingerprint for a thread turn at its DOM index."""
    payload = f"{turn.get('index', 0)}:{turn.get('role', 'unknown')}:{turn.get('text', '')}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class DualAIClient:
    """Client for bidirectional coordination with ChatGPT and full-fidelity report saving."""

    def __init__(self, config: Optional[BridgeConfig] = None, base_dir: Optional[Path] = None):
        self.config = config or BridgeConfig.load()
        self.base_dir = Path(base_dir) if base_dir else Path(__file__).resolve().parent.parent
        self.bridge_dir = self.base_dir / self.config.bridge_directory
        self.history_dir = self.base_dir / self.config.history_directory
        self.bridge_dir.mkdir(parents=True, exist_ok=True)
        self.history_dir.mkdir(parents=True, exist_ok=True)
        self.sync_state_file = self.bridge_dir / "sync_state.json"
        self.inbox_file = self.bridge_dir / "inbox.json"
        self.transcript_file = self.bridge_dir / "transcript.md"
        self.browser = ChatGPTBrowser(self.config)

    def _load_sync_state(self) -> Dict[str, Any]:
        if self.sync_state_file.exists():
            try:
                with open(self.sync_state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return {
                            "seen_fingerprints": list(data.get("seen_fingerprints", [])),
                            "last_total_turns": int(data.get("last_total_turns", 0)),
                            "last_synced_at": data.get("last_synced_at"),
                        }
            except Exception:
                pass
        return {
            "seen_fingerprints": [],
            "last_total_turns": 0,
            "last_synced_at": None,
        }

    def _save_sync_state(self, turns: List[Dict[str, Any]]) -> None:
        state = {
            "seen_fingerprints": [turn_fingerprint(t) for t in turns],
            "last_total_turns": len(turns),
            "last_synced_at": datetime.now().isoformat(),
        }
        with open(self.sync_state_file, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)

    @staticmethod
    def _format_transcript(turns: List[Dict[str, Any]]) -> str:
        lines = []
        for t in turns:
            sender = t.get("sender") or ChatGPTBrowser.classify_sender(
                t.get("role", "unknown"), t.get("text", "")
            )
            lines.append(f"### [{t.get('index', '?')}] {sender}\n\n{t.get('text', '').strip()}")
        return "\n\n---\n\n".join(lines) + ("\n" if lines else "")

    def sync_turns(
        self,
        turns: List[Dict[str, Any]],
        limit: int = 10,
        mark_seen: bool = True,
    ) -> Dict[str, Any]:
        """Processes extracted turns against local sync state and updates bridge inbox/report."""
        state = self._load_sync_state()
        seen_set = set(state.get("seen_fingerprints", []))

        enriched_turns: List[Dict[str, Any]] = []
        for idx, t in enumerate(turns):
            role = t.get("role", "unknown")
            text = (t.get("text") or "").strip()
            turn_index = t.get("index", idx)
            sender = t.get("sender") or ChatGPTBrowser.classify_sender(role, text)
            item = {
                "index": turn_index,
                "role": role,
                "sender": sender,
                "text": text,
            }
            item["fingerprint"] = turn_fingerprint(item)
            enriched_turns.append(item)

        unread_turns = [t for t in enriched_turns if t["fingerprint"] not in seen_set]
        recent_turns = enriched_turns[-limit:] if limit > 0 else enriched_turns

        inbox_payload = {
            "thread_url": self.config.chatgpt_url,
            "synced_at": datetime.now().isoformat(),
            "total_turns": len(enriched_turns),
            "unread_count": len(unread_turns),
            "unread_turns": unread_turns,
            "recent_turns": recent_turns,
        }
        with open(self.inbox_file, "w", encoding="utf-8") as f:
            json.dump(inbox_payload, f, indent=2, ensure_ascii=False)

        with open(self.transcript_file, "w", encoding="utf-8") as f:
            f.write(self._format_transcript(recent_turns))

        assistant_turns = [t for t in enriched_turns if t["role"] == "assistant" and t["text"]]
        if assistant_turns:
            report_file = self.bridge_dir / "report.md"
            with open(report_file, "w", encoding="utf-8") as f:
                f.write(assistant_turns[-1]["text"])

        if mark_seen:
            self._save_sync_state(enriched_turns)

        return inbox_payload

    def read_thread(
        self,
        limit: int = 10,
        wait_if_generating: bool = True,
        timeout: Optional[int] = None,
    ) -> Tuple[bool, Any]:
        """Read-only fetch of recent turns from the ChatGPT thread without sending a prompt."""
        return self.browser.read_thread(
            limit=limit,
            wait_if_generating=wait_if_generating,
            timeout=timeout,
        )

    def sync(
        self,
        limit: int = 10,
        mark_seen: bool = True,
        wait_if_generating: bool = True,
        timeout: Optional[int] = None,
    ) -> Tuple[bool, Any]:
        """Pulls the thread from ChatGPT and returns unread + recent turns from Krishna & GPT."""
        success, result = self.browser.read_thread(
            limit=0,
            wait_if_generating=wait_if_generating,
            timeout=timeout,
        )
        if not success:
            Logger.error(f"Thread sync failed: {result}")
            return False, result

        payload = self.sync_turns(result, limit=limit, mark_seen=mark_seen)
        Logger.success(
            f"Synced {payload['total_turns']} thread turn(s); {payload['unread_count']} unread."
        )
        return True, payload

    def watch_thread(
        self,
        interval_seconds: float = 15.0,
        max_checks: Optional[int] = None,
        on_unread: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        """Polls the ChatGPT thread for new messages from Krishna or GPT."""
        checks = 0
        Logger.info(f"Watching ChatGPT thread every {interval_seconds}s...")
        while max_checks is None or checks < max_checks:
            checks += 1
            success, payload = self.sync(limit=10, mark_seen=True)
            if success and payload["unread_count"] > 0:
                if on_unread:
                    on_unread(payload)
                else:
                    print(self._format_transcript(payload["unread_turns"]), flush=True)
            if max_checks is not None and checks >= max_checks:
                break
            time.sleep(interval_seconds)

    def query(self, prompt: str, deep_mode: bool = False, timeout: Optional[int] = None) -> Tuple[bool, str]:
        """Queries ChatGPT and saves 100% complete, uncompressed verbatim output to report.md."""
        # 1. Write prompt to bridge/prompt.md for auditability
        prompt_file = self.bridge_dir / "prompt.md"
        with open(prompt_file, "w", encoding="utf-8") as f:
            f.write(prompt)

        # 2. Execute via browser engine
        start_t = time.time()
        success, response = self.browser.query(prompt, deep_mode=deep_mode, timeout=timeout)
        elapsed = time.time() - start_t

        if success:
            # 3. Save verbatim response to bridge/report.md
            report_file = self.bridge_dir / "report.md"
            with open(report_file, "w", encoding="utf-8") as f:
                f.write(response)

            # 4. Update two-way sync state with the turns seen during this query
            if getattr(self.browser, "last_turns", None):
                self.sync_turns(self.browser.last_turns, limit=10, mark_seen=True)

            # 5. Save to history for persistent memory
            timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
            mode_tag = "deep" if deep_mode else "std"
            hist_file = self.history_dir / f"{timestamp_str}_{mode_tag}.md"
            with open(hist_file, "w", encoding="utf-8") as f:
                f.write(f"# Query Timestamp: {datetime.now().isoformat()}\n# Mode: {mode_tag.upper()}\n\n## Prompt:\n{prompt}\n\n## Response:\n{response}\n")

            Logger.success(f"Report saved to {report_file} ({len(response)} chars, {elapsed:.1f}s)")
            return True, response
        else:
            Logger.error(f"Query failed: {response}")
            return False, response
