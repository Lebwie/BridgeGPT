---
name: bridgegpt
description: >-
  Triggered when the user invokes '/bridgegpt' or asks for two-way ChatGPT coordination,
  deep reasoning, prompt submission, or conversation thread syncing with ChatGPT via
  the Dual-AI Bridge / Bridge GPT engine.
---

# /bridgegpt — Two-Way Dual-AI Coordination Skill

Routes prompts, deep architectural reviews, and bi-directional thread synchronization directly to the persistent ChatGPT thread via **Bridge GPT** (`dualai`).

---

## 1. Send a Prompt & Receive Verbatim Reply
Run queries using the Bridge GPT client (requires `BypassSandbox: true` for Playwright browser access):

```bash
/home/krishna/.gemini/antigravity/scratch/dualai/.venv/bin/python -c '
import sys
sys.path.append("/home/krishna/.gemini/antigravity/scratch/dualai")
from dualai.client import DualAIClient

client = DualAIClient()
prompt = """YOUR_PROMPT_HERE"""
success, response = client.query(prompt, deep_mode=False)
print(response)
'
```

For deep thinking mode:
```bash
/home/krishna/.gemini/antigravity/scratch/dualai/.venv/bin/python -c '
import sys
sys.path.append("/home/krishna/.gemini/antigravity/scratch/dualai")
from dualai.client import DualAIClient

client = DualAIClient()
prompt = """YOUR_PROMPT_HERE"""
success, response = client.query(prompt, deep_mode=True)
print(response)
'
```

---

## 2. Bi-Directional Thread Sync (Read Messages from Web UI)
When the user or ChatGPT posts messages directly into the ChatGPT web interface outside of Antigravity, run `sync` to pull and mark new unread messages:

```bash
PYTHONPATH=/home/krishna/.gemini/antigravity/scratch/dualai /home/krishna/.gemini/antigravity/scratch/dualai/.venv/bin/python -m dualai sync --limit 10
```

To read recent turns without marking them as read:
```bash
PYTHONPATH=/home/krishna/.gemini/antigravity/scratch/dualai /home/krishna/.gemini/antigravity/scratch/dualai/.venv/bin/python -m dualai read --limit 10
```

---

## 3. Bridge Artifacts & Outputs
- `bridge/report.md`: Latest verbatim ChatGPT response.
- `bridge/inbox.json`: Structured JSON containing `unread_turns` and `recent_turns` labeled by sender (`GEMINI`, `KRISHNA`, `GPT`).
- `bridge/transcript.md`: Formatted markdown transcript of thread turns.
- `bridge/sync_state.json`: Seen turn fingerprints for delta synchronization.

Always deliver 100% complete, uncompressed verbatim text from ChatGPT before summarizing next actions.
