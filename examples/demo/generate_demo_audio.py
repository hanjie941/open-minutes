"""Rebuild the synthetic demo meeting from ``script.json``.

The demo recording is synthesised rather than recorded so it carries no real voices and
can be regenerated bit-for-bit by anyone. It uses Piper TTS with the multi-speaker
``en_US-libritts_r-medium`` voice (trained on LibriTTS-R, CC BY 4.0).

Usage (needs ``pip install piper-tts`` and ffmpeg on PATH):

    python examples/demo/generate_demo_audio.py --model path/to/en_US-libritts_r-medium.onnx

Writes ``demo-meeting.m4a``, ``speakers/<Name>.wav`` and ``timeline.json`` (the true
start/end of every line, used to build the pre-baked demo transcript).
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent


def synthesise(model: Path, speaker_id: int, text: str, output: Path) -> None:
    piper = shutil.which("piper")
    if piper is None:
        raise SystemExit("piper was not found on PATH. Install it with: pip install piper-tts")
    subprocess.run(
        [piper, "-m", str(model), "-s", str(speaker_id), "-f", str(output)],
        input=text.encode("utf-8"),
        check=True,
        capture_output=True,
    )


def wav_frames(path: Path) -> tuple[bytes, int, int, int]:
    with wave.open(str(path), "rb") as handle:
        return (
            handle.readframes(handle.getnframes()),
            handle.getframerate(),
            handle.getsampwidth(),
            handle.getnchannels(),
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", type=Path, required=True, help="Piper .onnx voice model.")
    args = parser.parse_args()

    script = json.loads((HERE / "script.json").read_text(encoding="utf-8"))
    voices: dict[str, int] = script["voices"]
    gap = float(script["gap_seconds"])

    timeline = []
    pcm = bytearray()
    rate = width = channels = 0
    with tempfile.TemporaryDirectory() as tmp:
        for index, (name, text) in enumerate(script["lines"]):
            clip = Path(tmp) / f"{index:03d}.wav"
            synthesise(args.model, voices[name], text, clip)
            frames, rate, width, channels = wav_frames(clip)
            start = len(pcm) / (rate * width * channels)
            pcm.extend(frames)
            end = len(pcm) / (rate * width * channels)
            timeline.append({"speaker": name, "start": round(start, 2), "end": round(end, 2), "text": text})
            pcm.extend(b"\x00" * int(gap * rate) * width * channels)

        joined = Path(tmp) / "meeting.wav"
        with wave.open(str(joined), "wb") as handle:
            handle.setnchannels(channels)
            handle.setsampwidth(width)
            handle.setframerate(rate)
            handle.writeframes(bytes(pcm))

        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(joined),
             "-ac", "1", "-c:a", "aac", "-b:a", "64k", str(HERE / "demo-meeting.m4a")],
            check=True,
        )

    speakers_dir = HERE / "speakers"
    speakers_dir.mkdir(exist_ok=True)
    for name, text in script.get("references", {}).items():
        synthesise(args.model, voices[name], text, speakers_dir / f"{name}.wav")

    (HERE / "timeline.json").write_text(json.dumps(timeline, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote demo-meeting.m4a ({len(timeline)} lines), timeline.json and speakers/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
