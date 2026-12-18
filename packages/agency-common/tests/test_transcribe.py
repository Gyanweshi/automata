"""Local speech to text (scripts/transcribe.py): pinned model files, made-up lines dropped, words.json and .srt."""
import hashlib
import importlib.util
import io
import json
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "transcribe.py"
spec = importlib.util.spec_from_file_location("transcribe", SCRIPT)
transcribe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(transcribe)


def seg(start, end, text, words=()):
    return SimpleNamespace(start=start, end=end, text=text,
                           words=[SimpleNamespace(start=a, end=b, word=w, probability=p) for a, b, w, p in words])


@pytest.fixture
def model_root(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATA_MODEL_DIR", str(tmp_path / "models"))
    return tmp_path / "models" / "transcribe" / "faster-whisper-medium"


# ---------------------------------------------------------------------------
# Model pin
# ---------------------------------------------------------------------------

def test_the_model_is_pinned_to_one_revision_and_checksums():
    assert re.fullmatch(r"[0-9a-f]{40}", transcribe.MODEL["revision"])
    assert set(transcribe.MODEL["files"]) == {"config.json", "model.bin", "tokenizer.json", "vocabulary.txt"}
    assert all(re.fullmatch(r"[0-9a-f]{64}", d) for d in transcribe.MODEL["files"].values())
    assert transcribe.file_url("model.bin") == (
        "https://huggingface.co/Systran/faster-whisper-medium/resolve/"
        f"{transcribe.MODEL['revision']}/model.bin")


def test_model_folder_follows_the_override(model_root):
    assert transcribe.model_dir() == model_root


def _fake_model_files(monkeypatch, contents: dict[str, bytes]):
    monkeypatch.setitem(transcribe.MODEL, "files",
                        {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()})


def test_check_reports_missing_and_wrong_files(model_root, monkeypatch, capsys):
    _fake_model_files(monkeypatch, {"config.json": b"{}", "model.bin": b"weights"})
    assert transcribe.main(["models", "check"]) == 1

    model_root.mkdir(parents=True)
    (model_root / "config.json").write_bytes(b"{}")
    (model_root / "model.bin").write_bytes(b"tampered")
    assert transcribe.missing_files() == ["model.bin"]
    assert transcribe.missing_files(quick=True) == []  # quick: present is enough

    (model_root / "model.bin").write_bytes(b"weights")
    assert transcribe.main(["models", "check"]) == 0


def test_install_keeps_only_files_whose_checksum_matches(model_root, monkeypatch):
    _fake_model_files(monkeypatch, {"config.json": b"{}", "model.bin": b"weights"})
    served = {"config.json": b"{}", "model.bin": b"something else"}
    monkeypatch.setattr(transcribe.urllib.request, "urlopen",
                        lambda request: io.BytesIO(served[request.full_url.rsplit("/", 1)[1]]))

    assert transcribe.main(["models", "install"]) == 1
    assert not (model_root / "model.bin").exists() and not (model_root / "model.bin.part").exists()

    served["model.bin"] = b"weights"
    assert transcribe.main(["models", "install"]) == 0
    assert (model_root / "model.bin").read_bytes() == b"weights"


# ---------------------------------------------------------------------------
# Made-up lines are dropped
# ---------------------------------------------------------------------------

def test_segments_past_the_end_too_short_or_empty_are_dropped():
    segments = [
        seg(0.0, 5.06, " An Indian may always greet you.", [(0.0, 0.4, " An", 0.99), (0.4, 1.0, " Indian", 0.97)]),
        seg(58.3, 62.2, " House of Malhotra."),
        seg(62.8, 62.8, " Thank you."),           # zero length: seen live from large-v3-turbo
        seg(63.5, 64.4, " We network moves."),    # starts after the audio ends
        seg(10.0, 11.0, "   "),
        seg(61.0, 64.0, " we know a thing or two"),  # runs past the end: kept, end clamped
    ]
    kept = transcribe.keep_segments(segments, duration=63.16)

    assert [s["text"] for s in kept] == ["An Indian may always greet you.", "House of Malhotra.", "we know a thing or two"]
    assert kept[0]["words"][1] == {"start": 0.4, "end": 1.0, "word": "Indian", "probability": 0.97}
    assert kept[2]["end"] == 63.16


def test_whisper_runs_with_the_guards_against_made_up_lines():
    calls = {}

    class Model:
        def transcribe(self, audio, **kwargs):
            calls.update(kwargs)
            return iter([seg(0.0, 1.0, " hello")]), SimpleNamespace(language="en", language_probability=0.9)

    kept, _ = transcribe.transcribe(Model(), np.zeros(16_000 * 2, np.float32), "hi")

    assert kept[0]["text"] == "hello"
    assert calls["language"] == "hi"
    # Hindi in Latin letters, not translated, in every 30 s piece: initial_prompt reaches only the first one
    assert calls["hotwords"] == transcribe.HINGLISH_PROMPT and calls.get("initial_prompt") is None
    assert calls["vad_filter"] is True and calls["condition_on_previous_text"] is False
    assert calls["word_timestamps"] is True and calls["hallucination_silence_threshold"] == 2.0


def test_srt_times():
    srt = transcribe.to_srt([{"start": 0.0, "end": 5.06, "text": "One"}, {"start": 3725.5, "end": 3727.0, "text": "Two"}])
    assert srt == ("1\n00:00:00,000 --> 00:00:05,060\nOne\n\n"
                   "2\n01:02:05,500 --> 01:02:07,000\nTwo\n")


# ---------------------------------------------------------------------------
# End to end with a fake model
# ---------------------------------------------------------------------------

def test_transcribes_a_file_to_words_json_and_srt(tmp_path, model_root, monkeypatch, capsys):
    media = tmp_path / "ad.mp4"
    media.write_bytes(b"fake")
    monkeypatch.setattr(transcribe, "missing_files", lambda quick=False: [])
    monkeypatch.setattr(transcribe, "decode", lambda path: np.zeros(16_000 * 3, np.float32))

    class Model:
        def transcribe(self, audio, **kwargs):
            return iter([seg(0.2, 1.5, " sab kismat ka khel hai"), seg(2.9, 2.9, " Thank you.")]), \
                SimpleNamespace(language="en", language_probability=0.95)

    monkeypatch.setattr(transcribe, "load_model", lambda: Model())

    assert transcribe.main([str(media), "--out", str(tmp_path / "out")]) == 0

    data = json.loads((tmp_path / "out" / "ad.words.json").read_text(encoding="utf-8"))
    assert data["model"] == f"Systran/faster-whisper-medium@{transcribe.MODEL['revision'][:7]}"
    assert data["language"] == "en" and data["duration"] == 3.0
    assert [s["text"] for s in data["segments"]] == ["sab kismat ka khel hai"]
    assert "listening" in data["note"]
    assert (tmp_path / "out" / "ad.srt").read_text(encoding="utf-8").startswith("1\n00:00:00,200 --> 00:00:01,500\n")
    assert "sab kismat ka khel hai" in capsys.readouterr().out


def _fake_run(monkeypatch, lines, calls):
    monkeypatch.setattr(transcribe, "missing_files", lambda quick=False: [])
    monkeypatch.setattr(transcribe, "decode", lambda path: np.zeros(16_000 * 3, np.float32))

    class Model:
        def transcribe(self, audio, **kwargs):
            calls.append(kwargs)
            return iter([seg(0.2, 1.5, line) for line in lines]), SimpleNamespace(language="hi", language_probability=0.52)

    monkeypatch.setattr(transcribe, "load_model", lambda: Model())


def test_the_hinglish_example_is_used_unless_switched_off(tmp_path, monkeypatch):
    media = tmp_path / "ad.mp4"
    media.write_bytes(b"fake")
    calls = []
    _fake_run(monkeypatch, [" Aaj mera birthday hai"], calls)

    assert transcribe.main([str(media)]) == 0
    assert calls[-1]["hotwords"] == transcribe.HINGLISH_PROMPT
    data = json.loads((tmp_path / "ad.words.json").read_text(encoding="utf-8"))
    assert data["prompt"] == transcribe.HINGLISH_PROMPT

    assert transcribe.main([str(media), "--no-hinglish"]) == 0
    assert calls[-1]["hotwords"] is None
    assert json.loads((tmp_path / "ad.words.json").read_text(encoding="utf-8"))["prompt"] is None


def test_the_example_has_no_topic_words():
    assert not set(re.findall(r"[a-z]+", transcribe.HINGLISH_PROMPT.lower())) & {"cake", "phone", "food", "insurance"}


def test_devanagari_output_is_flagged(tmp_path, monkeypatch, capsys):
    media = tmp_path / "ad.mp4"
    media.write_bytes(b"fake")
    _fake_run(monkeypatch, [" आज मेरा बड़े तो चलो"], [])

    assert transcribe.main([str(media)]) == 0
    assert "Devanagari" in capsys.readouterr().err

    _fake_run(monkeypatch, [" Aaj mera birthday hai"], [])
    assert transcribe.main([str(media)]) == 0
    assert "Devanagari" not in capsys.readouterr().err


def test_two_files_with_one_name_are_refused_before_anything_is_written(tmp_path, monkeypatch, capsys):
    for folder in ("a", "b"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "reel.mp4").write_bytes(b"fake")
    calls = []
    _fake_run(monkeypatch, [" hello"], calls)
    files = [str(tmp_path / "a" / "reel.mp4"), str(tmp_path / "b" / "reel.mp4")]

    assert transcribe.main([*files, "--out", str(tmp_path / "out")]) == 2
    assert "same transcript" in capsys.readouterr().err
    assert calls == [] and not (tmp_path / "out").exists()

    assert transcribe.main(files) == 0  # beside each file: no clash
    assert (tmp_path / "a" / "reel.words.json").is_file() and (tmp_path / "b" / "reel.words.json").is_file()


def test_without_the_model_it_says_how_to_install(tmp_path, model_root, capsys):
    media = tmp_path / "ad.mp4"
    media.write_bytes(b"fake")
    assert transcribe.main([str(media)]) == 1
    assert "models install" in capsys.readouterr().err


def test_a_missing_file_is_named(tmp_path, capsys):
    assert transcribe.main([str(tmp_path / "nope.mp4")]) == 2
    assert "nope.mp4" in capsys.readouterr().err
