"""Export journal rows in the four-column AiRT commentary format."""

import csv
from html import escape
from urllib.parse import urlsplit

from .transcripts import get_time


def link(url, label, *, source=False):
    parsed = urlsplit(url)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise ValueError(f"Invalid commentary link {url!r}")
    marker = " data-source" if source else ""
    return f'<a{marker} href="{escape(url)}">{escape(label, quote=False)}</a>'


def linked_text(row):
    """Keep the merge's text, including punctuation, and the original link positions."""
    text = row["text"]
    if "<a " not in row["html"]:
        return escape(text, quote=False)
    from bs4 import BeautifulSoup

    body = BeautifulSoup(row["html"], "lxml").body
    for tag in body.find_all(True):
        if tag.name != "a":
            tag.unwrap()
    # The surface journal brackets sometimes wrap the whole paragraph.
    plain = " ".join(body.get_text().split())
    if plain != text and not (plain.startswith("[") and plain.endswith("]") and plain[1:-1].strip() == text):
        raise ValueError(f"Comment and markup disagree at {row['block_key']}")
    parts = []
    for node in body.children:
        if node.name == "a":
            label = node.get_text() or urlsplit(node["href"]).path.split("/")[-1]
            parts.append(link(node["href"], label))
        else:
            parts.append(escape(str(node), quote=False))
    result = " ".join("".join(parts).split())
    if plain != text:
        result = result.removeprefix("[").removesuffix("]").strip()
    return result


def render(path):
    lines = []
    last = None
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE):
            seconds = int(row["get_seconds"])
            if last is not None and seconds < last:
                raise ValueError(f"Out of order at {row['block_key']}")
            last = seconds
            time_id = get_time(seconds).replace(":", "")
            source = row["source"]
            attribution = link(row["source_url"], source, source=True)
            # The journal also marks headings and technical labels in bold.
            # Keep those in the prose, reserving the speaker column for crew.
            speaker = row["who"] if row["who"] in ("CDR", "CMP", "LMP") else ""
            content = linked_text(row)
            if not content or len(time_id) != 7 or "|" in content + attribution + source:
                raise ValueError(f"Invalid commentary at {row['block_key']}")
            lines.append(f"{time_id}|{source}|{speaker}|{content} {attribution}\n")
    if not lines:
        raise ValueError(f"Empty commentary table {path}")
    return "".join(lines)
