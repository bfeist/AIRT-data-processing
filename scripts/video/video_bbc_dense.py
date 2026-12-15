"""Dense BBC survey using scheduled SG and the original DVD pictures."""

import argparse
import time
from collections import defaultdict

import numpy as np
import torch
from video_bbc import WORK, picture_matches
from video_bbc_scan import DENSE, masters
from video_dvd_sync import search, windows
from video_sources import read_table, write_table
from video_sync import features, reference


def broad(sid, y):
    offsets = [
        float(h["get_s"]) - float(h["file_s"])
        for h in read_table(WORK / "hits.tsv")
        if h["source"] == sid
    ]
    lo, hi = int(min(offsets)) - 600, int(max(offsets) + len(y) / 8000) + 600
    # The compilation needs a mission-wide search. Find leads first, then refine locally.
    if sid.startswith("BBC-I-"):
        lo, hi = -10000, 1070000
    step = 4 if hi - lo > 50000 else 1
    q = [windows(features(x), step * 40) for x in y.T]
    channels = [{} for _ in q]
    for i, g, score, file in search(torch.cat(q), lo, hi, tile_seconds=300):
        ch, n = divmod(i, len(q[0]))
        t = 4 + n * step
        channels[ch][t] = (score, g, file, ch)
    # Some stereo pairs differ by a PAL field. Keep one programme clock
    # throughout each tape rather than switching channels at speech boundaries.
    print(sid, "channel counts", [len(c) for c in channels], flush=True)
    return max(channels, key=lambda c: (len(c), sum(h[0] for h in c.values())))


def precise(sid, y, hits):
    # Build 1 ms SG features in short blocks and test four-second windows
    # near the independent eight-second match. Do not join SG file boundaries.
    tiles = defaultdict(list)
    for t, (_, g, file, ch) in hits.items():
        tiles[int(g // 120) * 120].append((t, g, file, ch))
    queries = {ch: features(y[:, ch]) for ch in {h[3] for h in hits.values()}}
    width = 159 * 25 + 1
    out = []
    for start, points in sorted(tiles.items()):
        origin = start - 5
        refs = [
            reference(origin + i / 1000, start + 125 + i / 1000)[0] for i in range(25)
        ]
        bank = np.stack(refs, axis=2).reshape(10, -1)
        for t, g, file, ch in points:
            x = queries[ch][:, (t - 2) * 40 : (t + 2) * 40]
            j = round((g - origin - 2) * 1000) - 40
            block = bank[:, j : j + width + 80]
            patch = np.lib.stride_tricks.sliding_window_view(block, width, axis=1)[
                :, :, ::25
            ]
            scores = np.einsum("ijk,ik->j", patch, x) / np.maximum(
                np.linalg.norm(x) * np.sqrt(np.einsum("ijk,ijk->j", patch, patch)), 1e-8
            )
            k = int(scores.argmax())
            if 0 < k < 80 and scores[k] >= 0.35:
                out.append(
                    {
                        "source": sid,
                        "file_s": t,
                        "get_s": round(g + (k - 40) / 1000, 3),
                        "correlation": round(float(scores[k]), 5),
                        "reference": file,
                        "channel": ch,
                    }
                )
    return sorted(out, key=lambda p: p["file_s"])


def process(sid):
    with np.load(DENSE / f"{sid}.npz") as data:
        dest = DENSE / f"{sid}.pictures.tsv"
        if not dest.exists():
            pics = data["pics"]
            times = [(sid, i // 2 + 0.48 * (i % 2)) for i in range(len(pics))]
            write_table(dest, picture_matches(pics, times))
            print("pictures", sid, len(pics), flush=True)
        dest = DENSE / f"{sid}.audio.tsv"
        if not dest.exists():
            y = data["y"]
            torch.cuda.empty_cache()
            hits = broad(sid, y)
            torch.cuda.empty_cache()
            print("broad", sid, len(hits), flush=True)
            rows = precise(sid, y, hits)
            write_table(dest, rows)
            print("audio", sid, len(rows), flush=True)


if __name__ == "__main__":
    torch.cuda.set_per_process_memory_fraction(0.15)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="*")
    parser.add_argument(
        "--wait", action="store_true", help="Wait for a concurrent scan"
    )
    args = parser.parse_args()
    pending = set(args.sources or masters())
    if not pending.issubset(masters()):
        parser.error("Unknown BBC source")
    while pending:
        ready = [sid for sid in pending if (DENSE / f"{sid}.npz").exists()]
        if not ready:
            if not args.wait:
                raise FileNotFoundError(f"Scan missing for {sorted(pending)}")
            time.sleep(10)
        for sid in sorted(ready):
            process(sid)
            torch.cuda.empty_cache()
            pending.remove(sid)
