# 🧠 BridgeGPT (Google Antigravity x ChatGPT)

A persistent, bi-directional, sovereign AI coordination bridge between **Google Antigravity** and **ChatGPT**.

Designed for deep architectural reasoning, zero-truncation markdown extraction, two-way message synchronization, and autonomous pair-programming.

---

## ✨ Features

- **Bi-Directional Synchronization**: Pulls messages and questions written directly in the ChatGPT browser UI back into Antigravity with delta fingerprinting.
- **100% Verbatim Fidelity**: Guaranteed zero truncation, zero compression, and full markdown preservation.
- **Deep Thinking Mode**: Extended timeout with automatic deep reasoning directives.
- **Standard Fast Consultation (`/bridgegpt`)**: Interactive reasoning queries and continuous thread alignment.
- **Single-Thread Continuity**: Preserves conversation memory across queries inside the same persistent ChatGPT URL.
- **Isolated & Lightweight**: Clean Playwright automation with process-safe locks for multi-instance integrity.

---

## 🚀 Quick Start

### 1. Setup & Installation
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

### 2. Antigravity Skill Integration
Install the `/bridgegpt` skill into your Antigravity skills directory:
```bash
mkdir -p ~/.gemini/config/skills/bridgegpt
cp .agents/skills/bridgegpt/SKILL.md ~/.gemini/config/skills/bridgegpt/
```

### 3. CLI Commands
```bash
# Sync new messages from the ChatGPT web UI into Antigravity
python -m dualai sync --limit 10

# Read recent thread messages without updating read state
python -m dualai read --limit 10

# Send a query directly via CLI
python -m dualai query "Review our architecture"
```

### 4. Python API Usage
```python
from dualai.client import DualAIClient

client = DualAIClient()

# Standard Query
success, response = client.query("Explain distributed consensus in 3 paragraphs")

# Deep Thinking Mode Query
success, deep_response = client.query("Design an atomic transactional lock engine", deep_mode=True)
print(deep_response)

# Two-Way Sync
success, payload = client.sync(limit=10)
print(f"Unread turns from thread: {payload['unread_count']}")
```

---

## 📁 Repository Structure

```text
BridgeGPT/
├── .agents/skills/
│   └── bridgegpt/SKILL.md     # /bridgegpt skill definition
├── bridge/
│   ├── prompt.md              # Input query buffer (git-ignored)
│   ├── report.md              # Output verbatim report buffer (git-ignored)
│   ├── inbox.json             # Structured turns with unread status (git-ignored)
│   └── sync_state.json        # Seen turn fingerprints (git-ignored)
├── browser_profile/           # Persistent authenticated browser session (git-ignored)
├── dualai/
│   ├── browser.py             # Playwright driver with bi-directional turn extraction
│   ├── client.py              # High-level query & sync API
│   ├── config.py              # Configuration loader
│   ├── __main__.py            # CLI entrypoint (sync, read, query, watch)
│   └── utils/                 # Logger and text cleaner
├── tests/                     # Integrity and bi-directional test suite
├── ARCHITECTURE.md            # Deep system design
├── BRIDGE_PROTOCOL.md         # File IPC protocol
├── RULES.md                   # Operating rules
└── config.json                # System configuration
```

---

## 📜 License
Created by **Krishna Chopra ([Lebwie](https://github.com/Lebwie))**. Licensed under the [MIT License](LICENSE).
