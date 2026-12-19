"""Stage finished Apollo 15 renditions in the media share. Never encode, sync or replace files."""

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile

from video_sources import CATALOG, movie_header_first, read_table
from video_timeline import APOLLO, VIDEO_ROOT, compile_index, number, without_simulations


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify(path, end):
    if movie_header_first(path) != "yes":
        raise ValueError(f"{path} needs fast start")
    streams = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,codec_name,start_time,duration,pix_fmt",
                "-of",
                "json",
                str(path),
            ]
        )
    )["streams"]
    (video,) = [s for s in streams if s["codec_type"] == "video"]
    if video["codec_name"] != "h264" or video["pix_fmt"] != "yuv420p":
        raise ValueError(f"Check video encoding of {path}")
    if number(video["start_time"]) != 0 or number(video["duration"]) + 0.001 < end:
        raise ValueError(f"Check time range of {path}")


def stage(index, folder, root=VIDEO_ROOT, check=False, expected=None):
    required = {}
    for clip in index["clips"]:
        name = clip["file"]
        end = clip["offset"] + clip["duration"] * clip["rate"]
        required[name] = max(end, required.get(name, 0))
    for name, end in required.items():
        source = f"{APOLLO.prefix}/{name}"
        path, target = folder / source, root / name
        verify(path, end)
        digest = checksum(path)
        if expected is not None and expected[source] != digest:
            raise ValueError(f"Changed rendition at {path}")
        if check or target.exists():
            if checksum(target) != digest:
                raise ValueError(f"Different file already staged at {target}")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(
                dir=target.parent, suffix=".part", delete=False
            ) as f:
                tmp = Path(f.name)
            try:
                shutil.copyfile(path, tmp)
                if checksum(tmp) != digest:
                    raise ValueError(f"Copy verification failed for {target}")
                # On the Windows staging host rename fails if another writer won the race.
                tmp.rename(target)
            finally:
                tmp.unlink(missing_ok=True)
        print(digest, name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--from",
        dest="folder",
        type=Path,
        required=True,
        help="Directory containing finished A15/*.mp4 files",
    )
    parser.add_argument(
        "--root", type=Path, default=VIDEO_ROOT, help="Destination video directory"
    )
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--exclude-simulations",
        action="store_true",
        help="Stage only the filtered index. Existing files in the destination are retained.",
    )
    args = parser.parse_args()
    manifest = args.catalog / "web.tsv"
    expected = None
    if manifest.exists():
        expected = {}
        for r in read_table(manifest):
            if r["status"] != "approved":
                continue
            if expected.setdefault(r["web_file"], r["sha256"]) != r["sha256"]:
                raise ValueError(f"Conflicting digests for {r['web_file']}")
    index = compile_index(args.catalog, web=True)
    stage(
        without_simulations(index) if args.exclude_simulations else index,
        args.folder,
        args.root,
        args.check,
        expected,
    )


if __name__ == "__main__":
    main()
