"""Make 8 kHz SG web intermediates for later IA reels with saved transcript fits."""

import hashlib
import json
import subprocess
import sys

import numpy as np
from sg_replay import CACHE, HERE

sys.path.insert(0, str(HERE / "scripts"))
from _bootstrap import install

install()
import sg_respeed

LATE = HERE / "MISSION_DATA/15/catalog/sg_web/late_maps.json"


def prepare_late(wav, reel):
    pcm = CACHE / (reel["reel"] + ".s16")
    if pcm.exists() and pcm.stat().st_mtime_ns >= max(
        wav.stat().st_mtime_ns, LATE.stat().st_mtime_ns
    ):
        return
    with wav.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != reel["sha256"]:
            raise ValueError(f"Source hash mismatch for {wav}")
    # Downmix and band-limit once before applying the existing drift model.
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(wav),
            "-ar",
            "8000",
            "-ac",
            "1",
            "-f",
            "f32le",
            "pipe:1",
        ]
    )
    x = np.frombuffer(raw, "<f4")[:, None]
    t, u = sg_respeed.inverse_map(reel, len(x) / 8000)
    kernel = sg_respeed.kernel_table(0.97)
    n = round(u[-1] * 8000)
    tmp = pcm.with_suffix(".part")
    with tmp.open("wb") as f:
        for start in range(0, n, 800000):
            pos = (
                np.interp(np.arange(start, min(start + 800000, n)) / 8000, u, t) * 8000
            )
            y = sg_respeed.sinc_at(x, pos, kernel)
            np.clip(np.rint(y * 32768), -32768, 32767).astype("<i2").tofile(f)
    tmp.replace(pcm)
    print("Retimed", wav.name, flush=True)


if __name__ == "__main__":
    for reel in json.loads(LATE.read_text()).values():
        prepare_late(CACHE / reel["file"], reel)
