"""Mission discovery and validated clock evidence for the Hansen runner."""

from itertools import combinations
import re
import zipfile

from lxml import etree
from tape_metadata import digest, read

FIELDS = {
    "candidates": "Candidate companions",
    "confirmed": "Confirmed companions",
    "estimated": "Estimated overlap (s)",
    "measured": "Measured overlap (s)",
    "survey": "Original IRIG",
    "coverage": "Original coverage (%)",
    "verification": "Corrected IRIG",
    "authority": "Timing authority",
    "reference": "Reference",
    "confidence": "Alignment confidence",
    "anchors": "Accepted anchors",
    "residual": "Residuals (ms)",
    "dependencies": "Dependencies",
    "review": "Companion review",
    "get": "Verified GET (s)",
    "utc": "Verified UTC",
}


def catalog_rows(path, mission):
    with zipfile.ZipFile(path) as book:
        sheet = next(
            s
            for s in etree.fromstring(book.read("xl/workbook.xml")).find("{*}sheets")
            if s.get("name") == "Tapes"
        )
        rid = sheet.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        )
        target = next(
            r.get("Target")
            for r in etree.fromstring(book.read("xl/_rels/workbook.xml.rels"))
            if r.get("Id") == rid
        )
        data = etree.fromstring(
            book.read(target.lstrip("/") if target.startswith("/") else "xl/" + target)
        )
        strings = (
            [
                "".join(s.itertext())
                for s in etree.fromstring(book.read("xl/sharedStrings.xml"))
            ]
            if "xl/sharedStrings.xml" in book.namelist()
            else []
        )
    result = {}
    for i, row in enumerate(data.find("{*}sheetData")):
        values = {}
        for cell in row:
            value = cell.findtext("{*}v")
            if cell.get("t") == "s":
                value = strings[int(value)]
            if cell.get("t") == "inlineStr":
                value = "".join(cell.itertext())
            values[cell.get("r").rstrip("0123456789")] = value
        if not i:
            header = values
            continue
        item = {name: values.get(col) for col, name in header.items()}
        if item["Mission"] != f"Apollo {mission}":
            continue
        key = item["Tape"]
        # Display estimates must never schedule a transfer or promote a label to clock evidence.
        if item.get("Timing source") in ("Inferred gap", "Inferred edge") and key.startswith("Gap "):
            continue
        if item.get("Timing source") in ("Label estimate", "Quarantined", "IRIG frame span"):
            for field in ("GET start", "GET stop", "GET start (s)", "GET stop (s)", "UTC start", "UTC stop"):
                item[field] = None
        elif (item.get("Timing source") or "").startswith("Earlier IRIG GET"):
            item["UTC start"] = item["UTC stop"] = None
        if not re.fullmatch(rf"A{mission}_T[0-9]+", key) or key in result:
            raise ValueError(f"Invalid or duplicate tape {key}")
        result[key] = item
    if not result:
        raise ValueError("No mission rows")
    # Keep explicit dependencies even when their partner has no row yet.
    for row in list(result.values()):
        for peer in re.findall(
            rf"\bA{mission}_T[0-9]+\b", row.get("Possible companion") or ""
        ):
            result.setdefault(peer, {"Tape": peer, "Mission": f"Apollo {mission}"})
    # Preserve numeric processing order independently of the chronological workbook layout.
    return dict(sorted(result.items(), key=lambda pair: int(pair[0].split("_T")[1])))


def intervals(row):
    spans = {}
    for scale, left, right, factor in [
        ("label", "Label start", "Label stop", 86400),
        ("utc", "UTC start", "UTC stop", 86400),
        ("frames", "First IRIG (UTC)", "Last IRIG (UTC)", 86400),
        ("get", "GET start (s)", "GET stop (s)", 1),
    ]:
        if row.get(left) in ("", None) or row.get(right) in ("", None):
            continue
        a, b = float(row[left]) * factor, float(row[right]) * factor
        if scale == "label":
            if not row.get("Label date"):
                continue
            day = float(row["Label date"]) * factor
            a, b = day + a, day + b + (86400 if b < a else 0)
        if b > a:
            spans[scale] = (a, b)
    return spans


def discover(records):
    graph = {key: {} for key in records}
    active = ((k, r) for k, r in records.items() if r.get("Audio evidence") != "Quarantined")
    for (a, x), (b, y) in combinations(active, 2):
        if a.split("_")[0] != b.split("_")[0]:
            continue
        heads = {(r.get("Head") or "").upper()[:3] for r in (x, y)}
        explicit = any(
            k in re.findall(r"A\d+_T\d+", r.get("Possible companion") or "")
            for k, r in [(a, y), (b, x)]
        )
        if heads != {"HR1", "HR2"} and not (explicit and "" in heads):
            continue
        u, v = intervals(x), intervals(y)
        overlap = None
        for l, r in [
            ("frames", "frames"),
            ("utc", "utc"),
            ("get", "get"),
            ("label", "label"),
            ("utc", "label"),
            ("label", "utc"),
            ("frames", "label"),
            ("label", "frames"),
        ]:
            if l in u and r in v:
                overlap = max(0, min(u[l][1], v[r][1]) - max(u[l][0], v[r][0]))
                break
        if explicit or overlap:
            graph[a][b] = graph[b][a] = dict(
                assigned=explicit,
                seconds=round(overlap, 3) if overlap is not None else None,
            )
    return graph


def route(a, b):
    if "unavailable" in (a, b):
        return "independent"
    if any(v in ("unknown", "detected") for v in (a, b)):
        return "survey"
    if "mixed" in (a, b):
        return "interval matching"
    if a == b == "verified":
        return "cross-check"
    if "verified" in (a, b):
        return ("hybrid" if "partial" in (a, b) else "reference") + (
            "-1" if a == "verified" else "-2"
        )
    return "fallback"


def native(tape):
    """Only an independent corrected decode bound to this selection can lend GET."""
    import verified_irig

    reports = list(tape.path.glob("irig/verified/*/verification.json"))
    if not reports:
        return None
    if not (tape.path / "timing/plan.json").exists():
        # A corrected decode without mission calibration is not yet a root.
        return None
    if not verified_irig.selected(tape):
        raise ValueError("No native waveform selection")
    folder = tape.path / "flutter"
    plan = read(folder / "plan.json")
    evidence = read(folder / "evidence.json")
    path = next(
        (p for p in reports if read(p)["map_sha256"] == plan["map"]["sha256"]), None
    )
    if not path or digest(folder / "evidence.json") != plan["evidence"]["sha256"]:
        raise ValueError("Stale corrected clock")
    report = read(path)
    ch = f"CH{report['channel']:02}.json"
    decode = read(path.parent / ch)
    if (
        decode["tape"] != tape.name
        or decode["channel"] != report["channel"]
        or plan["inventory"]["tape"] != tape.name
        or evidence["method"] != plan["qualification_method"]
        or decode["review_sha256"] != path.parent.name
        or report["review_sha256"] != path.parent.name
        or report["channel"] != evidence["channel"]
        or report["survey_sha256"] != plan["irig_survey_sha256"]
        or not any(
            digest(p) == report["survey_sha256"]
            for p in (tape.path / "irig/original").rglob(ch)
        )
    ):
        raise ValueError("Stale survey or verification")
    checked = verified_irig.check_frames(decode, evidence, include_bounds=True)
    if abs(checked["clock_zero_s"] - report["clock_zero_s"]) > 1e-6:
        raise ValueError("Changed corrected placement")
    zero = read(tape.base / "shared/range-zero.json")
    if zero["mission"] != tape.base.name or not zero.get("source"):
        raise ValueError("Wrong mission calibration")
    verified_irig.validate_selection(tape, report, zero)
    return dict(
        tape=tape.name,
        authority="native",
        verification=digest(path),
        decode=digest(path.parent / ch),
        survey=report["survey_sha256"],
        waveform=digest(folder / "plan.json"),
        timing=digest(tape.path / "timing/plan.json"),
        calibration=digest(tape.base / "shared/range-zero.json"),
        start=checked["first_clock"] - zero["range_zero_s"],
        stop=checked["last_clock"] - zero["range_zero_s"],
        offset=checked["clock_zero_s"] - zero["range_zero_s"],
        p99_ms=checked["placement_p99_ms"],
    )


def summary(base, key):
    path = base / "companions" / (key + ".json")
    return read(path)["summary"] if path.is_file() else {}
