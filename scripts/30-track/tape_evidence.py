"""Index an existing stage tree or one tape workspace and seal verified evidence ZIPs."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import tempfile
import zipfile

TAPE = re.compile(r"(?<![a-z0-9])A[0-9]+_T[0-9]+(?![a-z0-9])", re.I)
STAGES = {
    "orig_concatenated", "deflutter_alignment", "denoised", "crosstalk_removed",
    "deflutter_detection_census", "deflutter_maps", "defluttered_shared",
    "timing_transcripts", "stage_evidence", "retimed", "channel_id", "final",
}
MEDIA = {".wav", ".flac", ".mp3", ".m4a", ".ogg", ".aif", ".aiff", ".mp4", ".pkf"}
TEMP = {".planning_locks", ".queue", ".logs", "__pycache__"}
SCHEMA = "tape-evidence-v1"


def owner(relative, mission):
    # A cross-tape comparison belongs to the mission even inside a tape folder.
    ids = {m.upper() for m in TAPE.findall(relative)}
    if any(t.split("_")[0] != mission for t in ids):
        raise ValueError(f"Different mission in {relative}")
    return next(iter(ids)) if len(ids) == 1 else mission


def scan(root, stages):
    def walk(folder):
        for path in sorted(folder.iterdir()):
            if stages and folder == root and path.name not in stages:
                continue
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024:
                yield path, info, "link"
            elif path.name in TEMP or path.name.endswith((".lock", ".partial", ".tmp")):
                yield path, info, "temporary"
            elif stat.S_ISDIR(info.st_mode):
                yield from walk(path)
            elif not stat.S_ISREG(info.st_mode):
                raise ValueError(f"Unexpected file type {path}")
            else:
                yield path, info, "media" if path.suffix.lower() in MEDIA else "record"
    yield from walk(root)


def index(scope, roots, output, legacy, stages=None):
    if not re.fullmatch(r"A[0-9]+", scope) and not TAPE.fullmatch(scope):
        raise ValueError("Expected mission A15 or tape A7_T121")
    mission = scope.split("_")[0]
    if legacy and scope != mission:
        raise ValueError("Index all legacy stages once with a mission ID")
    if stages and not legacy:
        raise ValueError("Stage selection applies only to legacy roots")
    selected = sorted(stages or STAGES) if legacy else []
    if not legacy and (len(roots) != 1 or roots[0].name != scope):
        raise ValueError("Use one dedicated workspace named for the scope")
    roots = [p.resolve(strict=True) for p in roots]
    if any(output.resolve().is_relative_to(p) for p in roots):
        raise ValueError("Put the index outside the workspace")
    if len(set(roots)) != len(roots):
        raise ValueError("Duplicate root")
    buckets = {}
    for i, root in enumerate(roots):
        label = f"root{i}"
        for path, info, kind in scan(root, selected):
            rel = path.relative_to(root).as_posix()
            group = owner(rel, mission)
            if not legacy:
                if scope != mission and any(t.upper() != scope for t in TAPE.findall(rel)):
                    raise ValueError(f"Foreign tape in {path}")
                group = scope
            row = dict(name=f"{label}/{rel}", size=info.st_size, mtime_ns=info.st_mtime_ns,
                       kind=kind)
            if kind == "link":
                row["target"] = str(path.resolve())
            buckets.setdefault(group, []).append(row)
    if not buckets:
        raise ValueError("No evidence found")
    output.mkdir(parents=True, exist_ok=False)
    for group, rows in sorted(buckets.items()):
        records = [r for r in rows if r["kind"] == "record"]
        data = dict(schema=SCHEMA, scope=group, mission=mission, legacy=legacy, stages=selected,
                    roots={f"root{i}": str(p) for i, p in enumerate(roots)}, files=rows)
        with (output / f"{group}.json").open("x", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        print(f"{group}  {len(records)} records  {sum(r['size'] for r in records)/2**20:.1f} MiB"
              f"  {len(rows)-len(records)} excluded")


def transfer(source, target=None):
    digest = hashlib.sha256()
    while chunk := source.read(1024 * 1024):
        digest.update(chunk)
        if target:
            target.write(chunk)
    return digest.hexdigest()


def verify(path, expected=None, sources=False):
    with zipfile.ZipFile(path) as z:
        manifest = json.loads(z.read("manifest.json"))
        if manifest["schema"] != SCHEMA or (expected is not None and manifest != expected):
            raise ValueError("Unexpected evidence manifest")
        records = [r for r in manifest["files"] if r["kind"] == "record"]
        names = {r["name"] for r in records}
        if (not records or len(names) != len(records) or len(z.infolist()) != len(records)+1
                or names | {"manifest.json"} != set(z.namelist())):
            raise ValueError("Archive membership mismatch")
        for row in records:
            with z.open(row["name"]) as src:
                if z.getinfo(row["name"]).file_size != row["size"] or transfer(src) != row["sha256"]:
                    raise ValueError(f"Failed verification: {row['name']}")
            if sources:
                with source_path(manifest, row).open("rb") as original:
                    if transfer(original) != row["sha256"]:
                        raise ValueError(f"Source hash mismatch: {row['name']}")
    print(f"Verified {manifest['scope']}  {len(records)} records")


def source_path(data, row):
    label, rel = row["name"].split("/", 1)
    root = Path(data["roots"][label])
    path = root / rel
    if path.resolve(strict=True) != path or not path.is_relative_to(root) or ".." in path.parts:
        raise ValueError(f"Unsafe path {path}")
    info = path.stat()
    if (info.st_size, info.st_mtime_ns) != (row["size"], row["mtime_ns"]):
        raise ValueError(f"Source changed since inventory: {path}")
    return path


def pack(plan, directory):
    data = json.loads(plan.read_bytes())
    scope = data["scope"]
    if data["schema"] != SCHEMA or not re.fullmatch(r"A[0-9]+(?:_T[0-9]+)?", scope):
        raise ValueError("Invalid inventory")
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"{scope}.evidence.zip"
    if destination.exists():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        staged = Path(tmp) / destination.name
        with zipfile.ZipFile(staged, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for row in data["files"]:
                if row["kind"] != "record":
                    continue
                source = source_path(data, row)
                with source.open("rb") as src, z.open(row["name"], "w", force_zip64=True) as dst:
                    row["sha256"] = transfer(src, dst)
                source_path(data, row)
            z.writestr("manifest.json", json.dumps(data, indent=2) + "\n")
        verify(staged, data)
        # Reserve a new name without depending on hard-link support.
        with destination.open("xb"):
            pass
        try:
            staged.replace(destination)
        except OSError:
            destination.unlink(missing_ok=True)
            raise
    print(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    idx = sub.add_parser("index", help="write a new directory of per-scope inventories")
    idx.add_argument("scope")
    idx.add_argument("output", type=Path)
    idx.add_argument("roots", nargs="+", type=Path)
    idx.add_argument("--legacy", action="store_true", help="split stage trees by mission and tape")
    idx.add_argument("--stage", action="append", choices=sorted(STAGES))
    p = sub.add_parser("pack", help="seal one inventory into a new ZIP")
    p.add_argument("plan", type=Path)
    p.add_argument("directory", type=Path)
    check = sub.add_parser("verify")
    check.add_argument("archive", type=Path)
    check.add_argument("--sources", action="store_true", help="also rehash original records")
    args = parser.parse_args()
    if args.action == "index":
        index(args.scope, args.roots, args.output, args.legacy, args.stage)
    elif args.action == "pack":
        pack(args.plan, args.directory)
    else:
        verify(args.archive, sources=args.sources)


if __name__ == "__main__":
    main()
