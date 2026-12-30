"""Commentary stays separate from speech and traceable to the saved journal."""

from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import _bootstrap  # noqa: F401
import md_commentary as commentary
from airt import commentary as web


BASE = "https://example.org/alsj/a15/"


def block(key, text, **changes):
    row = dict(source="ALSJ", chapter="first.html", block_key=key, kind="comment",
               get_seconds="", get_basis="", anchor="", attribution="", text=text, html=text)
    return row | changes


def test_chapter_locations_and_opening_notes():
    blocks = [
        block("a", "Index to events"),
        block("b", "Roger. (see plan)", kind="utterance",
              html='<a href="other">Roger.</a> (see <a href="../plan?q=1&amp;r=2#p">plan</a>)'),
        block("c", "[Next, they step outside.]"),
        block("d", "Go.", kind="utterance", get_seconds="-17", anchor="-0000017", get_basis="anchor"),
        block("e", "[Index is a crater.]", get_seconds="-17", get_basis="inherited"),
        block("f", "Intro", chapter="second.html"),
        block("g", "Hello", chapter="second.html", kind="utterance", get_seconds="2", get_basis="stamp"),
    ]
    rows = commentary.journal_rows(blocks, {"b": ["(see plan)"]}, BASE, {})
    assert [r["block_key"] for r in rows] == ["b", "c", "e", "f"]
    assert [r["get_seconds"] for r in rows] == [-17, -17, -17, 2]
    assert rows[0]["get_basis"] == "next"
    assert rows[0]["html"] == 'see <a href="https://example.org/alsj/plan?q=1&amp;r=2#p" target="_blank">plan</a>'
    assert rows[1]["source_url"] == BASE + "first.html"
    assert rows[2]["source_url"] == BASE + "first.html#-0000017"
    assert rows[3]["source_url"] == BASE + "second.html"
    with pytest.raises(ValueError, match="No chapter timing"):
        commentary.journal_rows(blocks[:-1], {}, BASE, {})


def test_link_around_note_and_same_page_target():
    page = BASE + "chapter.html"
    html = '<b>Worden:</b> Read <a href="#photo">[the photo]</a> again.'
    assert commentary.clean_html(html, page, "[the photo]") == (
        f'<a href="{page}#photo" target="_blank">the photo</a>'
    )
    with pytest.raises(ValueError, match="editorial span"):
        commentary.clean_html(html + html, page, "[the photo]")


def test_every_mission_tracks_commentary():
    from issues import read_issues

    tasks = {int(mission): row for mission, row in read_issues() if row["id"] == "TXT-COMMENTARY"}
    assert set(range(7, 18)) <= tasks.keys()
    assert all("commentary" in row["areas"].split(",") for row in tasks.values())


def test_web_export_keeps_ties_and_distinguishes_inline_and_source_links(tmp_path):
    rows = commentary.journal_rows([
        block("one", "[Index crater]", html='<i>[<a href="images?q=x&amp;r=y#p">Index</a> crater]</i>',
              get_seconds="-17", get_basis="anchor", anchor="-0000017"),
        block("two", "Next, we turn.", get_seconds="-17", get_basis="inherited"),
    ], {}, BASE, {})
    path = tmp_path / "merged.tsv"
    commentary.write_tsv(path, commentary.FIELDS, rows)
    first, second = web.render(path).splitlines()
    assert first == (
        f'-000017|ALSJ||<a href="{BASE}images?q=x&amp;r=y#p">Index</a> crater '
        f'<a data-source href="{BASE}first.html#-0000017">ALSJ</a>'
    )
    assert second.startswith("-000017|ALSJ||Next, we turn. ")
    with pytest.raises(ValueError, match="Invalid commentary link"):
        web.link("javascript:void(0)", "link")
