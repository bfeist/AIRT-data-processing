"""Render local, chaptered timing reviews from the pilot edit and the SG cache."""

import argparse
import json
import math
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from video_sources import CATALOG, ROOT, read_table
from video_sync import CACHE, HZ, SG
from video_timeline import compile_index

WORK = ROOT / ".local/video"
CUES = CATALOG.parents[1] / "review/video_cues.tsv"
REVIEWS = {
    "launch": (
        "01-launch",
        "Launch   /   Cameras 1–8",
        [f"launch-{n}" for n in range(1, 9)],
    ),
    "rover": ("02-rover", "EVA 2   /   Rover traverse", ["eva2-rover"]),
    "genesis": ("03-genesis", "EVA 2   /   Genesis Rock", ["eva2-genesis"]),
}
FPS = 30


def soundtrack(start, end, cache=CACHE, manifest=SG):
    """Schedule the retimed samples directly, including edits inside a review."""
    out = np.zeros(round((end - start) * HZ), dtype="<i2")
    filled = 0
    for seg in json.loads(manifest.read_bytes())["segments"]:
        a, b = max(start, seg["start"]), min(end, seg["end"])
        if b <= a or seg["kind"] != "sg":
            continue
        name = Path(seg["file"]).stem.removeprefix("A15_SG_")
        path = cache / (name + ".s16")
        if not path.exists():
            path = cache / ("255-PAOa-" + name + ".s16")
        i, j = round((a - start) * HZ), round((b - start) * HZ)
        if i != filled:
            raise ValueError("Incomplete SG edit")
        offset = round((seg["offset"] + a - seg["start"]) * HZ)
        gain = 10 ** (
            json.loads(path.with_suffix(".receipt").read_bytes())["gain_db"] / 20
        )
        samples = np.memmap(path, mode="r", dtype="<i2")[offset : offset + j - i]
        out[i:j] = np.clip(samples * gain, -32768, 32767)
        filled = j
    if filled != len(out):
        raise ValueError("Review extends beyond SG coverage")
    return out


def cue_list(name, start, end):
    cues = []
    for row in read_table(CUES):
        if row["review"] != name:
            continue
        t = float(row["get_s"]) if row["get_s"] else start
        if not start <= t < end:
            continue
        # Start each chapter a little before the call so the lead-in is visible.
        at = max(0, round((t - start - 7) * 1000))
        if cues and at <= cues[-1][0]:
            raise ValueError("Overlapping chapter starts")
        stamp = f"{int(t // 3600):03}:{int((t % 3600) // 60):02}:{int(t % 60):02}"
        label = f"{stamp}   /   " if row["get_s"] else ""
        cues.append((at, label + row["chapter"], row["prompt"]))
    if not cues or cues[0][0]:
        raise ValueError("Missing opening cue")
    return cues


def text_filter(text, x, y, size, color="white", font="seguisb", extra=""):
    return (
        rf"drawtext=fontfile='C\:/Windows/Fonts/{font}.ttf':text='{text}':"
        f"fontsize={size}:fontcolor={color}:x={x}:y={y}{extra}"
    )


def render(name, inputs, output, index):
    slug, title, ids = REVIEWS[name]
    clips = [index[k] for k in ids]
    start = min(c["start"] for c in clips)
    end = max(c["end"] for c in clips)
    duration = end - start
    n = len(clips)
    filters = []
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-y",
        "-filter_complex_threads",
        "6",
    ]
    for i, c in enumerate(clips):
        path = inputs / (c["source"] + ".mp4")
        limit = c["offset"] + c["rate"] * c["duration"]
        length = float(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=duration",
                    "-of",
                    "csv=p=0",
                    str(path),
                ]
            )
        )
        if length < limit - 0.001:
            raise ValueError(f"Short review source {path}")
        cmd.extend(["-threads", "2", "-i", str(path)])
        a = math.ceil((c["start"] - start) * FPS)
        b = math.ceil((c["end"] - start) * FPS)
        # Place every angle once on the common output frame grid.
        offset = c["offset"] + (start + a / FPS - c["start"]) * c["rate"]
        chain = [
            f"trim=start={offset}:end={limit}",
            f"setpts=(PTS-STARTPTS)/{c['rate']}",
            f"fps={FPS}",
            f"scale={480 if n == 8 else 960}:{360 if n == 8 else 720}:flags=bicubic",
        ]
        chain += [
            "setsar=1",
            "tpad=stop=2:stop_mode=clone",
            f"trim=end_frame={b - a}",
            f"tpad=start={a}:stop={math.ceil(duration * FPS) - b}:color=0x111921",
        ]
        if n == 8:
            chain += [
                "drawbox=x=0:y=0:w=iw:h=ih:c=0x070D14:t=2",
                text_filter(
                    f" {i + 1} ",
                    12,
                    12,
                    23,
                    font="consolab",
                    extra=":box=1:boxborderw=4:boxcolor=0x091623@0.85",
                ),
            ]
        filters.append(f"[{i}:v]" + ",".join(chain) + f"[v{i}]")
    src = "[v0]"
    if n == 8:
        filters.append(
            "".join(f"[v{i}]" for i in range(8))
            + "xstack=inputs=8:grid=4x2:shortest=1[grid]"
        )
        src = "[grid]"
    ui = [
        "pad=iw:900:0:64:color=0x09131E",
        text_filter("GET", 24, 20, 22, "0x65DBDA"),
        text_filter(r"%{pts\:hms\:" + str(start) + "}", 84, 18, 30, font="consolab"),
        text_filter(title, "w-tw-24", 18, 24),
        "drawbox=x=0:y=784:w=iw:h=2:c=0x3DAEA9:t=fill",
    ]
    cues = cue_list(name, start, end)
    chapters = [";FFMETADATA1", "title=Apollo 15  /  " + title]
    for idx, (at, label, prompt) in enumerate(cues):
        until = cues[idx + 1][0] if idx + 1 < len(cues) else round(duration * 1000)
        chapters.extend(
            [
                "[CHAPTER]",
                "TIMEBASE=1/1000",
                f"START={at}",
                f"END={until}",
                "title=" + label,
            ]
        )
        when = f":enable='gte(t,{at / 1000})*lt(t,{until / 1000})'"
        ui += [
            text_filter(label.replace(":", r"\:"), 24, 804, 25, "0x65DBDA", extra=when),
            text_filter(prompt, 24, 847, 22, font="segoeui", extra=when),
        ]
    filters.append(src + ",".join(ui) + "[screen]")
    output.mkdir(parents=True, exist_ok=True)
    target = output / (slug + ".mp4")
    with TemporaryDirectory(dir=output) as tmp:
        tmp = Path(tmp)
        audio = tmp / "audio.s16"
        soundtrack(start, end).tofile(audio)
        metadata = tmp / "chapters.txt"
        metadata.write_text("\n".join(chapters) + "\n", encoding="utf-8", newline="\n")
        movie = tmp / "review.mp4"
        cmd += [
            "-f",
            "s16le",
            "-ar",
            str(HZ),
            "-ac",
            "1",
            "-i",
            str(audio),
            "-f",
            "ffmetadata",
            "-i",
            str(metadata),
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[screen]",
            "-map",
            f"{n}:a:0",
            "-map_metadata",
            str(n + 1),
            "-map_chapters",
            str(n + 1),
            "-t",
            str(duration),
            "-c:v",
            "libx264",
            "-threads",
            "8",
            "-preset",
            "veryfast",
            "-crf",
            "19",
            "-g",
            "60",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-b:a",
            "80k",
            "-movflags",
            "+faststart",
            str(movie),
        ]
        subprocess.run(cmd, check=True)
        info = json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "stream=codec_type,duration,start_time:chapter=start_time",
                    "-of",
                    "json",
                    str(movie),
                ]
            )
        )
        for kind in ("audio", "video"):
            (track,) = [s for s in info["streams"] if s["codec_type"] == kind]
            if (
                abs(float(track["duration"]) - duration) > 1 / FPS
                or float(track["start_time"]) != 0
            ):
                raise ValueError(f"Check {kind} timing on {slug}")
        if [round(float(c["start_time"]) * 1000) for c in info["chapters"]] != [
            c[0] for c in cues
        ]:
            raise ValueError(f"Check chapters on {slug}")
        movie.replace(target)
    print(target, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=WORK / "input")
    parser.add_argument("--out", type=Path, default=WORK / "review")
    parser.add_argument("--only", choices=REVIEWS)
    args = parser.parse_args()
    index = {c["id"]: c for c in compile_index()["clips"]}
    for name in [args.only] if args.only else REVIEWS:
        render(name, args.inputs, args.out, index)
    if not args.only:
        playlist(args.out)


def playlist(folder):
    lines = ["#EXTM3U"]
    for slug, title, _ in REVIEWS.values():
        lines.extend([f"#EXTINF:-1,Apollo 15 / {title}", f"{slug}.mp4"])
    (folder / "Apollo 15 review.m3u8").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
