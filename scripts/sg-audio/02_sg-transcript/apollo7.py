"""Build Apollo 7 source tables from staged snapshots and the verified stage 06 store."""
import gzip
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _bootstrap import install

install()
import md_journals as journal
import md_transcripts as nasa
from md_common import REPO, format_get, write_tsv, read_tsv

MISSION = REPO / 'MISSION_DATA/7'
OUT = REPO / '.local/mission_data/7/scraped_data'
ROOT = Path('F:/Apollo_7_data')
RAW = ROOT / 'raw'
SG = ROOT / 'processing/sg'
SETTINGS = 'asr-9196b5b3308f'
AFJ = 'https://apollojournals.org/afj/ap07fj/'
ROLES = {
    '255-avt-07-03001': ('prime_goss', '157685097'),
    '255-pao-718-aaj': ('prime_goss', '78075671'),
    '255-pao-3051': ('interview', '86028423'),
    'Apollo7Highlights': ('highlights', ''),
    'ap7_01_liftoff': ('launch_clip', ''),
}


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def manifest():
    rows = []
    for p in sorted(RAW.rglob('*')):
        if not p.is_file():
            continue
        kind, naid = ROLES.get(p.stem, (p.suffix.lower()[1:], ''))
        url = 'https://catalog.archives.gov/id/' + naid if naid else ''
        if p.parent.name == 'documents':
            url = ('https://apollojournals.org/alsj/a410/' if p.name == 'A07_PressKit.pdf'
                   else AFJ + 'pdf/') + p.name
        if p.suffix == '.html':
            url = AFJ + p.name
        if kind == 'launch_clip':
            url = AFJ + 'audio/' + p.name
        rows.append(dict(path=p.relative_to(RAW).as_posix(), url=url, bytes=p.stat().st_size,
                         sha256=digest(p), kind=kind))
    write_tsv(MISSION / 'raw_manifest.tsv', rows[0], rows)


def journals():
    blocks, spans = [], []
    for path in sorted((RAW / 'Transcripts/AFJ').glob('a7_*.html')):
        cp = journal.parse_afj(path, base_url=AFJ)
        blocks.extend(cp.blocks)
        spans.extend(cp.spans)
    print(Counter(b['kind'] for b in blocks))
    ground = [b for b in blocks if b['kind'] == 'utterance' and not b['onboard']
              and 'onboard' not in b['div_class'] and b['get_basis'] == 'stamp']
    write_tsv(OUT / 'afj_ground.tsv', ('block_key', 'get', 'get_seconds', 'speaker_label', 'text'), ground)
    write_tsv(OUT / 'journal_afj.tsv', journal.BLOCK_FIELDS, blocks)
    write_tsv(OUT / 'journal_spans_afj.tsv', journal.SPAN_FIELDS, spans)


def pao(page, url):
    """Keep all OCR lines. A printed GET belongs to the commentary header only."""
    seconds = None
    for i, line in enumerate(nasa.page_lines(page), 1):
        text = ' '.join(w[4] for w in line)
        header = re.search(r'APOLLO\s+[7?]\s+(?:MISSION\s+)?COMMENTARY', text, re.I)
        if header:
            seconds = None
            match = re.search(r'(?:GET[: ]+([\d:]+)|([\d:]+)\s+GET\b)', text)
            if match:
                token = (match[1] or match[2]).strip(':')
                if re.fullmatch(r'\d{6,7}', token):
                    token = f'{token[:-4]}:{token[-4:-2]}:{token[-2:]}'
                if re.fullmatch(r'\d{1,3}:[0-5]\d:[0-5]\d', token):
                    h, m, s = map(int, token.split(':'))
                    if h <= 262:
                        seconds = h * 3600 + m * 60 + s
        yield dict(event_id=f'AS07_PAO-p{page.number+1:04}-l{i:03}', edition='AS07_PAO',
                   pdf_page=page.number+1, get=format_get(seconds), get_seconds=seconds,
                   get_basis='header' if seconds is not None else '', text_ocr=text,
                   search_text=nasa.normalize_text(text), flags='header' if header else 'ocr_line',
                   scan_url=f'{url}#page={page.number+1}', link_context='pao')


def documents():
    pages = []
    supplementary = []
    for path in sorted((RAW / 'documents').glob('*.pdf')):
        with pymupdf.open(path) as doc:
            for page in doc:
                supplementary.append(dict(document=path.name, pdf_page=page.number+1,
                                          text_ocr=' '.join(page.get_text().split())))
    write_tsv(OUT / 'document_pages.tsv', supplementary[0], supplementary)
    for ed in ('tec', 'cm', 'pao'):
        name = 'AS07_' + ed.upper()
        path = RAW / 'Transcripts/original_docs' / (name + '.PDF')
        rows, context = [], 'single'
        with pymupdf.open(path) as doc:
            for page in doc:
                if ed == 'pao':
                    items = list(pao(page, path.as_uri()))
                else:
                    try:
                        items, context = nasa.extract_page(
                            page, context, ed, path.as_uri(), edition_id=name,
                            text_offset=121 if ed == 'tec' else 144, speaker_limit=54)
                    except LookupError as exc:
                        context, items = str(exc), []
                    for item in items:
                        item['flags'] = ';'.join(item['flags'])
                rows.extend(items)
                pages.append(dict(edition=name, pdf_page=page.number+1, rows=len(items),
                                  text_ocr=' '.join(page.get_text().split())))
        print(name, len(rows), sum(bool(r['get']) for r in rows))
        write_tsv(OUT / f'transcript_{ed}.tsv', nasa.FIELDS, rows)
    write_tsv(OUT / 'transcript_pages.tsv', pages[0], pages)


def audio():
    reels, segments = [], []
    for reel, (role, _) in ROLES.items():
        folder, audio_dir = ('speech_transcripts', 'speech') if role == 'prime_goss' else ('timing_transcripts', 'wav')
        store = SG / folder / SETTINGS
        source, = (store / 'sources/sg' / reel).glob('*/source.json')
        info = json.loads(source.read_text())['identity']
        rate = info['sample_rate']
        if digest(SG / audio_dir / info['relpath']) != info['content_sha256']:
            raise ValueError(f'WAV differs from transcription input for {reel}')
        reels.append(dict(reel=reel, file=audio_dir + '/' + info['relpath'], sha256=info['content_sha256'],
                          sample_rate=rate, channels=info['source_channels'], frames=info['frames'],
                          duration_s=f"{info['frames']/rate:.6f}", role=role,
                          asr_settings_id=store.name, asr_identity_id=source.parent.name))
        for chunk in sorted(source.parent.glob('chunks/*/segments.jsonl.gz')):
            with gzip.open(chunk) as f:
                for line in f:
                    seg = json.loads(line)
                    segments.append(dict(reel=reel, role=role, start_s=f"{seg['sf']/rate:.6f}",
                                         end_s=f"{seg['ef']/rate:.6f}", text=seg['text'].strip(),
                                         flags=seg['flags']))
    write_tsv(MISSION / 'sg_reels.tsv', reels[0], reels)
    write_tsv(MISSION / 'indexes/sg_transcript.tsv', segments[0], segments)
    write_tsv(OUT / 'sg_transcript.tsv', segments[0], segments)


def phrases(words):
    for i in range(len(words) - 3):
        for n in range(4, min(9, len(words)-i+1)):
            yield i, tuple(words[i:i+n])


def candidates():
    # A phrase must be unique among the journal's timed ground exchanges.
    index = {}
    for row in read_tsv(OUT / 'afj_ground.tsv'):
        text = re.sub(r'\[[^]]*\]', '', row['text'])
        for i, phrase in phrases(nasa.normalize_text(text).split()):
            index[phrase] = None if phrase in index else (row, i)
    hits = []
    for reel, (role, _) in ROLES.items():
        if role != 'prime_goss':
            continue
        store = SG / 'speech_transcripts' / SETTINGS / 'sources/sg' / reel
        source, = store.glob('*/source.json')
        rate = json.loads(source.read_text())['identity']['sample_rate']
        words = []
        for chunk in sorted(store.glob('*/chunks/*/segments.jsonl.gz')):
            with gzip.open(chunk) as f:
                for line in f:
                    for w in json.loads(line)['words']:
                        for token in nasa.normalize_text(w['w']).split():
                            words.append((token, w['sf'] / rate, w['ef'] / rate))
        best = {}
        for i, phrase in phrases([w[0] for w in words]):
            match = index.get(phrase)
            if not match:
                continue
            row, skip = match
            start = words[i][1]
            end = words[i+len(phrase)-1][2]
            if end-start > 8 or skip > 4:
                continue
            key = row['block_key']
            if key not in best or len(phrase) > best[key]['tokens']:
                best[key] = dict(reel=reel, source_s=round(start, 3), source_end_s=round(end, 3),
                                 event_id=key, get=row['get'], get_seconds=row['get_seconds'],
                                 offset_s=round(int(row['get_seconds'])-start, 3), skipped_words=skip,
                                 tokens=len(phrase), phrase=' '.join(phrase), speaker=row['speaker_label'])
        hits.extend(sorted(best.values(), key=lambda r: r['source_s']))
    # Require two other exchanges at distinct times with similar local offsets.
    supported = []
    for hit in hits:
        near = {other['get'] for other in hits
                if other['reel'] == hit['reel'] and other['tokens'] >= 5
                and 2 < abs(other['source_s'] - hit['source_s']) < 1800
                and abs(other['offset_s'] - hit['offset_s']) < 3 + .012 * abs(other['source_s'] - hit['source_s'])}
        if len(near) >= 2 and hit['tokens'] >= 5:
            supported.append(hit)
    for hit in hits:
        for field in ('source_s', 'source_end_s', 'offset_s'):
            hit[field] = f'{hit[field]:.3f}'
    if not hits:
        raise ValueError('No AFJ matches for the Prime GOSS recordings')
    write_tsv(OUT.parent / 'sg/sg_candidates.tsv', hits[0], hits)
    write_tsv(MISSION / 'catalog/sg_afj_matches.tsv', hits[0], supported)


if __name__ == '__main__':
    manifest()
    audio()
    journals()
    documents()
    candidates()
