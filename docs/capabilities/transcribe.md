---
id: transcribe
name: transcribe (local speech to text, Whisper medium)
kind: script
cost: free
covers: ["script:scripts/transcribe.py", "dep:transcribe-models"]
deps: ["transcribe-models"]
audited: 2026-12-16
sources_read: ["scripts/transcribe.py docstring and options", "test on a 63 s Hinglish ad (House of Malhotra, 16 Dec)"]
inventory: python:scripts/transcribe.py
entry: python scripts/transcribe.py
guide: skills/agency-research/SKILL.md
summary: Free local speech to text - transcribe a video or audio file word by word on the CPU with Whisper medium (faster-whisper), into a words.json with timed segments and words and an .srt; Hindi words kept as spoken; nothing is uploaded.
---

# transcribe (local speech to text, Whisper medium)

## Parts

- `models` install or check the Whisper medium files (about 1.5 GB once; `--quick` skips checksums).
- FILE ...: transcribe each file to FILE.words.json (segments, words with times and probability, language)
  and FILE.srt beside it; `--out` DIR, `--language` hi or en (default: detect).
- Guards against made-up lines: skips long silences, does not carry earlier text forward, drops segments past
  the end of the audio or shorter than 0.15 s.
- Hinglish: a short Hinglish example sentence goes to Whisper before every 30 s piece, so Hindi comes out in
  Latin letters as spoken, not in Devanagari and not translated (`--no-hinglish` leaves it out). A warning names any file whose
  lines still come out in Devanagari.
- Refuses two input files that would write the same transcript (same name, same output folder).

## Combines with

- agency-research: voiceovers of competitor ads, after published captions (Research beyond scraping, rule 5).
- agency-video-editing: time-aligned transcript for take selection and captions.
- ffmpeg frame sheets: what is said next to what is shown.

## Proven

- 2026-12-16: 63 s Hinglish ad on the CPU in about 26 s after loading. One word misheard ("racer's" for
  razor's); the Hindi line "sab kismat ka khel hai" kept as spoken. Silence gives no lines.
- 2026-12-16: 54 s creator reel that opens in Hindi (@samael_shots). Without the Hinglish example every line
  came out in Devanagari; with `--language en` the Hindi opener was translated into English. With the example:
  "Aaj mera birthday toh chalo thode cakes khaa lete hain", English lines intact.
- 2026-12-16: 36 s Grest ad, Hinglish throughout. With the example given only before the first piece, the last
  13 s came out in Devanagari; with it before every piece, the whole ad came out in Latin letters, the spoken
  prices included. `--language en` dropped the opening 5 s.

## Cannot or untested

- A machine transcript: names, numbers and every quoted line still need a listen.
- Ads spoken mostly in Hindi are untested.
- The Hinglish example is sensitive to its wording: a two-sentence version brought the Devanagari back. Test
  both reels before changing it; the warning catches a failure.
- Brand names get misheard: "Forever Oshar" for (probably) Ferrero Rocher in the 54 s reel.
- Hindi words are spelled by ear and often wrong ("Mirko" for mujhko, "kaan se" for kahan se): read them for
  the sense and listen before quoting. Spoken prices can come out impossible ("Rs. 1,8,000").
- CPU only; no GPU route is set up.

## Log

- 2026-12-16: Card written with the script. medium chosen over small (two words misheard) and large-v3-turbo
  (turned a Hindi line into English, made up lines after the end).
- 2026-12-16: Hinglish example sentence, Devanagari warning and same-name refusal added after the second reel.
- 2026-12-16: Example moved from initial_prompt to hotwords after the Grest ad (initial_prompt reaches only the
  first 30 s).
