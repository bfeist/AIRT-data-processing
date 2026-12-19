"""Export Apollo 15 air-to-ground and public affairs to AiRT2 after reconciliation.

uv run python scripts/sg-audio/02_sg-transcript/export_sg.py D:/Apollo_15_30-Track/final ../AiRT2/public/15/indexes/utteranceData.csv
"""
import argparse
import csv
import hashlib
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


def overlapping_witnesses(audit, decisions, *, pao):
    """Omit only the reviewed, unchanged passages covered by a fuller witness."""
    texts = {r['event_id']: r['text'] for r in audit if (r['who'] == 'PAO') == pao}
    omit = set()
    keep = set()
    for decision in decisions:
        key = decision['omit']
        retained = decision['retain'].split(',')
        ids = [key, *retained]
        if not all(k in texts for k in ids):
            raise ValueError(f'Missing transcript witness for {key}')
        wording = '\n'.join(texts[k] for k in ids)
        if hashlib.sha256(wording.encode()).hexdigest() != decision['text_sha256']:
            raise ValueError(f'Recheck {key} against PDF pages {decision["pdf_pages"]}')
        omit.add(key)
        keep.update(retained)
    if omit & keep:
        raise ValueError(f'Conflicting transcript decisions for {omit & keep}')
    return omit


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

    # Both editions carry the entire 51:08 bulletin. Keep the journal reading.
    duplicate = groups['AS15_PAO-p0171-s158r01']
    if len(duplicate) != 1 or not duplicate[0]['printed_text'].startswith('This is Apollo Control at 51 hours'):
        raise ValueError('Recheck the IA 549 bulletin against NARA 616')
    groups['J-afj:07day3_flashing_lights:0501205+9'].extend(groups.pop('AS15_PAO-p0171-s158r01'))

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
        # The printed page 55 paragraph resumes after 15 minutes on NARA 609.
        if event_id == 'AS15_PAO-p0055-s54r09':
            words, boundary, report = words.partition(' This is Apollo Control. The change of shift')
            if not boundary or not words.endswith('feet per second.'):
                raise ValueError('Recheck the page 55 news conference announcement')
            report_id = event_id + '-news'
            report = boundary.lstrip() + report
            audit.append(dict(event_id=report_id, key=None, stamp=27000, baseline=27000,
                              who='PAO', text=report, irig_get_s=None))
            rows.append((27000, len(order), 'PAO', report, 'P', report_id))
            counts[source] += 1
        # Pages 580 and 581 have the previous hour's header. Use the spoken
        # minute until the corresponding audio can be placed (SG-IA).
        if event_id in ('AS15_PAO-p0580-s541r01', 'AS15_PAO-p0581-s542r01'):
            hour = 135 if event_id == 'AS15_PAO-p0580-s541r01' else 136
            if not words.startswith(f'This is Apollo Control at {hour} hours 58 minutes.'):
                raise ValueError('Recheck the sleep report against IA 568')
            seconds = hour * 3600 + 58 * 60
        # Page 944 continues the sentence already partly present on page 943.
        if event_id == 'AS15_PAO-p0943-s898r07':
            words, boundary, tail = words.partition(' LM guidance and control officers both report')
            if not boundary or not tail.endswith('present time for') or not words.endswith('LM ascent stage.'):
                raise ValueError('Recheck the deorbit commentary against NARA 638')
        # NARA 616 confirms the separate page 152 bulletin (SG-616-PAO).
        if event_id == 'AS15_PAO-p0151-s139r01':
            words, heading, report = words.partition(
                ' MISSION COMMENTARY APOLLO 15 7/28/71 GET 46:00 CST 6:34 MC 119/1 PAO ')
            if not heading or not report.startswith('This is Apollo Control at 46 hours.'):
                raise ValueError('Recheck the page 152 bulletin split against NARA 616')
            report_id = 'AS15_PAO-p0152-u088'
            audit.append(dict(event_id=report_id, key=None, stamp=165600, baseline=165600,
                              who='PAO', text=report, irig_get_s=None))
            rows.append((165600, len(order), 'PAO', report, 'P', report_id))
            counts['printed'] += 1
        # The AFJ closing ends where the printed witness continues (SG-627-PAO).
        if event_id == 'AS15_PAO-p0412-s387r17':
            prefix = ("That was the extent of the conversation with A1 Worden. "
                      "We don't expect to contact them again during this pass. ")
            if not words.startswith(prefix + 'We have not talked with FALCON'):
                raise ValueError('Recheck the replay closing against NARA 627')
            words = words.removeprefix(prefix)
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
    omit = set()
    for group in ('pao', 'crew'):
        reviewed = read_tsv(CATALOG / f'sg_web/{group}_witnesses.tsv')
        overlaps = overlapping_witnesses(audit, reviewed, pao=group == 'pao')
        counts['overlapping_' + group] = len(overlaps)
        omit.update(overlaps)
    audit = [r for r in audit if r['event_id'] not in omit]
    rows = [r for r in rows if r[-1] not in omit]
    reviewed = json.loads((CATALOG / 'sg_web/nara_programme.json').read_bytes())
    encodes = {r['file']: r['sha256'] for r in json.loads((CATALOG / 'sg_web/encodes.json').read_bytes())}
    for reel, source in json.loads((CATALOG / 'sg_web/ia_openings.json').read_bytes()).items():
        if reel in reviewed or source['sha256'] != encodes[f'A15_SG_{reel}.mp3']:
            raise ValueError(f'Recheck reviewed PAO openings on {reel}')
        reviewed[reel] = dict(source, clock='schedule')
    selected = sg_onsets.align(
        audit, CATALOG / 'sg_web/manifest.json', observations=programme_observations(),
        runs=refit_runs(), final=final,
        heads=('HR1',), audit=timing_audit, refit=CATALOG / 'sg_refit/map.json',
        reviewed=reviewed,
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
