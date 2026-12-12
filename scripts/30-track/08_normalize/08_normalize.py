"""Finalize 07b channels with residual hum reduction, speech clarity EQ and one speech gain.

Run --all-tapes --all-channels on Proprius for the two-host queue, or --dashboard to watch it.
Delivery WAVs are named with the tape, mapped channel and original folder under F:/Apollo_15_30-Track/final.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _bootstrap import install
install()

import argparse
import hashlib
import json
import os
import re
import time

import final_delivery
from final_channel_key import delivery_name, load_tape_map, publish_key
from head_rows import CHANNEL_MAPS
import retime_cluster as cluster
from retime_dashboard import Dashboard
from rich.live import Live
from sg_inputs import TAPE_DATA
from flutter_plan_store import planning_lock
from speech_normalization import DEFAULT_NORMALIZED_ROOT, Settings

DEFAULT_RETIMED_ROOT = TAPE_DATA / 'retimed'


def resolve_source(path, require_complete=False):
    path = Path(path)
    if path.is_dir():
        choices = [path/name for name in ('deflutter.wav', 'retimed.wav') if (path/name).is_file()]
        if not choices:
            choices = list(path.glob('*.wav'))
        if len(choices) != 1:
            raise ValueError(f'Select one WAV explicitly: {path}')
        path = choices[0]
    timing = 'irig' in path.name.lower()
    metadata = path.parent/('retime.json' if path.name == 'retimed.wav' else 'review.json')
    if require_complete and not metadata.is_file():
        raise ValueError(f'Missing completed stage manifest: {metadata}')
    if metadata.is_file():
        saved = json.loads(metadata.read_text(encoding='utf-8'))
        if saved.get('status') != 'complete':
            raise ValueError(f'Input stage is incomplete: {metadata}')
        origin = saved.get('source', {})
        timing |= origin.get('role') == 'timing_only' or 'irig' in str(origin.get('path', '')).lower()
    return path, timing


def prepare_tape(tape, args, log=print):
    folders = sorted((args.input_root / tape).glob('CH[0-9][0-9]'))
    if not folders:
        raise ValueError(f'No retimed channels for {tape}')
    channel_map = load_tape_map(tape, args.maps)
    return None, [(folder / 'retimed.wav', args.output_root / tape / folder.name,
                   dict(args.options, output_name=delivery_name(channel_map, folder.name)))
                  for folder in folders]


def archive(args):
    if args.tapes:
        names = args.tapes.split(',')
        if not all(re.fullmatch(r'(?:A|GT?)[0-9]+_T[0-9]+', t) for t in names):
            raise ValueError('--tapes requires comma-separated canonical tape names')
    else:
        names = cluster.tapes_of(args)
    names = [t for t in names if t not in args.exclude_tape]
    if not names:
        raise ValueError('No retimed tapes selected')
    args.tapes = ','.join(names)
    # run_stream owns scratch/<tape> and clears it on retry. Always give it a private subtree.
    args.scratch = (args.scratch or (Path('F:/Apollo_15_30-Track/work') if os.name == 'nt'
                                     else Path(cluster.GENUS['scratch']).parent)) / 'final-delivery-scratch'
    edition = cluster.linux_path(args.output_root.resolve())
    args.scratch /= hashlib.sha256(edition.encode()).hexdigest()[:16]
    roots = [p.resolve() for p in (args.input_root, args.output_root, args.scratch)]
    if any(a in (b, *b.parents) for a in roots for b in roots if a is not b):
        raise ValueError('Input, final output and scratch must be separate directories')
    if min(args.workers, args.genus_workers) < 1:
        raise ValueError('Both worker counts must be positive')
    # F: is independent of the D: source disk. Publish while the next channel stages.
    stream = dict(render=final_delivery.render, check_complete=final_delivery.matching, publish_under_lock=False)
    if args.queue_worker:
        return cluster.run(args, prepare_tape, TAPE_DATA, **stream)
    with planning_lock(args.output_root / '.coordinator'):
        queue = cluster.TapeQueue(args.output_root)
        for tape in names:
            if queue.state(tape) == 'done':
                _, jobs = prepare_tape(tape, args)
                if not all(final_delivery.matching(dest, src, opts) for src, dest, opts in jobs):
                    (queue.root / (tape + '.done')).unlink()
        result = cluster.run(args, prepare_tape, TAPE_DATA, **stream)
        if result == 0:
            print(publish_key(args.output_root, args.maps))
        return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input', type=Path, help='One mono WAV or completed channel folder')
    p.add_argument('--output', type=Path, help='New destination for one channel')
    p.add_argument('--maps', type=Path, default=CHANNEL_MAPS)
    p.add_argument('--input-root', type=Path, default=DEFAULT_RETIMED_ROOT, help='Retimed channels (07b); or the 05b root')
    p.add_argument('--output-root', type=Path, default=DEFAULT_NORMALIZED_ROOT)
    tapes = p.add_mutually_exclusive_group()
    tapes.add_argument('--tape')
    tapes.add_argument('--all-tapes', action='store_true')
    channels = p.add_mutually_exclusive_group()
    channels.add_argument('--channel', type=int)
    channels.add_argument('--all-channels', action='store_true')
    p.add_argument('--exclude-tape', action='append', default=[])
    p.add_argument('--dry-run', action='store_true', help='Measure and print proposed gain; write nothing')
    p.add_argument('--timing-only', action='store_true', help='Explicitly bypass speech gain and peak limiting')
    defaults = Settings()
    for name, value in vars(defaults).items():
        help_text = 'Optional limit; disabled by default' if name in {'max_boost_db', 'max_noise_dbfs'} else None
        p.add_argument('--'+name.replace('_', '-'), type=float, default=value, help=help_text)
    p.add_argument('--max-reduction-db', type=float, default=6., help='Maximum historical hum reduction in dB')
    p.add_argument('--presence-db', type=float, default=3., help='Maximum speech presence lift in dB')
    p.add_argument('--scratch', type=Path)
    p.add_argument('--workers', type=int, default=8)
    p.add_argument('--dashboard', action='store_true', help='Watch final delivery progress from either host')
    cluster.add_arguments(p)
    p.set_defaults(cluster_stage=cluster.FINAL, genus_scratch='/home/bfeist/.local/share/apollo15-final')
    args = p.parse_args(argv)
    if args.stop:
        return cluster.request_stop(args)
    if args.dashboard:
        board = Dashboard(args.input_root, args.output_root, all_tapes=args.all_tapes, stage=cluster.FINAL)
        try:
            with Live(get_renderable=board.render, refresh_per_second=.5):
                while True:
                    time.sleep(1)
        except KeyboardInterrupt:
            return 0
    try:
        settings = Settings(**{name:getattr(args, name) for name in vars(defaults)})
        settings.validate()
        args.options = dict(settings=settings, hum_db=args.max_reduction_db, presence_db=args.presence_db,
                            timing_only=args.timing_only)
        if not (0 <= args.max_reduction_db <= 10 and 0 <= args.presence_db <= 3):
            p.error('Hum reduction must be 0-10 dB and presence must be 0-3 dB')
        if args.all_tapes and args.all_channels and not args.dry_run and not args.input:
            if args.output:
                p.error('Batch output uses --output-root')
            # Older comparison commands can still normalize an explicit 05b archive.
            if args.queue_worker or args.tapes or not any(args.input_root.glob('[AG]*_T[0-9]*/CH*/deflutter.wav')):
                return archive(args)
        if args.queue_worker or args.tapes:
            p.error('--queue-worker and --tapes require the all-tape archive render')
        if args.channel is not None and not 1 <= args.channel <= 30:
            p.error('--channel must be 1-30')
        if any(Path(t).name != t or t in {'.', '..'} for t in [*args.exclude_tape, *([args.tape] if args.tape else [])]):
            p.error('Tape must be a simple folder name')
        if args.input:
            if not args.output or args.tape or args.all_tapes or args.channel or args.all_channels or args.exclude_tape:
                p.error('--input requires --output and no tape/channel selectors')
            jobs = [(args.input, args.output, False)]
        else:
            if not (args.tape or args.all_tapes) or not (args.channel or args.all_channels):
                p.error('Use --input/--output or select tapes and channels')
            if args.output and (args.all_tapes or args.all_channels):
                p.error('Batch output uses --output-root')
            if args.exclude_tape and not args.all_tapes:
                p.error('--exclude-tape requires --all-tapes')
            folders = sorted(args.input_root.glob('[AG]*_T[0-9]*')) if args.all_tapes else [args.input_root/args.tape]
            jobs = []
            for folder in folders:
                if folder.name in args.exclude_tape:
                    continue
                sources = sorted(folder.glob('CH[0-9][0-9]')) if args.all_channels else [folder/f'CH{args.channel:02d}']
                for source in sources:
                    jobs.append((source, args.output or args.output_root/folder.name/source.name, True))
            if not jobs:
                raise ValueError('No input channels found')
        failures = []
        maps = {}
        for source, output, complete in jobs:
            try:
                source, timing = resolve_source(source, complete)
                options = dict(args.options, timing_only=args.timing_only or timing)
                tape, folder = source.parent.parent.name, source.parent.name
                if re.fullmatch(r'(?:A|GT?)[0-9]+_T[0-9]+', tape) and re.fullmatch(r'CH[0-9]{2}', folder):
                    if tape not in maps:
                        maps[tape] = load_tape_map(tape, args.maps)
                    options['output_name'] = delivery_name(maps[tape], folder)
                result = final_delivery.finalize(source, output, **options, dry_run=args.dry_run, scratch=args.scratch)
                analysis = result['analysis']
                print(json.dumps(dict(source=str(source), output=str(output), status=result['status'],
                    reason=analysis['reason'], gain_db=analysis['gain_db'],
                    speech_seconds=analysis['speech_seconds'], speech_level_dbfs=analysis['speech_level_dbfs'],
                    noise_level_dbfs=analysis['noise_level_dbfs'])), flush=True)
            except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
                failures.append(f'{source}: {error}')
                print(f'FAILED {failures[-1]}', file=sys.stderr, flush=True)
        if failures:
            raise ValueError('; '.join(failures))
        if not (args.input or args.output or args.dry_run):
            print(publish_key(args.output_root, args.maps))
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        p.error(str(error))


if __name__ == '__main__':
    sys.exit(main())
