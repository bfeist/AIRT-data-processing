"""Inspect mission inputs or build a local preview. See docs/mission_exports.md."""

import argparse
import csv
import json
from math import isfinite
from pathlib import Path
import re

from airt import Mission, commentary, mocr, photos, sg_audio, timeline, video
from issues import read_issues


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def epoch(mission):
    if mission.number == 15:
        from airt15._mission import GET_ZERO_UTC
        return GET_ZERO_UTC
    return mission.range_zero()


def inspect(mission, final):
    print(f"Apollo {mission.number}   {mission.data}")
    print(f"Local previews   {mission.local}")
    try:
        print(f"GET zero   {epoch(mission)}")
    except FileNotFoundError:
        print("GET zero   no catalog/range-zero.json")
    print("Local inputs (presence only)")
    for name in ("raw_manifest.tsv", "catalog/source_inventory.tsv", "sg_reels.tsv",
                 "indexes/sg_transcript.tsv", "indexes/commentaryData.csv",
                 "catalog/sg_web/clips.json", "catalog/sg_web/manifest.json",
                 "catalog/flight_photos.tsv", f"{mission.prefix}_photos.csv",
                 "catalog/video/clips.tsv", "flight_plan/fp_pages.tsv",
                 "catalog/samples/events.tsv", "catalog/surface/sources.json"):
        print(f"  {'+' if (mission.data / name).is_file() else '-'} {name}")
    if final:
        tracks = mocr.channels(final, mission)
        print(f"Channel key   {len(tracks)} mapped audio tracks on "
              f"{len({t for t, _ in tracks})} tapes (WAVs unchecked)")
    for number, row in read_issues(mission.repo):
        if number == str(mission.number) and row["status"] != "verified":
            print(f"{row['id']} [{row['status']}] {row['issue']}")


def sg_preview(mission):
    """Use reviewed offsets and durations only. No media drive or probing required."""
    edit = json.loads((mission.catalog / "sg_web/clips.json").read_bytes())
    if any(not item.get("timing") for item in edit["clips"]):
        raise ValueError("Each playback choice needs a timing basis")
    clips = [timeline.Clip(**item) for item in edit["clips"]]
    for clip in clips:
        if not all(map(isfinite, (clip.start, clip.end, clip.offset))) or (
            clip.start >= clip.end or clip.offset < 0
            or clip.kind not in ("sg", "capcom")
            or not clip.timing.strip()
        ):
            raise ValueError(f"Invalid clip {clip}")
        if clip.kind == "sg":
            if clip.channel:
                raise ValueError("Logical channels apply only to MOCR fallback")
            pattern = rf"SG_audio/{mission.prefix}_SG_[\w.-]+\.mp3"
        else:
            if type(clip.channel) is not int or not 1 <= clip.channel <= 60:
                raise ValueError(f"Invalid logical fallback channel {clip.channel}")
            track = (clip.channel - 1) % 30 + 1
            pattern = rf"MOCR_audio/(T\d+)/{mission.prefix}_\1_CH{track}\.mp3"
        if not re.fullmatch(pattern, clip.file):
            raise ValueError(f"Unexpected file for {mission.prefix}: {clip.file}")
    data = timeline.build_manifest(clips, start=edit["start"], end=edit["end"],
                                   get_zero_utc=epoch(mission))
    if not data["segments"]:
        raise ValueError("No scheduled audio")
    sg_audio.validate(data, None, edit["durations"])
    return data


def video_preview(mission):
    folder = mission.catalog / "video"
    rows = table(folder / "sources.tsv")
    sources = {row["source"]: row for row in rows}
    if len(sources) != len(rows):
        raise ValueError("Duplicate source ID")
    return video.build(sources, table(folder / "clips.tsv"), table(folder / "anchors.tsv"),
                       mission=mission, get_zero_utc=epoch(mission))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mission", type=int)
    commands = parser.add_subparsers(dest="command", required=True)
    inventory = commands.add_parser("inspect", help="List local inputs and outstanding issues")
    inventory.add_argument("--final", type=Path, help="Also inspect a delivery channel key")
    audio = commands.add_parser("mocr", help="Stage or check mapped MP3 and waveform pairs")
    mocr.add_arguments(audio)
    for name, help_text in (("commentary", "Export timed journal commentary with source links"),
                            ("photos", "Validate the photo master and select timed images"),
                            ("sg", "Resolve reviewed playback clips"),
                            ("video", "Fit the film and video preview timeline")):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("--check", action="store_true", help="Validate inputs without writing")
        if name == "commentary":
            sub.add_argument("--input", required=True, type=Path, help="Merged commentary TSV")
        if name == "photos":
            sub.add_argument("--flight-end", required=True, metavar="HHH:MM:SS")
            sub.add_argument("--include-estimates", action="store_true")
    args = parser.parse_args(argv)
    mission = Mission(args.mission)
    if not mission.data.is_dir():
        parser.error(f"Missing mission directory {mission.data}")
    if args.command == "inspect":
        inspect(mission, args.final)
    elif args.command == "mocr":
        delivery = None
        if mission.number == 15:
            from airt15.tail105 import delivery
        mocr.stage(args, mission, delivery=delivery)
    elif args.command == "commentary":
        text = commentary.render(args.input)
        print(f"{len(text.splitlines())} comments")
        if not args.check:
            target = mission.local / "indexes/commentaryData.csv"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode("utf-8"))
            print(target)
    elif args.command == "photos":
        text = photos.render(mission.data / f"{mission.prefix}_photos.csv",
                             mission.catalog / "flight_photos.tsv", args.include_estimates,
                             flight_end=args.flight_end)
        if mission.number == 15:
            from airt15._mission import START, END
            text = photos.merge_supporting(text, mission.catalog / "supporting_photos.tsv",
                                            start=START, end=END)
        print(f"{len(text.splitlines())} selected photos")
        if not args.check:
            photos.publish(text, mission.local / "indexes")
    else:
        if args.command == "sg":
            data = sg_preview(mission)
            target = mission.local / "indexes/sgAudio.json"
        else:
            data = video_preview(mission)
            print(f"{len(data['clips'])} clips")
            target = mission.local / "video/preview.json"
        encoded = (json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()
        if not args.check:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(encoded)
            print(target)


if __name__ == "__main__":
    main()
