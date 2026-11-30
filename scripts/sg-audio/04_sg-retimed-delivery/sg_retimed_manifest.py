"""Write GET and UTC manifests for the delivered retimed SG audio.

Reads the respeed record (JSON) beside every delivered WAV and writes, in each
delivery folder:

* ``manifest.tsv``  one row per tape: file start and end in GET and UTC
* ``segments.tsv``  one row per GET segment (recorder gaps split an IA reel)
* ``manifest.md``   the same tables for reading, with the conventions

GET is counted from range zero, 1971-07-26 13:34:00 UTC (as ``nara_tape_map``).
Within a segment, GET = output seconds + the segment constant. A file's start
and end are the GET of output second 0 and of its last sample, through the
first and last segment. Example:

    uv run python scripts/run.py sg_retimed_manifest.py
"""
import argparse
import datetime as dt
import json
from pathlib import Path

AUDIO = Path('N:/Projects/Apollo/Mission Data/Apollo 15/Audio')
DRIFT_MAPS = Path(__file__).resolve().parents[3] / 'MISSION_DATA' / '15' / 'catalog' / 'sg_drift' / 'sg_drift_maps.json'
RANGE_ZERO = dt.datetime(1971, 7, 26, 13, 34, 0, tzinfo=dt.timezone.utc)


def get_text(seconds):
    if seconds is None:
        return ''
    sign = '-' if seconds < 0 else ''
    ms = round(abs(seconds) * 1000)
    h, rest = divmod(ms, 3600_000)
    m, rest = divmod(rest, 60_000)
    s, ms = divmod(rest, 1000)
    return f'{sign}{h:03d}:{m:02d}:{s:02d}.{ms:03d}'


def utc_text(seconds):
    if seconds is None:
        return ''
    t = RANGE_ZERO + dt.timedelta(milliseconds=round(seconds * 1000))
    return t.strftime('%Y-%m-%dT%H:%M:%S.') + f'{t.microsecond // 1000:03d}Z'


def times(start, end):
    return dict(get_start=get_text(start), get_end=get_text(end), utc_start=utc_text(start), utc_end=utc_text(end))


def ia_rows(folder):
    maps = {r['reel']: r for r in json.loads(DRIFT_MAPS.read_text(encoding='utf-8'))['reels']}
    tapes, segments = [], []
    for record in sorted(folder.glob('*/*.json')):
        d = json.loads(record.read_text(encoding='utf-8'))
        name, duration, segs = d['reel'], d['output_duration_s'], d['segments']
        fit = maps.get(d['reel'], {})
        start = segs[0]['get_equals_output_plus_s'] if segs else None
        end = duration + segs[-1]['get_equals_output_plus_s'] if segs else None
        tapes.append(dict(tape=name, files=f'{name}.wav', status=d['status'], duration_s=f'{duration:.3f}',
                          segments=len(segs), **times(start, end),
                          timing='TEC/journal anchors (sg_drift)' if segs else 'speed only, no GET',
                          accuracy=f"held-out MAE {fit['cv_mae_s']} s" if segs and 'cv_mae_s' in fit else '',
                          note=d.get('note', '')))
        for k, s in enumerate(segs):
            c = s['get_equals_output_plus_s']
            out_end = duration if k == len(segs) - 1 else s['output_end_s']
            segments.append(dict(tape=name, segment=s['segment'], boundary=s['boundary'],
                                 file_start_s=f"{s['output_start_s']:.3f}", file_end_s=f'{out_end:.3f}',
                                 **times(s['output_start_s'] + c, out_end + c), anchors=s['anchors']))
    return tapes, segments


def nara_rows(folder):
    tapes, segments = [], []
    for record in sorted(folder.glob('*/*.json')):
        d = json.loads(record.read_text(encoding='utf-8'))
        duration, segs = d['output_duration_s'], d['segments']
        files = sorted(o['file'] for o in d['outputs'].values())
        start = segs[0]['get_equals_output_plus_s']
        end = duration + segs[-1]['get_equals_output_plus_s']
        rms = max(s['residual_rms_ms'] for s in segs)
        tapes.append(dict(tape=d['tape'], files=', '.join(files), status='timecode', duration_s=f'{duration:.3f}',
                          segments=len(segs), **times(start, end), timing='IRIG-B time code',
                          accuracy=f'map residual rms {rms} ms; time code on {d["timecode_coverage_share"]:.1%}',
                          note=' '.join(d.get('caveats', []))))
        for i, s in enumerate(segs):
            c = s['get_equals_output_plus_s']
            out_end = duration if i == len(segs) - 1 else s['output_end_s']
            segments.append(dict(tape=d['tape'], segment=i, file_start_s=f"{s['output_start_s']:.3f}",
                                 file_end_s=f'{out_end:.3f}', **times(s['output_start_s'] + c, out_end + c),
                                 timecode_get_first=s['get_first'], timecode_get_last=s['get_last'],
                                 untimed_before_s=s['untimed_before_s'], untimed_after_s=s['untimed_after_s']))
    return tapes, segments


def tsv(path, rows):
    keys = list(rows[0])
    lines = ['\t'.join(keys)] + ['\t'.join(str(r[k]) for k in keys) for r in rows]
    path.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))


def table(rows, keys):
    out = ['| ' + ' | '.join(keys) + ' |', '|' + '---|' * len(keys)]
    out += ['| ' + ' | '.join(str(r[k]).replace('|', '/') for k in keys) + ' |' for r in rows]
    return '\n'.join(out)


def markdown(path, title, intro, tapes, segments, segment_keys):
    text = '\n\n'.join([
        f'# {title}', intro,
        'GET is ground elapsed time from range zero, 1971-07-26 13:34:00 UTC. UTC = range zero + GET. '
        'Start and end are the first and last sample of the retimed WAV. Within a segment, '
        'GET = file seconds + the segment constant. A new segment starts where the recorder '
        'stopped, so GET jumps forward there.',
        f'Written {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M} UTC from the JSON record beside each WAV. '
        'The same data is in `manifest.tsv` and `segments.tsv`.',
        '## Tapes',
        table(tapes, ['tape', 'status', 'duration_s', 'segments', 'get_start', 'get_end', 'utc_start', 'utc_end', 'accuracy']),
        '## Segments',
        table(segments, segment_keys),
    ])
    path.write_bytes((text + '\n').encode('utf-8'))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('--audio-root', type=Path, default=AUDIO)
    args = p.parse_args(argv)
    ia = args.audio_root / 'internet_archive_retimed'
    tapes, segments = ia_rows(ia)
    tsv(ia / 'manifest.tsv', tapes)
    tsv(ia / 'segments.tsv', segments)
    markdown(ia / 'manifest.md', 'Internet Archive SG reels, retimed to GET',
             'Each reel is respeeded by its drift map (`MISSION_DATA/15/catalog/sg_drift`) and placed on GET by TEC and '
             'journal anchors. Reels 567-AAA and 568-AAA have no usable anchors: they are speed corrected '
             'only and have no GET.', tapes, segments,
             ['tape', 'segment', 'boundary', 'file_start_s', 'file_end_s', 'get_start', 'get_end', 'utc_start', 'utc_end', 'anchors'])
    nara = args.audio_root / 'nara_retimed'
    tapes_n, segments_n = nara_rows(nara)
    tsv(nara / 'manifest.tsv', tapes_n)
    tsv(nara / 'segments.tsv', segments_n)
    markdown(nara / 'manifest.md', 'NARA flight tapes, retimed to GET',
             'Each tape is respeeded from its IRIG-B time code. The four tracks and the mix of a tape share '
             'one timeline, so the times apply to every file in the folder. Outside the time-coded span '
             '(`untimed_before_s`, `untimed_after_s`) GET is extended at the edge rate.', tapes_n, segments_n,
             ['tape', 'segment', 'file_start_s', 'file_end_s', 'get_start', 'get_end', 'utc_start', 'utc_end',
              'timecode_get_first', 'timecode_get_last', 'untimed_before_s', 'untimed_after_s'])
    print(f'IA: {len(tapes)} reels, {len(segments)} segments -> {ia}')
    print(f'NARA: {len(tapes_n)} tapes, {len(segments_n)} segments -> {nara}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
