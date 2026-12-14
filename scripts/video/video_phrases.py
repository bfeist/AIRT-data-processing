"""Find coarse GET search windows from the existing DVD ASR and mission dialogue."""

import argparse
import json
import re
import sys
from pathlib import Path

from video_sources import ROOT, sources, write_table

sys.path.insert(0, str(ROOT / "scripts/00_common"))
from transcript_read import identity_rows

UTTERANCES = ROOT.parent / "AiRT2/public/15/indexes/utteranceData.csv"
DVD = Path("F:/30-track-processing-metadata/Apollo_15/shared/other-transcripts/dvd")


def phrases(text):
    words = re.findall(r"[a-z0-9]+", text.lower().replace("'", ""))
    for i in range(len(words) - 5):
        yield " ".join(words[i : i + 6])


def dialogue(path):
    """Keep only phrases unique to a single utterance time."""
    index = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        stamp, _, text, *_ = line.split("|")
        digits = stamp.lstrip("-")
        seconds = int(digits[:-4]) * 3600 + int(digits[-4:-2]) * 60 + int(digits[-2:])
        get = -seconds if stamp.startswith("-") else seconds
        for phrase in phrases(text):
            if index.setdefault(phrase, get) != get:
                index[phrase] = None
    return index


def find(folder, index, inventory):
    identity = json.loads((folder / "source.json").read_bytes())["identity"]
    sid = identity["key"].split("/")[1]
    row = inventory[sid]
    if identity["relpath"] != row["filename"]:
        raise ValueError(f"Transcript does not belong to {sid}")
    origin = identity["pts_origin_s"] - float(row["origin_s"])
    for segment in identity_rows(folder):
        if segment.get("sf") is None:
            continue
        hits = {
            p: index[p] for p in phrases(segment["text"]) if index.get(p) is not None
        }
        if len(set(hits.values())) == 1:
            phrase, get = next(iter(hits.items()))
            yield {
                "source": sid,
                "stream": identity["stream"],
                "identity": folder.name,
                "segment_s": round(origin + segment["sf"] / identity["sample_rate"], 3),
                "utterance_get_s": get,
                "phrase": phrase,
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dvd",
        type=Path,
        default=DVD,
        help="One transcript store's sources/dvd folder",
    )
    parser.add_argument("--utterances", type=Path, default=UTTERANCES)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    index = dialogue(args.utterances)
    inventory = sources()
    hits = []
    for record in sorted(args.dvd.glob("*/*/*/source.json")):
        matches = list(find(record.parent, index, inventory))
        print(record.parent.relative_to(args.dvd), len(matches), "phrase leads")
        hits.extend(matches)
    write_table(args.out, hits)


if __name__ == "__main__":
    main()
