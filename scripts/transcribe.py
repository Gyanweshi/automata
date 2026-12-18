#!/usr/bin/env python3
"""Transcribe the speech in a video or audio file on this machine, word by word (faster-whisper, Whisper medium).

Nothing leaves the machine: the model runs on the CPU and only the model files are downloaded, once.
    python scripts/transcribe.py models install         # once per machine (about 1.5 GB)
    python scripts/transcribe.py FILE [FILE ...]        # -> FILE.words.json and FILE.srt beside each file
    python scripts/transcribe.py FILE --language hi     # set the language (default: detect it)
    python scripts/transcribe.py FILE --out DIR         # write the outputs into DIR
    python scripts/transcribe.py FILE --no-hinglish     # leave out the Hinglish example sentence
The result is a machine transcript: check names, numbers and every line you quote by listening first.
Guides: skills/agency-research/SKILL.md (Research beyond scraping), skills/agency-video-editing/SKILL.md

Why medium (tested 16 Dec on a 63 s Hinglish ad, CPU): it kept the Hindi line as spoken ("sab kismat ka khel
hai") and misheard one word. large-v3-turbo turned that line into English and made up text after the end;
small misheard two words. Lines in silence or music are the known Whisper fault, so the transcription skips
long silences, does not carry earlier text forward, and drops segments past the end or too short to be speech.

Why the Hinglish example sentence (tested 16 Dec on a 54 s reel that opens in Hindi): without it, Whisper
detected Hindi and wrote every line in Devanagari, English words garbled; with --language en it translated
the Hindi line into English. Given a short Hinglish example first, it wrote the Hindi as spoken in Latin letters
and left the English alone; the English-first ad and silence came out the same as before. If Devanagari still
appears, the tool says so: try --language en, then listen.
The example goes in as hotwords, which faster-whisper adds to every 30 s piece. As initial_prompt it reached
only the first piece (the earlier text is dropped after each piece here): a 36 s ad turned to Devanagari at 23 s.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess  # nosec B404 - ffmpeg only, argument lists
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_RATE = 16_000
MIN_SEGMENT_SECONDS = 0.15  # shorter than any spoken word: a stray "Thank you." at the very end is this
NOTE = "Machine transcript (Whisper medium, run locally). Check names, numbers and quoted lines by listening."
# Shown to Whisper before each 30 s piece so Hindi comes out in Latin letters as spoken, not in Devanagari and not
# translated. No topic words: a prompt about one subject pulls every transcript towards that subject's words.
# The wording is fragile: two longer sentences brought the Devanagari back on the Hindi-first reel, so change it
# only after running both test reels, and keep the Devanagari warning below.
HINGLISH_PROMPT = "Haan toh doston. Aaj hum ye try kar rahe hain. It is really good. Chalo shuru karte hain."
DEVANAGARI = re.compile(r"[ऀ-ॿ]")

MODEL = {
    "name": "faster-whisper-medium",
    "repo": "Systran/faster-whisper-medium",
    "revision": "08e178d48790749d25932bbc082711ddcfdfbc4f",
    "license": "MIT",
    "files": {
        "config.json": "3622a2ddc41ec0e0fd4e68c13c6830f03b90c38d89aaad184de02c8c642cf807",
        "model.bin": "9b45e1009dcc4ab601eff815b61d80e60ce3fd8c74c1a14f4a282258286b51ae",
        "tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
        "vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
    },
}


# ------------------------------------------------------------------ model files

def model_dir() -> Path:
    """~/.cache/automata/transcribe/<model>; AUTOMATA_MODEL_DIR replaces ~/.cache/automata."""
    root = Path(os.environ["AUTOMATA_MODEL_DIR"]) if os.environ.get("AUTOMATA_MODEL_DIR") else \
        Path.home() / ".cache" / "automata"
    return root / "transcribe" / MODEL["name"]


def file_url(name: str) -> str:
    return f"https://huggingface.co/{MODEL['repo']}/resolve/{MODEL['revision']}/{name}"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def missing_files(quick: bool = False) -> list[str]:
    """Model files that are absent, or (unless quick) whose checksum does not match the pin."""
    d = model_dir()
    return [name for name, digest in MODEL["files"].items()
            if not (d / name).is_file() or (not quick and sha256(d / name) != digest)]


def cmd_models(args) -> int:
    d = model_dir()
    if args.action == "install":
        d.mkdir(parents=True, exist_ok=True)
        for name, digest in MODEL["files"].items():
            target = d / name
            if target.is_file() and sha256(target) == digest:
                print(f"ok      {name}")
                continue
            print(f"fetch   {file_url(name)}")
            part = target.with_name(target.name + ".part")
            request = urllib.request.Request(file_url(name), headers={"User-Agent": "automata-transcribe"})
            with urllib.request.urlopen(request) as response, open(part, "wb") as out:  # nosec B310 - pinned https URL
                shutil.copyfileobj(response, out, 1 << 20)
            if sha256(part) != digest:
                part.unlink()
                print(f"FAILED  {name}: checksum mismatch", file=sys.stderr)
                return 1
            part.replace(target)
            print(f"ok      {name}")
        print(f"installed {MODEL['repo']}@{MODEL['revision'][:7]} ({MODEL['license']}) in {d}")
        return 0
    bad = missing_files(quick=args.quick)
    for name in MODEL["files"]:
        print(f"{'missing' if name in bad else 'ok':8}{name}")
    if bad:
        print("Install: python scripts/transcribe.py models install")
    return 1 if bad else 0


# ------------------------------------------------------------------ transcription

def _rerun_in_venv() -> None:
    """Started by a Python without faster-whisper (e.g. the system one): rerun under the repo venv Python."""
    venv = ROOT / ".venv"
    venv_python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if os.environ.get("TRANSCRIBE_IN_VENV") or not venv_python.is_file() or Path(sys.prefix).resolve() == venv.resolve():
        raise SystemExit("transcribe needs faster-whisper and numpy: run it with the repo venv Python "
                         "(.venv/Scripts/python.exe on Windows, .venv/bin/python elsewhere) after `uv sync`")
    env = dict(os.environ, TRANSCRIBE_IN_VENV="1")
    raise SystemExit(subprocess.call([str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]], env=env))  # nosec B603


def ffmpeg_exe() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg  # in the repo venv; ships an ffmpeg for every OS
    return imageio_ffmpeg.get_ffmpeg_exe()


def decode(path: Path):
    """16 kHz mono samples for Whisper. ffmpeg, not PyAV: faster-whisper 1.2.1's PyAV call fails on PyAV 19."""
    import numpy as np
    pcm = subprocess.run([ffmpeg_exe(), "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1",  # nosec B603
                          "-ar", str(SAMPLE_RATE), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0


def load_model():
    from faster_whisper import WhisperModel
    return WhisperModel(str(model_dir()), device="cpu", compute_type="int8")


def keep_segments(segments, duration: float) -> list[dict]:
    """Timed segments as plain data, without the ones Whisper made up: past the end, too short, or empty."""
    kept = []
    for s in segments:
        text = (s.text or "").strip()
        if not text or s.start >= duration or s.end - s.start < MIN_SEGMENT_SECONDS:
            continue
        kept.append({
            "start": round(s.start, 2), "end": round(min(s.end, duration), 2), "text": text,
            "words": [{"start": round(w.start, 2), "end": round(w.end, 2), "word": w.word.strip(),
                       "probability": round(w.probability, 2)} for w in (s.words or [])],
        })
    return kept


def transcribe(model, audio, language: str | None, prompt: str | None = HINGLISH_PROMPT) -> tuple[list[dict], object]:
    duration = len(audio) / SAMPLE_RATE
    segments, info = model.transcribe(
        audio, language=language, beam_size=5, vad_filter=True, condition_on_previous_text=False,
        word_timestamps=True, hallucination_silence_threshold=2.0, hotwords=prompt)  # every piece, not only the first
    return keep_segments(segments, duration), info


def _clock(seconds: float, sep: str = ",") -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def to_srt(segments: list[dict]) -> str:
    blocks = [f"{i}\n{_clock(s['start'])} --> {_clock(s['end'])}\n{s['text']}\n" for i, s in enumerate(segments, 1)]
    return "\n".join(blocks)


def write_outputs(media: Path, out_dir: Path, segments: list[dict], info, duration: float,
                  prompt: str | None = None) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    words_json = out_dir / f"{media.stem}.words.json"
    srt = out_dir / f"{media.stem}.srt"
    words_json.write_text(json.dumps({
        "file": media.name,
        "model": f"{MODEL['repo']}@{MODEL['revision'][:7]}",
        "language": info.language,
        "language_probability": round(info.language_probability, 2),
        "prompt": prompt,
        "duration": round(duration, 2),
        "transcribed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": NOTE,
        "segments": segments,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    srt.write_text(to_srt(segments), encoding="utf-8")
    return words_json, srt


def cmd_transcribe(args) -> int:
    try:
        import faster_whisper  # noqa: F401
        import numpy  # noqa: F401
    except ImportError:
        _rerun_in_venv()
    absent = [str(f) for f in args.files if not f.is_file()]
    if absent:
        print(f"not found: {', '.join(absent)}", file=sys.stderr)
        return 2
    targets = [((args.out or f.parent).resolve() / f.stem) for f in args.files]
    clashes = sorted({str(t) for t in targets if targets.count(t) > 1})
    if clashes:
        print(f"two files would write the same transcript ({', '.join(clashes)}.words.json): "
              "rename one or transcribe them into different --out folders", file=sys.stderr)
        return 2
    if missing_files(quick=True):
        print("The model is not installed: python scripts/transcribe.py models install", file=sys.stderr)
        return 1
    prompt = None if args.no_hinglish else HINGLISH_PROMPT
    model = load_model()
    for media in args.files:
        audio = decode(media)
        segments, info = transcribe(model, audio, args.language, prompt)
        duration = len(audio) / SAMPLE_RATE
        words_json, srt = write_outputs(media, args.out or media.parent, segments, info, duration, prompt)
        print(f"== {media.name}: {info.language} ({info.language_probability:.2f}), {duration:.0f} s, "
              f"{len(segments)} segments -> {words_json.name}, {srt.name}")
        for s in segments:
            print(f"  [{_clock(s['start'], '.')[3:8]}] {s['text']}")
        if any(DEVANAGARI.search(s["text"]) for s in segments):
            print(f"WARNING {media.name}: lines came out in Devanagari script, likely garbled. Try --language en "
                  "and check that Hindi lines were not translated into English.", file=sys.stderr)
    print(NOTE)
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["models"]:
        p = argparse.ArgumentParser(prog="transcribe.py models", description="install or check the Whisper model")
        p.add_argument("action", choices=["install", "check"])
        p.add_argument("--quick", action="store_true", help="check: files present, skip the checksums")
        return cmd_models(p.parse_args(argv[1:]))
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+", type=Path, help="video or audio files")
    p.add_argument("--language", default=None, help="language code such as hi or en (default: detect)")
    p.add_argument("--out", type=Path, default=None, help="folder for the outputs (default: beside each file)")
    p.add_argument("--no-hinglish", action="store_true",
                   help="leave out the Hinglish example sentence (default: Hindi in Latin letters, as spoken)")
    return cmd_transcribe(p.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
