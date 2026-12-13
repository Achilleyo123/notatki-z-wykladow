"""Course materials for the lab assistant: the subject folder plus the folder of the current class."""

import html
import os
import re
import zipfile
from pathlib import Path


TEXT_SUFFIXES = {".md", ".txt", ".asm", ".inc", ".s", ".c", ".h", ".cpp", ".py", ".java", ".sql", ".csv"}
OFFICE_SUFFIXES = {".docx", ".pptx"}
SUFFIXES = TEXT_SUFFIXES | OFFICE_SUFFIXES
# Installers, emulators, IDE caches and build output are not course material.
SKIP_DIRS = {"narzedzia", "narzędzia", "tools", ".vs", ".git", ".venv", "venv", "node_modules", "__pycache__",
             "debug", "release", "obj", "bin", "build"}
SKIP_NAMES = {"stdout.txt", "stderr.txt"}
MAX_FILE_CHARS = 40_000
MAX_TOTAL_CHARS = 320_000
MAX_FILES_SCANNED = 3000
SESSION_ID = re.compile(r"\[([0-9a-f]{8})\]")


class MaterialsError(ValueError):
    pass


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1250"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def _xml_text(xml: str, paragraph: str) -> str:
    xml = re.sub(paragraph, "\n", xml)
    xml = re.sub(r"<(?:w|a):tab/>", "\t", xml)
    text = html.unescape(re.sub(r"<[^>]+>", "", xml))
    return "\n".join(line.rstrip() for line in text.splitlines() if line.strip())


def read_document(path: Path) -> str:
    """Plain text of one file. Password-protected Office files are not ZIP archives and raise BadZipFile."""
    suffix = path.suffix.lower()
    if suffix == ".docx":
        with zipfile.ZipFile(path) as archive:
            return _xml_text(archive.read("word/document.xml").decode("utf-8", "ignore"), r"</w:p>")
    if suffix == ".pptx":
        with zipfile.ZipFile(path) as archive:
            slides = sorted((name for name in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)),
                            key=lambda name: int(re.search(r"(\d+)\.xml$", name).group(1)))
            parts = []
            for number, name in enumerate(slides, 1):
                text = _xml_text(archive.read(name).decode("utf-8", "ignore"), r"</a:p>")
                if text:
                    parts.append(f"--- Slajd {number} ---\n{text}")
            return "\n".join(parts)
    return _read_text(path).strip()


def _category(path: Path) -> int:
    """Guides and slides first, then code, then plain text such as transcripts."""
    suffix = path.suffix.lower()
    if suffix in {".md", ".docx", ".pptx"}:
        return 0
    if suffix == ".txt":
        return 2
    return 1


def _scan(folder: Path, exclude: Path | None = None) -> list[Path]:
    found = []
    for root, dirs, files in os.walk(folder):
        here = Path(root)
        dirs[:] = sorted(d for d in dirs if d.casefold() not in SKIP_DIRS and not d.startswith(".")
                         and (exclude is None or (here / d).resolve() != exclude))
        for name in files:
            path = here / name
            if (path.suffix.lower() in SUFFIXES and not name.startswith("~$")
                    and name.casefold() not in SKIP_NAMES):
                found.append(path)
                if len(found) >= MAX_FILES_SCANNED:
                    return found
    return found


def _latest_copies(paths: list[Path]) -> list[Path]:
    """Several saved versions of one transcript ("... [15ccd936] (2).txt"): keep only the newest."""
    newest: dict[str, Path] = {}
    rest = []
    for path in paths:
        match = SESSION_ID.search(path.name) if path.suffix.lower() == ".txt" else None
        if not match:
            rest.append(path)
            continue
        key = f"{path.parent}|{match.group(1)}|{'asystent' in path.name.casefold()}"
        if key not in newest or path.stat().st_mtime > newest[key].stat().st_mtime:
            newest[key] = path
    return rest + list(newest.values())


def _ordered(paths: list[Path]) -> list[Path]:
    return sorted(_latest_copies(paths), key=lambda p: (_category(p), -p.stat().st_mtime))


def check_folder(value: str, label: str) -> str:
    clean = (value or "").strip().strip('"')
    if clean and not Path(clean).is_dir():
        raise MaterialsError(f"{label} nie istnieje: {clean}")
    return clean


def signature(subject_dir: str, focus_dir: str) -> tuple:
    """Cheap fingerprint of the folders; materials are re-read only when a file changes."""
    items = []
    for folder in (focus_dir, subject_dir):
        if folder and Path(folder).is_dir():
            for path in _scan(Path(folder)):
                try:
                    stat = path.stat()
                except OSError:
                    continue
                items.append((str(path), stat.st_mtime_ns, stat.st_size))
    return (subject_dir, focus_dir, tuple(sorted(items)))


def load_materials(subject_dir: str, focus_dir: str = "") -> dict:
    """Files of the current class come first and in full; the rest of the subject fills the remaining budget."""
    subject = Path(subject_dir) if subject_dir else None
    focus = Path(focus_dir) if focus_dir else None
    if focus and subject and focus.resolve() == subject.resolve():
        focus = None
    groups = []
    if focus and focus.is_dir():
        groups.append(("focus", focus, _ordered(_scan(focus))))
    if subject and subject.is_dir():
        groups.append(("subject", subject, _ordered(_scan(subject, focus.resolve() if focus else None))))
    files, skipped, parts, total = [], [], [], 0
    for group, root, paths in groups:
        for path in paths:
            relative = path.relative_to(root).as_posix()
            label = f"{root.name}/{relative}"
            try:
                text = read_document(path)
            except zipfile.BadZipFile:
                skipped.append({"path": label, "reason": "plik zaszyfrowany albo uszkodzony"})
                continue
            except (OSError, KeyError, ValueError) as exc:
                skipped.append({"path": label, "reason": type(exc).__name__})
                continue
            if not text.strip():
                continue
            truncated = len(text) > MAX_FILE_CHARS
            text = text[:MAX_FILE_CHARS]
            if total + len(text) > MAX_TOTAL_CHARS:
                skipped.append({"path": label, "reason": "przekroczony limit materiałów"})
                continue
            total += len(text)
            files.append({"path": label, "group": group, "chars": len(text), "truncated": truncated})
            parts.append(f'<file path="{html.escape(label)}" group="{group}">\n{text}\n</file>')
    return {"text": "\n\n".join(parts), "files": files, "skipped": skipped, "chars": total,
            "subject_dir": subject_dir or "", "focus_dir": focus_dir or ""}


def summary(materials: dict) -> dict:
    return {k: materials[k] for k in ("files", "skipped", "chars", "subject_dir", "focus_dir")} | {
        "approx_tokens": round(materials["chars"] / 3.2)}
