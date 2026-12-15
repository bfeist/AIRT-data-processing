"""Search navigated DVD audio in batches on CUDA. Same grid as sg_replay."""

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import torch
from video_dvd import WORK
from video_sources import write_table
from video_sync import SG, features, reference, soundtrack

# Broad GET search regions, not placement constraints on the final edit.
REGIONS = {
    (1, 3): (-43660, 0),
    (4, 2): (515000, 545000),
    (4, 3): (585000, 595000),
    (5, 2): (588000, 615000),
    (3, 2): (430000, 480000),
    (3, 3): (500000, 530000),
    (2, 2): (0, 460000),
    (2, 3): (420000, 465000),
    (1, 5): (0, 30000),
    (6, 2): (610000, 710000),
    (6, 3): (850000, 900000),
    (6, 4): (1030000, 1070000),
}


def windows(x, step):
    matrix = torch.as_tensor(x, device="cuda").T.unfold(0, 320, step).flatten(1)
    return torch.nn.functional.normalize(matrix, dim=1, eps=1e-6).half()


def tiles(lo, hi, tile_seconds=3600):
    with ThreadPoolExecutor(3) as pool:
        pending = []
        for start in range(lo, hi, tile_seconds):
            pending.append(
                (
                    start,
                    pool.submit(reference, start, min(start + tile_seconds + 8, hi)),
                )
            )
            if len(pending) == 3:
                yield pending.pop(0)
        yield from pending


def search(query, lo, hi, *, tile_seconds=3600):
    # Compare normalized 8 s vectors, keeping the best and an independent
    # competitor per tile. Recheck the margin across tile boundaries.
    peaks = []
    spans = []
    for start, future in tiles(lo, hi, tile_seconds):
        try:
            ref, parts = future.result()
        except ValueError as e:
            if "No SG coverage" in str(e):
                continue
            raise
        if ref.shape[1] < 320:
            continue
        spans.extend(parts)
        y = windows(ref, 1)
        pairs = []
        for x in query.split(512):
            cc = x @ y.T
            best, j = cc.max(dim=1)
            mask = (j[:, None] + torch.arange(-80, 81, device="cuda")).clamp(
                0, len(y) - 1
            )
            cc.scatter_(1, mask, -1.0)
            pairs.append(
                torch.stack([best.float(), j.float(), cc.amax(dim=1).float()], 1)
            )
        peaks.append((start, torch.cat(pairs).cpu().numpy()))
        del y
    if not peaks:
        return
    values = np.stack([p[:, 0] for _, p in peaks])
    for i, k in enumerate(values.argmax(axis=0)):
        start, p = peaks[k]
        score, j, second = p[i]
        values[k, i] = -1
        if score <= 0.25 or score <= max(second, values[:, i].max()) + 0.075:
            continue
        get = start + float(j) / 40 + 4
        for a, b, file in spans:
            if a <= get - 4 and get + 4 <= b:
                yield i, get, float(score), file
                break


def measure(d, t):
    lo, hi = REGIONS[d, t]
    index, queries, streams = [], [], []
    for path in sorted(WORK.glob(f"D{d}T{t}C??A?.json")):
        meta = json.loads(path.read_bytes())
        for n, s in enumerate(meta["streams"][1:]):
            data = soundtrack(path.with_suffix(".mkv"), n)
            origin = float(s["start_time"])
            streams.append(
                {
                    "source": path.stem,
                    "stream": n,
                    "start_s": origin,
                    "pcm_s": len(data) / 16000,
                    "pcm_sha256": hashlib.sha256(data).hexdigest(),
                    "search_lo": lo,
                    "search_hi": hi,
                }
            )
            if len(data) < 129000:
                continue
            q = windows(features(np.frombuffer(data, "<i2").astype("f") / 32768), 160)
            queries.append(q)
            index.extend(
                (path.stem, n, round(origin + 4 + i * 4, 3)) for i in range(len(q))
            )
    if not queries:
        raise ValueError(f"No queries D{d}T{t}")
    hits = []
    for i, get, score, file in search(torch.cat(queries), lo, hi):
        name, n, at = index[i]
        hits.append(
            {
                "source": name,
                "stream": n,
                "file_s": at,
                "get_s": get,
                "correlation": round(score, 4),
                "reference": file,
            }
        )
    write_table(WORK / f"D{d}T{t}.streams.tsv", streams)
    write_table(
        WORK / f"D{d}T{t}.hits.tsv",
        hits,
        ["source", "stream", "file_s", "get_s", "correlation", "reference"],
    )
    print(d, t, len(streams), len(index), len(hits), flush=True)


if __name__ == "__main__":
    print(hashlib.sha256(SG.read_bytes()).hexdigest(), flush=True)
    for pair in sys.argv[1:]:
        measure(*map(int, pair))
