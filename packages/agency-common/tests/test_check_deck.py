"""scripts/check_deck.py flags titles that only name the topic and slide furniture (labels above titles, footers,
slide numbers, counters, repeated logos), and passes a deck whose titles state the point."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("check_deck", ROOT / "scripts" / "check_deck.py")
cd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cd)


@pytest.mark.parametrize("title", [
    "Objective",
    "Tone of voice",
    "Close to home first",
    "Four tones of voice in insurance video",
    "Five steps to grow the brand on social video",
    "We reviewed insurance video across three platforms",
    "How we will know it is working",
    "What each competitor posts, and the message it repeats.",
    "Why YouTube: where people look for answers",
    "Understanding the competition",
    "LinkedIn is their biggest platform. Posts by their people get more reactions.",
    "Buyers in the city compare every project on price, location, amenities, possession date and the builder's past record",
])
def test_label_titles_are_flagged(title):
    assert cd.title_findings(title), title


@pytest.mark.parametrize("title", [
    "Buyers trust an adviser they have seen before",
    "Competitors post about the same seven topics.",
    "When people ask ChatGPT what to buy, most categories still have no clear winner.",
    "Saves and weekday orders will show it is working",
    "Make AI choose you.",
    "What can a buyer take from an insurance video?",
])
def test_point_titles_pass(title):
    assert cd.title_findings(title) == [], title


CSS = """
<style>
 html,body{margin:0} .slide{width:1600px;height:900px;position:relative;overflow:hidden;font-family:sans-serif}
 .c{padding:120px 100px} h1{font-size:96px;margin:0} h2{font-size:56px;margin:0} p{font-size:26px}
 .kicker{font-size:16px;letter-spacing:.1em;margin-bottom:16px} .foot{position:absolute;left:100px;bottom:30px;font-size:14px}
 .num{position:absolute;right:60px;bottom:30px;font-size:14px} .logo{position:absolute;right:60px;top:40px;width:120px;height:40px}
 #counter{position:fixed;right:20px;bottom:20px}
</style>"""


def deck(tmp_path, slides, extra=""):
    body = "".join(f"<section class='slide'><div class='c'>{s}</div></section>" for s in slides)
    path = tmp_path / "deck.html"
    path.write_text(f"<!doctype html><html><head>{CSS}</head><body>{body}{extra}</body></html>", encoding="utf-8")
    return path


def run(path):
    try:
        return cd.analyse(*cd.measure(path, None, 1600, 900))
    except cd.CheckError as exc:
        pytest.skip(f"Chromium not available: {exc}")


POINT = "<h2>{t}</h2><p>One line with the reason, and then a second line of proof so the slide has a body that runs past twenty words in total for the test.</p>"


def test_clean_deck_passes(tmp_path):
    pytest.importorskip("playwright.sync_api")
    path = deck(tmp_path, [
        "<h1>Social video strategy</h1><p>December 2026</p>",
        "<h2>Where we stand</h2>",
        POINT.format(t="Buyers trust an adviser they have seen before"),
        POINT.format(t="Saves show which videos people want to keep"),
        "<h2>Thank you</h2>",
    ])
    assert run(path) == []


def test_furniture_is_flagged(tmp_path):
    pytest.importorskip("playwright.sync_api")
    svg = "<svg class='logo' viewBox='0 0 10 10'><rect width='10' height='10'/></svg>"
    slides = [
        "<h1>Social video strategy</h1>",
        *[f"<div class='kicker'>INSTAGRAM · FORMAT</div>" + POINT.format(t=f"Buyers save calm explainers {n}")
          + f"<div class='foot'>Brand · Social media strategy</div><div class='num'>0{n}</div>{svg}" for n in range(2, 6)],
        "<div class='kicker'>Comp scan · 3 of 8</div>" + POINT.format(t="Four tones of voice in insurance video"),
        "<h2>Thank you</h2>",
    ]
    found = "\n".join(run(deck(tmp_path, slides, "<div id='counter'>3 / 7</div>")))
    for expected in ("label above the title", "footer", "slide number", "slide counter", "same small text repeats",
                     "same logo", "outside the slides", "announces a list"):
        assert expected in found, expected


def test_missing_playwright_is_not_called_clean(tmp_path, monkeypatch):
    import builtins
    real_import = builtins.__import__

    def no_playwright(name, *args, **kwargs):
        if name.startswith("playwright"):
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_playwright)
    with pytest.raises(cd.CheckError):
        cd.measure(deck(tmp_path, ["<h1>x</h1>"]), None, 1600, 900)


def test_cli_refuses_non_html(tmp_path, monkeypatch):
    pdf = tmp_path / "deck.pdf"
    pdf.write_bytes(b"%PDF")
    monkeypatch.setattr("sys.argv", ["check_deck.py", str(pdf)])
    assert cd.main() == 2


# ---------------------------------------------------------------------------
# analyse() on measured slides, without a browser (runs on CI, which has no Chromium)
# ---------------------------------------------------------------------------

W, H = 1600, 900
BODY = "One line with the reason, and a second line of proof, so this slide has a body of more than twenty words."


def text(t, top, size=14, left=100, width=600, height=20, **extra):
    return {"kind": "text", "text": t, "fontSize": size, "top": top, "bottom": top + height, "left": left,
            "right": left + width, "width": width, "height": height, **extra}


def image(src, top, left=1400, width=120, height=60):
    return {"kind": "image", "src": src, "top": top, "bottom": top + height, "left": left, "right": left + width,
            "width": width, "height": height}


def slide(title, *items):
    """A measured slide: the title (h1/h2) at 200 px, a body paragraph under it, and the given items."""
    t = text(title, 200, size=48, width=1200, height=60, isTitle=True) if title else None
    body = text(BODY, 320, size=24, width=1200, height=80)
    return {"width": W, "height": H, "title": t and {k: v for k, v in t.items() if k not in ("kind", "isTitle")},
            "items": [i for i in (t, body, *items) if i]}


FURNITURE_DECK = [
    # 1 cover: labels are allowed, a counter is not
    slide("Maple", text("CONFIDENTIAL", 40), text("1 / 6", 860, width=60)),
    # 2 a label above the title, a footer standing apart, a slide number, a logo in the footer
    slide("Buyers trust a named adviser more than a brand page.", text("INSTAGRAM · FORMAT", 150),
          text("Source: Maple CRM, Oct 2026", 800), text("2", 860, left=1500, width=20), image("logo.png", 820),
          text("maple · strategy 2026", 30, left=1200, width=300)),
    # 3 a generic title, one zero-padded section number, the logo again, a page counter in running text
    slide("Objective", text("03", 120, size=14, width=30), image("logo.png", 820),
          text("maple · strategy 2026", 30, left=1200, width=300), text("Strategy · 3 of 6", 860, left=1300, width=200)),
    # 4 a topic title; the required picture label, a card's last line and a photo caption are not footers
    slide("How we will know it is working", text("Actual image", 870, left=900, width=100),
          text("Card heading line", 760, size=24), text("last line of the card", 785),
          image("photo.jpg", 700, left=800, width=400, height=200), text("Photo caption", 860, left=820, width=300),
          image("logo.png", 820), text("maple · strategy 2026", 30, left=1200, width=300)),
    # 5 a section divider with a number in its title
    {"width": W, "height": H, "title": {"text": "02 The plan", "fontSize": 64, "top": 400, "bottom": 470,
                                        "left": 100, "right": 900, "width": 800, "height": 70},
     "items": [text("02 The plan", 400, size=64, width=800, height=70, isTitle=True)]},
    # 6 closing slide: furniture is allowed there
    slide("Thank you", text("maple.in · hello@maple.in", 860), image("logo.png", 820)),
]


def test_analyse_reports_every_kind_of_furniture_without_a_browser():
    assert cd.analyse(FURNITURE_DECK, ["3 / 6", "3 / 6"]) == [
        "  slide 1: slide counter '1 / 6': drop it; the reader does not need to count slides",
        "  slide 2: label above the title 'INSTAGRAM · FORMAT': drop it; the title carries the point",
        "  slide 2: footer 'Source: Maple CRM, Oct 2026': drop it; sources and caveats go in the companion note",
        "  slide 2: slide number '2': drop it",
        "  slide 2: label above the title 'maple · strategy 2026': drop it; the title carries the point",
        "  slide 3: section number '03': drop it",
        "  slide 3: label above the title 'maple · strategy 2026': drop it; the title carries the point",
        "  slide 3: slide counter 'Strategy · 3 of 6': drop it; the reader does not need to count slides",
        "  slide 3: title 'Objective': generic label: the title only names the section; say what this slide shows",
        "  slide 4: label above the title 'maple · strategy 2026': drop it; the title carries the point",
        "  slide 4: title 'How we will know it is working': a 'How/What/Why ...' title names the topic; "
        "say the answer instead",
        "  slide 5: numbered section title '02 The plan': drop the number",
        "  slide 6: title 'Thank you': label, not a point: a title of four words or fewer with no verb names the "
        "topic; say the point",
        "  slides 2, 3, 4: the same small text repeats on 3 slides ('maple · strategy #'): running header or "
        "footer, drop it",
        "  slides 2, 3, 4: the same logo sits in the header or footer on 3 slides; keep it on the cover and "
        "closing slide only",
        "  on screen outside the slides: '3 / 6' (slide counter or progress): drop it",
    ]


def test_a_slide_without_h1_or_h2_uses_its_biggest_text_as_the_title():
    untitled = {"width": W, "height": H, "title": None,
                "items": [text("Agenda", 200, size=56, width=400, height=60), text(BODY, 320, size=24, width=1200)]}
    assert cd.analyse([slide("Cover"), untitled, slide("End")], []) == [
        "  slide 2: title 'Agenda': generic label: the title only names the section; say what this slide shows",
        "  slide 3: title 'End': label, not a point: a title of four words or fewer with no verb names the topic; "
        "say the point",
    ]
