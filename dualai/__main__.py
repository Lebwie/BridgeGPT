import argparse
import json
import sys
from pathlib import Path

from dualai.client import DualAIClient


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="dualai",
        description="Two-way Dual-AI Bridge CLI for Gemini Antigravity and ChatGPT.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    send_p = subparsers.add_parser("send", help="Send a prompt to ChatGPT and print verbatim reply.")
    send_p.add_argument("--prompt", help="Prompt text to send.")
    send_p.add_argument("--prompt-file", help="Path to UTF-8 file containing the prompt.")
    send_p.add_argument("--deep", action="store_true", help="Enable deep thinking mode.")

    read_p = subparsers.add_parser("read", help="Read recent ChatGPT thread turns without sending.")
    read_p.add_argument("--limit", type=int, default=10, help="Number of recent turns (0 for all).")
    read_p.add_argument("--json", action="store_true", help="Print structured JSON output.")

    sync_p = subparsers.add_parser("sync", help="Sync unread/recent ChatGPT turns into bridge/inbox.json.")
    sync_p.add_argument("--limit", type=int, default=10, help="Number of recent turns to include.")
    sync_p.add_argument("--no-mark-seen", action="store_true", help="Do not advance sync_state.json.")
    sync_p.add_argument("--json", action="store_true", help="Print structured JSON output.")

    watch_p = subparsers.add_parser("watch", help="Poll the ChatGPT thread for new messages.")
    watch_p.add_argument("--interval", type=float, default=15.0, help="Polling interval in seconds.")
    watch_p.add_argument("--max-checks", type=int, default=None, help="Optional maximum poll cycles.")

    args = parser.parse_args()
    client = DualAIClient()

    if args.command == "send":
        if args.prompt_file:
            prompt = Path(args.prompt_file).read_text(encoding="utf-8")
        elif args.prompt:
            prompt = args.prompt
        else:
            prompt = sys.stdin.read()
        success, response = client.query(prompt, deep_mode=args.deep)
        print(response)
        return 0 if success else 1

    if args.command == "read":
        success, turns = client.read_thread(limit=args.limit)
        if not success:
            print(turns, file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(turns, indent=2, ensure_ascii=False))
        else:
            print(client._format_transcript(turns))
        return 0

    if args.command == "sync":
        success, payload = client.sync(limit=args.limit, mark_seen=not args.no_mark_seen)
        if not success:
            print(payload, file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            turns = payload["unread_turns"] or payload["recent_turns"]
            header = f"Unread: {payload['unread_count']} / Total: {payload['total_turns']}"
            print(header)
            print("=" * len(header))
            print(client._format_transcript(turns))
        return 0

    if args.command == "watch":
        client.watch_thread(interval_seconds=args.interval, max_checks=args.max_checks)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
