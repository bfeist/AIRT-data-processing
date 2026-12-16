"""Run the SG transcript anchor workflow on a NARA mix or decoded mono reel.

Give each completed ASR identity directory (containing source.json). A GET
range narrows the text search only. The transcript fit is an independent
check for IRIG mixes and a candidate timing map for uncoded sources.
"""
import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _bootstrap import install

install()
import md_pao
import md_sg
import sg_drift_fit
import transcript_times
from md_common import SCRAPED, format_get, parse_get, read_tsv
from transcript_times import write_tsv
from transcript_read import identity_chunks


def announcements():
    rows = read_tsv(SCRAPED / "transcript_pao_corrected.tsv")
    if not rows:
        raise FileNotFoundError("Run the SG transcript PAO stage first")
    for row in rows:
        row["segment"] = int(row["segment"]) if row["segment"] else None
        row["t"] = parse_get(row["get"])
        row["ctokens"] = [t for _, _, t in md_pao.word_spans(row["text_corrected"])]
    return md_sg.load_pao_announcements(rows)


def timing(receipt, renders=None):
    """Only trust timing from the render bound to this transcript."""
    source = receipt["identity"]
    if renders:
        wav = Path(receipt["source"]["path"])
        name, track = wav.stem.rsplit("_", 1)
        folder = renders / ("255-PAOa-" + name)
        meta = json.loads((folder / (name + ".json")).read_bytes())
        output = meta["outputs"][track]
        if not wav.samefile(folder / output["file"]) or output["frames"] != source["frames"]:
            raise ValueError(f"Not the rendered track: {wav}")
        from audio_sources import file_sha256
        if file_sha256(wav) != source["content_sha256"]:
            raise ValueError(f"Source changed after transcription: {wav}")
        return meta["segments"]
    if source["collection"] != "sg_nara_respeed":
        return []
    name = source["key"].split("/")[-1]
    path = Path(receipt["source"]["path"]).with_name(name + ".json")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != source["review_sha256"]:
        raise ValueError(f"Changed NARA metadata: {path}")
    return json.loads(data)["segments"]


def timed_matches(segments, clock, name, events):
    """Find sparse individual utterances even when offset voting is inconclusive."""
    words, times = [], []
    for seg in segments:
        for word in seg["words"]:
            for s in clock:
                if s["output_start_s"] <= word["s"] < s["output_end_s"]:
                    words.append(word)
                    times.append(word["s"] + s["get_equals_output_plus_s"])
                    break
    return transcript_times.match([w["tok"] for w in words], times, ["map"] * len(times),
                                  events, name, [w["p"] for w in words])


def process(identity, out, events, pao, bounds, timed_events, renders):
    receipt = json.loads((identity / "source.json").read_bytes())
    source = receipt["identity"]
    cursor = 0
    for _, chunk in identity_chunks(identity):
        first, last = chunk["cut_frames"]
        if first != cursor or last <= first:
            raise ValueError(f"Noncontiguous ASR chunks in {identity}")
        cursor = last
    if cursor != source["frames"]:
        raise ValueError(f"Finish transcription of {identity} first")
    clock = timing(receipt, renders)
    if bounds:
        start, end = bounds
    elif clock:
        start = format_get(round(clock[0]["output_start_s"] + clock[0]["get_equals_output_plus_s"]))
        end = format_get(round(clock[-1]["output_end_s"] + clock[-1]["get_equals_output_plus_s"]))
    else:
        raise ValueError("Give --get START END for an uncoded source")
    name = source["key"].split("/")[-1]
    reel = dict(reel=name, file=Path(source["relpath"]).name,
                duration_s=source["frames"] / source["sample_rate"],
                sha256=source["content_sha256"], pao_get_start=start, pao_get_end=end,
                segment_first="", segment_last="")
    span = md_sg.reel_span(reel)
    candidates = [a for a in pao if not span or span[0] - 600 <= a["t"] <= span[1] + 600]
    numbers = [a["segment"] for a in candidates if a["segment"] is not None]
    if numbers:
        reel.update(segment_first=str(min(numbers)), segment_last=str(max(numbers)))
    segments = md_sg.load_asr(identity)
    intervals = md_sg.find_pao(reel, segments, candidates)
    excluded = {i for p in intervals for i in p["_segs"]}
    grid, anchors = md_sg.match_reel(reel, segments, events, excluded)
    folder = out / name / identity.name
    folder.mkdir(parents=True, exist_ok=True)
    if clock:
        matches = timed_matches(segments, clock, name, timed_events)
        write_tsv(folder / "timed_matches.tsv", transcript_times.FIELDS, matches)
    write_tsv(folder / "pao.tsv", md_sg.PAO_FIELDS, intervals)
    write_tsv(folder / "offsets.tsv", md_sg.OFFSET_FIELDS, grid)
    for a in anchors:
        a["flags"] = ";".join(a["flags"])
        for i, s in enumerate(clock):
            if s["output_start_s"] <= a["source_s"] < s["output_end_s"]:
                a["segment"] = i
                a["map_minus_transcript_s"] = round(s["get_equals_output_plus_s"] - a["offset_s"], 4)
                break
    write_tsv(folder / "anchors.tsv", (*md_sg.ANCHOR_FIELDS, "segment", "map_minus_transcript_s"), anchors)
    usable = [a for a in anchors if a["status"] in sg_drift_fit.WEIGHT]
    fit = sg_drift_fit.fit_reel(reel, usable, [], None)
    fit.pop("_arrays", None)
    record = dict(identity=str(identity.resolve()), search_get=[start, end],
                  counts=Counter(a["status"] for a in anchors), reels=[fit])
    (folder / "candidate.json").write_bytes((json.dumps(record, indent=2) + "\n").encode())
    print(name, record["counts"], fit["status"], fit.get("cv_mae_s"), folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identity", nargs="+", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--renders", type=Path, help="NARA respeed root for individual track WAVs or hard links")
    parser.add_argument("--get", nargs=2, metavar=("START", "END"), help="Search range for an uncoded reel")
    args = parser.parse_args()
    if args.get:
        start, end = map(parse_get, args.get)
        if start is None or end is None or end <= start:
            parser.error("Expected increasing GET bounds in HHH:MM:SS")
    events, pao = md_sg.load_events(), announcements()
    timed_events = transcript_times.load_events()
    for identity in args.identity:
        process(identity, args.out, events, pao, args.get, timed_events, args.renders)


if __name__ == "__main__":
    main()
