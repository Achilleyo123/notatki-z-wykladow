"""Stands in for the `claude` program in tests: answers one stream-json message like `claude -p` does."""

import json
import os
import sys


def out(event):
    print(json.dumps(event), flush=True)


args = sys.argv[1:]
line = sys.stdin.readline()
if not line.strip():
    sys.exit(0)  # a started-ahead process that was never used
record = os.environ.get("FAKE_CLAUDE_RECORD")
if record:
    with open(args[args.index("--system-prompt-file") + 1], encoding="utf-8") as prompt:
        system = prompt.read()
    with open(record, "a", encoding="utf-8") as file:
        file.write(json.dumps({"args": args, "input": json.loads(line), "system": system,
                               "api_key": os.environ.get("ANTHROPIC_API_KEY")}) + "\n")
out({"type": "system", "subtype": "init"})
if os.environ.get("FAKE_CLAUDE_MODE") == "auth":
    text = "Failed to authenticate. Run `claude auth login` to sign in again"
    out({"type": "assistant", "error": "authentication_failed", "message": {"content": [{"type": "text", "text": text}]}})
    out({"type": "result", "subtype": "success", "is_error": True, "result": text})
    sys.exit(1)
chunks = json.loads(os.environ.get("FAKE_CLAUDE_CHUNKS", '["**Odpowiedź**\\n", "PB0 to wyjście."]'))
for chunk in chunks:
    out({"type": "stream_event", "event": {"type": "content_block_delta", "index": 0,
                                           "delta": {"type": "text_delta", "text": chunk}}})
out({"type": "result", "subtype": "success", "is_error": False, "result": "".join(chunks)})
