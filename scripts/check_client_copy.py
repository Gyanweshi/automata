#!/usr/bin/env python3
"""Find internal-note wording in client-facing files before they go to the client.

A client deliverable (deck, calendar, document) is read by the client. It must not carry the team's
working notes: version trails ("v4", "new in v3"), vault or disk paths, approval status ("not approved",
"founders to confirm"), evidence caveats, the agency's own process ("handled by Verve"), or the client's
people named in the third person ("extras for Rajesh"). Those belong in the internal companion note.

What it reads:
  .html/.htm  text, alt/title/aria-label/placeholder/content attributes and data-presenter-notes (the PPTX
              speaker notes). A page with <script> is also opened in Chromium (Playwright) so text that
              scripts write is checked too; --static skips that.
  .xlsx       every cell, cell comment and sheet name (openpyxl)
  .pptx       text boxes, grouped shapes, tables and speaker notes (python-pptx)
  .docx       paragraphs, tables, headers and footers (python-docx)
  .md/.markdown/.txt/.csv  every line; Markdown frontmatter is skipped
Any other file type is refused. It never reports "clean" for something it could not read.

Client names come from `client_people` in the brand note frontmatter (brand found from a `Brands/<slug>/` or
`workspace/<slug>/` path, or --brand) plus --names.

    python scripts/check_client_copy.py deck/index.html calendar.xlsx
    python scripts/check_client_copy.py --brand rankup --names "Rajesh,Saurabh" file.html
    python scripts/check_client_copy.py --allow "Prepared by Verve" file.html

Exit 0 when clean, 1 when it finds internal wording, 2 when it could not check a file (missing library,
unsupported type, page that would not open) or on a usage error. Started with any Python, it reruns
itself under the repo venv Python, which has the libraries it needs.
html_to_pptx.js runs this automatically before every export.
"""
from __future__ import annotations

import argparse
import html
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".csv"}
VENV_HINT = "run it with the repo venv Python (.venv/Scripts/python.exe on Windows, .venv/bin/python elsewhere)"

# (category, pattern, what to do). Matched case-insensitively except the categories in CASE_SENSITIVE.
RULES: list[tuple[str, str, str]] = [
    ("version trail", r"\bv\d{1,2}\b|(?<!'s )(?<!’s )\bversion \d+\b|\bnew in v?\d|\bchanged (in|from) v?\d|\bsee v\d",
     "drop version labels; keep version history in the internal note"),
    ("file path", r"[A-Za-z]:\\|Brainiac\d?|\bVault:|\bvault\b|/Drafts/|\bworkspace/|\bscripts/|\b\w+\.(md|py|js|tsx)\b|\[\[|\bsheet,? row \d+",
     "remove paths and vault references"),
    ("approval status", r"\bnot (yet )?approved\b|\bstatus:? ?(draft|final)\b|\b(to|still to|must|needs? to) confirm\b"
     r"|\bnot confirmed\b|\bunconfirmed\b|\bpending (sign-?off|approval)\b|\bneeds? (founder |client )?sign-?off\b",
     "state it as a question or decision for the reader, or move it to the internal note"),
    ("third-person client", r"\bthe founders?\b|\bfounders? (to|have|haven't|still)\b|\bif (he|she) wants\b"
     r"|\b(he|she) (publishes|posts|wants|writes|approves|decides|prefers)\b|\b(his|her) (own|words|view|call|team)\b",
     "address the client as 'you'"),
    ("working note", r"\bevidence_readiness\b|\bprovisional\b|\bunverified\b|\bour reading\b|\buser clarification\b"
     r"|\bper the brief\b|\bcaveats?\b|\binferred\b|\bplaceholders?\b",
     "move caveats and sourcing notes to the internal note"),
    ("todo marker", r"\bTODO\b|\bTBD\b|\bFIXME\b", "finish or remove it before the client sees the file"),
    # A plain credit ("Verve Media" logo, "Prepared by Verve") is fine; the agency's own process is not.
    ("agency process", r"\bVerve(?: Media)?(?:'s|’s)\b|\b(?:handled|managed|done|run|owned|produced|edited|shot"
     r"|reviewed|approved|sourced|tracked|briefed|built|made|written|designed|checked|sent|posted|scheduled) by Verve\b"
     r"|\bVerve(?: Media)? (?:will|to|team|handles|handled|internal|side|end|does|owns|runs|checks|tracks|sends)\b",
     "the client should not read the agency's internal process; a plain name credit is fine"),
]
CASE_SENSITIVE = {"todo marker"}

HTML_ATTRS = re.compile(
    r"""\b(?:alt|title|aria-label|placeholder|content|data-presenter-notes)\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I)


class CheckError(Exception):
    """The file could not be checked. Never report such a file as clean."""


def parse_people(text: str) -> list[str]:
    m = re.search(r"^client_people:[ \t]*\[(.*?)\]", text, re.M)
    if m:
        items = m.group(1).split(",")
    else:
        m = re.search(r"^client_people:[ \t]*\r?\n((?:[ \t]*-[ \t][^\n]*\n?)+)", text, re.M)
        items = [line.strip()[1:] for line in m.group(1).splitlines()] if m else []
    return [p.strip().strip('"').strip("'") for p in items if p.strip().strip('"').strip("'")]


def read_frontmatter_people(brand: str) -> list[str]:
    vault = os.environ.get("OBSIDIAN_VAULT_PATH", "").strip()
    if not vault:
        env = ROOT / ".env"
        if env.is_file():
            for line in env.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("OBSIDIAN_VAULT_PATH="):
                    vault = line.split("=", 1)[1].strip().strip('"').strip("'")
    candidates = [Path(vault) / "Brands" / f"{brand}.md"] if vault else []
    candidates.append(ROOT / "workspace" / "vault" / "Brands" / f"{brand}.md")
    for note in candidates:
        if note.is_file():
            return parse_people(note.read_text(encoding="utf-8", errors="replace"))
    return []


def brand_from_path(path: Path) -> str | None:
    parts = path.resolve().parts
    for marker in ("Brands", "workspace"):
        for i, part in enumerate(parts[:-1]):
            if part.lower() == marker.lower() and i + 1 < len(parts) - 1 and parts[i + 1].lower() != "vault":
                return parts[i + 1].lower()
    return None


def html_text(raw: str) -> list[tuple[str, str]]:
    raw = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?is)<!--.*?-->", " ", raw)
    raw = re.sub(r"(?i)</?(sup|sub)\b[^>]*>", "", raw)  # "v<sup>4</sup>" reads as "v4"
    out = []
    for n, chunk in enumerate(re.split(r"(?i)<section\b", raw)):
        # Each tag becomes a space plus the attribute text a reader can see (alt, title, notes).
        chunk = re.sub(r"<[^>]+>", lambda m: " " + " ".join(a or b for a, b in HTML_ATTRS.findall(m.group(0))) + " ",
                       "<x" + chunk if n else chunk)
        text = re.sub(r"\s+", " ", html.unescape(chunk)).strip()
        if text:
            out.append((f"slide {n}" if n else "head", text))
    return out


def rendered_html(path: Path) -> str:
    """The page's DOM after its scripts ran, so text that scripts write gets checked."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise CheckError(f"{path} has scripts and Playwright is not installed here, so text the scripts write "
                         f"cannot be checked; {VENV_HINT}, or pass --static to check only the file's own text")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": 1600, "height": 900})
                page.goto(path.resolve().as_uri(), wait_until="load", timeout=60000)
                page.wait_for_timeout(800)
                return page.content()
            finally:
                browser.close()
    except Exception as exc:  # browser missing, page timeout
        raise CheckError(f"could not open {path} in Chromium to run its scripts ({exc.__class__.__name__}: "
                         f"{str(exc).splitlines()[0] if str(exc) else ''}); pass --static to check only the file's own text")


def xlsx_text(path: Path) -> list[tuple[str, str]]:
    try:
        import openpyxl
    except ImportError:
        raise CheckError(f"reading .xlsx needs openpyxl; {VENV_HINT}")
    wb = openpyxl.load_workbook(path, data_only=True)
    out = []
    for ws in wb.worksheets:
        out.append((f"sheet name '{ws.title}'", ws.title))
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.strip():
                    out.append((f"{ws.title}!{cell.coordinate}", cell.value))
                if cell.comment and cell.comment.text.strip():
                    out.append((f"{ws.title}!{cell.coordinate} comment", cell.comment.text))
    return out


def pptx_shape_text(shapes, where: str):
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from pptx_shape_text(shape.shapes, where)
            continue
        if shape.has_text_frame and shape.text_frame.text.strip():
            yield (where, shape.text_frame.text)
        if getattr(shape, "has_table", False) and shape.has_table:
            for r, row in enumerate(shape.table.rows, 1):
                for c, cell in enumerate(row.cells, 1):
                    if cell.text.strip():
                        yield (f"{where} table r{r}c{c}", cell.text)


def pptx_text(path: Path) -> list[tuple[str, str]]:
    try:
        from pptx import Presentation
    except ImportError:
        raise CheckError(f"reading .pptx needs python-pptx; {VENV_HINT}")
    out = []
    for n, slide in enumerate(Presentation(str(path)).slides, 1):
        out.extend(pptx_shape_text(slide.shapes, f"slide {n}"))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            out.append((f"slide {n} notes", slide.notes_slide.notes_text_frame.text))
    return out


def docx_blocks(container, where: str):
    for n, p in enumerate(container.paragraphs, 1):
        if p.text.strip():
            yield (f"{where} paragraph {n}", p.text)
    for t, table in enumerate(container.tables, 1):
        for r, row in enumerate(table.rows, 1):
            for c, cell in enumerate(row.cells, 1):
                yield from docx_blocks(cell, f"{where} table {t} r{r}c{c}")


def docx_text(path: Path) -> list[tuple[str, str]]:
    try:
        import docx
    except ImportError:
        raise CheckError(f"reading .docx needs python-docx; {VENV_HINT}")
    document = docx.Document(str(path))
    out = list(docx_blocks(document, "body"))
    for s, section in enumerate(document.sections, 1):
        for label, part in (("header", section.header), ("footer", section.footer)):
            out.extend(docx_blocks(part, f"section {s} {label}"))
    return list(dict.fromkeys(out))  # merged table cells repeat


def extract(path: Path, render: bool) -> list[tuple[str, str]]:
    suffix = path.suffix.lower()
    if suffix in {".html", ".htm"}:
        raw = path.read_text(encoding="utf-8", errors="replace")
        chunks = html_text(raw)
        if render and re.search(r"(?i)<script\b", raw):
            chunks += [(f"{where} (after scripts ran)", text) for where, text in html_text(rendered_html(path))]
        return chunks
    if suffix == ".xlsx":
        return xlsx_text(path)
    if suffix == ".pptx":
        return pptx_text(path)
    if suffix == ".docx":
        return docx_text(path)
    if suffix in TEXT_SUFFIXES:
        text = path.read_text(encoding="utf-8", errors="replace")
        text = re.sub(r"\A---\r?\n.*?\r?\n---\r?\n", "", text, flags=re.S)  # frontmatter is metadata, not copy
        return [(f"line {n}", line) for n, line in enumerate(text.splitlines(), 1) if line.strip()]
    raise CheckError(f"cannot read {suffix or 'extensionless'} files ({path}); check the source file "
                     "(HTML, PPTX, DOCX, XLSX or Markdown) the deliverable was made from")


def check(path: Path, names: list[str], allow: list[re.Pattern], render: bool = True) -> list[str]:
    rules = list(RULES)
    if names:
        rules.append(("client named", r"\b(" + "|".join(re.escape(n) for n in names) + r")('s)?\b",
                      "address the client as 'you'; never name them in the third person"))
    findings, seen = [], set()
    for where, text in extract(path, render):
        for allowed in allow:
            text = allowed.sub(" ", text)
        for category, pattern, fix in rules:
            for m in re.finditer(pattern, text, 0 if category in CASE_SENSITIVE else re.I):
                a, b = max(0, m.start() - 50), min(len(text), m.end() + 50)
                snippet = text[a:b].replace("\n", " ")
                if (category, snippet) in seen:  # the rendered page repeats the file's own text
                    continue
                seen.add((category, snippet))
                findings.append(f"  {where}: [{category}] ...{snippet}...\n      fix: {fix}")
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
    ap.add_argument("--brand", help="brand slug; default: taken from a Brands/<slug>/ or workspace/<slug>/ path")
    ap.add_argument("--names", default="", help="comma-separated client names to flag")
    ap.add_argument("--allow", action="append", default=[], help="regex for wording that is fine here")
    ap.add_argument("--static", action="store_true", help="HTML: check the file's own text only, do not run its scripts")
    args = ap.parse_args()

    allow = [re.compile(a, re.I) for a in args.allow]
    total, failed = 0, 0
    for path in args.files:
        if not path.is_file():
            print(f"check_client_copy: not a file: {path}", file=sys.stderr)
            return 2
        brand = args.brand or brand_from_path(path)
        names = [n.strip() for n in args.names.split(",") if n.strip()]
        names += read_frontmatter_people(brand) if brand else []
        try:
            findings = check(path, sorted(set(names)), allow, render=not args.static)
        except CheckError as exc:
            failed += 1
            print(f"{path}: NOT CHECKED: {exc}", file=sys.stderr)
            continue
        total += len(findings)
        if findings:
            print(f"{path}: {len(findings)} internal-note finding(s)")
            print("\n".join(findings))
        else:
            print(f"{path}: clean")
    if total:
        print(f"\n{total} finding(s). Client files speak to the client; keep sources, versions, approval "
              "status and caveats in the internal companion note.")
    if failed:
        print(f"\n{failed} file(s) could not be checked (see above). They are not clean until they are checked.",
              file=sys.stderr)
        return 2
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
