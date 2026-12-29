"""Plan or run stage 06b on one mission's already delivered timed transcripts."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
from hashlib import sha256
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _bootstrap import install

install()
from airt.transcripts import edition_root
from correction_inputs import HANSEN, Hansen, fragments
from flutter_plan_store import planning_lock
from tape_metadata import ROOT, Tape, digest, put, read
from transcript_correction import VERSION, apply, encoded, run


def parse(raw):
    """Keep the original cells for publication, including flags and blank times."""
    lines = [line.split("\t") for line in raw.decode("utf-8-sig").splitlines()]
    header = lines[0]
    if header[:4] != ["kind", "segment", "word", "text"]:
        raise ValueError("Unexpected timed transcript columns")
    start, end = (header.index(k) for k in ("source_start_s", "source_end_s"))
    segments = []
    for line in lines[1:]:
        kind, i, w, text = line[:4]
        if kind == "segment" and int(i) == len(segments):
            segments.append(dict(text=text, line=line, words=[],
                                 sf=round(float(line[start]) * 8000) if line[start] else None,
                                 ef=round(float(line[end]) * 8000) if line[end] else None))
        elif (kind == "word" and segments and int(i) == len(segments) - 1
              and int(w) == len(segments[-1]["words"])):
            segments[-1]["words"].append(dict(w=text, line=line))
        else:
            raise ValueError("Unexpected timed transcript row order")
    return lines, segments


class Edition:
    def __init__(self, final, name, records=None):
        self.source = final / name
        self.root = edition_root(final, name)
        self.records = records / name / VERSION if records else None
        self.entries = {}

    def patch(self, ch):
        return self.root / VERSION / f"CH{ch:02}/correction.json"

    def receipt(self, ch, flutter):
        folder = self.source / f"CH{ch:02}"
        path = folder / "timed_transcript.tsv"
        meta = folder / "timed_transcript.json"
        if not meta.is_file():
            # Early deliveries split the TSV and its receipt between two trees.
            mission = self.source.parent.parent.name.removesuffix("_30-Track")
            meta = (self.source.parent.parent / "metadata" / mission / "tapes" / self.source.name
                    / "delivery" / folder.name / "timed_transcript.json")
        receipt = read(meta)
        identity = Path(receipt["inputs"]["transcript_identity"].replace("\\", "/"))
        if (flutter["tape"] != self.source.name or flutter["channel"] != ch
                or receipt["status"] != "complete" or not path.is_file()
                or identity.parent.name != folder.name or self.source.name not in identity.parts
                or receipt["time_basis"]["canonical_origin_s"] != flutter["start_seconds"]):
            raise ValueError(f"Different tape, channel or clock at {path}")
        return path, receipt

    def load(self, ch, flutter):
        path, receipt = self.receipt(ch, flutter)
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != receipt["tsv_sha256"]:
            raise ValueError(f"Changed base transcript {path}")
        if receipt["inputs"].get("correction_sha256"):
            self.entries[path.parent.name] = dict(base=receipt["tsv_sha256"], native=True)
            return path, None
        if self.records:
            saved = self.records / f"CH{ch:02}.json"
            if saved.is_file():
                put(self.patch(ch), saved.read_bytes())
        self.lines, segments = parse(raw)
        if len(segments) != receipt["counts"]["segments"]:
            raise ValueError(f"Segment count mismatch {path}")
        return path, segments

    def write(self, ch, segments, record):
        apply(segments, record["edits"])
        for s in segments:
            s["line"][3] = s["text"]
            for word in s["words"]:
                word["line"][3] = word["w"]
        patch = self.patch(ch)
        if self.records:
            saved = self.records / f"CH{ch:02}.json"
            put(saved, patch.read_bytes())
            if digest(saved) != digest(patch):
                raise ValueError(f"Failed to verify archived correction {saved}")
        path = patch.with_name("timed_transcript.tsv")
        raw = "".join("\t".join(line) + "\n" for line in self.lines).encode()
        put(path, raw)
        self.entries[f"CH{ch:02}"] = dict(base=record["inputs"]["transcript_sha256"],
                                         corrected=digest(path), patch=digest(patch),
                                         counts=record["counts"])

    def publish(self, channels):
        if set(self.entries) != {f"CH{ch:02}" for ch in channels}:
            raise ValueError(f"Incomplete edition {self.source}")
        for tag, row in self.entries.items():
            if digest(self.source / tag / "timed_transcript.tsv") != row["base"]:
                raise ValueError(f"Base changed during correction {self.source}/{tag}")
        manifest = encoded(dict(version=VERSION, channels=self.entries))
        if self.records:
            saved = self.records / "manifest.json"
            put(saved, manifest)
            if saved.read_bytes() != manifest:
                raise ValueError(f"Failed to verify archived manifest {saved}")
        put(self.root / "active.json", manifest)


def inventory(final, mission, only=None):
    tapes = defaultdict(list)
    with (final / "tape_channel_key.tsv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            name, tag = row["tape"], row["delivered_channel"]
            if (not re.fullmatch(rf"A{mission}_T\d+", name) or not re.fullmatch(r"CH\d\d", tag)
                    or int(tag[2:]) in tapes[name]):
                raise ValueError(f"Unexpected or duplicate channel {name}/{tag}")
            tapes[name].append(int(tag[2:]))
    if not tapes or (only and only not in tapes):
        raise ValueError("No matching delivered tapes")
    return {k: sorted(v) for k, v in sorted(tapes.items()) if not only or k == only}


def plan(tape, final, channels, hansen):
    edition = Edition(final, tape.name)
    groups = fragments(tape)
    names = hansen.names[tape.name]
    stats = Counter(tapes=1, channels=len(channels))
    if not (tape.path / "flutter/tape_map.npy").is_file():
        raise ValueError(f"Missing tape map for {tape.name}")
    for ch in channels:
        f = read(tape.path / f"channels/CH{ch:02}/flutter.json")
        _, receipt = edition.receipt(ch, f)
        pieces = groups[ch]
        if not pieces or sum(n for _, n in pieces) != f["source"]["frames"]:
            raise ValueError(f"Check fragment coverage for {tape.name} CH{ch:02}")
        stats["fragments"] += len(pieces)
        stats["missing_trs"] += sum(stem not in names for stem, _ in pieces)
        stats["segments"] += receipt["counts"]["segments"]
        stats["native"] += int(bool(receipt["inputs"].get("correction_sha256")))
    stats["published"] += int((edition.root / "active.json").is_file())
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mission", type=int, choices=range(7, 18))
    parser.add_argument("--tape", help="One delivered tape, e.g. A15_T510073")
    parser.add_argument("--final", type=Path, help="Directory containing tape_channel_key.tsv and tape folders")
    parser.add_argument("--metadata", type=Path, default=ROOT)
    parser.add_argument("--hansen", type=Path, default=HANSEN)
    parser.add_argument("--records", type=Path, help="Durable patch archive (default N for standard deliveries)")
    parser.add_argument("--workers", type=int, choices=range(1, 17), default=16)
    parser.add_argument("--watch-hgx", action="store_true",
                        help="Stream HGX thinking and answers during --run. Use --workers 1 for individual deltas.")
    parser.add_argument("--run", action="store_true", help="Process and select complete tapes. Default is inventory only.")
    args = parser.parse_args()
    directory = f"Apollo_{args.mission:02}_30-Track/final"
    final = args.final or Path("D:/") / directory
    if not args.final and not (final / "tape_channel_key.tsv").is_file():
        final = Path("O:/30-track-audio") / directory
    tapes = inventory(final, args.mission, args.tape)
    records = args.records
    if not records and final in (Path("D:/") / directory, Path("O:/30-track-audio") / directory):
        records = (Path("N:/Projects/Apollo/Mission Data") / f"Apollo {args.mission}"
                   / "Processing records/30-track transcript corrections")
    total = Counter()
    with closing(Hansen(args.mission, args.hansen)) as hansen:
        for name, channels in tapes.items():
            tape = Tape(args.metadata, name)
            stats = plan(tape, final, channels, hansen)
            total.update(stats)
            print(name, dict(stats), flush=True)
            if args.run:
                with planning_lock(tape.processing / "jobs" / name):
                    edition = Edition(final, name, records)
                    run(tape, channels, hansen, args.workers, final=edition, watch_hgx=args.watch_hgx)
                    edition.publish(channels)
                    print("Selected", edition.root, flush=True)
    print("Processed" if args.run else "Inventory only", final, dict(total))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped correction. Re-run the same command to resume from checkpoints.")
        raise SystemExit(130) from None
