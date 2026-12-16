"""Stage the Apollo 15 SG programme. See README.md for timing and rebuild inputs."""

import argparse
import csv
import hashlib
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from sg_replay import CACHE, HERE

ROOT = Path("N:/Projects/Apollo")
AUDIO = ROOT / "Mission Data/Apollo 15/Audio"
MEDIA = ROOT / "media.apolloinrealtime.org/A15/SG_audio"
CATALOG = HERE / "MISSION_DATA/15/catalog/sg_web"


def sources(audio):
    for kind in ("internet_archive", "nara"):
        folder = audio / (kind + "_retimed")
        with (folder / "manifest.tsv").open(encoding="utf-8") as table:
            for row in csv.DictReader(table, delimiter="\t"):
                if row["get_start"]:
                    tape = row["tape"]
                    name = tape[-7:] + ("_mix" if kind == "nara" else "") + ".wav"
                    yield tape, folder / tape / name, float(row["duration_s"])


def prepare(item, cache=CACHE):
    tape, wav, duration = item
    pcm = cache / (tape + ".s16")
    if not pcm.exists() or pcm.stat().st_mtime_ns < wav.stat().st_mtime_ns:
        temp = pcm.with_suffix(".part")
        # Stage one large sequential read at a time on the archive.
        with TemporaryDirectory(dir=cache) as tmp:
            local = Path(tmp) / wav.name
            shutil.copyfile(wav, local)
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-xerror",
                    "-y",
                    "-filter_threads",
                    "1",
                    "-threads",
                    "1",
                    "-i",
                    str(local),
                    "-ar",
                    "8000",
                    "-ac",
                    "1",
                    "-f",
                    "s16le",
                    str(temp),
                ],
                check=True,
            )
            if abs(temp.stat().st_size / 16000 - duration) > 0.002:
                raise ValueError(f"Duration mismatch for {wav}")
            temp.replace(pcm)
    if abs(pcm.stat().st_size / 16000 - duration) > 0.002:
        raise ValueError(f"Wrong PCM duration for {tape}")


def filename(tape):
    if tape.startswith("GOSS"):
        return f"A15_SG_{tape}.mp3"
    return f"A15_SG_{tape[-7:]}.mp3"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def levels(pcm):
    # One gain per recording, with no gain riding in quiet intervals.
    x = np.memmap(pcm, mode="r", dtype="<i2")
    chunks = []
    for i in range(0, len(x), 8000000):
        y = x[i : i + 8000000]
        y = y[: len(y) // 2000 * 2000].astype("f").reshape(-1, 2000)
        chunks.append(np.mean(y * y, axis=1))
    level = 10 * np.log10(max(1, np.percentile(np.concatenate(chunks), 99)) / 32768**2)
    return round(float(np.clip(-17 - level, -12, 18)), 2)


def verify(mp3, duration):
    info = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-of",
                "json",
                str(mp3),
            ]
        )
    )["streams"]
    (stream,) = info
    if (
        stream["codec_name"],
        stream["sample_rate"],
        stream["channels"],
        stream["bit_rate"],
    ) != ("mp3", "8000", 1, "16000") or abs(
        float(stream["duration"]) - duration
    ) > 0.25:
        raise ValueError(f"Invalid MP3 {mp3}")
    if not 0 <= mp3.stat().st_size - duration * 2000 <= 2048:
        raise ValueError(f"Unexpected CBR size {mp3}")
    # Check every frame, including the gapless delay and padding at both ends.
    with subprocess.Popen(
        ["ffmpeg", "-v", "error", "-xerror", "-i", str(mp3), "-f", "s16le", "pipe:1"],
        stdout=subprocess.PIPE,
    ) as decoder:
        size = sum(len(b) for b in iter(lambda: decoder.stdout.read(1048576), b""))
        if decoder.wait() or not -0.002 <= size / 16000 - duration <= 0.072:
            raise ValueError(f"Decode length {size / 16000} vs {duration} for {mp3}")


def encode(pcm, media):
    target = media / filename(pcm.stem)
    duration = pcm.stat().st_size / 16000
    note = pcm.with_suffix(".receipt")
    if (
        note.exists()
        and note.stat().st_mtime_ns >= pcm.stat().st_mtime_ns
        and target.exists()
        and json.loads(note.read_text())["sha256"] == sha(target)
    ):
        return
    gain = levels(pcm)
    temp = pcm.with_suffix(".part.mp3")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-y",
            "-filter_threads",
            "1",
            "-threads",
            "1",
            "-f",
            "s16le",
            "-ar",
            "8000",
            "-ac",
            "1",
            "-i",
            str(pcm),
            "-af",
            f"volume={gain}dB,alimiter=limit=0.84:level=false:latency=true",
            "-c:a",
            "libmp3lame",
            "-compression_level",
            "7",
            "-b:a",
            "16k",
            str(temp),
        ],
        check=True,
    )
    verify(temp, duration)
    digest = sha(temp)
    transfer = target.with_suffix(".part")
    shutil.copyfile(temp, transfer)
    if sha(transfer) != digest:
        raise ValueError(f"Copy failed {target}")
    transfer.replace(target)
    temp.unlink()
    receipt = {
        "file": target.name,
        "duration": duration,
        "gain_db": gain,
        "sha256": digest,
    }
    note.write_text(json.dumps(receipt) + "\n", newline="\n")
    print(target.name, round(duration, 3), gain, flush=True)


def refit_id(plan, name):
    if str(HERE / "scripts") not in sys.path:
        sys.path.insert(0, str(HERE / "scripts"))
    import _bootstrap  # noqa: F401
    from sg_refit import check_replays, map_id

    check_replays(plan, CATALOG.parent)

    return map_id(plan, name)


def refit_pcm(name, plan, directory, media):
    """Encode only a verified full-resolution stage 03 WAV, in an isolated cache."""
    identity = refit_id(plan, name)
    wav = directory / name / (name + ".wav")
    meta = json.loads(wav.with_suffix(".json").read_bytes())
    if meta["map_sha256"] != identity or sha(wav) != meta["wav_sha256"]:
        raise ValueError(f"Stale stage 03 render: {wav}")
    cache = directory / "pcm" / identity
    cache.mkdir(parents=True, exist_ok=True)
    pcm = cache / (name + ".s16")
    prepare((name, wav, meta["output_duration_s"]), cache)
    encode(pcm, media)
    record = json.loads(pcm.with_suffix(".receipt").read_bytes())
    return {**record, "map_sha256": identity, "wav_sha256": meta["wav_sha256"]}


def edition(records, plan):
    """Never mix first-pass encodes with an updated source map."""
    for record in records:
        name = record["file"][-11:-4]
        if name not in plan["reels"]:
            if "map_sha256" in record:
                raise ValueError(f"Unscheduled refit for {name}")
            continue
        identity = refit_id(plan, name)
        if record.get("map_sha256") != identity:
            raise ValueError(f"Wrong SG timing edition for {name}")
    if set(plan["reels"]) - {r["file"][-11:-4] for r in records}:
        raise ValueError("Missing SG refit encodes")


def validate(data, media, durations):
    last = data["start"]
    files = {}
    seconds = {"sg": 0.0, "capcom": 0.0}
    for r in data["segments"]:
        if not last <= r["start"] < r["end"] <= data["end"] or r["offset"] < 0:
            raise ValueError(r)
        last = r["end"]
        seconds[r["kind"]] += r["end"] - r["start"]
        files[r["file"]] = max(
            files.get(r["file"], 0), r["offset"] + r["end"] - r["start"]
        )
    for name, end in files.items():
        if name in durations:
            length = durations[name]
        else:
            path = media.parent / name
            length = float(
                subprocess.check_output(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-show_entries",
                        "stream=duration",
                        "-of",
                        "csv=p=0",
                        str(path),
                    ]
                )
            )
        if end > length + 0.002:
            raise ValueError(f"{name} ends at {length} before requested {end}")
    if set(durations) - set(files):
        raise ValueError(f"Unused audio {set(durations) - set(files)}")
    print(
        len(data["segments"]),
        "ranges",
        len(durations),
        "SG files",
        seconds,
        "uncovered",
        data["end"] - data["start"] - sum(seconds.values()),
    )


def export_index(public, encoded, check=False):
    target = public / "indexes/sgAudio.json"
    if not check:
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(".part")
        temp.write_bytes(encoded)
        temp.replace(target)
    if target.read_bytes() != encoded:
        raise ValueError(f"Soundtrack index differs from the catalog: {target}")
    print(f"Verified {target}")


def main():
    import sg_goss
    import sg_nara_programme
    from sg_late import LATE, prepare_late
    from sg_replay import RANGES
    from sg_timeline import manifest

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--audio", type=Path, default=AUDIO)
    p.add_argument("--media", type=Path, default=MEDIA)
    p.add_argument("--refit-root", type=Path, default=CACHE.parent / "sg-refit")
    p.add_argument("--ranges", type=Path, default=RANGES)
    p.add_argument("--public", type=Path, default=HERE.parent / "AiRT2/public/15")
    p.add_argument(
        "--index-only",
        action="store_true",
        help="Export the cataloged edit without accessing recordings",
    )
    p.add_argument("--check", action="store_true")
    partial = p.add_mutually_exclusive_group()
    partial.add_argument("--nara-only", action="store_true", help="Reuse all other cataloged encodes")
    p.add_argument("--nara-root", type=Path, help="Verified NARA respeed folder")
    partial.add_argument(
        "--goss-only", action="store_true", help="Reuse cataloged non-GOSS encodes"
    )
    args = p.parse_args()
    catalog = CATALOG / "manifest.json"
    if args.index_only:
        export_index(args.public, catalog.read_bytes(), args.check)
        return
    plan = json.loads((CATALOG.parent / "sg_refit/map.json").read_bytes())
    if args.check:
        records = json.loads((CATALOG / "encodes.json").read_text())

        edition(records, plan)

        def check(r):
            path = args.media / r["file"]
            if sha(path) != r["sha256"]:
                raise ValueError(path)
            verify(path, r["duration"])

        with ThreadPoolExecutor(3) as pool:
            list(pool.map(check, records))
    elif args.goss_only or args.nara_only:
        key = "goss_sha256" if args.goss_only else "nara_sha256"
        records = [
            r for r in json.loads((CATALOG / "encodes.json").read_bytes())
            if key not in r
        ]
        edition(records, plan)
    else:
        args.media.mkdir(parents=True, exist_ok=True)
        CACHE.mkdir(parents=True, exist_ok=True)
        pcms = []
        replacements = {}
        for name in plan["reels"]:
            replacements[name] = refit_pcm(name, plan, args.refit_root, args.media)
        for item in sources(args.audio):
            if item[0] == "583-AAA" or item[0][-7:] in sg_nara_programme.sources():
                continue
            if item[0][-7:] not in replacements:
                prepare(item)
            pcms.append(CACHE / (item[0] + ".s16"))
        for reel in json.loads(LATE.read_text()).values():
            prepare_late(args.audio / "Internet Archive" / reel["file"], reel)
            pcms.append(CACHE / (reel["reel"] + ".s16"))
        with ThreadPoolExecutor(3) as pool:
            list(
                pool.map(
                    lambda pcm: encode(pcm, args.media),
                    [p for p in pcms if p.stem[-7:] not in replacements],
                )
            )
        records = [
            replacements.get(p.stem[-7:])
            or json.loads(p.with_suffix(".receipt").read_text())
            for p in sorted(pcms)
        ]
        edition(records, plan)
    if not args.check and not args.nara_only:
        records.extend(sg_goss.render(args.audio, args.media))
    if not args.check and not args.goss_only:
        root = args.nara_root or args.audio / "nara_retimed"
        records.extend(sg_nara_programme.render(root, args.media))
    sg_nara_programme.check(records)
    sg_goss.check(records)
    durations = {"SG_audio/" + r["file"]: r["duration"] for r in records}
    data = manifest(args.audio, durations, args.ranges)
    validate(data, args.media, durations)
    encoded = (json.dumps(data, indent=2) + "\n").encode()
    if args.check:
        if catalog.read_bytes() != encoded:
            raise ValueError("Manifest differs from the resolved edit")
    else:
        (CATALOG / "encodes.json").write_text(
            json.dumps(records, indent=2) + "\n", newline="\n"
        )
        catalog.write_bytes(encoded)
    export_index(args.public, encoded, args.check)


if __name__ == "__main__":
    main()
