"""Build the Apollo 12 README figures and GET intervals from portable records."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from apollo7 import BLUE, GOLD, GREY, INK, TEAL, channel_key, legend, motion_sources, plt, read_tape, rows
from apollo8 import intervals


MISSION = Path(__file__).resolve().parents[2] / "MISSION_DATA/12"
RUST = "#aa5024"


def coverage(tapes, spans, out):
    fig, (mission, edges) = plt.subplots(1, 2, figsize=(14, 8.4), width_ratios=[2, 1])
    fig.subplots_adjust(left=.108, right=.98, top=.9, bottom=.12, wspace=.09)
    for ax, title in [(mission, "Ground elapsed time (hours)"),
                      (edges, "Audio without GET (minutes)")]:
        ax.set(ylim=(len(tapes) - .5, -.5), yticks=[])
        ax.set_title(title, loc="left", weight="bold", pad=15)
        ax.tick_params(length=0, pad=7)
        ax.grid(axis="x", color=GREY)
        ax.set_axisbelow(True)
        ax.spines[:].set_visible(False)
    mission.set(xlim=(-24, 249), xticks=range(-24, 249, 24))
    mission.set_yticks(range(len(tapes)), [f"{p.name[4:]}   {s['head']}" for p, s, *_ in tapes])
    mission.axvline(0, color=INK, lw=1)
    edges.set(xlim=(0, 45), xticks=range(0, 46, 5))
    for i, (tape, (basis, segments)) in enumerate(zip(tapes, spans, strict=True)):
        folder, summary, _, duration, *_ = tape
        # Stacked edge lengths account for all unsupported tape time in this edition.
        if basis != "IRIG-B" or any(
            abs(left[1] - right[0]) > .001 or abs(left[3] - right[2]) > .001
            for left, right in zip(segments, segments[1:])
        ):
            raise ValueError(f"Review timing basis or internal gap on {folder.name}")
        color = BLUE if summary["head"].startswith("HR1") else TEAL
        for ax in (mission, edges):
            ax.axhline(i, color="#edf1f4", zorder=0)
        start, stop = segments[0][2], segments[-1][3]
        mission.barh(i, (stop - start) / 3600, left=start / 3600, color=color, height=.62)
        lead = segments[0][0] / 60
        tail = (duration - segments[-1][1]) / 60
        edges.barh(i, lead, color=GOLD, height=.62)
        edges.barh(i, tail, left=lead, color=RUST, height=.62)
    legend(fig, [(BLUE, "Recorder 1"), (TEAL, "Recorder 2"),
                 (GOLD, "Before placement"), (RUST, "After placement")])
    fig.savefig(out / "timing.png", dpi=150)
    plt.close(fig)


def restoration(tapes, path):
    records = []
    totals = Counter()
    # Frame-anchored plans lack the hybrid plans' irig_seconds subtotal.
    for folder, summary, spans, duration, heads, plan, channels in tapes:
        motion = Counter()
        cursor = plan["start_seconds"]
        for window in json.loads((folder / "flutter/selection.json").read_bytes()):
            start, end = window["start_seconds"], window["end_seconds"]
            if abs(start - cursor) > .001 or end <= start:
                raise ValueError(f"Check motion intervals on {folder.name}")
            source = window["selected"] or "bypass"
            if window.get("estimate"):
                source = "estimated"
            elif source.startswith("qualified_"):
                source = "tones"
            motion[source] += end - start
            cursor = end
        if abs(cursor - plan["end_seconds"]) > .001:
            raise ValueError(f"Check motion coverage on {folder.name}")
        totals.update(motion)
        repeats = Counter(c["direction"] for c in rows(folder / "crosstalk.tsv")
                          if float(c["applied_seconds"]) > 0)
        assigned = {c["mapped_track"] for c in channels}
        records.append(dict(
            tape=folder.name, head=summary["head"], fragments=len(rows(folder / "source-fragments.tsv")),
            earlier_channels=repeats["earlier"], later_channels=repeats["later"],
            irig_s=round(motion["irig-b/CH30"], 6), tone_s=round(motion["tones"], 6),
            estimated_s=round(motion["estimated"], 6), bypass_s=round(motion["bypass"], 6),
            corrected_s=duration, unplaced_start_s=spans[0][0],
            unplaced_end_s=round(duration - spans[-1][1], 6),
            row_gap_s=round(heads["late_row_gap_s"], 6),
            unresolved_rows=" ".join(c["delivered_channel"] for c in channels
                                     if "?" in heads["channels"][str(int(c["delivered_channel"][2:]))]["rows"]),
            unmapped=" ".join(c["delivered_channel"] for c in channels if c["mapped_track"] == "No track"),
            unassigned_tracks=" ".join(f"{i:02}" for i in range(1, 31) if f"CH{i:02}" not in assigned),
        ))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    print(dict(totals))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", type=Path, default=Path("F:/30-track-processing-metadata/Apollo_12"))
    parser.add_argument("--out", type=Path, default=MISSION)
    args = parser.parse_args()
    tapes = [read_tape(args.metadata, r) for r in rows(args.metadata / "shared/tape_summary.tsv")]
    out = args.out / "figures"
    out.mkdir(parents=True, exist_ok=True)
    catalog = args.out / "catalog"
    catalog.mkdir(exist_ok=True)
    spans = list(intervals(tapes, catalog / "get_intervals.tsv"))
    restoration(tapes, catalog / "restoration.tsv")
    plt.rcParams.update({"text.color": INK, "xtick.color": INK, "ytick.color": INK})
    coverage(tapes, spans, out)
    motion_sources(tapes, out)
    channel_key(tapes, out)


if __name__ == "__main__":
    main()
