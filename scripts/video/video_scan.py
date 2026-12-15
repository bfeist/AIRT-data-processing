"""Flag possible cuts and dark/title intervals. Save review frames locally."""

import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from video_sources import DVD_ROOT, MASTERS, ROOT, media_path, sources, write_table

CACHE = ROOT / ".local/video"


def scan(path, duration, fps=5, threshold=8):
    """Sample in elapsed seconds. Dark fraction also catches white lettering on black."""
    filters = (
        f"fps={fps},scale=160:-2:flags=fast_bilinear,format=yuv420p,scdet,"
        "blackframe=amount=0:threshold=40,metadata=mode=print:file=-"
    )
    result = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-nostdin",
            "-threads",
            "3",
            "-filter_threads",
            "1",
            "-i",
            str(path),
            "-an",
            "-vf",
            filters,
            "-f",
            "null",
            "-",
        ],
        text=True,
    )
    dark = None
    events = []
    for line in result.splitlines():
        key, _, value = line.partition("=")
        if line.startswith("frame:"):
            t = int(line.split()[0][6:]) / fps
        elif key == "lavfi.scd.score" and float(value) >= threshold:
            events.append({"start_s": t, "end_s": t, "event": "scene", "score": value})
        elif key == "lavfi.blackframe.pblack":
            if int(value) >= 90:
                if dark is None:
                    dark = t
            elif dark is not None:
                if t - dark >= 0.4:
                    events.append(
                        {"start_s": dark, "end_s": t, "event": "dark", "score": ""}
                    )
                dark = None
    if dark is not None:
        events.append(
            {"start_s": dark, "end_s": duration, "event": "dark", "score": ""}
        )
    return sorted(events, key=lambda item: item["start_s"])


def frames(path, times, output):
    """Extract independent samples, including from large intraframe masters."""
    for i, t in enumerate(times):
        target = output / f"{i:02d}_{t:.3f}.jpg"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-xerror",
                "-abort_on",
                "empty_output",
                "-nostdin",
                "-y",
                "-ss",
                str(t),
                "-threads",
                "2",
                "-i",
                str(path),
                "-frames:v",
                "1",
                "-an",
                "-vf",
                "scale=320:round(320/dar/2)*2,setsar=1",
                str(target),
            ],
            check=True,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "ids", nargs="+", help="Source IDs or dvd / master5 / bbc for a whole collection"
    )
    parser.add_argument(
        "--frames",
        type=float,
        nargs="+",
        help="Extract at these file seconds instead of scanning",
    )
    parser.add_argument(
        "--sample", action="store_true", help="Extract at 10, 40, 70 and 90 percent"
    )
    parser.add_argument("--out", type=Path, default=CACHE)
    parser.add_argument("--dvd", type=Path, default=DVD_ROOT)
    parser.add_argument("--masters", type=Path, default=MASTERS)
    args = parser.parse_args()
    rows = sources()
    unknown = set(args.ids) - rows.keys() - {"dvd", "master5", "bbc"}
    if unknown:
        parser.error(f"Unknown sources {unknown}")

    def process(row):
        sid = row["source"]
        path = media_path(row, args.dvd, args.masters)
        duration = float(row["video_duration_s"])
        folder = args.out / sid
        folder.mkdir(parents=True, exist_ok=True)
        if args.sample or args.frames:
            times = args.frames or [
                round(duration * f, 3) for f in (0.1, 0.4, 0.7, 0.9)
            ]
            frames(path, times, folder)
        else:
            events = scan(path, duration)
            write_table(
                folder / "events.tsv",
                [
                    {"start_s": 0, "end_s": duration, "event": "extent", "score": ""},
                    *events,
                ],
            )
        print(sid, flush=True)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(
            pool.map(
                process,
                (
                    r
                    for k, r in rows.items()
                    if k in args.ids or r["family"] in args.ids
                ),
            )
        )


if __name__ == "__main__":
    main()
