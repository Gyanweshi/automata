#!/usr/bin/env python3
"""Check an HTML slide deck for slide furniture and titles that only name the topic.

A slide title says the point the slide makes, in one short sentence ("Buyers trust a named adviser more than
a brand page"), not what the slide is about ("Objective", "Four tones of voice", "We reviewed three
platforms", "How we will know it is working"). Slides carry no running furniture: no label above the title,
no footer, no slide or section numbers, no logo repeated on every slide. Sources and caveats go in the
companion note (AGENTS.md, Client-Facing Deliverables).

The deck is opened in Chromium (Playwright) at the export size, and each slide is measured, so the check
sees what the reader sees, including text that scripts write.

    python scripts/check_deck.py deck.html
    python scripts/check_deck.py --selector "section" deck.html

Exit 0 when clean, 1 when it finds something, 2 when the deck could not be checked. Started with any
Python, it reruns itself under the repo venv Python. html_to_pptx.js runs it before every export.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

VENV_HINT = "run it with the repo venv Python (.venv/Scripts/python.exe on Windows, .venv/bin/python elsewhere)"

# Image labels that real-estate and ad rules require on the picture itself.
REQUIRED_LABELS = re.compile(r"(?i)\b(actual|representative|indicative) (image|photo|view)\b|artist'?s impression"
                             r"|\bfor illustration\b|\bimage for representation\b")

GENERIC_TITLES = {
    "agenda", "overview", "introduction", "intro", "summary", "executive summary", "objective", "objectives",
    "background", "context", "approach", "our approach", "methodology", "method", "key findings", "findings",
    "insights", "key insights", "the insight", "next steps", "recommendations", "recommendation", "conclusion",
    "the brief", "the problem", "the opportunity", "the solution", "strategy", "the strategy", "the idea",
    "the way forward", "way forward", "learnings", "key learnings", "takeaways", "key takeaways", "results",
    "timeline", "deliverables", "scope", "budget", "team", "about us", "competition", "competitor analysis",
    "the competitors", "audience", "target audience", "tone of voice", "platforms", "content pillars",
}
NUMBER_WORDS = r"(?:two|three|four|five|six|seven|eight|nine|ten|\d+)"
LIST_NOUNS = (r"(?:ways|things|tones|types|kinds|steps|pillars|reasons|themes|formats|lessons|principles|areas"
              r"|buckets|routes|ideas|questions|priorities|audiences|buyers|personas|series|moves|levers|platforms"
              r"|pillars|rules|tips|truths|takeaways|insights|findings|patterns|roles|groups|segments|stages)")
TITLE_RULES: list[tuple[str, re.Pattern, str]] = [
    ("topic phrase", re.compile(r"(?i)^(how|what|why|who)\b(?!.*\?\s*$)"),
     "a 'How/What/Why ...' title names the topic; say the answer instead"),
    ("describes the slide", re.compile(
        r"(?i)^(we (reviewed|looked at|looked|analysed|analyzed|studied|read|scanned|checked|compared|mapped|"
        r"audited|surveyed|explored|examined)\b|this (slide|section|page|deck)\b|here (is|are)\b|"
        r"an? (overview|look|summary|snapshot|breakdown|review) (of|at)\b|introducing\b|the sample\b|"
        r"(an )?(overview|summary|breakdown|snapshot) of\b|understanding\b|exploring\b|looking at\b)"),
     "the title describes what the slide contains; say what it shows"),
    ("announces a list", re.compile(rf"(?i)^(the |our )?{NUMBER_WORDS}( \w+){{0,2}} {LIST_NOUNS}\b"),
     "'Five ways ...' announces a list; say what the list proves"),
    ("label prefix", re.compile(r"^(?:[^\s:.!?]+\s?){1,3}:\s"),
     "a 'Label: ...' title is a heading plus a caption; keep only the point"),
]


class CheckError(Exception):
    """The deck could not be checked. Never report it as clean."""


COLLECT_JS = r"""
({ index, selector }) => {
  const slides = [...document.querySelectorAll(selector)];
  slides.forEach((s, n) => s.classList.toggle("visible", n === index));
  const slide = slides[index];
  slide.scrollIntoView({ block: "start" });
  const sr = slide.getBoundingClientRect();
  const hidden = (el) => {
    for (let e = el; e && e !== slide.parentElement; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.display === "none" || cs.visibility === "hidden") return true;
    }
    return false;
  };
  const rel = (r) => ({ top: r.top - sr.top, bottom: r.bottom - sr.top, left: r.left - sr.left,
                        right: r.right - sr.left, width: r.width, height: r.height });
  const ownText = (el) => [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
  const titleEl = slide.querySelector("h1, h2");
  const taken = new Set();
  const items = [];
  for (const el of slide.querySelectorAll("*")) {
    if (["SCRIPT", "STYLE", "NOSCRIPT", "TEMPLATE"].includes(el.tagName)) continue;
    if (el.tagName === "IMG" || el.tagName === "svg") {
      const r = el.getBoundingClientRect();
      if (r.width && r.height && !hidden(el))
        items.push({ kind: "image", src: el.tagName === "IMG" ? el.currentSrc || el.src : el.outerHTML.slice(0, 400),
                     ...rel(r) });
      continue;
    }
    const bg = getComputedStyle(el).backgroundImage;
    if (bg && bg.includes("url(")) {
      const r = el.getBoundingClientRect();
      if (r.width > 40 && r.height > 40 && !hidden(el)) items.push({ kind: "image", src: bg.slice(0, 400), ...rel(r) });
    }
    if (!ownText(el)) continue;
    let anc = el.parentElement, inside = false;
    while (anc && anc !== slide) { if (taken.has(anc)) { inside = true; break; } anc = anc.parentElement; }
    if (inside) continue;
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || hidden(el)) continue;
    taken.add(el);
    const text = (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
    if (!text) continue;
    items.push({ kind: "text", text, fontSize: parseFloat(getComputedStyle(el).fontSize),
                 isTitle: titleEl === el || (titleEl && titleEl.contains(el)), ...rel(r) });
  }
  let title = null;
  if (titleEl && !hidden(titleEl)) {
    const r = titleEl.getBoundingClientRect();
    title = { text: (titleEl.innerText || titleEl.textContent).replace(/\s+/g, " ").trim(),
              fontSize: parseFloat(getComputedStyle(titleEl).fontSize), ...rel(r) };
  }
  return { width: sr.width, height: sr.height, title, items };
}
"""

CHROME_JS = r"""
(selector) => {
  const out = [];
  for (const el of document.querySelectorAll("body *")) {
    if (el.closest(selector)) continue;
    const id = (el.id || "") + " " + (typeof el.className === "string" ? el.className : "");
    if (/(^|\s)(et-|editor)/i.test(id) || el.closest("#editorToolbar")) continue;
    const cs = getComputedStyle(el);
    if (!["fixed", "sticky"].includes(cs.position) || cs.display === "none" || cs.visibility === "hidden") continue;
    const r = el.getBoundingClientRect();
    const text = (el.innerText || "").replace(/\s+/g, " ").trim();
    if (r.width && r.height && /\d/.test(text) && text.length < 40) out.push(text);
  }
  return out;
}
"""

FREEZE_CSS = """
*, *::before, *::after { scroll-behavior: auto !important; transition: none !important; animation: none !important; }
.reveal { opacity: 1 !important; transform: none !important; filter: none !important; }
"""


def measure(path: Path, selector: str | None, width: int, height: int) -> tuple[list[dict], list[str]]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise CheckError(f"Playwright is not installed here; {VENV_HINT}")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": width, "height": height})
                page.goto(path.resolve().as_uri(), wait_until="load", timeout=60000)
                page.add_style_tag(content=FREEZE_CSS)
                page.wait_for_timeout(500)
                sel = selector or (".slide" if page.locator(".slide").count() else "section")
                count = page.locator(sel).count()
                if not count:
                    raise CheckError(f"no slides matched '{sel}'; pass --selector")
                slides = [page.evaluate(COLLECT_JS, {"index": i, "selector": sel}) for i in range(count)]
                chrome = page.evaluate(CHROME_JS, sel)
                return slides, chrome
            finally:
                browser.close()
    except CheckError:
        raise
    except Exception as exc:
        first = str(exc).splitlines()[0] if str(exc) else ""
        raise CheckError(f"could not open {path} in Chromium ({exc.__class__.__name__}: {first})")


def words(text: str) -> int:
    return len(re.findall(r"[\w'’]+", text))


def title_findings(title: str) -> list[str]:
    plain = title.strip().rstrip(".!").strip()
    out = []
    if plain.lower() in GENERIC_TITLES:
        out.append("generic label: the title only names the section; say what this slide shows")
    elif words(plain) <= 4 and not re.search(r"[.!?]$", title.strip()):
        out.append("label, not a point: a title of four words or fewer with no verb names the topic; say the point")
    for _, pattern, fix in TITLE_RULES:
        if pattern.search(plain):
            out.append(fix)
    if len(re.findall(r"[.!?](?=\s+[A-Z\"“])", title)) >= 1:
        out.append("two sentences: keep one short sentence as the title and move the rest under it")
    elif words(plain) > 14:
        out.append(f"{words(plain)} words: keep the title to one short sentence (14 words at most)")
    return out


def apart(item: dict, items: list[dict], H: float) -> bool:
    """A footer stands apart from the content above it; a card's last line or an image caption does not."""
    on_picture = any(o["kind"] == "image" and o["top"] <= item["top"] and o["bottom"] >= item["bottom"] - 2
                     and o["left"] <= item["left"] + 2 and o["right"] >= item["right"] - 2 for o in items)
    above = [o["bottom"] for o in items if o is not item and o["bottom"] <= item["top"] + 2 and o["top"] < 0.86 * H]
    return not on_picture and (not above or item["top"] - max(above) >= 0.02 * H)


def analyse(slides: list[dict], chrome: list[str]) -> list[str]:
    findings = []
    small_repeats: dict[str, set[int]] = defaultdict(set)
    logo_repeats: dict[str, set[int]] = defaultdict(set)
    last = len(slides)
    for n, s in enumerate(slides, 1):
        H, W = s["height"] or 1, s["width"] or 1
        title = s["title"]
        texts = [i for i in s["items"] if i["kind"] == "text"]
        if not title and texts:
            big = max(texts, key=lambda i: i["fontSize"])
            title = {**big, "text": big["text"]}
        tf = title["fontSize"] if title else max((i["fontSize"] for i in texts), default=16)
        total_words = sum(words(i["text"]) for i in texts)
        divider = total_words <= 20 and len(texts) <= 4
        cover = n == 1
        here = []
        zero_padded = [i for i in texts if re.fullmatch(r"0\d", i["text"])]
        for i in texts:
            if i.get("isTitle") or REQUIRED_LABELS.search(i["text"]):
                continue
            small = i["fontSize"] <= 0.6 * tf
            in_top = i["bottom"] <= 0.15 * H
            in_bottom = i["top"] >= 0.86 * H
            above_title = (title is not None and i["bottom"] <= title["top"] + 4 and words(i["text"]) <= 10
                           and i["left"] < title["right"] and i["right"] > title["left"])
            short = i["text"][:70]
            if small and (in_top or in_bottom):
                small_repeats[re.sub(r"\d+", "#", i["text"].lower())].add(n)
            if (small and (in_top or in_bottom) and re.fullmatch(r"\d{1,3}\s*(/|of)\s*\d{1,3}", i["text"], re.I)) or (
                    words(i["text"]) <= 10 and re.search(r"(?i)[·|]\s*\d{1,3}\s*(of|/)\s*\d{1,3}\b|^\d{1,3}\s*(of|/)\s*\d{1,3}\s*[·|]", i["text"])):
                here.append(f"slide counter '{short}': drop it; the reader does not need to count slides")
            elif re.fullmatch(r"\d{1,3}", i["text"]) and (in_top or in_bottom) and small:
                here.append(f"slide number '{short}': drop it")
            elif len(zero_padded) == 1 and i is zero_padded[0]:
                here.append(f"section number '{short}': drop it")
            elif cover or divider or n == last:
                continue
            elif small and (above_title or in_top):
                here.append(f"label above the title '{short}': drop it; the title carries the point")
            elif small and in_bottom and apart(i, s["items"], H):
                here.append(f"footer '{short}': drop it; sources and caveats go in the companion note")
        for i in s["items"]:
            if i["kind"] == "image" and i["width"] <= 0.25 * W and (i["bottom"] <= 0.18 * H or i["top"] >= 0.82 * H):
                logo_repeats[i["src"]].add(n)
        if title and words(title["text"]) and not cover and not divider:
            for fix in title_findings(title["text"]):
                here.append(f"title '{title['text'][:90]}': {fix}")
        if divider and title and not cover and n != last and re.fullmatch(r"(?i)(part|section|chapter)?\s*\d+.*", title["text"]):
            here.append(f"numbered section title '{title['text'][:60]}': drop the number")
        findings += [f"  slide {n}: {h}" for h in dict.fromkeys(here)]

    for text, where in small_repeats.items():
        if len(where) >= 3 and len(text) > 2 and not re.fullmatch(r"[#\s/of]+", text):
            nums = sorted(where)
            findings.append(f"  slides {', '.join(map(str, nums[:8]))}{'…' if len(nums) > 8 else ''}: the same small "
                            f"text repeats on {len(nums)} slides ('{text[:60]}'): running header or footer, drop it")
    for src, where in logo_repeats.items():
        rest = sorted(where - {1, last})
        if len(rest) >= 2:
            findings.append(f"  slides {', '.join(map(str, rest[:8]))}{'…' if len(rest) > 8 else ''}: the same logo sits "
                            f"in the header or footer on {len(rest)} slides; keep it on the cover and closing slide only")
    for text in dict.fromkeys(chrome):
        findings.append(f"  on screen outside the slides: '{text}' (slide counter or progress): drop it")
    return findings


def use_repo_python() -> int | None:
    """Rerun this check under the repo venv Python when another Python started it.

    The checks need Playwright, openpyxl, python-pptx and python-docx, which only the venv has. Plain `python`
    on a machine may be a different install (and `make` is not on every Windows machine), so `python
    scripts/<check>.py` switches to the venv itself. Returns the rerun's exit code, or None to go on here.
    """
    venv = ROOT / ".venv"
    venv_python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if os.environ.get("AGENCY_CHECK_IN_VENV") or not venv_python.is_file():
        return None
    try:
        if Path(sys.prefix).resolve() == venv.resolve():
            return None
    except OSError:
        pass
    env = {**os.environ, "AGENCY_CHECK_IN_VENV": "1"}
    return subprocess.call([str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]], env=env)


def main() -> int:
    rerun = use_repo_python()
    if rerun is not None:
        return rerun
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--selector", help="CSS selector for one slide; default .slide, else section")
    ap.add_argument("--width", type=int, default=1600)
    ap.add_argument("--height", type=int, default=900)
    args = ap.parse_args()

    total, failed = 0, 0
    for path in args.files:
        if not path.is_file() or path.suffix.lower() not in {".html", ".htm"}:
            print(f"{path}: NOT CHECKED: give an HTML deck", file=sys.stderr)
            failed += 1
            continue
        try:
            findings = analyse(*measure(path, args.selector, args.width, args.height))
        except CheckError as exc:
            print(f"{path}: NOT CHECKED: {exc}", file=sys.stderr)
            failed += 1
            continue
        total += len(findings)
        print(f"{path}: {len(findings)} slide finding(s)" if findings else f"{path}: clean")
        if findings:
            print("\n".join(findings))
    if total:
        print(f"\n{total} finding(s). Each title says the slide's point in one short sentence; slides carry no "
              "labels above the title, footers, numbers or repeated logos.")
    if failed:
        print(f"\n{failed} file(s) could not be checked (see above).", file=sys.stderr)
        return 2
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
