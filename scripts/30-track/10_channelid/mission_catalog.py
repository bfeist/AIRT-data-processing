"""Mission reel inventory and delivery indexes from portable Hansen records."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from io import BytesIO
import math
from pathlib import Path
import zipfile

from lxml import etree

from final_channel_key import COLUMNS, KEY
from tape_metadata import digest, mission, protect_history, put, read, rows, shared_write_lock, table

BOOK = "tape_channel_key.xlsx"
SUMMARY = "tape_summary.tsv"
FIELDS = ("tape", "head", "get_start", "get_stop", "get_start_s", "get_stop_s",
          "utc_start", "utc_stop", "audio_span_s", "channels", "mapped", "low_confidence", "timing")
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
LABELS = {f"CH{i:02}" for i in range(1, 31)}
MISSIONS = Path(__file__).resolve().parents[3] / "MISSION_DATA"
EPOCH = datetime(1899, 12, 30, tzinfo=timezone.utc)


def quarantine(number):
    """Retain reel history while excluding misdelivered recordings from processing."""
    path = MISSIONS / str(number) / "catalog/quarantine.tsv"
    excluded = {}
    for row in rows(path):
        key = row["tape"]
        if mission(key) != f"Apollo_{number:02}" or key in excluded or not row["reason"].strip():
            raise ValueError(f"Invalid quarantine entry in {path}: {key}")
        excluded[key] = row["reason"]
    return excluded


def labels_for(base):
    if not base.name.startswith("Apollo_"):
        return {}
    path = MISSIONS / str(int(base.name.split("_")[1])) / "catalog/reel_label_candidates.tsv"
    labels = {}
    for row in rows(path):
        name = row["tape"]
        if mission(name) != base.name or name in labels:
            raise ValueError(f"Wrong mission or duplicate reel in {path}: {name}")
        labels[name] = row
    return labels


def irig_bounds(folder, plan, year):
    """Look up the selected fit's accepted endpoints, excluding rejected strict frames."""
    if not plan["method"].startswith("irig_timecode") or not year:
        return None, None
    segments = (plan.get("get_placement") or {}).get("segments", [])
    channel = plan.get("evidence", {}).get("timecode_channel")
    if not segments or channel is None:
        return None, None
    path = folder / "timing/timecode" / f"CH{channel:02}.json"
    if not path.is_file():
        return None, None
    rec = read(path)
    if rec["tape"] != folder.name or rec["channel"] != channel:
        raise ValueError(f"Wrong IRIG decode at {path}")
    clocks = {t: clock for t, clock, _ in rec["frames"]}
    origin = datetime(year, 1, 1, tzinfo=timezone.utc)
    endpoints = segments[0].get("first_frame_s"), segments[-1].get("last_frame_s")
    if any(t not in clocks for t in endpoints):
        raise ValueError(f"Selected IRIG endpoints missing from {path}")
    return tuple(utc(origin, clocks[t]) for t in endpoints)


def unplaced_clock(folder, year):
    """Use only a verified corrected decode bound to the selected flutter map."""
    reports = list(folder.glob("irig/verified/*/verification.json"))
    if not reports or not year:
        return None
    from verified_irig import check_frames

    plan = read(folder / "flutter/plan.json")
    evidence = folder / "flutter/evidence.json"
    bounds = set()
    for path in reports:
        report = read(path)
        if report["map_sha256"] != plan["map"]["sha256"]:
            continue
        if (report["review_sha256"] != path.parent.name
                or report["survey_sha256"] != plan["irig_survey_sha256"]
                or digest(evidence) != plan["evidence"]["sha256"]):
            raise ValueError(f"Changed clock evidence at {path}")
        rec = read(path.parent / f"CH{report['channel']:02}.json")
        if (rec.get("tape", folder.name) != folder.name
                or rec.get("channel", report["channel"]) != report["channel"]
                or rec.get("review_sha256", path.parent.name) != path.parent.name):
            raise ValueError(f"Wrong corrected IRIG decode at {path.parent}")
        fit = check_frames(rec, read(evidence), include_bounds=True)
        if fit["accepted"] != report["accepted"]:
            raise ValueError(f"Changed clock selection at {path}")
        origin = datetime(year, 1, 1, tzinfo=timezone.utc)
        bounds.add((utc(origin, fit["first_clock"]), utc(origin, fit["last_clock"])))
    if len(bounds) > 1:
        raise ValueError(f"Conflicting verified clocks for {folder.name}")
    return next(iter(bounds), None)


def inventory(base, deliveries, zero, *, archived=False):
    labels = labels_for(base)
    excluded = quarantine(int(base.name.split("_")[1])) if labels else {}
    years = {int(r["label_date"][:4]) for r in labels.values() if r["label_date"]}
    year = zero.year if zero else next(iter(years)) if len(years) == 1 else None
    items = {t["tape"]: dict(t) for t in deliveries}
    if not archived:
        for name, label in labels.items():
            items.setdefault(name, dict(tape=name, head=label["head"], timing="Label only"))
    for name, item in items.items():
        label = labels.get(name, {})
        item.update({k: label.get(k, "") for k in
                     ("label_date", "label_start", "label_stop", "photo", "candidate", "review")})
        if label and item["head"] != label["head"]:
            item["review"] = f"Label head {label['head']} differs from delivery. " + item["review"]
        if item["candidate"] in excluded:
            item["candidate"] = ""
        if name in excluded:
            item.update(timing="Quarantined", candidate="", review=excluded[name])
            continue
        folder = base / "tapes" / name
        path = folder / "timing/plan.json"
        if path.is_file():
            plan = read(path)
            if plan["tape"] != name or plan["status"] != "complete":
                raise ValueError(f"Invalid selected timing at {path}")
            item["first_irig"], item["last_irig"] = irig_bounds(folder, plan, year)
            if item["timing"] == "Label only":
                item["timing"] = plan["method"]
        elif bounds := unplaced_clock(folder, year):
            item["first_irig"], item["last_irig"] = bounds
            item["timing"] = "Verified IRIG, GET pending"
    return list(items.values())


def excel_date(value):
    if value:
        dt = datetime.fromisoformat(value)
        return ((dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)) - EPOCH).total_seconds() / 86400


def excel_clock(value):
    if value:
        dt = datetime.strptime(value, "%H:%M")
        return (dt.hour * 60 + dt.minute) / 1440


def tape_cells(t):
    return [*(t.get(k) for k in FIELDS[:6]), t["timing"],
            *(excel_date(t.get(k)) for k in ("utc_start", "utc_stop", "first_irig", "last_irig", "label_date")),
            excel_clock(t.get("label_start")), excel_clock(t.get("label_stop")),
            t.get("candidate"), t.get("photo"), t.get("review")]


def hms(seconds):
    if seconds is None:
        return ""
    hours, rest = divmod(math.floor(abs(seconds) + .5), 3600)
    return f"{'-' if seconds < 0 else ''}{hours:03}:{rest // 60:02}:{rest % 60:02}"


def utc(zero, seconds):
    if zero is None or seconds is None:
        return ""
    return (zero + timedelta(seconds=seconds)).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def summarize(folder, channels, zero):
    """Use the entire delivered span, including quiet ends and 07b row placement."""
    plan = read(folder / "timing/plan.json")
    head = channels[0]["head"]
    originals = rows(folder / "originals.tsv")
    if (plan["tape"] != folder.name or plan["status"] != "complete" or not head
            or len(channels) != len(originals)
            or {c["concatenated_source_wav"] for c in channels} != {r["archived_wav"] for r in originals}):
        raise ValueError(f"Incomplete catalog inputs for {folder.name}")
    starts, stops, seen = [], [], set()
    for row in channels:
        label = row["delivered_channel"]
        if (row["head"] != head or row["tape"] != folder.name or label in seen
                or label not in LABELS):
            raise ValueError(f"Inconsistent channel key for {folder.name}")
        seen.add(label)
        record = read(folder / "channels" / label / "retime.json")
        shared = record["shared_plan"]
        origin, duration = shared["output_start_seconds"], record["output_duration_seconds"]
        if (record["status"] != "complete" or shared["tape"] != folder.name or shared["channel"] != int(label[2:])
                or not math.isfinite(origin) or not math.isfinite(duration) or duration <= 0):
            raise ValueError(f"Invalid retime receipt for {folder.name}/{label}")
        starts.append(origin)
        stops.append(origin + duration)
    first, last = min(starts), max(stops)
    segments = (plan.get("get_placement") or {}).get("segments", [])
    start = stop = None
    if segments:
        # Segment boundaries use input tape time. Only the outside offsets apply
        # to the two ends of the delivered output clock.
        start = first + segments[0]["get_equals_output_plus_s"]
        stop = last + segments[-1]["get_equals_output_plus_s"]
        if plan["method"] in ("companion_speech_v1", "interval_timing_v1"):
            start,stop = segments[0]["first_get_s"],segments[-1]["last_get_s"]
        if not math.isfinite(start) or not math.isfinite(stop) or stop <= start:
            raise ValueError(f"Invalid GET range for {folder.name}")
    return dict(tape=folder.name, head=head, get_start=hms(start), get_stop=hms(stop),
                get_start_s=start, get_stop_s=stop, utc_start=utc(zero, start), utc_stop=utc(zero, stop),
                audio_span_s=round(last - first, 9), channels=len(channels),
                mapped=sum(c["mapped_track"] != "No track" for c in channels),
                low_confidence=sum(c["confidence"] == "low" for c in channels), timing=plan["method"])


def description(info, channels):
    def labels(test):
        return ", ".join(c["delivered_channel"] for c in channels if test(c)) or "None"

    head = info["head"]
    stack = {"U": "upper", "L": "lower"}.get(head[3:], head[3:])
    get = f"{info['get_start']} to {info['get_stop']}" if info["get_start"] else "Unplaced"
    utc_range = f"{info['utc_start']} to {info['utc_stop']}" if info["utc_start"] else "Unavailable"
    lines = [
        f"# {info['tape']} ({head})", "",
        "| Field | Value |", "|---|---|",
        f"| Recorder | {head[:3]}, {stack} head stack |",
        f"| GET range | {get} |",
        f"| UTC range | {utc_range} |",
        f"| Audio span | {info['audio_span_s']:.6f} seconds |",
        f"| Timing | {info['timing'].replace('_', ' ').replace('irig', 'IRIG')} |",
        f"| Delivered channels | {info['channels']} |",
        f"| Mapped channels | {info['mapped']} |",
        f"| Unmapped | {labels(lambda c: c['mapped_track'] == 'No track')} |",
        f"| Low confidence | {labels(lambda c: c['confidence'] == 'low')} |",
        "", "[Channel key](channels.tsv)", "",
    ]
    return "\n".join(lines).encode()


def fill_sheet(data, values):
    """Extend the formatted second row, keeping live Excel formulas and cached GET text."""
    sheet = etree.fromstring(data)
    body = sheet.find(NS + "sheetData")
    prototype = body[1]
    body.remove(prototype)
    for number, values_row in enumerate(values, 2):
        row = deepcopy(prototype)
        row.set("r", str(number))
        for cell, value in zip(row, values_row, strict=True):
            cell.set("r", cell.get("r").rstrip("0123456789") + str(number))
            formula = cell.find(NS + "f")
            if value is None or value == "":
                for child in list(cell):
                    cell.remove(child)
                continue
            if formula is not None:
                formula.text = formula.text.replace("E2", f"E{number}").replace("F2", f"F{number}")
            cell.set("t", "str" if isinstance(value, str) else "n")
            node = cell.find(NS + "v")
            if node is None:
                node = etree.SubElement(cell, NS + "v")
            node.text = str(value)
        body.append(row)
    return etree.tostring(sheet, encoding="UTF-8", xml_declaration=True)


def workbook(tapes, channels):
    output = BytesIO()
    sheets = {
        "xl/worksheets/sheet1.xml": [tape_cells(t) for t in tapes],
        "xl/worksheets/sheet2.xml": [
            [float(c[k]) if k == "posterior" and c[k] else c[k] for k in COLUMNS] for c in channels
        ],
    }
    # Reuse template ZIP timestamps so an unchanged resume is byte-identical.
    with zipfile.ZipFile(Path(__file__).with_name("catalog.xlsx")) as template, zipfile.ZipFile(output, "w") as out:
        for part in template.infolist():
            data = template.read(part)
            if part.filename in sheets:
                data = fill_sheet(data, sheets[part.filename])
            out.writestr(part, data)
    return output.getvalue()


def publish(tape, final, *, archived=False, workbook_only=False):
    """Serialize the complete snapshot with other writers of this mission's index."""
    from contextlib import ExitStack
    from flutter_plan_store import planning_lock

    protect_history(tape.base)
    protect_history(final)
    shared = tape.base / "shared"
    with shared_write_lock(tape.base):
        zero = None
        if (shared / "range-zero.json").is_file():
            ref = read(shared / "range-zero.json")
            if ref.get("mission") == tape.base.name and ref.get("utc"):
                zero = datetime.fromisoformat(ref["utc"].replace("Z", "+00:00")).astimezone(timezone.utc)
        tapes, channels, summaries = [], [], {}
        for key in sorted(tape.base.glob("tapes/*/channels.tsv")):
            folder = key.parent
            if archived and not (folder / "archive.json").is_file():
                continue
            if mission(folder.name) != tape.base.name:
                raise ValueError(f"Wrong mission in {folder}")
            items = rows(key)
            if not items:
                continue
            info = summarize(folder, items, zero)
            tapes.append(info)
            channels.extend(items)
            if not archived and not workbook_only:
                summaries[folder] = description(info, items)
        tapes.sort(key=lambda t: (t["get_start_s"] is None, t["get_start_s"], t["tape"]))
        reels = inventory(tape.base, tapes, zero, archived=archived)
        if not reels:
            raise ValueError("No completed deliveries or reel labels to catalog")
        files = {BOOK: workbook(reels, channels)}
        if tapes and not workbook_only:
            files[KEY] = table(COLUMNS, [[r[k] for k in COLUMNS] for r in channels])
            files[SUMMARY] = table(FIELDS, [[r[k] for k in FIELDS] for r in tapes])
        for folder, data in summaries.items():
            # Don't rewrite a summary under archive verification or recreate
            # one after cleanup. Never wait for an archive under the index lock.
            owner = tape.processing / "jobs" / folder.name
            if (owner / "cleanup.json").exists():
                continue
            with ExitStack() as stack:
                try:
                    stack.enter_context(planning_lock(owner / "archive"))
                except ValueError as exc:
                    if not str(exc).startswith("Another planner"):
                        raise
                    continue
                if (owner / "cleanup.json").exists():
                    continue
                put(folder / "summary.md", data, replace=True)
                if (final / folder.name / "channels.tsv").is_file():
                    put(final / folder.name / "summary.md", data, replace=True)
        roots = [shared, final]
        if archived:
            from final_storage import working_root
            working = working_root(final.parent)
            if working and working.is_dir():
                roots.append(working)
        for root in roots:
            for name, data in files.items():
                put(root / name, data, replace=True)
                if archived and (root / name).read_bytes() != data:
                    raise ValueError(f"Archive catalog verification failed at {root / name}")
        return len(tapes), len(channels)
