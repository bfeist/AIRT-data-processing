"""Locate Hansen's text on the original acquisition clock for one stage 06b job."""
from bisect import bisect_right
from collections import defaultdict
import csv
from html import unescape
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np

from tape_metadata import digest, read, rows

HANSEN = Path("O:/30-track-audio/hansen_transcripts")


def fragments(tape):
    groups = defaultdict(list)
    with (tape.path / "source-fragments.tsv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            stem = Path(row["delivered_path"]).stem
            match = re.search(r"_CH(\d+)_", stem)
            if not match:  # unlabelled transfers have no delivered channel
                continue
            index = int(row.get("index") or stem.rsplit("-", 1)[1])
            # The first Apollo 15 inventory records mono PCM16 WAV sizes only.
            frames = int(row["frames"]) if row.get("frames") else (int(row["bytes"]) - 44) // 2
            groups[int(match[1])].append((index, stem, frames))
    # Ingest inserts measured silence between the two recorded neighbours.
    # Explicitly account for it, including gaps with no skipped sequence number.
    gaps = rows(tape.path / "hansen-replacements.tsv")
    for ch, entries in groups.items():
        missing = {Path(g["next_member"]).stem: g for g in gaps if int(g["channel"]) == ch}
        pieces = []
        expected, offset = 0, 0
        for index, stem, frames in sorted(entries):
            gap = missing.pop(stem, None)
            if gap:
                end = offset + int(gap["frames"])
                if (gap["tape"] != tape.name or not pieces or index < expected
                        or Path(gap["previous_member"]).stem != pieces[-1][0]
                        or offset != int(gap["start_frame"]) or end != int(gap["end_frame"])):
                    raise ValueError(f"Changed ingest gap before {stem}")
                pieces.append((None, end - offset))
                expected, offset = index, end
            if index != expected or frames <= 0:
                raise ValueError(f"Inconsistent fragment sequence at {stem}")
            pieces.append((stem, frames))
            offset += frames
            expected += 1
        if missing:
            raise ValueError(f"Unmatched ingest gaps on {tape.name} CH{ch:02}")
        groups[ch] = pieces
    return groups


class Hansen:
    def __init__(self, mission, root=HANSEN):
        path = root / f"Hansen-Transcripts-A{mission}.zip"
        self.sha = digest(path)
        self.zip = ZipFile(path)
        self.names = defaultdict(dict)
        for name in self.zip.namelist():
            if name.lower().endswith(".trs"):
                path = Path(name)
                names = self.names[path.parent.name]
                if path.stem in names:
                    raise ValueError(f"Duplicate Hansen source {name}")
                names[path.stem] = name

    def close(self):
        self.zip.close()

    def syncs(self, pieces):
        rows = []
        offset = 0
        for name, frames in pieces:
            if name:
                xml = self.zip.read(name).decode("latin1")
                for t, text in re.findall(r'<Sync time="([\d.]+)"\s*/>([^<]*)', xml):
                    if 0 <= float(t) < frames / 8000:
                        rows.append((offset / 8000 + float(t), unescape(text.strip())))
            offset += frames
        return sorted(rows)


class Sources:
    def __init__(self, tape, hansen):
        self.tape = tape
        self.hansen = hansen
        self.groups = fragments(tape)
        self.path = tape.path / "flutter/tape_map.npy"
        self.map_sha = digest(self.path)
        self.motion = np.load(self.path, mmap_mode="r")
        self.hashes = dict(hansen_sha256=hansen.sha, map_sha256=self.map_sha,
                           fragments_sha256=digest(tape.path / "source-fragments.tsv"))

        gaps = tape.path / "hansen-replacements.tsv"
        if gaps.is_file():
            self.hashes["gaps_sha256"] = digest(gaps)

    def channel(self, ch):
        folder = self.tape.path / f"channels/CH{ch:02}"
        flutter = read(folder / "flutter.json")
        if (flutter["tape"] != self.tape.name or flutter["channel"] != ch
                or flutter["sample_rate"] != 8000 or flutter["map_sha256"] != self.map_sha):
            raise ValueError(f"Wrong flutter receipt for {folder}")
        names = self.hansen.names[self.tape.name]
        pieces = [(names.get(stem), frames) for stem, frames in self.groups[ch]]
        if not pieces or sum(n for _, n in pieces) != flutter["source"]["frames"]:
            raise ValueError(f"Fragment frames do not match source for {folder}")
        return flutter, pieces

    def original(self, flutter, frames):
        """Same inverse as shared_render, sampled at utterance boundaries only."""
        data = self.motion
        start = flutter["source"]["start_seconds"]
        if "irig_first_tick" in flutter:
            idx, j = np.divmod(flutter["irig_first_tick"] + frames, 64)
            blocks = data[idx]
            positions = (blocks["base"] + blocks["step"] * j
                         + blocks["unit"] * blocks["residual"][np.arange(len(j)), j])
            return positions / 8000 - start
        times = start + (flutter["source_offset_frames"] + frames) / 8000
        # Avoid making a contiguous copy of a full multi-hour map for each lookup.
        hi = np.clip(np.searchsorted(data[:, 1], times), 1, len(data) - 1)
        left, right = data[hi - 1], data[hi]
        f = np.clip((times - left[:, 1]) / (right[:, 1] - left[:, 1]), 0, 1)
        return left[:, 0] + f * (right[:, 0] - left[:, 0]) - start

    def cases(self, segments, flutter, pieces, counts):
        syncs = self.hansen.syncs(pieces)
        times = [s[0] for s in syncs]
        ends = (np.cumsum([n for _, n in pieces]) / 8000).tolist()
        valid = {i: (s["sf"], s["ef"] - 1) for i, s in enumerate(segments)
                 if s.get("sf") is not None and s.get("ef") is not None
                 and 0 <= s["sf"] < s["ef"] <= flutter["frames"]}
        counts["untimed"] += len(segments) - len(valid)
        if not valid:
            return
        frames = np.array(list(valid.values()), dtype=np.int64).ravel()
        bounds = dict(zip(valid, self.original(flutter, frames).reshape(-1, 2)))
        for i, (a, b) in bounds.items():
            item = segments[i]
            if not item.get("words") or not item["text"].strip():
                counts["no_words"] += 1
                continue
            first, last = bisect_right(ends, a), bisect_right(ends, b)
            if a < 0 or last >= len(pieces) or any(not name for name, _ in pieces[first:last + 1]):
                counts["missing_hansen"] += 1
                continue
            lo = max(0, bisect_right(times, a - .4) - 1)
            text = " ".join(t for start, t in syncs[lo:bisect_right(times, b + .25)]
                            if start >= a - 9).strip()
            if not text or len(text.split()) > 60:
                counts["no_context"] += 1
                continue
            before = i - 1 in bounds and a - bounds[i - 1][1] < 6
            after = i + 1 in bounds and bounds[i + 1][0] - b < 6
            yield i, dict(before=segments[i - 1]["text"].strip() if before else "",
                          target=item["text"].strip(),
                          after=segments[i + 1]["text"].strip() if after else "", hansen=text)
