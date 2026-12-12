"""Finalize a retimed channel and publish its verified PCM and provenance together."""
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import soundfile as sf

import final_cleanup
import speech_normalization as speech
from final_channel_key import LEGACY_WAV, NAMED_DELIVERY_SHA256
from flutter_plan_store import planning_lock
from staged_io import note_progress, progress_path

SIDECARS = ('retime.json', 'review.json', 'denoised.json', 'markers.csv', 'timed_transcript.tsv',
            'timed_transcript.json', 'transcript_times.tsv', 'transcript_times.json')
MANIFEST = 'normalization.json'


def metadata(source):
    return {name: (source.parent / name).read_bytes() for name in SIDECARS if (source.parent / name).is_file()}


def fingerprint(blobs):
    return {name: hashlib.sha256(data).hexdigest() for name, data in blobs.items()}


def methods():
    files = [Path(__file__), Path(final_cleanup.__file__), Path(speech.__file__)]
    return fingerprint({p.name: p.read_bytes() for p in files})


def published_name(name):
    return 'source_' + name if name in ('review.json', 'retime.json', 'denoised.json') else name


def timing_channel(source, blobs):
    origin = json.loads(blobs.get('retime.json', blobs.get('review.json', b'{}'))).get('source', {})
    if origin.get('role') == 'timing_only' or 'irig' in (source.name + str(origin.get('path', ''))).lower():
        return True
    rows = source.parents[1] / 'head_rows.json'
    if source.parent.name.startswith('CH') and rows.is_file():
        return json.loads(rows.read_bytes()).get('timecode_channel') == int(source.parent.name[2:])
    return False


def finalize(source, destination, settings=speech.Settings(), *, read_from=None, timing_only=False,
             dry_run=False, hum_db=final_cleanup.HUM_DB, presence_db=final_cleanup.PRESENCE_DB,
             scratch=None, output_name=LEGACY_WAV, progress=lambda text, fraction: None):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if Path(output_name).name != output_name or Path(output_name).suffix != '.wav':
        raise ValueError(f'Expected a WAV filename: {output_name}')
    if destination in source.parents or source.parent in (destination, *destination.parents):
        raise ValueError('Final output overlaps the source')
    if destination.exists() and any(destination.iterdir()):
        raise ValueError(f'Existing output is immutable: {destination}')
    settings.validate()
    if not (0 <= hum_db <= 10 and 0 <= presence_db <= 3):
        raise ValueError('Hum cap must be 0–10 dB and speech presence 0–3 dB')
    binding = speech.signature(source)
    blobs = metadata(source)
    retime = json.loads(blobs.get('retime.json', b'{}'))
    if source.name == 'retimed.wav' and (retime.get('status') != 'complete' or not retime.get('audio')):
        raise ValueError(f'Missing completed 07b record for {source}')
    timing_only = timing_only or timing_channel(source, blobs)
    local = Path(read_from) if read_from else source
    # The private directory holds float working audio and the complete output until publication.
    if scratch:
        Path(scratch).mkdir(parents=True, exist_ok=True)
    if not dry_run:
        destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch or (None if dry_run else destination.parent)) as tmp:
        temp = Path(tmp)
        work = local
        resampling = dict(applied=False)
        if binding['sample_rate'] != speech.DELIVERY_RATE:
            work = temp / 'at_8k.wav'
            resampling = speech.resample_file(local, work, progress=lambda _: None)
        cleaned = temp / 'cleaned.wav'
        expected = retime.get('audio', {})
        cuts = retime.get('output_join_frames', [])
        if timing_only:
            cleanup = dict(bypass='timing_only')
        else:
            cleanup = final_cleanup.clean(work, cleaned, cuts, hum_db, presence_db,
                                          lambda label, frac: progress(label, .50 * frac))
            work = cleaned
        progress('Measuring speech and headroom', .50)
        minutes = sf.info(work).duration / 60

        def measurement(message):
            if message.startswith('Measured '):
                progress('Measuring speech and headroom', .50 + .26 * min(1., float(message.split()[1]) / minutes))
            elif message.startswith('Encoding '):
                progress('Encoding PCM', .76 + .20 * float(message.split()[1]))
        # Publish by directory rename on the destination volume, including with external scratch.
        with TemporaryDirectory(dir=None if dry_run else destination.parent) as publish_tmp:
            out = Path(publish_tmp) / 'channel'
            record = speech.normalize(work, out, settings, dry_run=dry_run, timing_only=timing_only,
                                      timed_words=blobs.get('timed_transcript.tsv', b'') if retime else None,
                                      progress=measurement)
            measured = record['analysis']['source']
            sha = cleanup.get('decoded_float32_sha256', measured['decoded_float32_sha256'])
            if expected and (expected['sample_rate'], expected['frames'], expected['decoded_float32_sha256']) != (
                    binding['sample_rate'], binding['frames'], sha):
                raise ValueError('07b audio differs from its completed retime record')
            if speech.signature(source) != binding or metadata(source) != blobs:
                raise ValueError('Source audio or metadata changed during finalization')
            measured['path'] = 'cleaned float working audio' if not timing_only else str(source)
            record.update(stage='07c/08', input=binding, cleanup=cleanup, timing_only=timing_only,
                          resampling=resampling, source_metadata=fingerprint(blobs), methods=methods(),
                          output_join_frames=cuts)
            if binding['sample_rate'] == speech.DELIVERY_RATE:
                record['input']['decoded_float32_sha256'] = sha
            if not dry_run:
                if output_name != LEGACY_WAV:
                    (out / LEGACY_WAV).rename(out / output_name)
                    record['output']['file'] = output_name
                for name, data in blobs.items():
                    (out / published_name(name)).write_bytes(data)
                speech.write_json(out / MANIFEST, record)
                with planning_lock(destination):
                    if destination.exists():
                        destination.rmdir()  # only succeeds for an empty directory
                    out.rename(destination)
            return record


def matching(destination, source, options):
    if not destination.exists() or not any(destination.iterdir()):
        return False
    record = json.loads((destination / MANIFEST).read_bytes())
    binding = speech.signature(source)
    blobs = metadata(source)
    output_name = record['output']['file']
    if output_name != options.get('output_name', LEGACY_WAV):
        raise ValueError(f'Final WAV name differs from the active channel map: {destination / output_name}')
    info = sf.info(destination / output_name)
    if (record.get('stage') == '07c/08' and record.get('status') == 'complete'
            and methods_match(record.get('methods'))
            and record.get('source_metadata') == fingerprint(blobs)
            and all(record['input'][k] == binding[k] for k in ('bytes', 'mtime_ns', 'frames', 'sample_rate'))
            and all((destination / published_name(k)).read_bytes() == v for k, v in blobs.items())
            and record['analysis']['settings'] == asdict(options['settings'])
            and record['timing_only'] == (options['timing_only'] or timing_channel(source, blobs))
            and (record['timing_only'] or (record['cleanup']['hum_cap_db'], record['cleanup']['presence_cap_db'])
                 == (options['hum_db'], options['presence_db']))
            and (info.frames, info.samplerate, info.channels, info.subtype)
            == (record['output']['frames'], speech.DELIVERY_RATE, 1, 'PCM_16')):
        return True
    raise ValueError(f'Final output differs from current input or settings: {destination}. Use a new output root.')


def methods_match(saved):
    current = methods()
    # The naming migration reuses verified PCM from this exact audio implementation.
    return saved == current or (current['final_delivery.py'] == NAMED_DELIVERY_SHA256 and saved == {
        **current, 'final_delivery.py': 'c6c57392879722aa63cb6e1d895a576878c7a53ca044958da55fef7a567a8bef'})


def render(job):
    source, local, out, _, options = job
    report = finalize(source, out, read_from=local, **options,
                      progress=lambda label, frac: note_progress(progress_path(out), label, 100 * frac))
    return [f"{report['output']['frames']} verified PCM frames, gain {report['analysis']['gain_db']:.2f} dB"]
