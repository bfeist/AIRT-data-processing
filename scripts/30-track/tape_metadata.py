"""Selected records for one Hansen delivery. Only the two mission indexes span tapes."""

import csv
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

ROOT = Path("F:/30-track-processing-metadata")
TAPE = re.compile(r"(A|GT?)(\d+)_T(\d+)")
INDEX = "tape status original_wavs source_fragments source_records final_channels timing capture_adjusted crosstalk_channels"
README = """# Processing metadata

Start with [tapes.tsv](tapes.tsv). Each row names a directory under tapes/.
Originals and final WAV paths are relative to their respective audio collections.
See originals.tsv and source-fragments.tsv for source identities and join order.
source-records.zip contains supplied non-audio files when available.
capture-offsets.json records stage 02 including unchanged clocks and holds.
channels/CHnn contains selected processing receipts. crosstalk.tsv summarizes
fixed directions and treated seconds. flutter/ contains one shared inverse map.
timing/ contains the selected mission clock solution and measured head rows
when available. channel-map.json records assignments and uncertainty.
channels.tsv indexes delivered audio. shared/ holds mission reference records.
Names of discarded working files in receipts are provenance only.
Incomplete stages can be absent. Only Delivered indicates verified delivery.
"""


def mission(tape):
    match = TAPE.fullmatch(tape)
    if not match:
        raise ValueError(f"Expected a mission-qualified Hansen tape identifier, got {tape}")
    return f"{'Apollo' if match[1] == 'A' else 'Gemini'}_{int(match[2]):02d}"


def protect_history(path):
    path = Path(path).resolve()
    for folder in (
        ROOT / "Apollo_15",
        Path("D:/30-track-processing-metadata/Apollo_15"),
        Path("O:/30-track-audio/Apollo_15_30-Track"),
        Path("D:/Apollo_15_30-Track"),
        Path("F:/Apollo_15_30-Track"),
    ):
        if path.is_relative_to(folder.absolute()):
            raise ValueError("Historical Apollo 15 data is read-only")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def shared_reader(path, flags):
    """Allow other Windows handles to request read, write and delete access."""
    if os.name != "nt":
        return os.open(path, flags)
    import _winapi
    import msvcrt

    # FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE
    handle = _winapi.CreateFile(path, _winapi.GENERIC_READ, 7, 0, _winapi.OPEN_EXISTING, 0, 0)
    try:
        return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        _winapi.CloseHandle(handle)
        raise


def read(path):
    with open(path, "rb", opener=shared_reader) as stream:
        data = stream.read()
    return json.loads(data)


def portable(value):
    """Retain descriptive filenames, including when reading Windows records on Linux."""
    if isinstance(value, dict):
        result = {portable(k): portable(v) for k, v in value.items()}
        if len(result) != len(value):
            raise ValueError("Ambiguous absolute path keys")
        return result
    if isinstance(value, (list, tuple)):
        return [portable(item) for item in value]
    if isinstance(value, str):
        path = value.replace("\\", "/")
        if re.match(r"^(?:[A-Za-z]:/|/)", path):
            return PurePosixPath(path).name
        if re.search(r"(?:[a-zA-Z]:/|//[^/ ]+/)", path) and "://" not in path:
            raise ValueError(f"Embedded working path in {value!r}")
    return value


def encoded(record):
    return (json.dumps(portable(record), indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def table(columns, rows):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(columns.split() if isinstance(columns, str) else columns)
    writer.writerows(rows)
    return buf.getvalue().encode()


def rows(path):
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="", opener=shared_reader) as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def put(path, data, *, replace=False):
    if path.exists():
        if path.read_bytes() == data:
            return
        if not replace:
            raise ValueError(f"Selected record differs at {path}. Use a separate staging root.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        pending = Path(tmp) / path.name
        pending.write_bytes(data)
        pending.replace(path)


@contextmanager
def shared_write_lock(path):
    """Different tape jobs can briefly contend for the same mission index."""
    from contextlib import ExitStack
    from flutter_plan_store import planning_lock

    deadline = time.monotonic() + 30
    with ExitStack() as stack:
        while True:
            try:
                stack.enter_context(planning_lock(path))
                break
            except ValueError as exc:
                if not str(exc).startswith("Another planner") or time.monotonic() >= deadline:
                    raise
                time.sleep(0.05)
        yield


def processing_root(metadata):
    return Path(metadata) / "_processing"


def generation_root(work, stage, final=None):
    return final if stage == "final" and final else Path(work) / stage


def generation(work, stage, name, final=None):
    return generation_root(work, stage, final) / name


class Tape:
    def __init__(self, root, tape):
        self.name = tape
        self.base = Path(root) / mission(tape)
        self.path = self.base / "tapes" / tape
        # Machine-local state is separate from portable, selected evidence.
        self.processing = processing_root(self.base.parent) / self.base.name

    @property
    def catalog_book(self):
        program, number = self.base.name.split("_")
        return f"{program[0]}{int(number)}_tape_channel_key.xlsx"

    def is_catalog_file(self, name):
        # These mutable indexes are rebuilt for archived deliveries. Also skip
        # the old workbook name when working with pre-rename metadata.
        return name in {self.catalog_book, "tape_channel_key.xlsx", "tape_channel_key.tsv", "tape_summary.tsv"}

    def default_work(self, drive):
        program, number = self.base.name.split("_")
        return drive / f"{program}_{int(number)}_30-Track"

    def receipts(self, stage):
        if stage == ".denoise-staging":
            return self.processing / "checkpoints" / self.name
        return self.processing / "receipts" / stage / self.name

    def audio(self, work, stage, final=None):
        return generation(work, stage, self.name, final)

    def development_root(self, override=None):
        return override or self.base.parent.parent / "30-track-development"

    def diagnostics(self, development=None):
        return self.development_root(development) / self.base.name / "irig_diagnostics_v3" / self.name

    def transcription(self, work):
        return {"tape-root": work, "review-root": self.receipts("defluttered_shared").parent,
                "transcript-root": self.processing / "timing_transcripts",
                "evidence-root": self.processing / "asr_sessions"}

    def census(self, original):
        import flutter_detection

        return flutter_detection.open_run(root=self.processing / "census", originals=original.parent,
                                          tag=self.name, alignment_root=self.base)

    @contextmanager
    def update(self):
        protect_history(self.base)
        protect_history(self.path)
        with shared_write_lock(self.base):
            put(self.base / "README.md", README.encode())
            (self.base / "shared").mkdir(parents=True, exist_ok=True)
            self.path.mkdir(parents=True, exist_ok=True)
            yield
            self.index()

    def index(self):
        p = self.path
        capture = read(p / "capture-offsets.json")["action"] if (p / "capture-offsets.json").exists() else ""
        timing = read(p / "timing/plan.json")["method"] if (p / "timing/plan.json").exists() else ""
        cross = []
        for path in sorted(p.glob("channels/CH*/crosstalk.json")):
            data = read(path)
            cross.append((path.parent.name, data["direction"], data["applied_seconds"], data["variant"]))
        if cross:
            put(p / "crosstalk.tsv", table("channel direction applied_seconds variant", cross), replace=True)
        records = 0
        if (p / "source-records.zip").exists():
            with zipfile.ZipFile(p / "source-records.zip") as archive:
                records = len(archive.infolist())
        final = rows(p / "channels.tsv")
        status = (
            "Delivered"
            if final
            else ("HOLD" if capture and capture not in ("reuse", "retrace") else "Partial")
        )
        index = self.base / "tapes.tsv"
        entries = {r["tape"]: [r[k] for k in INDEX.split()] for r in rows(index)}
        entries[self.name] = (
            self.name,
            status,
            len(rows(p / "originals.tsv")),
            len(rows(p / "source-fragments.tsv")),
            records,
            len(final),
            timing,
            capture == "retrace" if capture else "",
            sum(bool(r[1]) for r in cross),
        )
        put(index, table(INDEX, [entries[k] for k in sorted(entries)]), replace=True)
        if final:
            combined = [r for path in sorted(self.base.glob("tapes/*/channels.tsv")) for r in rows(path)]
            put(
                self.base / "shared/tape_channel_key.tsv",
                table(list(final[0]), [[r[k] for k in final[0]] for r in combined]),
                replace=True,
            )

    def ingest(self, folder, archives=()):
        data = read(folder / "ingest.json")
        originals, fragments = [], []
        sizes = {r["delivered_path"]: r["bytes"] for r in rows(self.path / "source-fragments.tsv")}
        for archive in archives:
            if archive.name == Path(data["zip"]).name:
                with zipfile.ZipFile(archive) as z:
                    sizes.update({i.filename: i.file_size for i in z.infolist()})
        if folder.name != self.name or not data["outputs"]:
            raise ValueError("Wrong or empty ingest")
        for name, item in sorted(data["outputs"].items()):
            if Path(name).name != name or not name.startswith(self.name + "_"):
                raise ValueError("Unexpected original name")
            wav = folder / name
            if digest(wav) != item["sha256"]:
                raise ValueError(f"Original checksum mismatch for {name}")
            originals.append((name, wav.stat().st_size, item["sha256"]))
            for i, f in enumerate(item["sources"]):
                fragments.append(
                    (f["member"], f.get("bytes", sizes.get(f["member"])), name, f.get("index", i), f["frames"], f["crc32"])
                )
        # A blank archived_wav records a source-only member. Archive verification
        # compares this complete list to the ZIP, including unassigned audio.
        for f in data.get("unassigned", []):
            fragments.append((f["member"], f["bytes"], "", f["index"], f["frames"], f["crc32"]))
        with self.update():
            put(self.path / "source.json", encoded({k: data[k] for k in ("zip", "bytes")}))
            put(self.path / "originals.tsv", table("archived_wav bytes sha256", originals))
            target = self.path / "source-fragments.tsv"
            columns = "delivered_path bytes archived_wav index frames crc32"
            previous = rows(target)
            # Older ingest manifests lack member sizes. Fill only those blanks
            # from a matching ZIP without altering any other selected field.
            if previous and any(not r["bytes"] for r in previous):
                for r in previous:
                    if not r["bytes"]:
                        r["bytes"] = sizes.get(r["delivered_path"])
                if table(columns, [list(r.values()) for r in previous]) != table(columns, fragments):
                    raise ValueError("Different source fragment identities")
                put(target, table(columns, fragments), replace=True)
            else:
                put(target, table(columns, fragments))
            if data.get("gaps"):
                fields = list(data["gaps"][0])
                put(self.path / "hansen-replacements.tsv",
                    table(fields, [[gap[k] for k in fields] for gap in data["gaps"]]))
            if archives:
                self.records(archives)

    def records(self, archives):
        target = self.path / "source-records.zip"
        with tempfile.TemporaryDirectory(dir=self.path) as tmp:
            pending = Path(tmp) / target.name
            seen = set()
            with zipfile.ZipFile(pending, "w", zipfile.ZIP_DEFLATED) as out:
                for archive in archives:
                    with zipfile.ZipFile(archive) as src:
                        for item in src.infolist():
                            path = PurePosixPath(item.filename.replace("\\", "/"))
                            if item.is_dir() or path.suffix.lower() in (".wav", ".mp3", ".flac", ".zip"):
                                continue
                            if self.name not in path.parts and not path.name.startswith(self.name + "_"):
                                continue
                            if (
                                path.is_absolute()
                                or ":" in str(path)
                                or ".." in path.parts
                                or str(path) in seen
                            ):
                                raise ValueError(f"Unsafe or duplicate source member {path}")
                            seen.add(str(path))
                            with src.open(item) as inp, out.open(str(path), "w") as dest:
                                shutil.copyfileobj(inp, dest)
            if seen:
                if target.exists():
                    with zipfile.ZipFile(target) as old, zipfile.ZipFile(pending) as new:
                        if old.testzip() or [(i.filename, i.CRC) for i in old.infolist()] != [
                            (i.filename, i.CRC) for i in new.infolist()
                        ]:
                            raise ValueError("Different source records already selected")
                else:
                    pending.rename(target)

    def verify_sources(self, inv):
        expected = {r["archived_wav"]: r["sha256"] for r in rows(self.path / "originals.tsv")}
        if inv["tape"] != self.name or not expected or len(expected) != len(inv["channels"]):
            raise ValueError("Missing or different tape inventory")
        for row in inv["channels"]:
            path = Path(row["path"])
            if digest(path) != expected.get(path.name):
                raise ValueError(f"Changed original {path}")

    def capture(self, inv, report):
        from flutter_alignment import source_key

        if report["tape"] != self.name or report["source_key"] != source_key(inv):
            raise ValueError("Capture result belongs to different originals")
        with self.update():
            dest = self.path / "capture-offsets.json"
            if dest.exists() and read(dest)["action"] in ("reuse", "retrace"):
                if read(dest)["channels"] != report["channels"]:
                    raise ValueError("Capture clock changed")
                return
            put(dest, encoded(report), replace=dest.exists() and read(dest)["action"] == "review")

    def aligned(self, inv):
        from tape_coordinates import apply_offsets

        self.verify_sources(inv)
        path = self.path / "capture-offsets.json"
        report = read(path)
        if report["tape"] != self.name or report["action"] not in ("reuse", "retrace"):
            raise ValueError("Missing or unresolved capture alignment")
        if "recovery_method" in report:
            from capture_recovery import verify

            verify(inv, report)
        if "windows" in report:
            from flutter_alignment import decide

            if any(report.get(k) != v for k, v in decide(inv, report["windows"]).items()):
                raise ValueError("Capture decisions disagree with measured evidence")
        delays = [report["channels"][str(r["channel"])]["delayed_frames"] for r in inv["channels"]]
        if any(type(d) is not int for d in delays) or (report["action"] == "retrace") != any(delays):
            raise ValueError("Inconsistent capture offsets")
        return apply_offsets(inv, report, path.resolve(), path.read_bytes())

    def channel(self, number, name, data):
        if (
            name not in ("denoised", "crosstalk", "flutter", "retime", "transcript", "normalization")
            or not 1 <= number <= 30
        ):
            raise ValueError("Unknown channel record")
        if data.get("tape", self.name) != self.name or data.get("channel", number) != number:
            raise ValueError("Wrong tape or channel")
        if data.get("status", "complete") != "complete":
            raise ValueError("Incomplete channel")
        with self.update():
            dest = self.path / f"channels/CH{number:02d}/{name}.json"
            if dest.exists() and name != "transcript":
                # Rebuilt scratch has new paths, mtimes and worker durations.
                # Keep the first receipt for the same decision and audio.
                previous = read(dest)
                keys = {
                    "denoised": ("original_sha256", "algorithm", "frozen", "gain", "cleanup_log_sha256"),
                    "crosstalk": ("algorithm", "direction", "variant", "applied_seconds"),
                    "flutter": ("map_sha256", "source_audio_sha256", "start_seconds", "frames"),
                    "retime": ("input_audio", "output_duration_seconds"),
                    "normalization": ("wav_sha256", "methods", "timing_only"),
                }[name]
                if all(previous.get(k) == data.get(k) for k in keys) and previous.get("audio") == data.get(
                    "audio"
                ):
                    return
                if (
                    name == "denoised"
                    and all(previous.get(k) == data.get(k) for k in keys)
                    and previous["audio"]["sha256"] == data["audio"]["sha256"]
                ):
                    return
            put(dest, encoded(data))

    def direction(self, number):
        path = self.path / f"channels/CH{number:02d}/crosstalk.json"
        return read(path)["direction"] if path.exists() else None

    def publish_flutter(self, source):
        from shared_tape import load_tape_plan

        path, plan, _ = load_tape_plan(source)
        if plan["inventory"]["tape"] != self.name or not plan["full_tape"] or not plan["qualified"]:
            raise ValueError("Expected a qualified whole-tape plan")
        with tempfile.TemporaryDirectory(dir=self.base.parent) as tmp:
            dest = Path(tmp) / "flutter"
            dest.mkdir()
            for key, filename in [
                ("map", "tape_map.npy"),
                ("selection", "selection.json"),
                ("evidence", "evidence.json"),
            ]:
                spec = plan[key]
                if spec["file"] != filename:
                    raise ValueError("Unexpected flutter artifact")
                if key == "map":
                    shutil.copyfile(path.parent / filename, dest / filename)
                    if digest(dest / filename) != spec["sha256"]:
                        raise ValueError("Changed tape map")
                else:
                    put(dest / filename, encoded(read(path.parent / filename)))
                    spec["sha256"] = digest(dest / filename)
            put(dest / "plan.json", encoded(plan))
            self.select(dest)

    def select(self, folder):
        with self.update():
            target = self.path / folder.name
            if target.exists():
                for path in folder.rglob("*"):
                    if path.is_file() and digest(path) != digest(target / path.relative_to(folder)):
                        raise ValueError(f"Different {folder.name} already selected")
            else:
                folder.rename(target)

    def flutter(self, current=None):
        from shared_tape import METHODOLOGY, checked_map

        path = self.path / "flutter/plan.json"
        plan = read(path)
        inv = plan["inventory"]
        if (
            inv["tape"] != self.name
            or plan["methodology"] != METHODOLOGY
            or not plan["complete"]
            or not plan["full_tape"]
            or not plan["tape_level"]
            or plan["selection_depends_on_output_channel"]
            or plan["cleanup_version"] != "v2"
            or plan["source_validation"] != "verified"
        ):
            raise ValueError("Expected completed shared tape map")
        if current is not None:

            def clock(data):
                return [
                    (
                        r["channel"],
                        Path(r["path"]).name,
                        r["frames"],
                        r["sample_rate"],
                        r["start_seconds"],
                        r["end_seconds"],
                    )
                    for r in data["channels"]
                ]

            if not plan["qualified"] or clock(inv) != clock(current) or current["tape"] != self.name:
                raise ValueError("Tape registration differs from selected flutter plan")
            plan["inventory"] = current
        return checked_map(path, plan)

    def publish_timing(self, source, head_rows=None, anchors=None, timecode=None):
        plan = read(source / "plan.json")
        if (
            plan["tape"] != self.name
            or plan["status"] != "complete"
            or not plan["complete_defluttered_coverage"]
        ):
            raise ValueError("Expected complete timing solution for this tape")
        if not plan.get("get_placement", {}).get("segments"):
            raise ValueError("Missing mission time placement")
        flutter = self.path / "flutter/plan.json"
        if flutter.exists():
            saved = read(flutter)
            wanted = {r["channel"]: r for r in saved["inventory"]["channels"]}
            if len(plan["targets"]) != len(wanted) or {r["channel"] for r in plan["targets"]} != set(wanted):
                raise ValueError("Timing target set differs from flutter map")
            for r in plan["targets"]:
                original = wanted[r["channel"]]
                if (
                    r["flutter_map_sha256"] != saved["map"]["sha256"]
                    or any(
                        r.get(k) != original.get(k)
                        for k in ("frames", "sample_rate", "start_seconds", "absolute_start")
                    )
                    or Path(r["path"]).name != original["path"]
                ):
                    raise ValueError("Timing uses a different capture or flutter map")
        with tempfile.TemporaryDirectory(dir=self.base.parent) as tmp:
            dest = Path(tmp) / "timing"
            dest.mkdir()
            for name in ("timing_map.npz", "curve.json"):
                if digest(source / name) != plan["artifacts"][name]:
                    raise ValueError("Timing artifact changed")
                if name.endswith(".json"):
                    put(dest / name, encoded(read(source / name)))
                else:
                    shutil.copyfile(source / name, dest / name)
            plan["artifacts"] = {name: digest(dest / name) for name in ("timing_map.npz", "curve.json")}
            if head_rows:
                measured = read(head_rows)
                validate_heads(plan, measured)
                put(dest / "head_rows.json", encoded(measured))
                plan["artifacts"]["head_rows.json"] = digest(dest / "head_rows.json")
            for folder, names in [
                (
                    anchors,
                    (
                        "manifest.json",
                        "blocks.tsv",
                        "curve.json",
                        "events.tsv",
                        "pairs.tsv.gz",
                        "stagger.tsv",
                    ),
                ),
                (timecode, tuple(p.name for p in timecode.glob("CH[0-9][0-9].json")) if timecode else ()),
            ]:
                if folder:
                    for name in names:
                        path = folder / name
                        if path.is_file():
                            out = dest / ("anchors" if folder == anchors else "timecode") / name
                            if name.endswith(".json"):
                                record = read(path)
                                if record.get("tape", self.name) != self.name:
                                    raise ValueError("Different timing evidence tape")
                                put(out, encoded(record))
                            else:
                                out.parent.mkdir(exist_ok=True)
                                if path.suffix == ".tsv":
                                    put(out, path.read_bytes().replace(b"\r\n", b"\n"))
                                else:
                                    shutil.copyfile(path, out)
            put(dest / "plan.json", encoded(plan))
            check_timing(dest, self.name)
            self.select(dest)

    def attach_rows(self, path):
        plan, _ = self.timing()
        measured = read(path)
        validate_heads(plan, measured)
        with self.update():
            dest = self.path / "timing"
            put(dest / "head_rows.json", encoded(measured))
            plan["artifacts"]["head_rows.json"] = digest(dest / "head_rows.json")
            put(dest / "plan.json", encoded(plan), replace=True)

    def timing(self):
        return check_timing(self.path / "timing", self.name)

    def mapping(self, maps, label=None):
        from final_channel_key import delivery_name, load_tape_map

        data = load_tape_map(self.name, maps)
        names = {r["archived_wav"] for r in rows(self.path / "originals.tsv")}
        lines = [f"# {self.name}", ""]
        for key, item in data["channels"].items():
            channel = f"CH{int(key):02d}"
            delivery_name(data, channel)
            if names and item["source_filename"] not in names:
                raise ValueError("Map belongs to different originals")
            lines.append(
                f"* {channel} {item['delivered_label']} - {item['true_label'] or 'Unmapped'} ({item['confidence']})"
            )
        with self.update():
            put(self.path / "channel-map.json", encoded(data))
            put(
                self.path / "channels.md",
                ((label.read_text(encoding="utf8") if label else "\n".join(lines)) + "\n").encode(),
            )

    def delivery(self, root):
        import soundfile as sf
        from final_channel_key import COLUMNS, key_rows

        items = list(key_rows(root, self.base / "tapes", self.name))
        if not items or {i[-1] for i in items} != {
            r["archived_wav"] for r in rows(self.path / "originals.tsv")
        }:
            raise ValueError("Final output set differs from originals")
        for item in items:
            wav = root / item[-2]
            record = read(wav.parent / "normalization.json")
            if record["status"] != "complete" or record["stage"] != "07c/08":
                raise ValueError("Incomplete normalization")
            with sf.SoundFile(wav) as audio:
                if (audio.samplerate, audio.channels, audio.subtype, audio.frames) != (
                    8000,
                    1,
                    "PCM_16",
                    record["output"]["frames"],
                ):
                    raise ValueError("Unexpected delivery format")
                h = hashlib.sha256()
                for block in audio.blocks(blocksize=240000, dtype="int16"):
                    h.update(block.astype("<i2", copy=False).tobytes())
                if h.hexdigest() != record["output"]["decoded_int16_sha256"]:
                    raise ValueError("Changed delivery PCM")
            for stem in ("timed_transcript", "transcript_times"):
                meta = wav.parent / (stem + ".json")
                required = stem == "timed_transcript" and not record["timing_only"]
                if (meta.exists() or required) and digest(meta.with_suffix(".tsv")) != read(meta)[
                    "tsv_sha256"
                ]:
                    raise ValueError("Changed transcript")
            self.channel(int(item[2][2:]), "normalization", dict(record, wav_sha256=digest(wav)))
        with self.update():
            put(self.path / "channels.tsv", table(COLUMNS, items))


def validate_heads(plan, measured):
    import numpy as np

    if (
        measured["tape"] != plan["tape"]
        or not measured["anchors"]
        or not measured["late_row_gap_s"]
        or not np.isfinite(measured["late_row_gap_s"])
        or measured["late_row_gap_s"] <= 0
    ):
        raise ValueError("Need measured head rows for this tape")
    if (plan.get("method") == "irig_timecode_frame_anchored"
            and measured.get("timecode_channel") != plan["evidence"]["timecode_channel"]):
        raise ValueError("Measured earlier row must include the verified IRIG channel")
    for target in plan["targets"]:
        ch = target["channel"]
        knots = np.asarray(measured["channels"][str(ch)]["knots"], float)
        if (
            knots.ndim != 2
            or knots.shape[1] != 2
            or len(knots) < 2
            or not np.isfinite(knots).all()
            or (np.diff(knots[:, 0]) <= 0).any()
            or (knots[:, 1] < 0).any()
            or ch == measured.get("timecode_channel")
            and knots[:, 1].any()
        ):
            raise ValueError("Invalid measured row shifts")


def check_timing(folder, tape):
    import numpy as np

    plan = read(folder / "plan.json")
    if (
        plan["tape"] != tape
        or plan["status"] != "complete"
        or plan["input_stage"] != "defluttered"
        or not plan["complete_defluttered_coverage"]
        or not {"curve.json", "timing_map.npz"} <= plan["artifacts"].keys()
    ):
        raise ValueError("Incomplete timing plan")
    for name, expected in plan["artifacts"].items():
        if Path(name).name != name or digest(folder / name) != expected:
            raise ValueError("Timing artifact changed")
    if "head_rows.json" in plan["artifacts"]:
        validate_heads(plan, read(folder / "head_rows.json"))
    with np.load(folder / "timing_map.npz", allow_pickle=False) as arrays:
        x, y, speed = (arrays[k] for k in ("input_seconds", "output_seconds", "recorded_speed_ratio"))
        if (
            x.ndim != 1
            or len(x) < 2
            or x.shape != y.shape
            or x.shape != speed.shape
            or not all(np.isfinite(v).all() for v in (x, y, speed))
            or np.min(np.diff(x)) <= 0
            or np.min(np.diff(y)) <= 0
            or np.min(speed) <= 0
        ):
            raise ValueError("Invalid timing map")
    return plan, (x, y, speed)


def copy_verified(src, dest):
    """Resume by content. Never overwrite a different archive file."""
    expected = digest(src)
    if dest.exists():
        if digest(dest) != expected:
            raise ValueError(f"Archive conflict at {dest}")
        return expected
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        pending = Path(tmp) / dest.name
        shutil.copyfile(src, pending)
        if digest(pending) != expected:
            raise ValueError(f"Transfer failed at {dest}")
        pending.rename(dest)
    return expected


def archive(tape, source, final, root, status=None):
    """Publish delivery and metadata. The incoming ZIP is read only for provenance."""
    import final_storage

    # Normalize mapped drive letters to the same UNC root used by the path checks.
    mission_root = root.resolve() / (tape.base.name + "_30-Track")
    protect_history(mission_root)
    target = Tape(mission_root / "metadata", tape.name)
    if target.base.resolve() == tape.base.resolve():
        raise ValueError("Choose independent archival storage")
    tape.delivery(final)
    identity = read(tape.path / "source.json")
    if identity["zip"] != source.name or identity["bytes"] != source.stat().st_size:
        raise ValueError("Different delivery ZIP")
    if status:
        status.stage("Archive source ZIP CRC")
    with zipfile.ZipFile(source) as z:
        expected = {r["delivered_path"]: r["crc32"] for r in rows(tape.path / "source-fragments.tsv")}
        if (
            expected
            != {i.filename: f"{i.CRC:08x}" for i in z.infolist() if i.filename.lower().endswith(".wav")}
            or z.testzip()
        ):
            raise ValueError("Invalid source ZIP")
    # The owner transfers originals separately in bulk. Keep the source digest
    # in the receipt without writing to the archive originals folder.
    if status:
        status.stage("Archive source SHA-256")
    source_hash = digest(source)
    working = final_storage.working_root(mission_root)
    dest = (working or mission_root / "final") / tape.name
    if working and (mission_root / "final" / tape.name).exists():
        raise ValueError(f"Verify and migrate the existing loose delivery for {tape.name}")
    files = {}
    receipts = {}
    for row in rows(tape.path / "channels.tsv"):
        wav = final / row["final_wav"]
        ch = row["delivered_channel"]
        if not re.fullmatch(r"CH[0-9]{2}", ch) or wav.parent != final / tape.name / ch:
            raise ValueError(f"Unexpected delivery path {wav}")
        files[f"{ch}/{wav.name}"] = wav
        for name in ("timed_transcript.tsv", "transcript_times.tsv", "normalization.json",
                     "source_retime.json", "timed_transcript.json", "transcript_times.json", "markers.csv"):
            path = wav.parent / name
            if path.exists():
                group = files if path.suffix == ".tsv" else receipts
                group[f"{ch}/{name}"] = path
    if (tape.path / "summary.md").is_file():
        files["summary.md"] = tape.path / "summary.md"
    # Publish channels.tsv last so interrupted transfers stay off the dashboard.
    files["channels.tsv"] = tape.path / "channels.tsv"
    manifests = {}
    if status:
        status.stage("Publish final and receipts")
        total = sum(path.stat().st_size for path in (*files.values(), *receipts.values()))
        done = written = 0
    for label, folder, sources in (("delivery_receipts", target.path / "delivery", receipts),
                                   ("files", dest, files)):
        manifests[label] = {}
        for name, path in sources.items():
            output = folder / name
            if output.resolve() != output.absolute() or output.is_symlink():
                raise ValueError(f"Redirected archive output {output}")
            if status:
                status.progress(done, total, name, unit="bytes")
                new = not output.exists()
            manifests[label][name] = copy_verified(path, output)
            if status:
                size = path.stat().st_size
                done += size
                if new:
                    written += size
                status.publish(done=done, written=written)
    receipt = dict(original=source.name, original_sha256=source_hash, final=dest.name, **manifests)
    if working:
        for key, path in receipts.items():
            out = dest / key
            if out.resolve() != out.absolute() or copy_verified(path, out) != manifests["delivery_receipts"][key]:
                raise ValueError(f"Working receipt conflict at {out}")
        final_storage.publish(mission_root, target, dest, receipt, status)
    if status:
        status.stage("Publish archive metadata")
    # Enumerate immutable mission records between local index publications.
    # Release the local lock before copying anything over the network.
    with shared_write_lock(tape.base):
        shared = [p for p in (tape.base / "shared").rglob("*") if p.is_file()
                  and not tape.is_catalog_file(p.name)]
    with target.update():
        for path in shared:
            copy_verified(path, target.base / path.relative_to(tape.base))
        for path in sorted(tape.path.rglob("*"), key=lambda p: p.name == "channels.tsv"):
            if path.is_file():
                copy_verified(path, target.path / path.relative_to(tape.path))
        put(target.path / "archive.json", encoded(receipt))
