"""Validate a pipe-delimited photo master against its scan inventory."""
import csv
import re

GET = re.compile(r"[0-9]{3}:[0-5][0-9]:[0-5][0-9]")
FIELDS = "GET_taken photo_id status earliest_GET latest_GET description credit journal_GET source notes".split()


def render(master, inventory, include_estimates=False, *, flight_end):
    if not GET.fullmatch(flight_end):
        raise ValueError(f"Invalid flight end {flight_end}")
    with inventory.open(encoding="utf-8-sig", newline="") as file:
        photos = {}
        for row in csv.DictReader(file, delimiter="\t"):
            if row["kind"] != "flight":
                continue
            key, name = row["photo_id"], row["source_file"]
            if not key or not name or key in photos or any(c in key + name for c in "|\r\n"):
                raise ValueError(f"Invalid or duplicate inventory photo {key}")
            photos[key] = name
    seen = set()
    entries = []
    with master.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, delimiter="|", strict=True)
        if reader.fieldnames != FIELDS:
            raise ValueError(f"Expected header {'|'.join(FIELDS)}")
        for row in reader:
            where = f"{master}:{reader.line_num}"
            if None in row or None in row.values():
                raise ValueError(f"{where}: wrong field count")
            key = row["photo_id"]
            if key not in photos or key in seen:
                raise ValueError(f"{where}: unknown or duplicate photo {key}")
            seen.add(key)
            status = row["status"]
            get = row["GET_taken"]
            if status not in {"open", "estimate", "ready", "skip"}:
                raise ValueError(f"{where}: invalid status {status}")
            if status in {"estimate", "ready"} and not get:
                raise ValueError(f"{where}: missing GET_taken")
            times = [t for t in (row["earliest_GET"], get, row["latest_GET"]) if t]
            for t in times + [row["journal_GET"]]:
                if t and not GET.fullmatch(t):
                    raise ValueError(f"{where}: invalid GET {t}")
            if times != sorted(times) or any(t > flight_end for t in times):
                raise ValueError(f"{where}: outside flight or inconsistent bounds")
            if any(c in row[field] for field in ("description", "credit") for c in "|\r\n"):
                raise ValueError(f"{where}: unsafe delimiter in public text")
            if status == "ready" or (include_estimates and status == "estimate"):
                caption = row["description"]
                if status == "estimate":
                    caption = f"[Estimated time] {caption}".rstrip()
                entries.append((get.replace(":", ""), key, photos[key], "", caption, row["credit"]))
    missing = photos.keys() - seen
    if missing:
        raise ValueError(f"Missing {len(missing)} photos including {min(missing)}")
    # Keep simultaneous frames together in stable photo ID order.
    return "".join("|".join(entry) + "\n" for entry in sorted(entries))


def merge_supporting(index, catalog, *, start, end):
    """Refresh supporting rows while retaining flight rows and their order at ties."""
    flight = []
    ids = set()
    for line in index.splitlines():
        time_id, key, filename, supporting, _, _ = line.split("|")
        if not filename and supporting:
            continue
        if not filename or supporting or not key or key in ids or not re.fullmatch(
                r"[0-9]{3}[0-5][0-9][0-5][0-9]", time_id):
            raise ValueError(f"Invalid flight row for {key}")
        ids.add(key)
        flight.append(line)

    names = set()
    rows = []
    with catalog.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t", strict=True)
        required = {"display_GET", "photo_id", "filename", "description", "credit"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError(f"{catalog}: missing supporting photo columns")
        for row in reader:
            where = f"{catalog}:{reader.line_num}"
            if None in row or not all(row.values()):
                raise ValueError(f"{where}: incomplete supporting record")
            get, key, name = row["display_GET"], row["photo_id"], row["filename"]
            if not re.fullmatch(r"(?:-\d\d|\d{3}):[0-5]\d:[0-5]\d", get, re.ASCII):
                raise ValueError(f"{where}: invalid display time {get}")
            h, m, s = map(int, get.lstrip("-").split(":"))
            seconds = (h * 3600 + m * 60 + s) * (-1 if get.startswith("-") else 1)
            if not start <= seconds <= end or get == "-00:00:00":
                raise ValueError(f"{where}: outside playback or invalid zero")
            if key in ids or name.lower() in names or not re.fullmatch(
                    r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.(?:jpe?g|png|gif)", name, re.I):
                raise ValueError(f"{where}: duplicate ID or invalid or duplicate filename {name}")
            ids.add(key)
            names.add(name.lower())
            fields = (get.replace(":", ""), key, "", name, row["description"], row["credit"])
            if any(c in value for value in fields for c in "|\r\n"):
                raise ValueError(f"{where}: unsafe public field")
            rows.append("|".join(fields))
    if not rows:
        raise ValueError("Empty supporting catalog")
    # AiRT selects the last image at a GET. Preserve flight precedence.
    return "".join(line + "\n" for line in sorted(rows + flight, key=lambda line: int(line[:7])))


def publish(output, indexes):
    if not output:
        raise ValueError("No selected photos. Leaving index untouched.")
    dest = indexes / "photoData.csv"
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = output.encode("utf-8")
    if not dest.exists() or dest.read_bytes() != data:
        temp = dest.with_suffix(".csv.tmp")
        temp.write_bytes(data)
        try:
            temp.replace(dest)
        finally:
            temp.unlink(missing_ok=True)
    print(dest)
