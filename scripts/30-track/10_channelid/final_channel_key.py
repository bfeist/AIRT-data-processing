"""Index the published 30-track WAVs using the saved stage-10 per-tape maps."""
import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from channelid_report import parse_filename
from flutter_plan_store import planning_lock

KEY = 'tape_channel_key.tsv'
COLUMNS = ('tape', 'head', 'delivered_channel', 'original_filename_label', 'mapped_track',
           'mapped_channel_name', 'confidence', 'posterior', 'final_wav', 'concatenated_source_wav')


def key_rows(final_root, maps):
    for tape in sorted(final_root.glob('A15_T*')):
        wavs = sorted(tape.glob('CH[0-9][0-9]/normalized.wav'))
        if not wavs:
            continue
        path = maps / (tape.name + '.json')
        record = json.loads(path.read_bytes())
        if (record['version'], record['shared']['grouping'], record['tape']) != (
                'channelid-shared-v2', 'tape', tape.name):
            raise ValueError(f'Expected a stage-10 v2 per-tape map for {tape.name} in {path}')
        for wav in wavs:
            folder = wav.parent.name
            number = int(folder[2:])
            channel = record['channels'].get(str(number))
            if channel is None:
                raise ValueError(f'Missing stage-10 entry for {tape.name}/{folder} in {path}')
            source = channel['source_filename']
            identity = parse_filename(source)
            if (not identity or 'A15_' + identity['tape'] != tape.name or
                    (identity['head'], identity['channel'], identity['label']) !=
                    (record['head'], number, channel['delivered_label'])):
                raise ValueError(f'Source filename disagrees with map for {tape.name}/{folder}: {source}')
            track = channel['true_channel']
            yield (tape.name, record['head'], folder, identity['label'],
                   f'CH{track:02d}' if track is not None else 'No track', channel['true_label'],
                   channel['confidence'], channel['posterior'], wav.relative_to(final_root).as_posix(), source)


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
