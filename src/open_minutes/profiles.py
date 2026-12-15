"""Named profiles: per-team data kept apart from the tool's code.

A profile is a folder holding everything specific to one team or meeting series::

    <profiles-dir>/<name>/
        context.md        terminology notes, cast, background
        glossary.json     wrong -> right terminology rules (or glossary.yaml)
        template.md       minutes template (optional; a built-in default is used otherwise)
        speakers/         voice reference clips, one file per person, named after them
        meetings/<stem>/  transcripts, speaker maps, repair logs and minutes per recording
        .cache/<stem>/    staged audio parts, cached API responses and voice-id clips

Profiles live outside the repository by default so recordings, names and terminology are
never committed by accident.
"""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from open_minutes.errors import OpenMinutesError

PROFILES_ENV = "OPEN_MINUTES_PROFILES_DIR"
DEFAULT_HOME = Path("~/.open-minutes/profiles")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

STARTER_CONTEXT = """# Context for this profile

Background the minutes writer should know. Everything here is passed to the model.

## Background

- What this team or meeting series is about.

## Cast

| Name | Role | Notes |
|------|------|-------|
|      |      |       |

## Terminology

- **Term** - meaning.
"""

STARTER_GLOSSARY = """{
  "$comment": "Terms the transcription model gets wrong. 'wrong' may be a string or a list. Matching is case-insensitive and whole-word unless case_sensitive / whole_word say otherwise.",
  "rules": [
    { "wrong": ["example misheard term"], "right": "Example Term" }
  ]
}
"""


def read_resource(name: str) -> str:
    return resources.files("open_minutes.resources").joinpath(name).read_text(encoding="utf-8")


def default_template() -> str:
    return read_resource("default_template.md")


def validate_name(name: str) -> str:
    if not _NAME.match(name):
        raise OpenMinutesError(
            f"Invalid profile name '{name}'. Use letters, digits, '.', '_' or '-' (max 64 chars)."
        )
    return name


def resolve_profiles_dir(explicit: Path | str | None = None, cwd: Path | None = None) -> Path:
    """Where profiles live: flag, then env var, then a local ``profiles/``, then home."""
    if explicit:
        return Path(explicit).expanduser().resolve()
    env = os.environ.get(PROFILES_ENV)
    if env:
        return Path(env).expanduser().resolve()
    local = (cwd or Path.cwd()) / "profiles"
    if local.is_dir():
        return local.resolve()
    return DEFAULT_HOME.expanduser()


@dataclass(frozen=True)
class Profile:
    name: str
    root: Path

    @property
    def context_path(self) -> Path:
        return self.root / "context.md"

    @property
    def glossary_path(self) -> Path | None:
        for name in ("glossary.json", "glossary.yaml", "glossary.yml"):
            candidate = self.root / name
            if candidate.exists():
                return candidate
        return None

    @property
    def template_path(self) -> Path:
        return self.root / "template.md"

    @property
    def speakers_dir(self) -> Path:
        return self.root / "speakers"

    @property
    def meetings_dir(self) -> Path:
        return self.root / "meetings"

    @property
    def cache_dir(self) -> Path:
        return self.root / ".cache"

    @property
    def inbox_state_path(self) -> Path:
        return self.root / "inbox-state.json"

    def context(self) -> str:
        return self.context_path.read_text(encoding="utf-8") if self.context_path.exists() else ""

    def template(self) -> str:
        if self.template_path.exists():
            return self.template_path.read_text(encoding="utf-8")
        return default_template()

    def meeting_dir(self, stem: str) -> Path:
        return self.meetings_dir / stem

    def meetings(self) -> list[str]:
        if not self.meetings_dir.is_dir():
            return []
        return sorted(p.name for p in self.meetings_dir.iterdir() if (p / "meeting.json").exists())


def load_profile(name: str, profiles_dir: Path | str | None = None) -> Profile:
    root = resolve_profiles_dir(profiles_dir) / validate_name(name)
    if not root.is_dir():
        raise OpenMinutesError(
            f"Profile '{name}' not found in {root.parent}. Create it with: open-minutes profile init {name}"
        )
    return Profile(name=name, root=root)


def list_profiles(profiles_dir: Path | str | None = None) -> list[str]:
    base = resolve_profiles_dir(profiles_dir)
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir() if p.is_dir() and _NAME.match(p.name))


def init_profile(
    name: str,
    profiles_dir: Path | str | None = None,
    copy_from: Path | None = None,
) -> Profile:
    """Create a profile skeleton, or copy an existing profile folder (e.g. examples/demo)."""
    root = resolve_profiles_dir(profiles_dir) / validate_name(name)
    if root.exists() and any(root.iterdir()):
        raise OpenMinutesError(f"Profile '{name}' already exists at {root}")
    root.mkdir(parents=True, exist_ok=True)
    if copy_from is not None:
        for item in ("context.md", "glossary.json", "glossary.yaml", "glossary.yml", "template.md"):
            if (copy_from / item).exists():
                shutil.copy2(copy_from / item, root / item)
        if (copy_from / "speakers").is_dir():
            shutil.copytree(copy_from / "speakers", root / "speakers", dirs_exist_ok=True)
    else:
        (root / "context.md").write_text(STARTER_CONTEXT, encoding="utf-8")
        (root / "glossary.json").write_text(STARTER_GLOSSARY, encoding="utf-8")
    (root / "speakers").mkdir(exist_ok=True)
    (root / "meetings").mkdir(exist_ok=True)
    return Profile(name=name, root=root)
