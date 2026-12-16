"""Export Apollo 15 air-to-ground and public affairs to AiRT2 after reconciliation.

uv run python scripts/sg-audio/02_sg-transcript/export_sg.py D:/Apollo_15_30-Track/final ../AiRT2/public/15/indexes/utteranceData.csv
"""
import argparse
import csv
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _bootstrap  # noqa: F401
from md_common import LOCAL, MISSION_DATA, REPO, REVIEW, SCRAPED, WORK, read_tsv
from md_reconcile import editorial_classes
from md_editorial import assemble, tidy
import sg_onsets
from sg_respeed import drift
from sg_refit import check_replays, digest

CATALOG = MISSION_DATA / 'catalog'


def refit_runs():
    """Use the exact first-pass scan even after a later tape repair."""
    root = REPO / '.local/airt15/sg/pause-scan'
    expected = json.loads((CATALOG / 'sg_refit/map.json').read_bytes())['inputs']['runs']
    for path in (root / 'runs.csv', *sorted(root.glob('*/runs.csv'))):
        if path.is_file() and digest(path) == expected:
            return path
    raise ValueError(f'Missing waveform scan for source refit {expected}')


def programme_observations():
    """Convert Apollo 15 IA source seconds and voice-corrected NARA GET for stage 05."""
    maps = json.loads((CATALOG / 'sg_drift/sg_drift_maps.json').read_bytes())
    reels = {r['reel']: r for r in maps['reels']}
    reels.update(json.loads((CATALOG / 'sg_web/late_maps.json').read_bytes()))
    for row in sg_onsets.read(LOCAL / 'sg/sg_anchors.tsv'):
        reel = row['reel']
        if reel in reels and int(row['run']) >= 3 and float(row['coverage']) >= .65:
            t = float(row['source_s'])
            yield dict(event_id=row['event_id'], reel=reel, asr_text=row['asr_text'],
                       file_s=t + drift(reels[reel], t))
    for row in sg_onsets.read(LOCAL / 'sg/nara_transcript_check.tsv'):
        if float(row['follow']) >= .75:
            yield dict(event_id=row['event_id'], reel=row['tape'], asr_text=row['asr'],
                       irig_get_s=row['heard_get_s'])


def observations(final):
    """Use only onset measurements from recognition, never recognized wording."""
    files = sorted(final.glob('A15_T*/CH*/transcript_times.tsv'))
    if not files:
        raise FileNotFoundError(f'No channel timing checks under {final}')
    excluded = json.loads((CATALOG / 'sg_refit/exclusions.json').read_bytes())
    # The headset used for the PAO repeat is a mapped channel number.
    channels = {(r['tape'], r['delivered_channel']): str(int(r['mapped_track'][2:]))
                for r in sg_onsets.read(final / 'tape_channel_key.tsv')
                if r['head'].startswith('HR1') and re.fullmatch(r'CH[0-9]+', r['mapped_track'])}
    heard = defaultdict(list)
    irig = defaultdict(list)
    for path in [*files, LOCAL / 'sg/nara_transcript_check.tsv']:
        ch = channels.get((path.parent.parent.name, path.parent.name))
        blocked = excluded['capcom_get_seconds'].get(ch, ())
        with path.open(encoding='utf-8-sig', newline='') as stream:
            for row in csv.DictReader(stream, delimiter='\t'):
                if float(row['follow']) >= .75 and float(row['word_p']) >= .3:
                    t = float(row['heard_get_s'])
                    spans = excluded['flight_get_seconds'].get(row.get('tape'), blocked)
                    if any(lo <= t < hi for lo, hi in spans):
                        continue
                    heard[row['event_id']].append(t)
                    if row.get('timing') == 'timecode':
                        irig[row['event_id']].append(float(row['heard_get_s']))
    return heard, irig


def onset(stamp, matches):
    if not matches:
        return stamp
    center = median(matches)
    # Repeated short calls can match another exchange. Require corroboration
    # for larger errors such as a misprinted minute.
    if abs(center - stamp) > 4 and sum(abs(t - center) < 1 for t in matches) < 3:
        return stamp
    return math.floor(center)


def time_id(seconds):
    hours, remainder = divmod(abs(seconds), 3600)
    prefix = f'-{hours:02d}' if seconds < 0 else f'{hours:03d}'
    return f'{prefix}{remainder // 60:02d}{remainder % 60:02d}'


def export(final, output, timing_audit=None):
    check_replays(json.loads((CATALOG / 'sg_refit/map.json').read_bytes()), CATALOG)
    heard, irig = observations(final)
    audit = []
    decisions = editorial_classes()
    spans = defaultdict(list)
    blocks = {}
    for source in ('afj', 'alsj'):
        for span in read_tsv(SCRAPED / f'journal_spans_{source}.tsv'):
            spans[span['block_key']].append(span)
        for block in read_tsv(SCRAPED / f'journal_{source}.tsv'):
            if block['kind'] in ('utterance', 'pao') and block['get_seconds']:
                blocks[block['block_key']] = block

    def published(key):
        pieces = spans[key]
        return assemble(pieces, [decisions.get(s['span_key']) for s in pieces])

    wording = {r['event_id']: r for r in read_tsv(WORK / 'wording.tsv')}
    events = read_tsv(SCRAPED / 'utterance_events.tsv')
    links = defaultdict(list)
    for link in read_tsv(SCRAPED / 'journal_links.tsv'):
        links[link['event_id']].append(link['block_key'])
    groups = defaultdict(list)
    for event in events:
        if event['type'] in ('T', 'P'):
            groups[event['group_id'] or event['event_id']].append(event)

    capcoms = {r['label'] for r in read_tsv(REVIEW / 'speakers.tsv')
               if r['who'] == 'CC' and r['name'] != 'Capsule Communicator'}
    rows = []
    counts = Counter()
    order = {key: i for i, key in enumerate(blocks)}
    # AFJ chapter 1 has no GET anchors before T-17. Use the spoken countdown
    # marks and keep continuing paragraphs with their preceding announcement.
    countdown = {
        8160: [20], 7200: [23, 24], 6660: [27], 6060: [30], 5460: [33], 4860: [36],
        4260: [39], 3660: [42], 3360: [45], 3180: [48], 2760: [51], 2454: [56, 60],
        1860: [63], 1560: [67], 1256: [70], 953: [77], 655: [81, 83], 355: [87],
        210: [93, 95], 120: [97], 60: [99], 50: [101], 40: [103], 25: [104],
    }
    for remaining, paragraphs in countdown.items():
        words = ' '.join(published(f'afj:01launch_to_earth_orbit:start+{i}') for i in paragraphs)
        if not words:
            raise ValueError(f'Missing countdown at T-{remaining}')
        rows.append((-remaining, 0, 'PAO', words, 'P', None))
        counts['afj'] += 1

    for event_id, group in groups.items():
        ev = next(e for e in group if e['event_id'] == event_id)
        # TEC OCR 'Maul' repeats the 'Bam!' included in ALSJ 104:42:29.
        if event_id == 'AS15_TEC-p0301-r03' and ev['printed_text'] == 'Maul':
            continue
        keys = {key for e in group for key in links[e['event_id']]}
        keys.update(ev[k] for k in ('afj_key', 'alsj_key') if ev[k])
        review = wording.get(event_id)
        source = review['resolved'] if review else next(
            (s for s in ('alsj', 'afj') if any(k.startswith(s + ':') for k in keys)), 'printed')
        journal = sorted((k for k in keys if k.startswith(source + ':')), key=order.get)
        stamp = int(ev['get_seconds'])
        if journal:
            words = ' '.join(published(k) for k in journal)
        else:
            words = review['printed'] if review else ' '.join(e['printed_text'] for e in group)
            words = tidy(re.sub(r'\[(?:sic|\?)\]', '', words, flags=re.I).replace('[', '').replace(']', ''))
        # PAO headers can be minutes away from the individual announcement.
        key = (journal or sorted(keys, key=order.get) or [None])[0]
        if key and (ev['type'] == 'P' or blocks[key]['get_basis'] in ('anchor', 'stamp')):
            stamp = int(blocks[key]['get_seconds'])
        if ev['type'] == 'P' and not key and stamp < 0:
            continue  # covered by the AFJ countdown
        matches = heard.get(key) or heard.get(event_id)
        seconds = onset(stamp, matches)
        words = ' '.join(words.replace('|', ' ').split())
        if not words or not -43667 <= seconds <= 1069165:
            continue
        who = ev['who'] or 'Unknown'
        role = 'P' if who == 'PAO' else 'C' if who == 'CC' else 'F' if who == 'MCC' else ''
        if who == 'CC' and key and blocks[key]['speaker_label'] in capcoms:
            who = blocks[key]['speaker_label']
        checks = irig.get(key) or irig.get(event_id)
        audit.append(dict(event_id=event_id, key=key, stamp=stamp, baseline=seconds, who=who, text=words,
                          irig_get_s=median(checks) if checks else None))
        rows.append((seconds, order.get(key, len(order)), who, words, role, event_id))
        counts[source] += 1
        counts['adjusted'] += seconds != stamp
    selected = sg_onsets.align(
        audit, CATALOG / 'sg_web/manifest.json', observations=programme_observations(),
        runs=refit_runs(), final=final,
        heads=('HR1',), audit=timing_audit, refit=CATALOG / 'sg_refit/map.json',
        reviewed=json.loads((CATALOG / 'sg_web/nara_programme.json').read_bytes()),
    )
    counts['programme_changes'] = sum(selected.get(k, t) != t for t, *_, k in rows)
    rows = [(selected.get(k, t), order, who, text, role) for t, order, who, text, role, k in rows]
    rows.sort(key=lambda r: r[:2])
    with output.open('w', encoding='utf8', newline='') as stream:
        for seconds, _, who, text, role in rows:
            stream.write(f'{time_id(seconds)}|{who}|{text}|{role}\n')
    print(len(rows), counts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('final', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--timing-audit', type=Path, help='Report source, baseline and programme times for each event')
    args = parser.parse_args()
    export(args.final, args.output, args.timing_audit)
