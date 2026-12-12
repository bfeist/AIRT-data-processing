"""Inspect Hansen audio ZIP directories or ingest one tape into a new stage-01 folder."""

import argparse
import hashlib
import json
import re
import shutil
import tempfile
import wave
import zipfile
import zlib
from collections import defaultdict
from importlib import import_module
from pathlib import Path

stage01 = import_module("01_concatenate")
ARCHIVE = re.compile(r"Hansen-Audio-((?:A|GT?)[0-9]+_T[0-9]+)\.zip", re.I)
TRACK = re.compile(r"((?:A|GT?)[0-9]+_T[0-9]+)_(HR[12][UL])_CH([0-9]{1,2})_([A-Z0-9_ -]+)", re.I)


def inventory(archive, tape):
    groups = defaultdict(list)
    heads = set()
    for info in archive.infolist():
        if not info.filename.lower().endswith(".wav"):
            continue
        name = Path(info.filename).name
        match = stage01.FRAGMENT_NAME.fullmatch(name)
        track = match and TRACK.fullmatch(match["base"])
        if not track or track[1].upper() != tape or not match["number"]:
            raise ValueError(f"unexpected fragment {name}")
        heads.add(track[2].upper())
        channel = int(track[3])
        if not 1 <= channel <= 30 or info.file_size <= 44 or info.flag_bits & 1:
            raise ValueError(f"unsupported channel or WAV member {name}")
        for clock in (match["start"], match["end"]):
            day, hour, minute, second = map(int, clock.split("-"))
            # Hansen writes 139-24-21-00 immediately before 140-00-21-00.
            # Stage 01 checks adjacency in seconds while retaining both labels.
            if not (1 <= day <= 366 and hour <= 24 and minute < 60 and second < 60):
                raise ValueError(f"invalid clock {clock} in {name}")
        groups[channel].append((int(match["number"]), info))
    if len(heads) != 1:
        raise ValueError("expected one recorder/head and at least one WAV")
    outputs = {}
    ranges = []
    for channel, parts in sorted(groups.items()):
        parts.sort(key=lambda part: part[0])
        if [n for n, _ in parts] != list(range(len(parts))):
            indices = [n for n, _ in parts]
            missing = sorted(set(range(min(indices[-1], 1000))) - set(indices))
            raise ValueError(f"CH{channel:02} missing or duplicate fragment index, "
                             f"first missing indices {missing[:5]}")
        paths = [Path(info.filename) for _, info in parts]
        bases = {stage01.extract_base_name(path.name) for path in paths}
        if len(bases) != 1:
            raise ValueError(f"CH{channel:02} inconsistent names")
        span = stage01.fragment_time_range(paths)
        ranges.append(span)
        base = bases.pop()
        # Downstream head recognition is case-sensitive (A8_T194 uses HR2l).
        base = re.sub(r"_HR[12][UL]_", lambda m: m[0].upper(), base, count=1, flags=re.I)
        outputs[f"{base}_{span}.wav"] = [info for _, info in parts]
    return outputs, stage01.tape_time_range(ranges, 2)


def render(archive, parts, target):
    sources = []
    with wave.open(str(target), "wb") as out:
        out.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        for info in parts:
            with archive.open(info) as stream, wave.open(stream) as wav:
                frames = wav.getnframes()
                if wav.getparams()[:3] != (1, 2, 8000) or not frames:
                    raise ValueError(f"expected mono 8 kHz PCM16 in {info.filename}")
                remaining = frames
                while remaining:
                    count = min(remaining, 65536)
                    data = wav.readframes(count)
                    if len(data) != 2 * count:
                        raise ValueError(f"short audio in {info.filename}")
                    out.writeframesraw(data)
                    remaining -= count
                # Force the ZIP CRC check even for WAVs with trailing metadata.
                while stream.read(65536):
                    pass
            sources.append(dict(member=info.filename, bytes=info.file_size, crc32=f"{info.CRC:08x}", frames=frames))
    match = stage01.FRAGMENT_NAME.fullmatch(target.name)
    duration = stage01.timestamp_seconds(match["end"]) - stage01.timestamp_seconds(match["start"])
    if abs(sum(row["frames"] for row in sources) / 8000 - duration) > 1:
        raise ValueError(f"audio duration disagrees with filename range for {target.name}")
    digest = hashlib.sha256()
    with target.open("rb") as result:
        for chunk in iter(lambda: result.read(1024 * 1024), b""):
            digest.update(chunk)
    return dict(sha256=digest.hexdigest(), sources=sources)


def inspect_zip(path, root=None):
    match = ARCHIVE.fullmatch(path.name)
    if not match:
        raise ValueError("expected Hansen-Audio-<mission>_T<tape>.zip")
    tape = match[1].upper()
    before = path.stat()
    with zipfile.ZipFile(path) as archive:
        outputs, span = inventory(archive, tape)
        size = sum(info.file_size for parts in outputs.values() for info in parts)
        print(f"{tape}  {len(outputs)} channels  {size / 2**30:.2f} GiB  "
              f"{span or 'different channel endpoints'}", flush=True)
        if root is None:
            return
        destination = root / tape
        root.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise FileExistsError(f"refusing to replace {destination}")
        if shutil.disk_usage(root).free < size + 2**30:
            raise ValueError("insufficient space for originals and 1 GiB margin")
        with tempfile.TemporaryDirectory(dir=root, prefix=".ingest-") as scratch:
            pending = Path(scratch) / tape
            pending.mkdir()
            records = {}
            for name, parts in outputs.items():
                records[name] = render(archive, parts, pending / name)
            after = path.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError("ZIP changed during ingest")
            if span:
                (pending / f".timerange-{span}").touch()
            manifest = dict(zip=str(path.resolve()), bytes=before.st_size,
                            mtime_ns=before.st_mtime_ns, outputs=records)
            (pending / "ingest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                                 encoding="utf-8", newline="\n")
            pending.rename(destination)
            print(f"Created {destination}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--originals", type=Path, help="write concatenated WAVs for a single ZIP")
    parser.add_argument('--metadata-root', type=Path)
    parser.add_argument('--records', type=Path, action='append', default=[])
    args = parser.parse_args()
    if args.metadata_root and not args.originals:
        parser.error('--metadata-root requires --originals')
    paths = [args.source]
    if args.source.is_dir():
        if args.originals:
            parser.error("select one ZIP to ingest")
        paths = sorted(args.source.glob("Hansen-Audio-*.zip"))
        if not paths:
            parser.error("no Hansen audio ZIPs")
    held = 0
    for path in paths:
        try:
            inspect_zip(path, args.originals)
            if args.metadata_root:
                import sys
                sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
                from _bootstrap import install
                install()
                from tape_metadata import Tape
                tape = ARCHIVE.fullmatch(path.name)[1].upper()
                Tape(args.metadata_root, tape).ingest(args.originals/tape, [path, *args.records])
        except (OSError, EOFError, ValueError, zipfile.BadZipFile, wave.Error, zlib.error,
                NotImplementedError) as error:
            print(f"HOLD {path.name}  {error}")
            held += 1
    print(f"{len(paths)} inspected, {held} held")
    return 2 if held else 0


if __name__ == "__main__":
    raise SystemExit(main())
