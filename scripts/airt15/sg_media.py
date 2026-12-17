"""Stage the Apollo 15 SG programme. See README.md for timing and rebuild inputs."""

import argparse
import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from _mission import APOLLO
from airt import sg_audio
from airt.sg_audio import export_index, sha, validate, verify
from sg_replay import CACHE, HERE

AUDIO = Path("N:/Projects/Apollo/Mission Data/Apollo 15/Audio")
MEDIA = APOLLO.media / "SG_audio"
CATALOG = APOLLO.catalog / "sg_web"


def sources(audio):
    for kind in ("internet_archive", "nara"):
        folder = audio / (kind + "_retimed")
        with (folder / "manifest.tsv").open(encoding="utf-8") as table:
            for row in csv.DictReader(table, delimiter="\t"):
                if row["get_start"]:
                    tape = row["tape"]
                    name = tape[-7:] + ("_mix" if kind == "nara" else "") + ".wav"
                    yield tape, folder / tape / name, float(row["duration_s"])


def filename(tape):
    if tape.startswith("GOSS"):
        return f"A15_SG_{tape}.mp3"
    return f"A15_SG_{tape[-7:]}.mp3"


def prepare(item, cache=CACHE):
    sg_audio.prepare(item, cache)


def encode(pcm, media):
    sg_audio.encode(pcm, media / filename(pcm.stem))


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
    p.add_argument("--public", type=Path, default=APOLLO.public)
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
