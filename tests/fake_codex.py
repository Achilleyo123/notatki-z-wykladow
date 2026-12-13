"""Stands in for `codex exec --json` in tests: records the call and prints Codex-style JSON lines."""

import json
import os
import sys
from pathlib import Path


sys.stdout.reconfigure(encoding="utf-8")
args = sys.argv[1:]
prompt = sys.stdin.buffer.read().decode("utf-8")
images = [args[i + 1] for i, a in enumerate(args) if a == "-i"]
config = [args[i + 1] for i, a in enumerate(args) if a == "-c"]
instructions = next((c.split("=", 1)[1] for c in config if c.startswith("model_instructions_file=")), "")
record = {"args": args, "prompt": prompt, "images": [Path(i).exists() for i in images],
          "image_bytes": [Path(i).read_bytes().hex() for i in images if Path(i).exists()],
          "system": Path(json.loads(instructions)).read_text(encoding="utf-8") if instructions else "",
          "api_key": os.environ.get("OPENAI_API_KEY", ""), "codex_key": os.environ.get("CODEX_API_KEY", "")}
with open(os.environ["FAKE_CODEX_RECORD"], "a", encoding="utf-8") as file:
    file.write(json.dumps(record, ensure_ascii=False) + "\n")

mode = os.environ.get("FAKE_CODEX_MODE", "")
if mode == "auth":
    print("Error: Not logged in. Run `codex login` or set CODEX_API_KEY.", file=sys.stderr)
    sys.exit(1)
print(json.dumps({"type": "thread.started", "thread_id": "t1"}))
print(json.dumps({"type": "turn.started"}))
if mode == "model":
    message = "The 'x' model is not supported when using Codex with a ChatGPT account."
    print(json.dumps({"type": "error", "message": message}))
    print(json.dumps({"type": "turn.failed", "error": {"message": message}}))
    sys.exit(0)
print(json.dumps({"type": "item.completed", "item": {"id": "item_0", "type": "agent_message",
                                                     "text": "**Odpowiedź:** sbi ustawia bit.", "phase": "final_answer"}},
                 ensure_ascii=False))
print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}}))
