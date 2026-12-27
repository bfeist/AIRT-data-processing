"""Rebuild the Apollo 8 README figures and interval catalog from saved plans."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from apollo7 import GREY, INK, TEAL, channel_key, legend, motion_sources, plt, read_tape, rows


MISSION = Path(__file__).resolve().parents[2] / "MISSION_DATA/8"
SPEECH = "#ae591b"


def intervals(tapes, path):
    """Keep pre-retime tape coordinates separate from the fitted mission clock."""
    elapsed = []
    totals = Counter()
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["tape", "head", "basis", "segment", "tape_start_s", "tape_end_s",
                         "get_start_s", "get_end_s", "plan_sha256"])
        for folder, summary, _, duration, _, _, channels in tapes:
            raw = (folder / "timing/plan.json").read_bytes()
            plan = json.loads(raw)
            basis = "Speech" if plan.get("evidence", {}).get("sg") else "IRIG-B"
            totals["tape seconds"] += duration
            totals["fragments"] += len(rows(folder / "source-fragments.tsv"))
            totals.update(c["direction"] for c in rows(folder / "crosstalk.tsv")
                          if float(c["applied_seconds"]) > 0)
            totals.update(c["confidence"] if c["mapped_track"] != "No track" else "unmapped"
                          for c in channels)
            spans = []
            for s in plan["get_placement"]["segments"]:
                a, b = s["tape_start_s"], s["tape_end_s"]
                if plan["method"] == "irig_timecode_frame_anchored":
                    start, end = a + s["get_equals_output_plus_s"], b + s["get_equals_output_plus_s"]
                else:
                    # Speech fits can change rate within the span. Use the fitted endpoints.
                    start, end = s["first_get_s"], s["last_get_s"]
                writer.writerow([folder.name, summary["head"], basis, s["segment"], a, b,
                                 start, end, hashlib.sha256(raw).hexdigest()])
                totals["placed tape seconds"] += b - a
                totals[basis + " seconds on GET"] += end - start
                elapsed.append((start, end))
                spans.append((a, b, start, end))
            yield basis, spans
    last = float("-inf")
    for start, end in sorted(elapsed):
        totals["distinct GET seconds"] += max(0, end - max(last, start))
        last = max(last, end)
    print(dict(totals))


def coverage(tapes, spans, out):
    fig, (mission, local) = plt.subplots(1, 2, figsize=(14, 4.9), width_ratios=[1.6, 1])
    fig.subplots_adjust(left=.11, right=.98, top=.86, bottom=.2, wspace=.09)
    for ax, title in [(mission, "Ground elapsed time (hours)"),
                      (local, "Hours on each reel before retiming")]:
        ax.set(ylim=(len(tapes) - .5, -.5), yticks=[])
        ax.set_title(title, loc="left", weight="bold", pad=15)
        ax.tick_params(length=0, pad=7)
        ax.grid(axis="x", color=GREY)
        ax.set_axisbelow(True)
        ax.spines[:].set_visible(False)
    mission.set(xlim=(-12, 144), xticks=range(-12, 145, 12))
    mission.set_yticks(range(len(tapes)), [f"{p.name[3:]}   {r['head']}" for p, r, *_ in tapes])
    mission.axvline(0, color=INK, lw=1)
    local.set(xlim=(0, 17.5), xticks=range(0, 18, 2))
    for i, ((_, _, _, duration, *_), (basis, segments)) in enumerate(zip(tapes, spans, strict=True)):
        color = TEAL if basis == "IRIG-B" else SPEECH
        mission.axhline(i, color="#edf1f4", zorder=0)
        local.barh(i, duration / 3600, color=GREY, height=.6)
        for a, b, start, end in segments:
            mission.barh(i, (end - start) / 3600, left=start / 3600, color=color, height=.6)
            local.barh(i, (b - a) / 3600, left=a / 3600, color=color, height=.6)
    legend(fig, [(TEAL, "IRIG-B time code"), (SPEECH, "Speech and speed estimate"),
                 (GREY, "Audio without GET")])
    fig.savefig(out / "timing.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", type=Path, default=Path("F:/30-track-processing-metadata/Apollo_08"))
    parser.add_argument("--out", type=Path, default=MISSION)
    args = parser.parse_args()
    tapes = [read_tape(args.metadata, r) for r in rows(args.metadata / "shared/tape_summary.tsv")]
    out = args.out / "figures"
    out.mkdir(parents=True, exist_ok=True)
    (args.out / "catalog").mkdir(exist_ok=True)
    spans = list(intervals(tapes, args.out / "catalog/get_intervals.tsv"))
    plt.rcParams.update({"text.color": INK, "xtick.color": INK, "ytick.color": INK})
    coverage(tapes, spans, out)
    motion_sources(tapes, out)
    channel_key(tapes, out)


if __name__ == "__main__":
    main()
