"""Index the published 30-track WAVs using the saved stage-10 per-tape maps."""
import argparse
import csv
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from channelid_report import parse_filename
from flutter_plan_store import planning_lock

KEY = 'tape_channel_key.tsv'
COLUMNS = ('tape', 'head', 'delivered_channel', 'original_filename_label', 'mapped_track',
           'mapped_channel_name', 'confidence', 'posterior', 'final_wav', 'concatenated_source_wav')
LEGACY_WAV = 'normalized.wav'
NAMED_DELIVERY_SHA256 = '9a87944359f64ecae853248471495ccb090a2f3518a6152665e2f1a6dd706615'


def load_tape_map(tape, maps):
    path = maps / (tape + '.json')
    if not path.exists() and (maps/tape/'channel-map.json').is_file():
        path = maps/tape/'channel-map.json'
    record = json.loads(path.read_bytes())
    if (record['version'], record['shared']['grouping'], record['tape']) != ('channelid-shared-v2', 'tape', tape):
        raise ValueError(f'Expected a stage-10 v2 per-tape map for {tape} in {path}')
    return record


def mapped_channel(record, folder):
    tape = record['tape']
    number = int(folder[2:])
    channel = record['channels'].get(str(number))
    if channel is None:
        raise ValueError(f'Missing stage-10 entry for {tape}/{folder}')
    source = channel['source_filename']
    identity = parse_filename(source)
    if (not identity or not source.startswith(tape + '_') or
            (identity['head'], identity['channel'], identity['label']) !=
            (record['head'], number, channel['delivered_label'])):
        raise ValueError(f'Source filename disagrees with map for {tape}/{folder}: {source}')
    return channel


def delivery_name(record, folder):
    channel = mapped_channel(record, folder)
    track, label = channel['true_channel'], channel['true_label']
    if track is None:
        mapping = 'unmapped'
    else:
        if not 1 <= track <= 30 or not label or not re.fullmatch(r'[A-Za-z0-9_]+', label):
            raise ValueError(f'Invalid mapped track or label for {record["tape"]}/{folder}: {track}, {label}')
        mapping = f'CH{track:02d}_{label}'
    return f'{record["tape"]}_{mapping}_orig{folder}.wav'


def key_rows(final_root, maps, selected=None):
    for tape in sorted(final_root.glob('[AG]*_T[0-9]*')):
        if selected and tape.name != selected:
            continue
        wavs = sorted(tape.glob('CH[0-9][0-9]/*.wav'))
        if not wavs:
            continue
        record = load_tape_map(tape.name, maps)
        for wav in wavs:
            folder = wav.parent.name
            expected = delivery_name(record, folder)
            if wav.name not in (LEGACY_WAV, expected) or (wav.name == LEGACY_WAV and wav.with_name(expected).exists()):
                raise ValueError(f'Unexpected final WAV for {tape.name}/{folder}: {wav.name}')
            channel = mapped_channel(record, folder)
            track = channel['true_channel']
            yield (tape.name, record['head'], folder, channel['delivered_label'],
                   f'CH{track:02d}' if track is not None else 'No track', channel['true_label'],
                   channel['confidence'], channel['posterior'], wav.relative_to(final_root).as_posix(),
                   channel['source_filename'])


def publish_key(final_root, maps):
    destination = final_root / KEY
    if not final_root.is_dir():
        raise ValueError(f'Final folder does not exist: {final_root}')
    with planning_lock(destination):
        rows = list(key_rows(final_root, maps))
        if not rows:
            raise ValueError(f'No published channels in {final_root}')
        with TemporaryDirectory(dir=final_root) as tmp:
            pending = Path(tmp) / KEY
            with pending.open('w', encoding='utf-8', newline='') as handle:
                writer = csv.writer(handle, delimiter='\t', lineterminator='\n')
                writer.writerow(COLUMNS)
                writer.writerows(rows)
            pending.replace(destination)
    return destination


if __name__ == '__main__':
    from head_rows import CHANNEL_MAPS
    from speech_normalization import DEFAULT_NORMALIZED_ROOT

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-root', type=Path, default=DEFAULT_NORMALIZED_ROOT)
    parser.add_argument('--maps', type=Path, default=CHANNEL_MAPS)
    args = parser.parse_args()
    print(publish_key(args.output_root, args.maps))
