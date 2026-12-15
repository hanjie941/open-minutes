"""Structured terminology repair with a readable diff log.

``gpt-4o-transcribe-diarize`` takes no prompt or vocabulary hints, so product names, acronyms
and people's names come back spelled however they sounded. Rather than asking the minutes
model to guess, a profile's glossary lists the known mistakes and every replacement is
logged so a human can audit exactly what was changed and where.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from open_minutes.errors import OpenMinutesError
from open_minutes.segments import Segment, format_timestamp

CONTEXT_CHARS = 32


@dataclass(frozen=True)
class GlossaryRule:
    wrong: str
    right: str
    case_sensitive: bool = False
    whole_word: bool = True

    def pattern(self) -> re.Pattern[str]:
        body = r"\s+".join(re.escape(piece) for piece in self.wrong.split())
        if self.whole_word:
            body = rf"(?<!\w){body}(?!\w)"
        return re.compile(body, 0 if self.case_sensitive else re.IGNORECASE)


@dataclass(frozen=True)
class RepairEntry:
    """One replacement: what was found, what replaced it, and where."""

    segment_index: int
    timestamp: float
    speaker: str
    found: str
    replacement: str
    before: str
    after: str


def parse_glossary(data: Any) -> list[GlossaryRule]:
    """Accept ``{"rules": [...]}`` or a flat ``{"wrong": "right"}`` mapping.

    Rules are returned longest ``wrong`` first, so a phrase such as "post gress sql" is
    repaired before a shorter rule could split it.
    """
    rules: list[GlossaryRule] = []
    if isinstance(data, dict) and "rules" in data:
        items = data["rules"]
        if not isinstance(items, list):
            raise OpenMinutesError("Glossary 'rules' must be a list")
        for item in items:
            if not isinstance(item, dict) or "wrong" not in item or "right" not in item:
                raise OpenMinutesError(f"Glossary rule needs 'wrong' and 'right': {item!r}")
            wrongs = item["wrong"] if isinstance(item["wrong"], list) else [item["wrong"]]
            for wrong in wrongs:
                if str(wrong).strip():
                    rules.append(
                        GlossaryRule(
                            wrong=str(wrong).strip(),
                            right=str(item["right"]),
                            case_sensitive=bool(item.get("case_sensitive", False)),
                            whole_word=bool(item.get("whole_word", True)),
                        )
                    )
    elif isinstance(data, dict):
        for wrong, right in data.items():
            if str(wrong).startswith("$") or not str(wrong).strip():
                continue
            rules.append(GlossaryRule(wrong=str(wrong).strip(), right=str(right)))
    elif data is None:
        return []
    else:
        raise OpenMinutesError("Glossary must be an object")
    return sorted(rules, key=lambda rule: len(rule.wrong), reverse=True)


def load_glossary(path: Path | None) -> list[GlossaryRule]:
    """Read a ``.json`` or ``.yaml`` glossary; a missing path means no rules."""
    if path is None or not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    try:
        if path.suffix.lower() in (".yaml", ".yml"):
            import yaml

            data = yaml.safe_load(text)
        else:
            data = json.loads(text)
    except Exception as exc:
        raise OpenMinutesError(f"Could not read glossary {path}: {exc}") from exc
    return parse_glossary(data)


def authoritative_terms(rules: Iterable[GlossaryRule]) -> list[str]:
    """The distinct correct spellings, for telling the minutes model how to spell things."""
    seen: list[str] = []
    for rule in rules:
        if rule.right not in seen:
            seen.append(rule.right)
    return seen


def _repair_text(
    text: str,
    rules: Sequence[GlossaryRule],
    on_change: Any,
) -> str:
    for rule in rules:
        pattern = rule.pattern()

        def substitute(match: re.Match[str], rule: GlossaryRule = rule) -> str:
            found = match.group(0)
            if found == rule.right:
                return found
            source = match.string
            before = source[max(0, match.start() - CONTEXT_CHARS) : match.start()]
            after = source[match.end() : match.end() + CONTEXT_CHARS]
            on_change(found, rule.right, before, after)
            return rule.right

        text = pattern.sub(substitute, text)
    return text


def repair_segments(
    segments: Sequence[Segment], rules: Sequence[GlossaryRule]
) -> tuple[list[Segment], list[RepairEntry]]:
    """Apply every rule to every segment, returning the repaired segments and the log."""
    if not rules:
        return list(segments), []
    entries: list[RepairEntry] = []
    repaired: list[Segment] = []
    for index, segment in enumerate(segments):

        def record(found: str, right: str, before: str, after: str, index: int = index, segment: Segment = segment) -> None:
            entries.append(RepairEntry(index, segment.start, segment.speaker, found, right, before, after))

        text = _repair_text(segment.text, rules, record)
        repaired.append(Segment(segment.speaker, segment.start, segment.end, text))
    return repaired, entries


def repair_lines(text: str, rules: Sequence[GlossaryRule]) -> tuple[str, list[RepairEntry]]:
    """Repair free text line by line; entries carry the 1-based line number as their index."""
    entries: list[RepairEntry] = []
    out: list[str] = []
    for number, line in enumerate(text.splitlines(keepends=True), start=1):

        def record(found: str, right: str, before: str, after: str, number: int = number) -> None:
            entries.append(RepairEntry(number, -1.0, "", found, right, before, after))

        out.append(_repair_text(line, rules, record))
    return "".join(out), entries


def render_repair_log(entries: Sequence[RepairEntry], source_name: str = "") -> str:
    """A human-readable log: per-rule totals, then every replacement in context."""
    header = f"Glossary repairs{f' for {source_name}' if source_name else ''}: "
    if not entries:
        return header + "no replacements.\n"
    totals = Counter((entry.found, entry.replacement) for entry in entries)
    lines = [
        header + f"{len(entries)} replacement(s) across {len({e.replacement for e in entries})} term(s)",
        "",
        "Summary:",
    ]
    for (found, right), count in sorted(totals.items(), key=lambda item: (-item[1], item[0])):
        lines.append(f'  - "{found}" -> "{right}" x{count}')
    lines.extend(["", "Changes:"])
    for entry in entries:
        where = (
            f"[{format_timestamp(entry.timestamp)}] Speaker {entry.speaker}"
            if entry.timestamp >= 0
            else f"line {entry.segment_index}"
        )
        before = entry.before.replace("\n", " ")
        after = entry.after.replace("\n", " ").rstrip()
        lines.append(f'  {where}: "{entry.found}" -> "{entry.replacement}"')
        lines.append(f"      ...{before}[-{entry.found}-]{{+{entry.replacement}+}}{after}...")
    return "\n".join(lines) + "\n"
