"""scripts/check_client_copy.py flags internal-note wording everywhere a client can read it, and never calls a
file clean when it could not read it."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("check_client_copy", ROOT / "scripts" / "check_client_copy.py")
cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)


def findings(path, names=(), render=False):
    return cc.check(path, list(names), [], render=render)


def html(tmp_path, body, name="deck.html"):
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return path


@pytest.mark.parametrize("body", [
    "<section><p>This is v4 of the plan, not approved yet.</p></section>",
    "<div class='slide'><p>New in v3: a better hook.</p></div>",
    "<section><p>Still&nbsp;not&nbsp;approved</p></section>",
    "<section><p>Provisional numbers below.</p></section>",
    "<section><p>Caveat: reach figures are estimates.</p></section>",
    "<section><p>Placeholder image here</p></section>",
    "<section><p>Plan v<sup>4</sup></p></section>",
    "<section><img src='a.png' alt='Hook draft, see /Drafts/hooks'></section>",
    "<section><span title='founders to confirm'>Price</span></section>",
    "<section data-presenter-notes='TODO swap the stat'><p>Hook</p></section>",
    "<section><aside class='notes'>TODO swap the stat</aside></section>",
    "<section><p>Editing handled by Verve.</p></section>",
    "<section><p>Verve's team posts on Mondays.</p></section>",
    "<section><p>Verve will brief the creators.</p></section>",
])
def test_html_internal_wording_is_found(tmp_path, body):
    assert findings(html(tmp_path, body))


@pytest.mark.parametrize("body", [
    "<section><h1>Your December plan</h1><p>Which hook do you prefer?</p></section>",
    "<section><p>The approved budget covers five reels. Confirm by Friday?</p><p>He said it best: quality first.</p></section>",
    "<section><p>A sponsored round on OTT. Maple's version 1: the counter test.</p></section>",
    "<section class='slide'><p>Your plan</p></section>",
    "<section><img alt='Verve Media' src='logo.png'><p>Prepared by Verve Media for you</p></section>",
])
def test_html_client_copy_is_clean(tmp_path, body):
    assert findings(html(tmp_path, body)) == []


def test_text_written_by_scripts_is_checked(tmp_path):
    pytest.importorskip("playwright.sync_api")
    deck = html(tmp_path, "<div id=deck></div><script>"
                "['Hook (not approved)'].forEach(t=>{const s=document.createElement('section');"
                "s.textContent=t;deck.appendChild(s)})</script>")
    assert findings(deck, render=False) == []
    try:
        found = findings(deck, render=True)
    except cc.CheckError as exc:
        pytest.skip(f"Chromium not available: {exc}")
    assert any("not approved" in f for f in found)


def test_scripted_page_without_playwright_is_not_called_clean(tmp_path, monkeypatch):
    import builtins
    real_import = builtins.__import__

    def no_playwright(name, *args, **kwargs):
        if name.startswith("playwright"):
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_playwright)
    deck = html(tmp_path, "<section>Your plan</section><script>1</script>")
    with pytest.raises(cc.CheckError):
        findings(deck, render=True)


def test_client_names_come_from_a_workspace_path(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    (vault / "Brands").mkdir(parents=True)
    (vault / "Brands" / "rankup.md").write_text("---\nclient_people:\n  - Rajesh\n  - \"Saurabh\"\n---\n",
                                                encoding="utf-8")
    monkeypatch.setenv("OBSIDIAN_VAULT_PATH", str(vault))
    deck_dir = tmp_path / "repo" / "workspace" / "rankup" / "deck"
    deck_dir.mkdir(parents=True)
    deck = html(deck_dir, "<section><p>Extras for Rajesh to review.</p></section>")
    brand = cc.brand_from_path(deck)
    assert brand == "rankup"
    assert cc.read_frontmatter_people(brand) == ["Rajesh", "Saurabh"]
    assert findings(deck, cc.read_frontmatter_people(brand))


def test_inline_client_people_list_is_read():
    assert cc.parse_people('client_people: ["Rajesh", "Saurabh"]\n') == ["Rajesh", "Saurabh"]
    assert cc.parse_people("client_people: []\n") == []


def test_markdown_frontmatter_is_skipped_with_windows_line_endings(tmp_path):
    note = tmp_path / "plan.md"
    note.write_bytes(b"---\r\nstatus: draft\r\n---\r\n# Your plan\r\nWhich hook do you like?\r\n")
    assert findings(note) == []
    note.write_bytes(b"---\r\nstatus: draft\r\n---\r\nThis is provisional.\r\n")
    assert findings(note)


def test_unsupported_file_types_are_refused(tmp_path):
    pdf = tmp_path / "deck.pdf"
    pdf.write_bytes(b"%PDF-1.4 not approved")
    with pytest.raises(cc.CheckError):
        findings(pdf)


def test_pptx_groups_tables_and_notes(tmp_path):
    pptx = pytest.importorskip("pptx")
    from pptx.util import Inches
    for where in ("textbox", "group", "table", "notes"):
        prs = pptx.Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        if where == "textbox":
            slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1)).text_frame.text = "Hook v4"
        elif where == "group":
            group = slide.shapes.add_group_shape()
            group.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1)).text_frame.text = "not approved"
        elif where == "table":
            slide.shapes.add_table(2, 2, Inches(1), Inches(1), Inches(4), Inches(1)).table.cell(1, 1).text = \
                "founders to confirm"
        else:
            slide.notes_slide.notes_text_frame.text = "TBD"
        path = tmp_path / f"{where}.pptx"
        prs.save(path)
        assert findings(path), where


def test_docx_body_tables_and_headers(tmp_path):
    docx = pytest.importorskip("docx")
    for where in ("body", "table", "header", "footer"):
        doc = docx.Document()
        doc.add_paragraph("Your plan")
        if where == "body":
            doc.add_paragraph("This is v2.")
        elif where == "table":
            doc.add_table(rows=1, cols=1).cell(0, 0).text = "not approved"
        elif where == "header":
            doc.sections[0].header.paragraphs[0].text = "Draft v3"
        else:
            doc.sections[0].footer.paragraphs[0].text = "Vault: Brands/x"
        path = tmp_path / f"{where}.docx"
        doc.save(path)
        assert findings(path), where


def test_xlsx_cells_sheet_names_and_comments(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from openpyxl.comments import Comment
    for where in ("cell", "sheet", "comment"):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws["A1"] = "Your posts"
        if where == "cell":
            ws["B4"] = "Concept (not approved)"
        elif where == "sheet":
            ws.title = "Changes v3"
        else:
            ws["A1"].comment = Comment("founders to confirm", "team")
        path = tmp_path / f"{where}.xlsx"
        wb.save(path)
        assert findings(path), where


def test_missing_library_is_not_called_clean(tmp_path, monkeypatch):
    import builtins
    real_import = builtins.__import__

    def no_office_libs(name, *args, **kwargs):
        if name.split(".")[0] in {"pptx", "docx", "openpyxl"}:
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_office_libs)
    for suffix in (".pptx", ".docx", ".xlsx"):
        path = tmp_path / f"file{suffix}"
        path.write_bytes(b"x")
        with pytest.raises(cc.CheckError):
            findings(path)


def test_cli_exit_codes(tmp_path, monkeypatch, capsys):
    clean = html(tmp_path, "<section>Your plan</section>", "clean.html")
    dirty = html(tmp_path, "<section>Plan v4</section>", "dirty.html")
    pdf = tmp_path / "deck.pdf"
    pdf.write_bytes(b"%PDF")
    for args, code in (([clean], 0), ([dirty], 1), ([clean, pdf], 2), ([dirty, pdf], 2)):
        monkeypatch.setattr("sys.argv", ["check_client_copy.py", *map(str, args)])
        assert cc.main() == code, args
