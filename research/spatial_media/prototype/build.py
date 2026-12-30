"""Package the Station 7 experiment as one local, offline Chrome document."""
import argparse
import base64
import csv
import math
from pathlib import Path
import re
import shutil
import subprocess

from motion import CACHE, COUNT, FPS, START, STRIDE
from station7 import CAT, ROOT, MEDIA, digest, h

HERE = Path(__file__).resolve().parent
SOURCE = "eva2-genesis.mp4"
SHA = "0a0c135c5a679353b230df9320606f1532d3267673be6a7157ec3f2953dc1acc"


def regenerate():
    import motion
    import solve
    import ground
    import trail

    CACHE.mkdir(parents=True, exist_ok=True)
    src = CACHE / SOURCE
    if not src.exists():
        shutil.copyfile(MEDIA / "video" / SOURCE, src)
    digest(src, SHA)
    subprocess.run([
        shutil.which("ffmpeg") or "ffmpeg", "-v", "error", "-nostdin", "-ss", str(START),
        "-i", str(src), "-an", "-vf",
        r"select=not(mod(n\,2)),scale=640:480:flags=lanczos,setsar=1,setpts=N*1001/(30000*TB)",
        "-r", "30000/1001", "-frames:v", str(COUNT), "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-g", "15", "-crf", "21", "-threads", "6", "-preset", "fast", "-movflags", "+faststart",
        "-y", str(CACHE / "station.mp4")
    ], check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    ground.generate()
    motion.extract()
    solve.export()
    trail.build()


def audio_window():
    """Map the first actual picture and the exclusive end to scheduled SG time."""
    with (CAT / "video/web.tsv").open(encoding="utf8") as f:
        clip, = (r for r in csv.DictReader(f, delimiter="\t") if r["id"] == "eva2-genesis")
    if clip["sha256"] != SHA:
        raise ValueError("Review the clock against the new Genesis video")
    rate = (float(clip["out_s"])-float(clip["in_s"])) / (
        float(clip["get_end_s"])-float(clip["get_start_s"]))
    first = math.ceil(START*2*FPS)/(2*FPS)
    get = float(clip["get_start_s"])+(first-float(clip["web_offset_s"]))/rate
    end = get+COUNT/FPS/rate
    schedule = h.read(CAT / "sg_web/manifest.json")["segments"]
    segment, = (s for s in schedule if s["start"] <= get and end <= s["end"])
    source = Path(segment["file"])
    record, = (r for r in h.read(CAT / "sg_web/encodes.json") if r["file"] == source.name)
    return source, record["sha256"], segment["offset"]+get-segment["start"], rate


def add_sound():
    source, sha, offset, rate = audio_window()
    mp3 = CACHE / source.name
    if not mp3.exists():
        shutil.copyfile(MEDIA / source, mp3)
    digest(mp3, sha)
    # Decode from the start to respect MP3 priming. Compress GET into the
    # file clock, then cut to the exact review video sample count.
    hz = 48000
    samples = round(COUNT/FPS*hz)
    filters = (f"atrim=start={offset:.9f},asetpts=PTS-STARTPTS,aresample={hz},"
               f"asetrate={round(hz/rate)},aresample={hz},atrim=end_sample={samples}")
    target = CACHE / "station-sound.mp4"
    subprocess.run([
        shutil.which("ffmpeg") or "ffmpeg", "-v", "error", "-nostdin",
        "-i", str(CACHE / "station.mp4"), "-i", str(mp3),
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-af", filters,
        "-c:a", "aac", "-b:a", "64k", "-movie_timescale", "240000",
        "-movflags", "+faststart", "-y", str(target)
    ], check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    print(f"{source} from {offset:.6f} s, {samples} output samples")
    return target


def encode(data):
    return base64.b64encode(data).decode("ascii")


def package(assets):
    three = assets / "node_modules/three"
    if h.read(three / "package.json")["version"] != "0.187.0":
        raise ValueError("Expected three@0.187.0")
    module = (three / "build/three.module.js").read_bytes().replace(b"'./three.core.js'", b"'core'")
    meta = h.read(CACHE / "mesh.json")
    if (CACHE / "mesh.bin").stat().st_size != meta["columns"]*len(meta["radii"])*2:
        raise ValueError("Inconsistent terrain dimensions")
    if len(h.read(CACHE / "track.json")) != (COUNT - 1)//STRIDE + 1:
        raise ValueError("Track does not cover the clip")
    parts = {
        "app": (HERE / "viewer.js").read_text("utf8"),
        "licence": (three / "LICENSE").read_text("utf8"),
        "three": encode(module),
        "core": encode((three / "build/three.core.js").read_bytes()),
        "patch": encode((assets / "public/15/img/insignia.png").read_bytes()),
    }
    for name, file in dict(model="mesh", track="track", stills="samples").items():
        parts[name] = (CACHE / (file+".json")).read_text("utf8")
    parts["video"] = encode(add_sound().read_bytes())
    for name, file in dict(surface="mesh.bin", atlas="atlas.jpg", soil="ground.jpg").items():
        parts[name] = encode((CACHE / file).read_bytes())
    page = re.sub(r"@@(\w+)@@", lambda m: parts[m[1]], (HERE / "index.html").read_text("utf8"))
    target = HERE / "Station-7.html"
    target.write_text(page, encoding="utf8", newline="\n")
    print(target, target.stat().st_size, "bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", help="regenerate the excerpt, terrain, motion and trail")
    parser.add_argument("--assets", type=Path, default=ROOT.parent / "AiRT2", help="read-only Three.js and patch source")
    args = parser.parse_args()
    if args.rebuild:
        regenerate()
    package(args.assets)
