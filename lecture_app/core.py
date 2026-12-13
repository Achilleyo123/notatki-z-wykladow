import json
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


class SessionStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        for path in self.root.glob("*.json"):
            try:
                item = json.loads(path.read_text(encoding="utf-8"))
                if not self._export_path(item).exists():
                    self._write_export(item)
            except (KeyError, ValueError, json.JSONDecodeError, OSError):
                continue

    def _path(self, session_id: str) -> Path:
        try:
            uuid.UUID(session_id)
        except (ValueError, TypeError) as exc:
            raise ValueError("Nieprawidłowy identyfikator sesji") from exc
        return self.root / f"{session_id}.json"

    def _export_path(self, item: dict) -> Path:
        self._path(item["id"])
        title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", item.get("title", "Wykład"))
        title = title.strip(" .")[:80] or "Wykład"
        return self.root / f"{title} [{item['id'][:8]}].txt"

    def _write_export(self, item: dict) -> None:
        parts = [item.get("title", "Wykład"), f"Data: {item.get('created_at', '')}", "", "Transkrypcja",
                 transcript_text(item.get("segments", []))]
        path = self._export_path(item)
        temp = path.with_suffix(".txt.tmp")
        temp.write_text("\n".join(parts) + "\n", encoding="utf-8-sig")
        temp.replace(path)

    def create(self, title: str) -> dict:
        title = title.strip()[:120] or "Nowy wykład"
        item = {"id": str(uuid.uuid4()), "title": title, "created_at": datetime.now(timezone.utc).isoformat(),
                "status": "recording", "segments": []}
        self.save(item)
        return item

    def save(self, item: dict) -> None:
        path = self._path(item["id"])
        with self.lock:
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps(item, ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(path)
            self._write_export(item)

    def load(self, session_id: str) -> dict:
        with self.lock:
            return json.loads(self._path(session_id).read_text(encoding="utf-8"))

    def update(self, session_id: str, **changes) -> dict:
        with self.lock:
            item = self.load(session_id)
            item.update(changes)
            self.save(item)
            return item

    def add_segment(self, session_id: str, time: float, text: str) -> dict:
        with self.lock:
            item = self.load(session_id)
            clean = text.strip()
            if clean:
                item["segments"].append({"time": round(max(0, time), 1), "text": clean})
                item["segments"].sort(key=lambda segment: segment["time"])
                self.save(item)
            return item

    def _assistant_path(self, item: dict) -> Path:
        transcript = self._export_path(item)
        return transcript.with_name(transcript.stem + " - asystent.txt")

    def _write_assistant_export(self, item: dict) -> None:
        turns = [t for t in item.get("assistant", []) if t.get("answer", "").strip()]
        if not turns:
            return
        parts = [f"{item.get('title', 'Wykład')} — podpowiedzi asystenta", ""]
        for turn in turns:
            heard = turn.get("heard", "")
            asked = turn.get("question") or (f"Usłyszane: {heard[:300]}" if heard
                                             else "(odpowiedź na ostatnie pytanie z transkrypcji)")
            extra = " + zrzut ekranu" if turn.get("screenshot") else ""
            parts += [f"=== [{stamp(turn.get('transcript_end', 0))}] {asked} ({turn.get('mode', '')}{extra})",
                      turn["answer"].strip(), ""]
        path = self._assistant_path(item)
        temp = path.with_suffix(".txt.tmp")
        temp.write_text("\n".join(parts) + "\n", encoding="utf-8-sig")
        temp.replace(path)

    def add_assistant_turn(self, session_id: str, turn: dict) -> dict:
        """Keep the assistant's answers in the session JSON and in a separate readable TXT."""
        with self.lock:
            item = self.load(session_id)
            item.setdefault("assistant", []).append(turn)
            self.save(item)
            self._write_assistant_export(item)
            return item

    def log_event(self, session_id: str, event: str, reason: str = "") -> None:
        """Keep small local connection diagnostics without lecture text or API credentials."""
        self._path(session_id)
        entry = {"time": datetime.now(timezone.utc).isoformat(), "session_id": session_id,
                 "event": event, "reason": reason}
        path = self.root / "transcription-events.jsonl"
        with self.lock:
            try:
                if path.exists() and path.stat().st_size > 1_000_000:
                    path.replace(self.root / "transcription-events.old.jsonl")
                with path.open("a", encoding="utf-8") as output:
                    output.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except OSError:
                pass  # Diagnostics must never stop the live transcription.

    def list(self) -> list[dict]:
        with self.lock:
            items = []
            for path in self.root.glob("*.json"):
                try:
                    item = json.loads(path.read_text(encoding="utf-8"))
                    items.append({k: item.get(k) for k in ("id", "title", "created_at", "status")})
                except (json.JSONDecodeError, OSError):
                    continue
            return sorted(items, key=lambda x: x.get("created_at") or "", reverse=True)

    def delete(self, session_id: str) -> None:
        with self.lock:
            item = self.load(session_id)
            export = self._export_path(item)
            self._path(session_id).unlink()
            self.root.joinpath(f"{session_id}.webm").unlink(missing_ok=True)
            export.unlink(missing_ok=True)
            self._assistant_path(item).unlink(missing_ok=True)


def stamp(seconds: float) -> str:
    n = int(seconds)
    return f"{n // 3600:02d}:{n // 60 % 60:02d}:{n % 60:02d}"


def transcript_text(segments: list[dict]) -> str:
    return "\n".join(f"[{stamp(s['time'])}] {s['text']}" for s in segments)
