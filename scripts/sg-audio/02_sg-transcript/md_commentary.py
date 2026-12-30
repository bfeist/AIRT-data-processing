"""Step 6: merge the commentary.

AFJ comments, ALSJ commentary, and editorial notes moved out of utterances
(span action ``to_commentary``) are sorted by GET, then source (AFJ, ALSJ,
other), then document order, as Apollo 11's ``merge_scraped_commentary.py``
did. Commentary keeps its editorial text and links; links are made absolute
and only simple inline markup is kept. "Comm break" notes keep their own kind.

PAO announcements are published as ``P`` utterances (the Apollo 11, 13 and 17
convention), so they are not repeated here.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from bs4 import BeautifulSoup

from md_common import AFJ_BASE, ALSJ_BASE, SCRAPED, WORK, absolute, format_get, nfc, read_tsv, write_tsv
from md_speakers import load_map, speaker_for

FIELDS = ('commentary_id', 'get', 'get_seconds', 'get_basis', 'source', 'who', 'kind', 'text', 'html', 'block_key',
          'chapter', 'source_url')
KEEP_TAGS = {'a', 'i', 'em', 'b', 'strong', 'sup', 'sub'}
SOURCE_ORDER = {'AFJ': 0, 'ALSJ': 1}


def clean_html(html: str, base: str, note: str = '') -> str:
    soup = BeautifulSoup(html or '', 'lxml')
    root = soup.body or soup
    for tag in root.find_all(['script', 'style', 'img', 'audio', 'iframe']):
        tag.decompose()
    if note:
        # Clip the original text nodes to the selected span. A link can
        # surround the brackets or cover just a few words inside them.
        body = root.get_text()
        if body.count(note) != 1:
            raise ValueError(f'Check editorial span in {base}: {note}')
        content = strip_outer_brackets(note.strip('()')).strip()
        start = body.index(note) + note.index(content)
        end = start + len(content)
        offset = 0
        for node in list(root.strings):
            node.replace_with(node[max(0, start - offset):max(0, end - offset)])
            offset += len(node)
        for tag in reversed(root.find_all(True)):
            if not tag.get_text(strip=True):
                tag.unwrap()
    for tag in root.find_all(True):
        if tag.name not in KEEP_TAGS:
            tag.unwrap()
            continue
        attrs = {}
        if tag.name == 'a':
            href = tag.get('href')
            if not href or href.startswith('#') and not tag.get_text(strip=True):
                tag.unwrap()
                continue
            attrs = {'href': absolute(base, href), 'target': '_blank'}
        tag.attrs = attrs
    out = root.decode_contents()
    return nfc(re.sub(r'\s+', ' ', out)).strip()


def strip_outer_brackets(text: str) -> str:
    text = text.strip()
    if text.startswith('[') and text.endswith(']'):
        depth = 0
        for i, ch in enumerate(text):
            depth += ch == '['
            depth -= ch == ']'
            if depth == 0 and i < len(text) - 1:
                return text
        return text[1:-1].strip()
    return text


def kind_of(text: str, attribution: str) -> str:
    low = text.casefold()
    if re.match(r'^(?:very )?(?:long |short |brief )?comm(?:unications?)? break', low) or low.startswith('comm break'):
        return 'comm_break'
    if attribution or re.match(r'^\[?\s*[A-Z][a-z]+(?:, from the \d{4}| -| \(\d{4}\))', text):
        return 'review_quote'
    return 'comment'


def journal_rows(blocks, notes, base, mapping):
    first_get = {}
    for b in blocks:
        if b['get_basis'] in ('anchor', 'stamp'):
            first_get.setdefault(b['chapter'], b['get_seconds'])

    anchors = {}
    rows = []
    for b in blocks:
        chapter = b['chapter']
        page = base + chapter
        if b['anchor']:
            anchors[chapter] = '#' + b['anchor']
        key = b['block_key']
        text = ''
        if b['kind'] == 'comment':
            text = strip_outer_brackets(b['text']) if b['source'] == 'ALSJ' else b['text']
            # Index Crater and sentences beginning "Next," are commentary.
            if text in ('Previous', 'Next', 'Index', 'Index to events'):
                text = ''
        if not text and key not in notes:
            continue
        seconds, basis = b['get_seconds'], b['get_basis']
        if seconds in ('', None):
            seconds, basis = first_get.get(chapter), 'next'
        if seconds is None:
            raise ValueError(f'No chapter timing for {key}')
        common = dict(get_seconds=int(seconds), get=format_get(seconds), get_basis=basis,
                      source=b['source'], block_key=key, chapter=chapter,
                      source_url=page + anchors.get(chapter, ''))
        if text:
            html = clean_html(b['html'], page)
            if b['source'] == 'ALSJ':
                html = strip_outer_brackets(html)
            attribution = b['attribution']
            who = ''
            if attribution:
                name = re.split(r'[ ,(]', attribution.strip())[0]
                entry = speaker_for(name, mapping)
                who = entry['who'] if entry and entry['kind'] in ('crew', 'capcom') else attribution
            rows.append(dict(common, who=who, kind=kind_of(text, attribution), text=text, html=html))
        for note in notes.get(key, ()):
            rows.append(dict(common, who='', kind='editorial_note',
                             text=strip_outer_brackets(note.strip('()')),
                             html=clean_html(b['html'], page, note)))
    return rows


def main(args=None) -> int:
    mapping = load_map()
    decisions = WORK / 'editorial_spans.tsv'
    if not decisions.is_file():
        raise FileNotFoundError(decisions)
    selected = {d['span_key'] for d in read_tsv(decisions) if d['action'] == 'to_commentary'}
    rows = []
    for source, base in (('afj', AFJ_BASE), ('alsj', ALSJ_BASE)):
        blocks = read_tsv(SCRAPED / f'journal_{source}.tsv')
        if not blocks:
            raise ValueError(f'Missing or empty {source} journal')
        notes = defaultdict(list)
        for span in read_tsv(SCRAPED / f'journal_spans_{source}.tsv'):
            if span['span_key'] in selected:
                notes[span['block_key']].append(span['source_chars'])
        rows.extend(journal_rows(blocks, notes, base, mapping))
    if sum(r['kind'] == 'editorial_note' for r in rows) != len(selected):
        raise ValueError('Reconcile editorial decisions with the journal spans and blocks')
    # Stable sort retains chapter and span order within a journal.
    rows.sort(key=lambda r: (r['get_seconds'], SOURCE_ORDER[r['source']]))
    seen = Counter()
    for r in rows:
        base = f'C{r["get"].replace(":", "")}'
        seen[base] += 1
        r['commentary_id'] = f'{base}-{seen[base]:02d}'
    write_tsv(SCRAPED / 'commentary_merged.tsv', FIELDS, rows)
    kinds = Counter(r['kind'] for r in rows)
    print(f'commentary: {len(rows)} rows {dict(kinds)}')
    return 0
