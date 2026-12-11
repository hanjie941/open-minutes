"""Optional local speaker-embedding suggestions (``pip install "open-minutes[embeddings]"``).

The diarize API takes at most four voice references, and anonymous labels drift between
parts ("A (part 1)" may be "C (part 2)"). Comparing each unnamed clip against every clip in
the profile's ``speakers/`` library on the local CPU fills in a *suggested* speaker map that
a person then confirms. Nothing is sent anywhere, and nothing is applied without review.
"""

from __future__ import annotations

import math
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from open_minutes.references import library_clips

INSTALL_HINT = 'Speaker suggestions need the optional extra: pip install "open-minutes[embeddings]"'

# SpeechBrain's ECAPA-TDNN speaker model (VoxCeleb), about 80 MB, downloaded from Hugging
# Face on first use and cached; inference runs locally on CPU.
MODEL_SOURCE = "speechbrain/spkrec-ecapa-voxceleb"
MODEL_DIR = Path("~/.open-minutes/models/spkrec-ecapa-voxceleb")

# Cosine similarity of ECAPA embeddings: same-speaker clips of a few seconds typically
# score 0.6-0.85, different speakers below 0.4. Anything under the threshold is shown as a
# low-confidence hint and never pre-filled.
DEFAULT_THRESHOLD = 0.55
HINT_FLOOR = 0.35

Embedder = Callable[[Path], Sequence[float]]


@dataclass(frozen=True)
class Suggestion:
    name: str
    score: float
    confident: bool


def embeddings_available() -> bool:
    import importlib.util

    return all(importlib.util.find_spec(name) is not None for name in ("speechbrain", "torch"))


def _load_mono_16k(path: Path):  # type: ignore[no-untyped-def]
    """Decode any audio file to a float tensor via ffmpeg (avoids torchaudio I/O backends)."""
    import numpy as np
    import torch

    from open_minutes.audio import TARGET_SAMPLE_RATE, require_executable

    result = subprocess.run(
        [require_executable("ffmpeg"), "-v", "error", "-i", str(path), "-ac", "1",
         "-ar", str(TARGET_SAMPLE_RATE), "-f", "s16le", "-"],
        capture_output=True,
        check=True,
    )
    samples = np.frombuffer(result.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    return torch.from_numpy(samples)


def default_embedder() -> Embedder:
    """The ECAPA speaker encoder pinned to CPU, loaded once."""
    import torch
    from speechbrain.inference.speaker import EncoderClassifier

    options: dict[str, object] = {}
    try:
        from speechbrain.utils.fetching import LocalStrategy

        # Symlinks need admin rights or developer mode on Windows.
        options["local_strategy"] = LocalStrategy.COPY
    except ImportError:
        pass
    encoder = EncoderClassifier.from_hparams(
        source=MODEL_SOURCE,
        savedir=str(MODEL_DIR.expanduser()),
        run_opts={"device": "cpu"},
        **options,
    )

    def embed(path: Path) -> Sequence[float]:
        with torch.no_grad():
            vector = encoder.encode_batch(_load_mono_16k(path).unsqueeze(0))
        return vector.squeeze().tolist()

    return embed


def library_people(speakers_dir: Path) -> dict[str, list[Path]]:
    """Group a speaker library by person.

    ``speakers/Name.wav`` is the reference clip sent to the API; extra clips promoted for
    the same person live in ``speakers/Name/*.wav`` and only feed local matching.
    """
    people: dict[str, list[Path]] = {}
    for clip in library_clips(speakers_dir):
        people.setdefault(clip.stem, []).append(clip)
    if speakers_dir.is_dir():
        for folder in sorted(p for p in speakers_dir.iterdir() if p.is_dir() and not p.name.startswith(".")):
            extra = library_clips(folder)
            if extra:
                people.setdefault(folder.name, []).extend(extra)
    return people


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def _centroid(vectors: Sequence[Sequence[float]]) -> list[float]:
    return [sum(values) / len(vectors) for values in zip(*vectors, strict=True)]


def suggest_speakers(
    clips: Mapping[str, Path],
    speakers_dir: Path,
    embed: Embedder | None = None,
    threshold: float = DEFAULT_THRESHOLD,
) -> dict[str, Suggestion]:
    """Best library match for each unnamed clip, keyed by transcript label.

    Each person is represented by the centroid of all their library clips, which is more
    robust than any single clip.
    """
    people = library_people(speakers_dir)
    if not clips or not people:
        return {}
    embed = embed or default_embedder()
    centroids = {name: _centroid([embed(path) for path in paths]) for name, paths in people.items()}
    suggestions: dict[str, Suggestion] = {}
    for label, clip in clips.items():
        vector = embed(clip)
        name, score = max(((n, cosine(vector, c)) for n, c in centroids.items()), key=lambda item: item[1])
        if score < HINT_FLOOR:
            continue
        suggestions[label] = Suggestion(name=name, score=round(score, 3), confident=score >= threshold)
    return suggestions
