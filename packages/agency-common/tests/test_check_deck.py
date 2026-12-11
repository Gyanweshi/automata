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
