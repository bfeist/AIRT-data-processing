"""Apollo 15 GOSS web renders from reviewed source-time to GET knots."""

import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from sg_media import CATALOG, encode, sha
from sg_replay import CACHE
from sg_timeline import Clip, table

MAP = CATALOG / "goss_maps.json"
RECEIPT = CATALOG.parent / "nara_goss_2026-12-15.tsv"


def source(audio, reel):
    return audio / "NARA" / reel / (reel.lower().replace("avta", "avt") + ".mp3")


def name(reel):
    return "GOSS" + reel[-5:]


def decode(path, raw, clean=False):
    # Keep the large PCM stream off Windows subprocess pipes.
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-n",
            "-i",
            str(path),
            *(["-af", "highpass=f=180:p=2"] if clean else []),
            "-ar",
            "8000",
            "-ac",
            "1",
            "-f",
            "f32le",
            str(raw),
        ],
        check=True,
    )
    return np.memmap(raw, dtype="<f4", mode="c")


def maps():
    data = json.loads(MAP.read_bytes())
    hashes = {r["reel"]: r["sha256"] for r in table(RECEIPT)}
    if {k: v["sha256"] for k, v in data.items()} != hashes:
        raise ValueError("GOSS source inventory mismatch")
    for reel, fit in data.items():
        t, g = np.array(fit["knots"]).T
        if (
            t[0] != 0
            or not np.all(np.diff(t) > 0)
            or not np.all(abs(np.diff(g) / np.diff(t) - 1) < 0.03)
            or not g[0] <= fit["start"] < fit["end"] <= g[-1]
        ):
            raise ValueError(f"Invalid GOSS timing curve for {reel}")
    return data


def identity(fit):
    return hashlib.sha256(json.dumps(fit, sort_keys=True).encode()).hexdigest()


def clips():
    for reel, fit in maps().items():
        yield Clip(
            fit["start"],
            fit["end"],
            fit["start"] - fit["knots"][0][1],
            f"SG_audio/A15_SG_{name(reel)}.mp3",
            priority=2,
            timing="waveform",
        )


def render(audio, media):
    from sg_late import sg_respeed

    kernel = sg_respeed.kernel_table(0.97)
    for reel, fit in maps().items():
        src = source(audio, reel)
        if sha(src) != fit["sha256"]:
            raise ValueError(f"Changed source {src}")
        folder = CACHE / "goss" / identity(fit)
        folder.mkdir(parents=True, exist_ok=True)
        pcm = folder / (name(reel) + ".s16")
        t, g = np.array(fit["knots"]).T
        n = round((g[-1] - g[0]) * 8000)
        if not pcm.exists() or pcm.stat().st_size != 2 * n:
            with TemporaryDirectory(dir=folder) as tmp:
                raw = decode(src, Path(tmp) / "source.raw", True)
                if abs(len(raw) / 8000 - t[-1]) > 0.002:
                    raise ValueError(f"Duration mismatch {src}")
                part = Path(tmp) / "audio.part"
                with part.open("wb") as f:
                    for i in range(0, n, 800000):
                        pos = (
                            np.interp(
                                np.arange(i, min(i + 800000, n)) / 8000, g - g[0], t
                            )
                            * 8000
                        )
                        y = sg_respeed.sinc_at(raw[:, None], pos, kernel)
                        np.clip(np.rint(y * 32768), -32768, 32767).astype("<i2").tofile(
                            f
                        )
                del raw
                part.replace(pcm)
        encode(pcm, media)
        yield {
            **json.loads(pcm.with_suffix(".receipt").read_bytes()),
            "goss_sha256": identity(fit),
        }


def check(records):
    expected = {f"A15_SG_{name(k)}.mp3": identity(v) for k, v in maps().items()}
    actual = {
        r["file"]: r.get("goss_sha256")
        for r in records
        if "GOSS" in r["file"] or "goss_sha256" in r
    }
    if actual != expected:
        raise ValueError("Wrong GOSS timing edition")
