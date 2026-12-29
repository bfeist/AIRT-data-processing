"""Rebuild the Apollo 7 README charts from portable metadata. Optionally audit delivery."""

import argparse
import csv
import hashlib
import json
import wave
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch, Rectangle


MISSION = Path(__file__).resolve().parents[2] / "MISSION_DATA/7"
INK, BLUE, TEAL, GOLD, GREY = "#173047", "#315f98", "#087970", "#efb553", "#dfe6eb"


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def read_tape(root, summary):
    folder = root / "tapes" / summary["tape"]
    timing = json.loads((folder / "timing/plan.json").read_bytes())
    heads = json.loads((folder / "timing/head_rows.json").read_bytes())
    motion = json.loads((folder / "flutter/plan.json").read_bytes())
    channels = rows(folder / "channels.tsv")
    segments = [(s["tape_start_s"], s["tape_end_s"], s["get_equals_output_plus_s"])
                for s in timing["get_placement"]["segments"]]
    duration = timing["input_duration_seconds"]
    gaps = sum(end - start for start, end in timing["support"].get("unsupported", []))
    if abs(sum(end - start for start, end, _ in segments) + gaps - duration) > 0.001:
        raise ValueError(f"Check timing support on {folder.name}")
    if {c["delivered_channel"] for c in channels} != {f"CH{i:02}" for i in range(2, 31)}:
        raise ValueError(f"Unexpected delivery on {folder.name}")
    print(folder.name, summary["head"], summary["get_start"], summary["get_stop"],
          len(segments), f"{gaps:.2f}", summary["mapped"], f"{heads['late_row_gap_s']:.4f}")
    return folder, summary, segments, duration, heads, motion, channels


def legend(fig, items):
    fig.legend(handles=[Patch(color=color, label=name) for color, name in items],
               loc="lower center", ncol=len(items), frameon=False, fontsize=11)


def write_intervals(tapes, path):
    """Export the selected earlier-row segments, retaining precision and source identity."""
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["tape", "head", "method", "segment", "tape_start_s", "tape_end_s",
                         "get_equals_output_plus_s", "get_start_s", "get_end_s", "plan_sha256"])
        for folder, summary, *_ in tapes:
            source = (folder / "timing/plan.json").read_bytes()
            plan = json.loads(source)
            for s in plan["get_placement"]["segments"]:
                a, b, k = s["tape_start_s"], s["tape_end_s"], s["get_equals_output_plus_s"]
                writer.writerow([folder.name, summary["head"], plan["method"], s["segment"],
                                 a, b, k, a + k, b + k, hashlib.sha256(source).hexdigest()])


def coverage(tapes, out):
    fig, (timeline, local) = plt.subplots(1, 2, figsize=(14, 5.8), width_ratios=[1.5, 1])
    fig.subplots_adjust(left=.106, right=.98, top=.88, bottom=.17, wspace=.09)
    labels = [f"{s['tape'][3:]}   {s['head']}" for _, s, *_ in tapes]
    for ax in (timeline, local):
        ax.set_ylim(len(tapes) - .5, -.5)
        ax.set_yticks([])
        ax.grid(axis="x", color=GREY, linewidth=.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0, pad=7)
        ax.spines[:].set_visible(False)
    timeline.set_yticks(range(len(tapes)), labels)
    timeline.set(xlim=(-8, 265), xticks=range(0, 265, 24))
    local.set(xlim=(0, 17.25), xticks=range(0, 18, 2))
    timeline.set_title("Ground elapsed time (hours)", loc="left", pad=15, weight="bold")
    local.set_title("Hours from each corrected tape start", loc="left", pad=15, weight="bold")
    for i, (_, summary, segments, duration, *_) in enumerate(tapes):
        color = BLUE if summary["head"].startswith("HR1") else TEAL
        local.barh(i, duration / 3600, color=GREY, height=.58)
        timeline.axhline(i, color="#edf1f4", zorder=0)
        for start, end, offset in segments:
            width = (end - start) / 3600
            timeline.barh(i, width, left=(start + offset) / 3600, color=color, height=.58)
            local.barh(i, width, left=start / 3600, color=color, height=.58)
    legend(fig, [(BLUE, "HR1 with GET"), (TEAL, "HR2 with GET"), (GREY, "Audio without GET")])
    fig.savefig(out / "timing.png", dpi=150)
    plt.close(fig)


def motion_sources(tapes, out):
    fig, ax = plt.subplots(figsize=(14, max(5.3, .38 * len(tapes))))
    fig.subplots_adjust(left=.07, right=.97, top=.88, bottom=.18)
    ax.set(xlim=(0, 17.5), xticks=range(18), ylim=(len(tapes) - .5, -.5))
    ax.set_yticks(range(len(tapes)), [s["tape"].split("_")[-1] for _, s, *_ in tapes])
    ax.tick_params(length=0, pad=7)
    ax.spines[:].set_visible(False)
    ax.set_title("Tape motion evidence by hour of original playback", loc="left", pad=15,
                 weight="bold")
    for i, (folder, *_) in enumerate(tapes):
        for window in json.loads((folder / "flutter/selection.json").read_bytes()):
            source = window["selected"]
            if window.get("estimate"):
                color = BLUE
            elif source == "irig-b/CH30":
                color = TEAL
            elif source is None:
                color = GREY
            elif source.startswith("qualified_"):
                color = GOLD
            else:
                raise ValueError(source)
            start, end = window["start_seconds"], window["end_seconds"]
            ax.barh(i, (end - start) / 3600, left=start / 3600, height=.65, color=color)
    legend(fig, [(TEAL, "IRIG-B waveform"), (GOLD, "Qualified tones"),
                 (BLUE, "Estimated edge rate"), (GREY, "Bypass")])
    fig.savefig(out / "motion.png", dpi=150)
    plt.close(fig)


def channel_key(tapes, out):
    fig, ax = plt.subplots(figsize=(14, max(5.7, .42 * len(tapes))))
    fig.subplots_adjust(left=.065, right=.99, top=.82, bottom=.15)
    ax.set(xlim=(1.5, 30.5), ylim=(len(tapes) - .5, -.5))
    ax.set_xticks(range(2, 31), [f"{n:02}" for n in range(2, 31)])
    ax.set_yticks(range(len(tapes)), [s["tape"].split("_")[-1] for _, s, *_ in tapes])
    ax.xaxis.tick_top()
    ax.tick_params(length=0, pad=7)
    ax.spines[:].set_visible(False)
    ax.set_title("Recorded track by delivered channel (CH02–CH30)", loc="left", pad=15,
                 weight="bold")
    colors = {"high": TEAL, "medium": "#b8dfda", "low": "#ffe1a6"}
    for i, (_, _, _, _, heads, _, channels) in enumerate(tapes):
        for row in channels:
            n = int(row["delivered_channel"][2:])
            mapped = row["mapped_track"] != "No track"
            color = colors[row["confidence"]] if mapped else GREY
            ax.add_patch(Rectangle((n - .5, i - .5), 1, 1, fc=color, ec="white"))
            label = row["mapped_track"][2:] if mapped else "–"
            ax.text(n, i, label, ha="center", va="center", fontsize=10,
                    color="white" if color == TEAL else INK)
            if "?" in heads["channels"][str(n)]["rows"]:
                ax.plot(n + .34, i - .29, "o", color="#a72f21", markersize=4)
    legend(fig, [(c, k.capitalize() + " confidence") for k, c in colors.items()] +
           [(GREY, "Unmapped"), ("#a72f21", "Head row unresolved")])
    fig.savefig(out / "channels.png", dpi=150)
    plt.close(fig)


def report(tapes):
    totals = Counter()
    spans = []
    for folder, _, segments, duration, heads, motion, channels in tapes:
        totals["source fragments"] += len(rows(folder / "source-fragments.tsv"))
        totals["input seconds"] += motion["end_seconds"] - motion["start_seconds"]
        totals["corrected seconds"] += duration
        for key in ("irig_seconds", "tone_seconds", "bypass_seconds"):
            totals[key] += motion["map"].get(key, 0)
        for c in rows(folder / "crosstalk.tsv"):
            if float(c["applied_seconds"]):
                totals[c["direction"]] += 1
                totals["crosstalk seconds"] += float(c["applied_seconds"])
        totals.update(c["confidence"] if c["mapped_track"] != "No track" else "unmapped"
                      for c in channels)
        totals["unknown row"] += sum("?" in v["rows"] for v in heads["channels"].values())
        for start, end, offset in segments:
            totals["placed seconds"] += end - start
            spans.append((start + offset, end + offset))
    last = float("-inf")
    for start, end in sorted(spans):
        totals["distinct GET seconds"] += max(0, end - max(start, last))
        last = max(end, last)
    for name, value in sorted(totals.items()):
        print(name, round(value, 4))


def audit(tapes, archive, processing):
    """Check WAV headers and the local transcript copies against archive receipts."""
    frames = placed = blank = 0
    for folder, _, segments, *_, channels in tapes:
        tape = folder.name
        receipt = archive / "metadata/Apollo_07/tapes" / tape / "archive.json"
        hashes = json.loads(receipt.read_bytes())["files"]
        for row in channels:
            wav = archive / "final" / row["final_wav"]
            with wave.open(str(wav)) as stream:
                if stream.getparams()[:3] != (1, 2, 8000) or stream.getcomptype() != "NONE":
                    raise ValueError(wav)
                frames += stream.getnframes()
            name = row["delivered_channel"] + "/timed_transcript.tsv"
            data = (processing / "receipts/retimed" / tape / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != hashes[name]:
                raise ValueError(f"Transcript differs from receipt: {tape}/{name}")
            for line in data.splitlines():
                if not line.startswith(b"segment\t"):
                    continue
                fields = line.split(b"\t")
                if not fields[8]:
                    blank += 1
                    continue
                start, get = float(fields[6]), float(fields[8])
                if not any(a - .0002 <= start <= b + .0002 and abs(start + k - get) < .0002
                           for a, b, k in segments):
                    raise ValueError(f"Check GET on {tape}/{name} at {start}")
                placed += 1
    print(f"{frames / 8000 / 3600:.2f} track-hours, {placed} timed starts, {blank} blank")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", type=Path,
                        default=Path("F:/30-track-processing-metadata/Apollo_07"))
    parser.add_argument("--out", type=Path, default=MISSION / "figures")
    parser.add_argument("--intervals", type=Path, help="Export selected GET intervals to a TSV")
    parser.add_argument("--audit", type=Path, metavar="ARCHIVE",
                        help="Also read WAV headers and check local transcript copies")
    args = parser.parse_args()
    summary = rows(args.metadata / "shared/tape_summary.tsv")
    tapes = [read_tape(args.metadata, row) for row in summary]
    report(tapes)
    if args.intervals:
        write_intervals(tapes, args.intervals)
    args.out.mkdir(exist_ok=True, parents=True)
    plt.rcParams.update({"text.color": INK, "xtick.color": INK, "ytick.color": INK})
    coverage(tapes, args.out)
    motion_sources(tapes, args.out)
    channel_key(tapes, args.out)
    if args.audit:
        audit(tapes, args.audit, args.metadata.parent / "_processing/Apollo_07")


if __name__ == "__main__":
    main()
