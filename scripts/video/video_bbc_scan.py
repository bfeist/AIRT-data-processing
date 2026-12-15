"""Single-pass PAL scan. Cache four channel audio, cut metrics and 2 fps pictures."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import lru_cache

import av
import cv2
import numpy as np
from scipy.signal import resample_poly
from video_bbc import WORK, unpack
from video_sources import media_path, sources

DENSE = WORK / "dense"


def masters():
    return {sid: r for sid, r in sources().items() if r["family"] == "bbc"}


class MediaReader:
    """Keep both access positions hot when MOV sound follows the video payload."""

    size = 8 * 1024 * 1024

    def __init__(self, path):
        self.f = path.open("rb", buffering=0)
        self.length = path.stat().st_size
        self.position = 0
        self.block = lru_cache(4)(self._block)

    def _block(self, i):
        self.f.seek(i * self.size)
        return self.f.read(self.size)

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        self.position = (0, self.position, self.length)[whence] + offset
        return self.position

    def read(self, n):
        parts = []
        while n and self.position < self.length:
            i, j = divmod(self.position, self.size)
            piece = self.block(i)[j : j + n]
            if not piece:
                raise EOFError(self.position)
            self.position += len(piece)
            n -= len(piece)
            parts.append(piece)
        return b"".join(parts)

    def close(self):
        self.block.cache_clear()
        self.f.close()


def scan(row, path):
    sid = row["source"]
    dest = DENSE / f"{sid}.npz"
    if dest.exists():
        return
    if path.stat().st_size != int(row["bytes"]):
        raise ValueError(path)
    mov = path.suffix.lower() == ".mov"
    pics, changes, raw, sound = [], [], [], []
    pos = 0
    prev = None
    print("start", sid, flush=True)
    with closing(MediaReader(path)) as inp, av.open(inp, buffer_size=1024 * 1024) as f:
        v = f.streams.video[0]
        v.thread_count = 3
        v.thread_type = "AUTO"
        for pkt in f.demux(v, f.streams.audio[0]):
            if pkt.stream == v:
                for frame in pkt.decode():
                    n = len(changes)
                    if abs(frame.time * 25 - n) > 0.001 or frame.is_corrupt:
                        raise ValueError((sid, n, frame.time))
                    plane = frame.planes[0]
                    dtype = np.uint16 if mov else np.uint8
                    a = np.frombuffer(plane, dtype).reshape(
                        -1, plane.line_size // np.dtype(dtype).itemsize
                    )[: frame.height, :720][-576:]
                    small = a[::8, ::8]
                    if mov:
                        small = (small >> 2).astype("B")
                    changes.append(
                        0 if prev is None else cv2.absdiff(prev, small).mean()
                    )
                    prev = small.copy()
                    if n % 25 in (0, 12):
                        pic = cv2.resize(a, (128, 96), interpolation=cv2.INTER_AREA)
                        pics.append((pic >> 2).astype("B") if mov else pic)
                    if n % 7500 == 0:
                        print(sid, n // 25, flush=True)
            elif pkt.pts is not None:
                if pkt.pts != pos or pkt.time_base * 48000 != 1:
                    raise ValueError((sid, pkt.pts, pos))
                pos += pkt.duration
                raw.append(bytes(pkt))
                if len(raw) >= 100 and pos % 6 == 0:
                    sound.append(downsample(raw, mov))
                    raw.clear()
    if raw:
        sound.append(downsample(raw, mov))
    y = np.concatenate(sound)
    if (
        len(changes) != round(float(row["video_duration_s"]) * 25)
        or len(y) != (pos + 5) // 6
    ):
        raise ValueError((sid, len(changes), pos, len(y)))
    tmp = dest.with_suffix(".tmp.npz")
    np.savez(tmp, y=y, changes=np.array(changes, "f"), pics=np.stack(pics))
    tmp.rename(dest)
    print("done", sid, len(changes), len(y), flush=True)


def downsample(raw, mov):
    samples = unpack(b"".join(raw), mov)
    # Interior blocks are aligned on six-sample boundaries. A partial final
    # block can have a fractional 8 kHz duration (e.g. H-01).
    return resample_poly(samples.astype("f") / 2**31, 1, 6, axis=0)


def cache(row):
    """Read one master sequentially over SMB, avoiding interleaved disk seeks."""
    path = media_path(row)
    target = DENSE / path.name
    if not target.exists():
        tmp = target.with_suffix(".partial")
        with path.open("rb", buffering=0) as src, tmp.open("wb") as dst:
            while block := src.read(8 * 1024 * 1024):
                dst.write(block)
        if tmp.stat().st_size != path.stat().st_size:
            raise ValueError(path)
        tmp.rename(target)
    return target


def run(rows):
    with ThreadPoolExecutor(2) as pool:
        pending = []
        for row in rows:
            sid = row["source"]
            if (DENSE / f"{sid}.npz").exists():
                continue
            print("read", sid, flush=True)
            path = cache(row)
            pending.append(pool.submit(scan, row, path))
            if len(pending) >= 3:
                pending.pop(0).result()
        for job in pending:
            job.result()


if __name__ == "__main__":
    import sys

    DENSE.mkdir(exist_ok=True)
    rows = [
        r for r in masters().values() if not sys.argv[1:] or r["source"] in sys.argv[1:]
    ]
    run(sorted(rows, key=lambda r: float(r["video_duration_s"])))
