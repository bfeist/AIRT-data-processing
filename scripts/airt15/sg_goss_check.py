"""Check decoded GOSS playback against calls withheld from the timing curves."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from sg_goss import decode, maps, name
from sg_goss_fit import HOLD
from sg_media import CATALOG, MEDIA
from sg_replay import RANGES, features, match


def main():
    segments = json.loads((CATALOG / "manifest.json").read_bytes())["segments"]
    line = next(
        r.split("|")
        for r in RANGES.read_text().splitlines()
        if r.startswith("T510111|") and r.split("|")[4] == "15"
    )
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        ref = decode(
            MEDIA.parent / "MOCR_audio/T510111/A15_T510111_CH15.mp3", root / "ref.raw"
        )
        origin = float(line[5]) - float(line[7])
        ia = decode(MEDIA / "A15_SG_600-AAA.mp3", root / "ia.raw")
        ia_clip = next(s for s in segments if s["file"].endswith("600-AAA.mp3"))
        for reel, fit in maps().items():
            s = next(s for s in segments if name(reel) in s["file"])
            audio = decode(MEDIA.parent / s["file"], root / (name(reel) + ".raw"))
            for lo, hi in HOLD[reel[-5:]]:
                a, b = np.interp([lo, hi], *np.array(fit["knots"]).T)
                if not s["start"] <= a < b <= s["end"]:
                    raise ValueError("Held-out call missing from edit")
                start = round((a - s["start"] + s["offset"]) * 8000)
                x = features(audio[start : start + round((b - a) * 8000)])
                for channel, y, zero in [
                    ("CH15", ref, origin),
                    ("IA600", ia, ia_clip["start"] - ia_clip["offset"]),
                ]:
                    if a < zero:
                        continue
                    i = round((a - zero - 10) * 8000)
                    refx = features(y[i : i + round((b - a + 20) * 8000)])
                    shifts = [
                        round(j - k - 10, 3) for k, j, cc in match(x, refx) if cc > 0.5
                    ]
                    print(
                        reel,
                        lo,
                        channel,
                        len(shifts),
                        np.median(shifts) if shifts else None,
                        max(map(abs, shifts), default=None),
                    )
                    if not shifts or max(map(abs, shifts)) > (
                        0.25 if channel == "CH15" else 0.8
                    ):
                        raise ValueError((reel, lo, shifts))
            del audio
        del y, ref, ia


if __name__ == "__main__":
    main()
