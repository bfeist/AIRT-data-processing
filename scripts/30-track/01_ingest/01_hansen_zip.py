"""Inspect Hansen audio ZIP directories or ingest one tape into a new stage-01 folder."""

import argparse
import csv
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

stage01 = import_module("01a_concatenate")
ARCHIVE = re.compile(r"Hansen-Audio-((?:A|GT?)[0-9]+_T[0-9]+)\.zip", re.I)
TRACK = re.compile(r"((?:A|GT?)[0-9]+_T[0-9]+)_(HR[12][UL])_CH([0-9]{1,2})_([A-Z0-9_ -]+)", re.I)


GAP_FIELDS = "zip tape channel missing_indices start end frames expected_member previous_member next_member".split()
MISSIONS = Path(__file__).resolve().parents[3] / "MISSION_DATA"


def reviewed_names(archive, tape):
    """Bind a nominal reel label to exactly one reviewed delivery."""
    apollo = re.fullmatch(r"A(\d+)_T\d+", tape)
    if not apollo:
        return None
    path = MISSIONS / apollo[1] / "catalog" / f"{tape}-ingest.json"
    if not path.is_file():
        return None
    review = json.loads(path.read_text(encoding="utf8"))
    members = sorted(f"{i.filename}\t{i.file_size}\t{i.CRC:08x}\n"
                     for i in archive.infolist() if i.filename.lower().endswith(".wav"))
    if (review["tape"] != tape or not review["source"] or not re.fullmatch(r"HR[12][UL]", review["head"])
            or not re.fullmatch(r"\d{3}-(?:[01]\d|2[0-3])-[0-5]\d-[0-5]\d", review["nominal_start"])
            or not 1 <= int(review["nominal_start"][:3]) <= 366
            or hashlib.sha256("".join(members).encode()).hexdigest() != review["members_sha256"]):
        raise ValueError(f"Check reviewed ZIP members and reel label in {path}")
    return review


def inventory(archive, tape, gaps=None, *, unassigned=None):
    review = reviewed_names(archive, tape)
    extra = review and review.get("unassigned_base")
    if extra and extra != f"{tape}_{review['head']}_":
        raise ValueError(f"Invalid unassigned stream for {tape}")
    if gaps is None:
        gaps = []
    groups = defaultdict(list)
    heads = set()
    for info in archive.infolist():
        if not info.filename.lower().endswith(".wav"):
            continue
        name = Path(info.filename).name
        match = stage01.FRAGMENT_NAME.fullmatch(name)
        track = match and TRACK.fullmatch(match["base"])
        if not match or not match["number"]:
            raise ValueError(f"unexpected fragment {name}")
        if track and track[1].upper() == tape and 1 <= int(track[3]) <= 30:
            heads.add(track[2].upper())
            channel = int(track[3])
        elif extra and match["base"] == extra:
            # Internal grouping only. Never emit a channel 0 WAV or use it for timing.
            channel = 0
        else:
            raise ValueError(f"unexpected fragment {name}")
        if info.file_size <= 44 or info.flag_bits & 1:
            raise ValueError(f"unsupported channel or WAV member {name}")
        for clock in (match["start"], match["end"]):
            day, hour, minute, second = map(int, clock.split("-"))
            # Hansen writes 139-24-21-00 immediately before 140-00-21-00.
            # Stage 01 checks adjacency in seconds while retaining both labels.
            if not (1 <= day <= 366 and (hour <= 24 or review is not None) and minute < 60 and second < 60):
                raise ValueError(f"invalid clock {clock} in {name}")
        groups[channel].append((int(match["number"]), info))
    if extra and (set(groups) != set(range(31)) or heads != {review["head"]}):
        raise ValueError(f"Expected all 30 channels and one unassigned stream for {tape}")
    if len(heads) != 1:
        raise ValueError("expected one recorder/head and at least one WAV")
    head = review["head"] if review else heads.pop()
    outputs = {}
    ranges = []
    for channel, parts in sorted(groups.items()):
        parts.sort(key=lambda part: part[0])
        paths = [Path(info.filename) for _, info in parts]
        bases = {stage01.extract_base_name(path.name) for path in paths}
        if len(bases) != 1:
            raise ValueError(f"CH{channel:02} inconsistent names")
        matches = [stage01.FRAGMENT_NAME.fullmatch(p.name) for p in paths]
        seconds = stage01.timestamp_seconds
        first = matches[0]["start"]
        if parts[0][0]:
            # A missing prefix needs independent evidence of the start clock.
            starts = set()
            for other in groups.values():
                peer = dict(other)
                index = parts[0][0]
                if 0 in peer and index in peer:
                    clock = stage01.FRAGMENT_NAME.fullmatch(Path(peer[index].filename).name)
                    if seconds(clock["start"]) == seconds(first):
                        starts.add(stage01.FRAGMENT_NAME.fullmatch(Path(peer[0].filename).name)["start"])
            if len(starts) != 1:
                raise ValueError(f"CH{channel:02} missing prefix before {parts[0][0]}, unknown start")
            first = starts.pop()
        previous, end, member = -1, first, ""
        for (number, info), match in zip(parts, matches):
            start = match["start"]
            gap = seconds(start) - seconds(end)
            if number <= previous or gap < 0 or seconds(match["end"]) <= seconds(start):
                raise ValueError(f"duplicate index, overlap or reversed clock at {info.filename}")
            missing = number - previous - 1
            if missing and not gap:
                raise ValueError(f"missing index without a measurable gap at {info.filename}")
            if gap:
                indices = str(previous + 1) if missing == 1 else (
                    f"{previous + 1}-{number - 1}" if missing else "clock gap")
                expected = f"{match['base']}_{end}_{start}-{previous + 1}.wav" if missing == 1 else ""
                gaps.append(dict(zip=Path(archive.filename).name, tape=tape, channel=channel,
                                 missing_indices=indices, start=end, end=start, frames=gap * 8000,
                                 expected_member=expected, previous_member=member, next_member=info.filename))
            previous, end, member = number, match["end"], info.filename
        duration = seconds(end) - seconds(first)
        if duration * 16000 > 0xFFFFFFFF - 36:
            raise ValueError(f"CH{channel:02} exceeds RIFF size limit")
        base = bases.pop()
        # Downstream head recognition is case-sensitive (A8_T194 uses HR2l).
        base = re.sub(r"_HR[12][UL]_", f"_{head}_", base, count=1, flags=re.I)
        if review:
            # Check joins in the delivered coordinates above. Only the working
            # name changes. Source member paths and frame counts stay intact.
            if first != review["delivered_start"] or gaps:
                raise ValueError(f"Check reviewed start and joins for {tape}")
            if channel == 0:
                if unassigned is not None:
                    unassigned.extend(info for _, info in parts)
                continue
            first = review["nominal_start"]
            day, rest = divmod(seconds(first) + duration, 86400)
            hour, rest = divmod(rest, 3600)
            minute, second = divmod(rest, 60)
            end = f"{day:03}-{hour:02}-{minute:02}-{second:02}"
        span = f"{first}_{end}"
        ranges.append(span)
        outputs[f"{base}_{span}.wav"] = [info for _, info in parts]
    return outputs, stage01.tape_time_range(ranges, 2)


def read_part(archive, info, out=None):
    """Verify the complete member even when its only copy stays in the ZIP."""
    match = stage01.FRAGMENT_NAME.fullmatch(Path(info.filename).name)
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
            if out is not None:
                out.writeframesraw(data)
            remaining -= count
        # Force the ZIP CRC check even for WAVs with trailing metadata.
        while stream.read(65536):
            pass
    return dict(index=int(match["number"]), member=info.filename, bytes=info.file_size,
                crc32=f"{info.CRC:08x}", frames=frames)


def render(archive, parts, target, before):
    sources = []
    with wave.open(str(target), "wb") as out:
        out.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        for info in parts:
            if gap := before.get(info.filename):
                gap["start_frame"] = out.getnframes()
                remaining = gap["frames"]
                while remaining:
                    count = min(remaining, 65536)
                    out.writeframesraw(bytes(2 * count))
                    remaining -= count
                gap["end_frame"] = out.getnframes()
            sources.append(read_part(archive, info, out))
    match = stage01.FRAGMENT_NAME.fullmatch(target.name)
    duration = stage01.timestamp_seconds(match["end"]) - stage01.timestamp_seconds(match["start"])
    if abs(out.getnframes() / 8000 - duration) > 1:
        raise ValueError(f"audio duration disagrees with filename range for {target.name}")
    digest = hashlib.sha256()
    with target.open("rb") as result:
        for chunk in iter(lambda: result.read(1024 * 1024), b""):
            digest.update(chunk)
    return dict(sha256=digest.hexdigest(), sources=sources)


def inspect_zip(path, root=None, report=None, progress=None):
    match = ARCHIVE.fullmatch(path.name)
    if not match:
        raise ValueError("expected Hansen-Audio-<mission>_T<tape>.zip")
    tape = match[1].upper()
    before = path.stat()
    with zipfile.ZipFile(path) as archive:
        gaps = []
        unassigned = []
        outputs, span = inventory(archive, tape, gaps, unassigned=unassigned)
        if unassigned:
            print(f"{tape}  {len(unassigned)} unassigned WAV fragments retained in source ZIP")
        before_member = {g["next_member"]: g for g in gaps}
        if report is not None:
            report.extend(gaps)
        for g in gaps:
            print(f"REPLACE {tape} CH{g['channel']:02} {g['missing_indices']} "
                  f"{g['start']} to {g['end']} ({g['frames'] / 8000:g}s silence)")
        size = sum(info.file_size for parts in outputs.values() for info in parts)
        size += sum(g["frames"] * 2 for g in gaps)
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
                if progress:
                    progress(len(records), len(outputs), name)
                records[name] = render(archive, parts, pending / name, before_member)
            if progress:
                progress(len(records), len(outputs), "verifying originals")
            retained = [read_part(archive, info) for info in unassigned]
            after = path.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError("ZIP changed during ingest")
            if span:
                (pending / f".timerange-{span}").touch()
            manifest = dict(zip=str(path.resolve()), bytes=before.st_size,
                            mtime_ns=before.st_mtime_ns, outputs=records, gaps=gaps)
            if retained:
                manifest["unassigned"] = retained
            (pending / "ingest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                                 encoding="utf-8", newline="\n")
            pending.rename(destination)
            print(f"Created {destination}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="write a TSV of replacement requests from the scan")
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
    report = []
    for path in paths:
        try:
            inspect_zip(path, args.originals, report)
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
    if args.report:
        with args.report.open("x", encoding="utf8", newline="") as out:
            writer = csv.DictWriter(out, GAP_FIELDS, delimiter="\t", lineterminator="\n", extrasaction="ignore")
            writer.writeheader()
            writer.writerows(report)
    print(f"{len(paths)} inspected, {held} held")
    return 2 if held else 0


if __name__ == "__main__":
    raise SystemExit(main())
