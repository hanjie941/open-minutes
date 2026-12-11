"""Watch a synced drop folder (OneDrive, Google Drive, Dropbox, local) for new recordings.

Phone recordings land in the folder; each new one is dry-run (duration, parts, cost) and
nothing is sent to an API until a person approves that specific recording.
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from open_minutes.audio import collect_inputs, format_size, probe_audio
from open_minutes.errors import OpenMinutesError
from open_minutes.segments import format_timestamp

# A file still being written by a sync client keeps changing size. It is only offered once
# it has been unchanged for this long.
SETTLE_SECONDS = 10.0


@dataclass(frozen=True)
class InboxItem:
    path: Path
    key: str


def item_key(path: Path) -> str:
    stat = path.stat()
    return f"{path.name}|{stat.st_size}|{int(stat.st_mtime)}"


class InboxState:
    """Remembers which recordings were already transcribed or skipped."""

    def __init__(self, path: Path):
        self.path = path
        self.data: dict[str, dict[str, str]] = {}
        if path.exists():
            try:
                self.data = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                self.data = {}

    def status(self, key: str) -> str | None:
        entry = self.data.get(key)
        return entry["status"] if entry else None

    def mark(self, key: str, status: str, note: str = "") -> None:
        self.data[key] = {"status": status, "note": note, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")


def settled(path: Path, now: float | None = None) -> bool:
    return (now or time.time()) - path.stat().st_mtime >= SETTLE_SECONDS


def pending_items(folder: Path, state: InboxState, now: float | None = None) -> list[InboxItem]:
    if not folder.is_dir():
        raise OpenMinutesError(f"Inbox folder {folder} does not exist")
    items = []
    for path in collect_inputs(folder):
        if not settled(path, now):
            continue
        key = item_key(path)
        if state.status(key) in ("done", "skipped"):
            continue
        items.append(InboxItem(path, key))
    return items


def ask(prompt: str, input_fn: Callable[[str], str] = input) -> str:
    try:
        return input_fn(prompt).strip().lower()
    except EOFError:
        return ""


def run_inbox(
    folder: Path,
    state: InboxState,
    estimate: Callable[[Path], tuple[int, float]],
    process: Callable[[Path], None],
    *,
    watch: bool = False,
    interval: float = 30.0,
    approve: Iterable[str] = (),
    interactive: bool | None = None,
    input_fn: Callable[[str], str] = input,
    log: Callable[[str], None] = print,
) -> int:
    """Scan (or keep scanning) the folder and process only approved recordings.

    ``estimate(path)`` returns ``(parts, usd)``; ``process(path)`` transcribes one recording.
    Approval comes from an interactive y/N prompt, or from ``approve`` naming files
    explicitly. Without a terminal and without ``approve``, recordings are only reported.
    """
    approved_names = set(approve)
    interactive = sys.stdin.isatty() if interactive is None else interactive
    processed = 0
    announced: set[str] = set()
    while True:
        for item in pending_items(folder, state):
            if item.key in announced and item.path.name not in approved_names:
                continue
            info = probe_audio(item.path)
            parts, usd = estimate(item.path)
            summary = (
                f"{item.path.name}: {format_timestamp(info.duration_seconds)}, {format_size(info.size_bytes)}, "
                f"{parts} part(s), estimated ${usd:.2f}"
            )
            if item.path.name in approved_names:
                answer = "y"
                log(f"[inbox] {summary} -> approved by --approve")
            elif interactive:
                answer = ask(f"[inbox] {summary}\n        Transcribe now? [y]es / [N]o / [s]kip forever: ", input_fn)
            else:
                log(f"[inbox] {summary} -> waiting for approval (re-run with --approve \"{item.path.name}\")")
                announced.add(item.key)
                continue

            if answer in ("y", "yes"):
                try:
                    process(item.path)
                    state.mark(item.key, "done")
                    processed += 1
                except OpenMinutesError as exc:
                    log(f"[inbox] FAILED {item.path.name}: {exc}")
                    state.mark(item.key, "failed", str(exc))
            elif answer in ("s", "skip"):
                state.mark(item.key, "skipped")
                log(f"[inbox] skipping {item.path.name} from now on")
            else:
                announced.add(item.key)
                log(f"[inbox] left {item.path.name} for later; nothing was spent")
        if not watch:
            return processed
        time.sleep(interval)
