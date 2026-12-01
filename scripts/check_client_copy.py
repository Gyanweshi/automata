#!/usr/bin/env python3
"""Find internal-note wording in client-facing files before they go to the client.

A client deliverable (deck, calendar, document) is read by the client. It must not carry the team's
working notes: version trails ("v4", "new in v3"), vault or disk paths, approval status ("not approved",
"founders to confirm"), evidence caveats, the agency's own process ("handled by Verve"), or the client's
people named in the third person ("extras for Rajesh"). Those belong in the internal companion note.

Reads .html/.htm, .md/.txt, .xlsx (every cell and sheet name), .pptx and .docx text when python-pptx or
python-docx is installed. Client names come from `client_people` in the brand note frontmatter (brand found
from a `Brands/<slug>/` path or --brand) plus --names.

    python scripts/check_client_copy.py deck/index.html calendar.xlsx
    python scripts/check_client_copy.py --brand rankup --names "Rajesh,Saurabh" file.html
    python scripts/check_client_copy.py --allow "Prepared by Verve" file.html

Exit 0 when clean, 1 when it finds internal wording, 2 on a usage error.
html_to_pptx.js runs this automatically before every export.
"""
from __future__ import annotations

import argparse
import html
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (category, pattern, what to do)
RULES: list[tuple[str, str, str]] = [
    ("version trail", r"\bv\d{1,2}\b|\bversion \d+\b|\bnew in v?\d|\bchanged (in|from) v?\d|\bsee v\d",
     "drop version labels; keep version history in the internal note"),
    ("file path", r"[A-Za-z]:\\|Brainiac\d?|\bVault:|\bvault\b|/Drafts/|\bworkspace/|\bscripts/|\b\w+\.(md|py|js|tsx)\b|\[\[|\bsheet,? row \d+",
     "remove paths and vault references"),
    ("approval status", r"\bnot (yet )?approved\b|\bstatus:? ?(draft|final)\b|\b(to|still to|must|needs? to) confirm\b"
     r"|\bnot confirmed\b|\bunconfirmed\b|\bpending (sign-?off|approval)\b|\bneeds? (founder |client )?sign-?off\b",
     "state it as a question or decision for the reader, or move it to the internal note"),
    ("third-person client", r"\bthe founders?\b|\bfounders? (to|have|haven't|still)\b|\bif (he|she) wants\b"
     r"|\b(he|she) (publishes|posts|wants|writes|said|approves|decides|prefers)\b|\b(his|her) (own|words|view|call|team)\b",
     "address the client as 'you'"),
    ("working note", r"\bevidence_readiness\b|\bprovisional\b|\bunverified\b|\bour reading\b|\buser clarification\b"
     r"|\bper the brief\b|\bTODO\b|\bTBD\b|\bFIXME\b|\bcaveat\b|\binferred\b|\bplaceholder\b",
     "move caveats and sourcing notes to the internal note"),
    ("agency process", r"\bVerve('s)?\b", "the client should not read the agency's internal process; "
     "use --allow for a cover credit such as 'Prepared by Verve'"),
]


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
            text = note.read_text(encoding="utf-8", errors="replace")
            m = re.search(r"^client_people:\s*\[(.*?)\]", text, re.M)
            if m:
                return [p.strip().strip('"').strip("'") for p in m.group(1).split(",") if p.strip()]
            return []
    return []


def brand_from_path(path: Path) -> str | None:
    parts = path.resolve().parts
    for i, part in enumerate(parts[:-1]):
        if part == "Brands" and i + 1 < len(parts) - 1:
            return parts[i + 1].lower()
    return None


def html_text(raw: str) -> list[tuple[str, str]]:
    raw = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?is)<!--.*?-->", " ", raw)
    out = []
    for n, chunk in enumerate(re.split(r"(?i)<section\b", raw)):
        text = html.unescape(re.sub(r"<[^>]+>", " ", chunk))
        text = re.sub(r"\s+", " ", text).strip()
        if text:
            out.append((f"slide {n}" if n else "head", text))
    return out


def xlsx_text(path: Path) -> list[tuple[str, str]]:
    try:
        import openpyxl
    except ImportError:
        sys.exit("check_client_copy: reading .xlsx needs openpyxl; run with the repo venv Python")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        out.append((f"sheet name '{ws.title}'", ws.title))
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.strip():
                    out.append((f"{ws.title}!{cell.coordinate}", cell.value))
    return out


def pptx_text(path: Path) -> list[tuple[str, str]]:
    try:
        from pptx import Presentation
    except ImportError:
        print(f"check_client_copy: python-pptx not installed, skipped {path}", file=sys.stderr)
        return []
    out = []
    for n, slide in enumerate(Presentation(str(path)).slides, 1):
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                out.append((f"slide {n}", shape.text_frame.text))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            out.append((f"slide {n} notes", slide.notes_slide.notes_text_frame.text))
    return out


def docx_text(path: Path) -> list[tuple[str, str]]:
    try:
        import docx
    except ImportError:
        print(f"check_client_copy: python-docx not installed, skipped {path}", file=sys.stderr)
        return []
    return [(f"paragraph {n}", p.text) for n, p in enumerate(docx.Document(str(path)).paragraphs, 1) if p.text.strip()]


def extract(path: Path) -> list[tuple[str, str]]:
    suffix = path.suffix.lower()
    if suffix in {".html", ".htm"}:
        return html_text(path.read_text(encoding="utf-8", errors="replace"))
    if suffix == ".xlsx":
        return xlsx_text(path)
    if suffix == ".pptx":
        return pptx_text(path)
    if suffix == ".docx":
        return docx_text(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)  # frontmatter is metadata, not copy
    return [(f"line {n}", line) for n, line in enumerate(text.splitlines(), 1) if line.strip()]


def check(path: Path, names: list[str], allow: list[re.Pattern]) -> list[str]:
    rules = list(RULES)
    if names:
        rules.append(("client named", r"\b(" + "|".join(re.escape(n) for n in names) + r")('s)?\b",
                      "address the client as 'you'; never name them in the third person"))
    findings = []
    for where, text in extract(path):
        for allowed in allow:
            text = allowed.sub(" ", text)
        for category, pattern, fix in rules:
            for m in re.finditer(pattern, text, re.I if category != "working note" else 0):
                a, b = max(0, m.start() - 50), min(len(text), m.end() + 50)
                snippet = text[a:b].replace("\n", " ")
                findings.append(f"  {where}: [{category}] ...{snippet}...\n      fix: {fix}")
    return findings


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--brand", help="brand slug; default: taken from a Brands/<slug>/ path")
    ap.add_argument("--names", default="", help="comma-separated client names to flag")
    ap.add_argument("--allow", action="append", default=[], help="regex for wording that is fine here")
    args = ap.parse_args()

    allow = [re.compile(a, re.I) for a in args.allow]
    total = 0
    for path in args.files:
        if not path.is_file():
            print(f"check_client_copy: not a file: {path}", file=sys.stderr)
            return 2
        brand = args.brand or brand_from_path(path)
        names = [n.strip() for n in args.names.split(",") if n.strip()]
        names += read_frontmatter_people(brand) if brand else []
        findings = check(path, sorted(set(names)), allow)
        total += len(findings)
        if findings:
            print(f"{path}: {len(findings)} internal-note finding(s)")
            print("\n".join(findings))
        else:
            print(f"{path}: clean")
    if total:
        print(f"\n{total} finding(s). Client files speak to the client; keep sources, versions, approval "
              "status and caveats in the internal companion note.")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
