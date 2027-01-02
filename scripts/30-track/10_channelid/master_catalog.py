"""One cross-mission index. Read only portable records, never audio or a live web sheet."""
from collections import defaultdict
from contextlib import nullcontext
from datetime import datetime
from io import BytesIO
from pathlib import Path
import re
import textwrap
import zipfile

from lxml import etree

import mission_catalog as catalog
import recorder_coverage
import companions
from tape_metadata import ROOT, put, read, rows, shared_write_lock

ARCHIVE = Path("O:/30-track-audio")
BOOK = "Apollo_all_tape_channel_key.xlsx"
IDENTITY_FIELDS = ("NASA reel", "Archive ID", "Digitized tape ID")
SOURCE_FIELDS = ("Transcript ZIP", "Audio evidence")
SOURCES = [
    ("Scope", "Apollo 7 through 15, ordered by mission and GET. Filter Head by HR1 or HR2 prefix. Amber Gap rows are estimates. Exclude them when counting identified tapes. Blue GET cells use reel labels."),
    ("Transcript ZIP", "Tape folder in Hansen-Transcripts-A*.zip. A transcript reference alone does not establish audio availability."),
    ("Audio evidence", "Snapshot of M: Hansen audio ZIPs and O: archive filenames, plus current delivery records. No audio located applies only to these sources. Files may be incomplete."),
    ("Timing", "Prefer delivery timing, then earlier IRIG GET. UTC follows GET plus the NASA range zero. Label estimates use written UTC to the minute. A8_T208 shows only the expected reel window. Its audio is Apollo 12."),
    ("Inferred gap", "Each recorder is checked independently. A gap of at least eight hours outside known reel spans suggests missing tapes. Overlapping label and transfer spans count together. Missing or silent audio on an identified reel does not create another row."),
    ("Inferred edge", "Lower confidence. The other recorder sets the start or end of the search window. Shorter differences and periods outside both recorders are left open."),
    ("Reel counts", "Divide by the mission median of 14–18 hour labels, or 16 h 40 min if absent. Prefer alternating decks when implied lengths are 12–18 hours. Split equally to the nearest minute. Counts and boundaries are search estimates."),
    ("IRIG frames", "First and last accepted frames in the current timing evidence. Coverage may have gaps. Raw historical GMT appears under Earlier processing."),
    ("Split recordings", "T868, T871 and T884 show outer GET bounds. See Earlier processing for the individual parts, edits and overlaps."),
    ("Reel labels", "Handwritten readings from Tape images. A stop before the start suggests midnight rollover. Possible companions are provisional overlap matches."),
    ("Companion timing", "Candidate overlap is in seconds. Only rechecked corrected native clocks can supply authority. Verified ranges describe supported clock evidence. See portable mission companion records for intervals and review details."),
    ("Digitization", "reels.csv from the December 12, 2026 review. Photo sessions, planned finishes, campaigns and upload dates do not establish an exact transfer day."),
    ("Earlier processing", "Apollo 30-track tape processing status.xlsx. Uses A9 Tape Data, A11, A13, A13 Tape Data and A14. Seven-track sources are excluded."),
    ("Google Sheet", "https://docs.google.com/spreadsheets/d/1boAei7hRXhxlNZdyL524hrfmAtdAsZT035Ga5Jvt0KA/edit"),
    ("Apollo 8", "CSV T206 is linked by the same photo to the provisional T205 identification. Check the ID against the original recording."),
    ("Tape identities", "Tape is the pipeline key. NASA reel uses the label catalog. Archive ID includes the suffix from reel or transfer photos. Digitized tape ID comes from Hansen transcript ZIP directories or audio records. Blank means unverified."),
    ("Identity evidence", "See each mission’s tape_identities.tsv for archive photo filenames and review notes. Archive numbers may repeat across missions. Never join on a number alone."),
    ("Apollo 11", "Identical photos link 28 CSV reels to digital tapes. Six links rely on track sheets alone and 0520 is a best guess. See Review and a11_photo_matches.tsv. Physical AAE stickers take precedence over AAC filenames."),
    ("Apollo 13", "GET and recorder come from A13. Reference data uses matching GET ranges in A13 Tape Data. Its first ID is blank and T916 has a misplaced recorder entry."),
    ("Apollo 14", "The status sheet gives only 509. That entry stays in Earlier processing without a reel assignment."),
    ("Apollo 15", "The historical delivery snapshot preserves the earlier GET ranges."),
    ("Refresh", "Automatic rebuilds use the mission catalog TSVs and portable processing records. Record corrections in those sources. Workbook edits are replaced on refresh."),
]


def get_seconds(value):
    h, m, s = map(int, value.lstrip("-").split(":"))
    return (-1 if value.startswith("-") else 1) * (h * 3600 + m * 60 + s)


def combine(number, items, digitization, earlier, sources=None):
    """Keep split transfers intact in the evidence sheet and use only their outer bounds here."""
    by_id = {r["tape"]: r for r in items}
    dates = {r["tape"]: r for r in digitization}
    if len(dates) != len(digitization) or len(by_id) != len(items):
        raise ValueError(f"Duplicate inventory ID in Apollo {number}")
    history = defaultdict(list)
    for r in earlier:
        if r["tape"]:
            history[r["tape"]].append(r)
    keys = by_id.keys() | dates.keys() | history.keys() | set(sources or ())
    for key in sorted(keys, key=lambda k: int(k.split("_T")[1])):
        if not key.startswith(f"A{number}_T"):
            raise ValueError(f"Wrong mission for {key}")
        info, date, parts = by_id.get(key, {}), dates.get(key, {}), history[key]
        head = info.get("head") or (parts[0]["head"] if parts else date.get("photo_head"))
        review = [info.get("review", "")]
        if any(p["head"] != head for p in parts):
            review.append("Check recorder against earlier processing.")
        if len(parts) > 1:
            review.append("Split recording. See Earlier processing.")
        start, stop = info.get("get_start"), info.get("get_stop")
        source = info.get("timing", "Digitization evidence" if date else "Source inventory only")
        if start and stop:
            a, b = float(info["get_start_s"]), float(info["get_stop_s"])
        elif parts:
            start = min((p["get_start"] for p in parts), key=get_seconds)
            stop = max((p["get_stop"] for p in parts), key=get_seconds)
            a, b = get_seconds(start), get_seconds(stop)
            source = "Earlier IRIG GET" if len(parts) == 1 else "Earlier IRIG GET (split)"
        else:
            a = b = None
        yield [f"Apollo {number}", key, head, start, stop, source, date.get("window"), date.get("basis"),
               info.get("candidate"), catalog.excel_date(info.get("label_date")),
               catalog.excel_clock(info.get("label_start")), catalog.excel_clock(info.get("label_stop")),
               *(catalog.excel_date(info.get(k)) for k in ("utc_start", "utc_stop", "first_irig", "last_irig")),
               info.get("photo"), " ".join(filter(None, review)), a, b]


def reconcile(items, evidence, identities, earlier):
    """Move only photo metadata to the processing key. Preserve actual delivery and clock records."""
    aliases = {r["photo_id"]: r["tape"] for r in identities.values() if r["photo_id"]}
    if len(aliases) != sum(bool(r["photo_id"]) for r in identities.values()):
        raise ValueError("Duplicate photo ID in tape identities")
    heads = {r["tape"]: r["head"] for r in earlier if r["tape"]}
    merged = {r["tape"]: dict(r) for r in items}
    for photo, key in aliases.items():
        if photo == key or photo not in merged:
            continue
        label = merged.pop(photo)
        if label["timing"] != "Label only":
            raise ValueError(f"Check processing evidence under photo alias {photo} before linking to {key}")
        item = merged.setdefault(key, dict(tape=key, head=heads.get(key, label["head"]), timing="Label only"))
        for field in ("label_date", "label_start", "label_stop", "photo", "candidate", "review"):
            item[field] = label.get(field, "")
        if label["head"] != item["head"]:
            item["review"] += f" Photo catalog lists {label['head']}. Using {item['head']}."
    for item in merged.values():
        if candidate := item.get("candidate"):
            item["candidate"] = aliases.get(candidate, candidate)
    return list(merged.values()), [dict(r, tape=aliases.get(r["tape"], r["tape"])) for r in evidence]


def collect(root=ROOT):
    tapes, dates, history = [], [], []
    sources_used = list(SOURCES)
    for number in range(7, 16):
        directory = catalog.MISSIONS / str(number) / "catalog"
        base = root / f"Apollo_{number:02}"
        shared = base / "shared"
        old = rows(directory / "earlier_processing.tsv")
        evidence = rows(directory / "digitization.tsv")
        if not evidence or not catalog.labels_for(base) or (number in (9, 11, 13, 14) and not old):
            raise ValueError(f"Incomplete mission sources in {directory}")
        # The frozen release predates the delivery summary TSV.
        summary = directory / "historical_delivery.tsv" if number == 15 else shared / catalog.SUMMARY
        # A delivery publishes the two indexes under the same mission lock.
        with (nullcontext() if number == 15 else shared_write_lock(base)):
            delivered, key = rows(summary), rows(shared / catalog.KEY)
            if number != 15:
                selected = {p.parent.name for p in base.glob("tapes/*/channels.tsv")}
                if not selected.issubset({r["tape"] for r in delivered}):
                    raise ValueError(f"Rebuild the mission catalog first at {shared}")
            # Read timing selections and the delivery indexes in one snapshot.
            # Another stage can publish a clock while the workbook is rendered.
            zero = None
            if (shared / "range-zero.json").exists():
                ref = read(shared / "range-zero.json")
                if ref.get("mission") == base.name and ref.get("utc"):
                    zero = datetime.fromisoformat(ref["utc"])
            items = catalog.inventory(base, delivered, zero)
        names = {r["tape"] for r in delivered}
        if (names != {r["tape"] for r in key} or (number == 15 and not names)
                or len({(r["tape"], r["delivered_channel"]) for r in key}) != len(key)
                or any(int(r["channels"]) != sum(c["tape"] == r["tape"] for c in key)
                       for r in delivered if "channels" in r)):
            raise ValueError(f"Inconsistent delivery index at {shared}")
        links = rows(directory / "tape_identities.tsv")
        identities = {r["tape"]: r for r in links}
        if not links or len(identities) != len(links):
            raise ValueError(f"Missing or duplicate tape identities in {directory}")
        items, evidence = reconcile(items, evidence, identities, old)
        inventory = rows(directory / "source_inventory.tsv")
        sources = {r["tape"]: r for r in inventory}
        if not inventory or len(sources) != len(inventory):
            raise ValueError(f"Missing or duplicate source inventory in {directory}")
        mission_rows = list(combine(number, items, evidence, old, sources))
        fields = {2:"Head", 8:"Possible companion", 9:"Label date", 10:"Label start", 11:"Label stop",
                  12:"UTC start", 13:"UTC stop", 14:"First IRIG (UTC)", 15:"Last IRIG (UTC)",
                  18:"GET start (s)", 19:"GET stop (s)"}
        excluded = catalog.quarantine(number)
        graph = companions.discover({row[1]: {field:row[i] for i,field in fields.items()}
                                     for row in mission_rows if row[1] not in excluded})
        physical = []
        for row in mission_rows:
            reason = excluded.get(row[1])
            if reason or row[8] in excluded:
                row[8] = None
            state = dict(review=reason) if reason else companions.summary(base, row[1])
            edges = graph.get(row[1], {})
            state.update(candidates=", ".join(edges),
                         estimated=", ".join(f"{peer} {edge['seconds']}" for peer, edge in edges.items()
                                             if edge["seconds"] is not None))
            link = identities.get(row[1], {})
            row[17] = " ".join(filter(None, (row[17], link.get("review"))))
            src = sources.get(row[1], {})
            delivered = row[1] in names
            ids = [link.get("nasa_reel"), link.get("archive_id"),
                   row[1] if delivered or src else link.get("digitized_id")]
            audio = ", ".join(filter(None, (src.get("audio"), "Delivery" if delivered else "")))
            if reason:
                audio = "Quarantined"
            availability = [src.get("transcript", "No") or "No", audio or "No audio located"]
            physical.append(row[:2] + ids + availability + row[2:] + [state.get(k) for k in companions.FIELDS])
        reference = read(directory / "range-zero.json")
        if reference["mission"] != base.name:
            raise ValueError(f"Wrong catalog range zero for {base.name}")
        origin = catalog.excel_date(reference["utc"])
        completed = recorder_coverage.complete(physical, origin)
        tapes.extend(completed)
        sources_used.append((f"Apollo {number} GET zero",
                             f"{reference['utc']} · {len(physical)} identified, "
                             f"{len(completed) - len(physical)} inferred. {reference['source']}"))
        for d in evidence:
            dates.append([d["tape"], d["source_tape"], d["window"], d["basis"], catalog.excel_date(d["label_day"]),
                          d["exif"], int(d["images"]), d["caveat"], d["evidence"], d["files"]])
        for r in old:
            history.append([r["tape"], r["source_tape"], r["head"], r["get_start"], r["get_stop"], r["source"],
                            catalog.excel_date(r["utc_start"]), catalog.excel_date(r["utc_stop"]), r["upload"],
                            tape_note(r["notes"]), tape_note(r["details"]), r["original_get"], r["decode"], r["interleave"],
                            float(r["duration_s"]) if r["duration_s"] else None,
                            float(r["ref_seconds"]) if r["ref_seconds"] else None,
                            catalog.excel_date(r["ref_gmt"]), tape_note(r["status"])])
    return tapes, dates, history, sources_used


def tape_note(value):
    """Leave channel-specific notes in the original historical records."""
    return None if re.search(r"\b(?:channels?|ch\s*\d+)", value, re.I) else value


ESTIMATE_RULES = (
    ("A{0}:Y{1}", 'LEFT($K2,8)="Inferred"', "FFFFE6B8"),
    ("I{0}:K{1}", 'OR($K2="Label estimate",$K2="Quarantined")', "FFD9EDFC"),
)


def estimate_styles(data):
    ns = catalog.NS
    styles = etree.fromstring(data)
    formats = etree.SubElement(styles, ns + "dxfs", count=str(len(ESTIMATE_RULES)))
    for _, _, color in ESTIMATE_RULES:
        fill = etree.SubElement(etree.SubElement(formats, ns + "dxf"), ns + "fill")
        pattern = etree.SubElement(fill, ns + "patternFill")
        etree.SubElement(pattern, ns + "bgColor", rgb=color)
    return etree.tostring(styles, encoding="UTF-8", xml_declaration=True)


def render_sheet(data, records, index):
    ns = catalog.NS
    if index == 1 and records and len(records[0]) > 20:
        from copy import deepcopy
        template = etree.fromstring(data)
        header, sample = template.find(ns+"sheetData")[:2]
        cols = template.find(ns+"cols")
        for name in companions.FIELDS.values():
            etree.SubElement(cols, ns+"col", width="44", customWidth="1")
            for row in (header, sample):
                row.append(deepcopy(row[17]))
            header[-1].find(ns+"v").text = name
        if len(records[0]) == len(header) + len(IDENTITY_FIELDS) + len(SOURCE_FIELDS):
            for offset, name in enumerate(reversed(IDENTITY_FIELDS + SOURCE_FIELDS)):
                width = "44" if name == "Audio evidence" else "23"
                cols.insert(2, etree.Element(ns+"col", width=width, customWidth="1"))
                for row in (header, sample):
                    row.insert(2, deepcopy(row[17 + offset] if width == "44" else row[1]))
                header[2].find(ns+"v").text = name
        for i, column in enumerate(cols, 1):
            column.set("min", str(i))
            column.set("max", str(i))
            col = chr(64+i) if i <= 26 else "A"+chr(64+i-26)
            for j, row in enumerate((header, sample), 1):
                row[i-1].set("r", col+str(j))
        data = etree.tostring(template)
    sheet = etree.fromstring(catalog.fill_sheet(data, records))
    body = sheet.find(ns + "sheetData")
    widths = [int(float(c.get("width"))) for c in sheet.find(ns + "cols")]
    for row, values in zip(body[1:], records, strict=True):
        lines = max((len(textwrap.wrap(str(v), int(w * .87))) for w, v in zip(widths, values) if w >= 40), default=1)
        row.set("ht", str(min(400, lines * 16) if lines > 1 else 14))
    if index != 4:
        pane = sheet.find(".//" + ns + "pane")
        pane.set("xSplit", "2" if index == 1 else "1")
        pane.set("topLeftCell", "C2" if index == 1 else "B2")
        pane.set("activePane", "bottomRight")
        sheet.insert(sheet.index(body) + 1, etree.Element(ns + "autoFilter", ref=f"A1:{body[0][-1].get('r').rstrip('0123456789')}{len(body)}"))
        if index == 1 and records and len(records[0]) > 20:
            for i, (region, formula, _) in enumerate(ESTIMATE_RULES):
                block = etree.Element(ns + "conditionalFormatting", sqref=region.format(2, len(body)))
                rule = etree.SubElement(block, ns + "cfRule", type="expression", dxfId=str(i), priority=str(i+1))
                etree.SubElement(rule, ns + "formula").text = formula
                sheet.insert(sheet.index(body) + 2 + i, block)
    return etree.tostring(sheet, encoding="UTF-8", xml_declaration=True)


def workbook(tables):
    output = BytesIO()
    parts = {f"xl/worksheets/sheet{i}.xml": (i, records) for i, records in enumerate(tables, 1)}
    with zipfile.ZipFile(Path(__file__).with_name("master.xlsx")) as template, zipfile.ZipFile(output, "w") as out:
        for part in template.infolist():
            data = template.read(part)
            if part.filename in parts:
                index, records = parts[part.filename]
                data = render_sheet(data, records, index)
            elif part.filename == "xl/styles.xml":
                data = estimate_styles(data)
            out.writestr(part, data)
    return output.getvalue()


def publish():
    if not ARCHIVE.is_absolute() or not ARCHIVE.is_dir():
        raise FileNotFoundError(f"Archive unavailable: {ARCHIVE}")
    path = ARCHIVE / BOOK
    with shared_write_lock(path):
        tables = collect()
        data = workbook(tables)
        put(path, data, replace=True)
        if path.read_bytes() != data:
            raise ValueError(f"Catalog verification failed at {path}")
    print(f"Updated {path} with {len(tables[0])} tapes")
