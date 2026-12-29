"""Read-only mission inventory and dependency decisions.

Portable selections, stage receipts and the archive journal are authoritative.
A scheduler heartbeat or a successful process exit is never a scientific receipt.
Stage workers still perform their full audio hashing and preflight checks.
"""

from collections import defaultdict
from contextlib import suppress
from itertools import combinations
from pathlib import Path
import re
import zipfile

import companions
import one_tape
from processing_files import AUDIO
from tape_finalize import cleanup_files, journal, restoration_journal, restoration_record
from tape_parking import marker as parking_marker, restore_bytes
from tape_metadata import Tape, digest, read, rows


ORIGINAL = "orig_concatenated"
RESTORED = ("ingest", "irig-scan", "align", "denoise", "crosstalk", "flutter")
FINISHED = (*RESTORED, "transcribe", "timing", "irig-rows", "retime", "mapping", "deliver")
NATIVE = ("detected", "partial", "verified")
CATALOG = (
    "Head", "Possible companion", "Label date", "Label start", "Label stop",
    "GET start (s)", "GET stop (s)", "UTC start", "UTC stop", "First IRIG (UTC)", "Last IRIG (UTC)",
)


def local_catalog(base, number):
    """When O: is offline, reconstruct workbook inputs without taking writer locks."""
    import master_catalog
    import mission_catalog

    folder = one_tape.MISSIONS / str(number) / "catalog"
    summary = folder / "historical_delivery.tsv" if number == 15 else base / "shared" / mission_catalog.SUMMARY
    labels = mission_catalog.inventory(base, rows(summary), None)
    old = rows(folder / "earlier_processing.tsv")
    ids = {r["tape"]: r for r in rows(folder / "tape_identities.tsv")}
    items, evidence = master_catalog.reconcile(labels, rows(folder / "digitization.tsv"), ids, old)
    fields = (2, 8, 9, 10, 11, 18, 19, 12, 13, 14, 15)
    return {
        r[1]: dict(Tape=r[1], **{key: r[i] for key, i in zip(CATALOG, fields)})
        for r in master_catalog.combine(number, items, evidence, old,
                                        {s["tape"] for s in rows(folder / "source_inventory.tsv")})
    }


def records(number, base, work, archive, dest):
    import master_catalog
    import mission_catalog

    try:
        catalog = companions.catalog_rows(archive / master_catalog.BOOK, number)
    except OSError:
        catalog = local_catalog(base, number)
    # Retain catalog ordering and explicitly named missing dependents. Adopt
    # deliveries, ingests and new ZIPs which arrived after workbook publication.
    found = set()
    for folder, pattern in (
        (base / "tapes", f"A{number}_T*"),
        (work / ORIGINAL, f"A{number}_T*"),
        (dest / "metadata" / base.name / "tapes", f"A{number}_T*"),
        (dest / "originals", f"Hansen-Audio-A{number}_T*.zip"),
        (one_tape.INCOMING, f"Hansen-Audio-A{number}_T*.zip"),
    ):
        for path in folder.glob(pattern):
            key = path.stem.removeprefix("Hansen-Audio-").upper()
            if re.fullmatch(rf"A{number}_T\d+", key):
                found.add(key)
    for item in catalog.values():
        found.update(re.findall(rf"\bA{number}_T\d+\b", item.get("Possible companion") or ""))
    for key in sorted(found - catalog.keys(), key=lambda k: int(k.split("_T")[1])):
        catalog[key] = {"Tape": key}
    # Filter last so neither a stale workbook nor rediscovered files can restore a rejected tape.
    excluded = mission_catalog.quarantine(number)
    return {key: item for key, item in catalog.items() if key not in excluded}


def survey(tape, inventory, state=None):
    """Replay the priority/neighbor search on bound scans, without any decoding."""
    import mission_queue

    evidence = mission_queue.inspect(tape, True)
    if state is not None:
        # Keep provisional coverage and scan identities for review even when
        # the original decision logic rejects a discontinuity or long gap.
        state["scans"] = evidence["scans"]
        state["summary"].update(survey=evidence["survey"], coverage=evidence["coverage"])
        state["incomplete_survey"] = True
    paths = {
        int(Path(name).stem[2:]): tape.path / "irig/original" / name
        for name in evidence["scans"]
    }
    if not inventory or not paths:
        return evidence
    items = [
        dict(channel=r["channel"], origin_s=r.get("acquisition_start_seconds", r["start_seconds"]),
             duration_s=r["frames"] / r["sample_rate"])
        for r in inventory["channels"]
    ]

    class Pending(Exception):
        pass

    def saved(row, *_):
        ch = row["channel"]
        if ch not in paths:
            raise Pending
        rec = read(paths[ch])
        if (abs(rec["decoded_s"] - row["duration_s"]) > 0.001
                or any(not f["strict"] for f in rec["frames"])):
            raise ValueError(f"Stale original IRIG survey {paths[ch]}")
        return dict(rec, frames=[
            [f["t"] + row["origin_s"], f["clock"], f["quality"]] for f in rec["frames"]
        ])

    try:
        results = one_tape.scan_irig(tape, None, items, decoder=saved, available=paths, replay=True)
    except Pending:
        evidence["survey"] = "unknown"
    else:
        selected = one_tape.select_survey(results, paths)
        evidence["survey"] = "missing" if not selected else (
            "detected" if "continuous" in results.values() else
            "mixed" if {"gap", "uncovered"} & set(results.values()) else "partial"
        )
    return evidence


def census_ready(tape, work):
    import flutter_detection as detection

    original = tape.audio(work, ORIGINAL)
    run, _ = detection.run_identity(detection.census.SETTINGS, original.parent, tape.name, tape.base)
    root = tape.processing / "census" / run
    if not (root / tape.name / "evidence.json").is_file():
        return False
    detection.load_census(root, tape.name)
    return True


def working_receipt(tape, work, generation, relative):
    """Allow interrupted sidecar collection, never silently choose conflicting copies."""
    saved = tape.receipts(generation) / relative
    current = tape.audio(work, generation) / relative
    if saved.is_file():
        if current.is_file() and digest(current) != digest(saved):
            raise ValueError(f"Conflicting stage receipt {current}")
        return saved
    return current


def registered(tape, work, inventory, originals):
    source = tape.path / "source.json"
    manifest = working_receipt(tape, work, ORIGINAL, "ingest.json")
    if not (originals and manifest.is_file() and source.is_file()
            and (tape.path / "source-fragments.tsv").is_file()):
        return False
    identity, ingest = read(source), read(manifest)
    if (identity["zip"] != f"Hansen-Audio-{tape.name}.zip" or identity["bytes"] != ingest["bytes"]
            or Path(ingest["zip"]).name != identity["zip"]
            or len(inventory["channels"]) != len(originals)
            or len(ingest["outputs"]) != len(originals)):
        raise ValueError("Original registration disagrees with ingest")
    for row in inventory["channels"]:
        name = Path(row["path"]).name
        if (int(originals[name]["bytes"]) != row["bytes"]
                or originals[name]["sha256"] != ingest["outputs"][name]["sha256"]):
            raise ValueError(f"Changed registered original {name}")
    return True


def channel_receipts(tape, work, channels, originals, flutter, *, cold=()):
    """Adopt only complete generations. Leave partial channels for their stage's own resume."""
    from transcript_correction import selected as correction_path, verified

    completed = defaultdict(list)
    marker = restoration_journal(tape)
    retired = bool(flutter and marker.is_file())
    if retired and read(marker) != restoration_record(tape, channels):
        raise ValueError(f"Restoration cleanup belongs to a different edition {marker}")
    absent = set()
    for ch in channels:
        stem = f"CH{ch:02}"
        folder = tape.path / "channels" / stem
        for stage, generation, record, receipt in (
            ("denoise", "denoised", "denoised", "denoised"),
            ("crosstalk", "crosstalk_removed", "crosstalk", "crosstalk"),
            ("flutter", "defluttered_shared", "flutter", "review"),
            ("retime", "retimed", "retime", "retime"),
        ):
            portable = folder / (record + ".json")
            if not portable.is_file():
                continue
            path = working_receipt(tape, work, generation, f"{stem}/{receipt}.json")
            wav = tape.audio(work, generation) / stem / AUDIO[generation].format(ch=stem)
            missing = not wav.is_file()
            if not path.is_file() or missing and stage not in cold and not (retired and stage in ("denoise", "crosstalk")):
                continue
            if missing and stage not in cold:
                absent.add(stage)
            selected, saved = read(portable), read(path)
            if (selected["status"] != "complete" or saved["status"] != "complete"
                    or selected.get("tape", tape.name) != tape.name or selected.get("channel", ch) != ch):
                raise ValueError(f"Invalid selected {stage} record {portable}")
            audio = selected["audio"]
            key = "decoded_float32_sha256" if stage == "retime" else "sha256"
            sample = audio["deflutter"] if stage == "flutter" else audio
            other = saved["audio"]["deflutter"] if stage == "flutter" else saved["audio"]
            frames = sample.get("frames", selected.get("frames"))
            if (not sample[key] or sample[key] != other[key] or (not missing and wav.stat().st_size < 4 * frames)
                    or (stage == "denoise" and
                        (selected["cleanup_version"] != "v2" or selected["source"]["channel"] != ch
                         or selected["original_sha256"] != originals[selected["source"]["path"]]["sha256"]))
                    or (stage == "flutter" and
                        (not flutter or not selected["crosstalk_removed"]
                         or selected["map_sha256"] != flutter["map"]["sha256"]))):
                raise ValueError(f"Changed {stage} inputs or receipt {path}")
            if stage == "retime":
                plan = selected["settings"]["shared_plan"]
                if plan["tape"] != tape.name or plan["channel"] != ch:
                    raise ValueError(f"Different retiming edition {portable}")
                timed = working_receipt(tape, work, generation, f"{stem}/timed_transcript.json")
                transcript = working_receipt(tape, work, generation, f"{stem}/timed_transcript.tsv")
                if not timed.is_file() or not transcript.is_file():
                    continue
                receipt = read(timed)
                patch = correction_path(tape, ch)
                if receipt.get("inputs", {}).get("correction_sha256") != (digest(patch) if patch.exists() else None):
                    raise ValueError(f"Changed correction for {timed}")
                if digest(transcript) != receipt["tsv_sha256"]:
                    raise ValueError(f"Changed timed transcript {timed}")
            completed[stage].append(ch)
            if stage == "flutter" and (folder / "transcript.json").is_file():
                tr = read(folder / "transcript.json")
                ident, state = tr["identity"], tr["state"]
                if (ident["key"] != f"tape/{tape.name}/{stem}"
                        or ident["content_sha256"] != sample["sha256"]
                        or ident["map_sha256"] != selected["map_sha256"]
                        or ident["canonical_origin_s"] != selected["start_seconds"]
                        or not state["chunks"] or state["chunks"] != state["aligned_chunks"]):
                    raise ValueError(f"Changed or incomplete transcript for {stem}")
                completed["transcribe"].append(ch)
                patch = correction_path(tape, ch)
                if patch.is_file():
                    verified(patch, digest(folder / "transcript.json"))
                    completed["correct"].append(ch)
    # An incomplete 05b needs actual inputs again, including every 03 donor.
    if completed.get("flutter") != channels or completed.get("crosstalk") != channels:
        for stage in absent:
            completed.pop(stage, None)
    return dict(completed)


def delivery(tape, folder, originals, receipt=None, *, index=None):
    """Check complete delivery membership against selected normalizations and receipt.

    Do not stream many terabytes of archived audio on startup. Archive publication
    hashes every file, cleanup repeats that check, and speech matching verifies
    all referenced transcripts and each WAV that it actually uses.
    """
    key = tape.path / "channels.tsv"
    items = rows(key)
    if not items or (index is None and not (folder / "channels.tsv").is_file()):
        return False
    # The ZIP reader verified channels.tsv against the receipt during inventory.
    if ((index is None and digest(key) != digest(folder / "channels.tsv")) or len(items) != len(originals)
            or {r["concatenated_source_wav"] for r in items} != originals.keys()):
        raise ValueError(f"Delivery inventory disagrees with registered sources at {key}")
    if receipt and (receipt["final"] != tape.name or receipt["files"]["channels.tsv"] != digest(key)
                    or receipt["original"] != read(tape.path / "source.json")["zip"]
                    or not re.fullmatch("[a-f0-9]{64}", receipt["original_sha256"])):
        raise ValueError(f"Wrong archive receipt for {tape.name}")
    for row in items:
        ch = row["delivered_channel"]
        wav = Path(row["final_wav"])
        if (row["tape"] != tape.name or not re.fullmatch(r"CH\d\d", ch)
                or wav.parts != (tape.name, ch, wav.name) or wav.suffix.lower() != ".wav"):
            raise ValueError(f"Unexpected delivery path {wav}")
        record = read(tape.path / "channels" / ch / "normalization.json")
        path = folder / ch / wav.name
        if record["status"] != "complete" or record["stage"] != "07c/08":
            raise ValueError(f"Normalization incomplete for {path}")
        if index is None and not path.is_file():
            return False
        size = path.stat().st_size if index is None else index["members"][f"{ch}/{wav.name}"][0]
        if size < record["output"]["frames"] * 2 + 44:
            return False
        if receipt and (receipt["files"][f"{ch}/{wav.name}"] != record["wav_sha256"]
                        or not receipt["delivery_receipts"][f"{ch}/normalization.json"]):
            raise ValueError(f"Conflicting archived normalization for {path}")
    return True


class Evidence:
    """Read-only inventory. Refresh one tape after a change, then reconsider every dependency."""

    def __init__(self, args):
        import master_catalog
        import mission_queue

        self.args = args
        self.solver = digest(Path(__file__).with_name('companion_fit.py'))
        self.number = int(args.tape_id)
        self.root = mission_queue.ROOT
        sample = Tape(self.root, f"A{self.number}_T0")
        self.work = sample.default_work(one_tape.WORK_ROOT)
        self.archive = master_catalog.ARCHIVE
        self.dest = self.archive / (sample.base.name + "_30-Track")
        self.records = records(self.number, sample.base, self.work, self.archive, self.dest)
        if self.number == 15:
            self.historical = {r["tape"]: r for r in rows(one_tape.MISSIONS / "15/catalog/historical_delivery.tsv")}
        candidates = companions.discover(self.records)
        self.graph = {
            k: dict(sorted(peers.items(), key=lambda p: (not p[1]["assigned"], -(p[1]["seconds"] or 0))))
            for k, peers in candidates.items()
        }
        self.states, self.tapes, self.info, self.clocks = {}, {}, {}, {}
        self.reviews = {}
        for key in self.records:
            self.refresh(key)
        if (getattr(args, "batch", None) and not getattr(args, "retry_reviews", False)
                and not getattr(args, "sg_reference", None) and not getattr(args, "select_companion", False)):
            for key in self.records:
                self._review(key)

    def _review(self, key):
        from mission_reviews import pending, unresolved_rows

        info = self.info[key]
        if info["hold"] or "timing" in info["done"] or "transcribe" not in info["done"]:
            return
        peers = [p for p in self.graph[key] if self._reference(p)]
        if info.get("interval_clock"):
            review = pending(self.tapes, self.info, self.work, key, peers, self.solver)
        elif peers and self.status(key) == "missing":
            review = unresolved_rows(self.tapes[key], self.work, info["channels"])
        else:
            return
        if review:
            self.reviews[key] = (peers, review)

    def refresh(self, k):
        affected = [key for key, (peers, _) in self.reviews.items() if k in peers]
        for key in (k, *affected):
            self.reviews.pop(key, None)
        tape = Tape(self.root, k)
        self.tapes[k] = tape
        self.clocks.pop(k, None)
        source = self.dest / "originals" / f"Hansen-Audio-{k}.zip"
        info = self.info[k] = dict(
            done=[], source=False, source_path=str(source), size=0, started=False,
            delivered=False, recorder=self.records[k].get("Head") or "", channels=[],
            duration=0, source_hours=0, disk={}, channel_done={}, hold="", bypass=[],
        )
        state = self.states.setdefault(k, dict(
            tape=k, catalog={f: self.records[k].get(f) for f in CATALOG}, edges=self.graph[k],
        ))
        summary = state["summary"] = dict(survey="unknown", authority="tape-relative", verification="unverified")
        state.pop("clock", None)
        state.pop("incomplete_survey", None)
        try:
            source = one_tape.source_zip(tape, self.archive)
            info.update(source=source.is_file(), source_path=str(source))
            if parking_marker(tape).exists():
                record = read(parking_marker(tape))
                phase = record["state"]
                info.update(started=True, parking=phase, parked_bytes=sum(
                    item[0] for item in record["files"].values()))
                if phase == "restore":
                    info["restore_bytes"] = restore_bytes(tape, self.work, record)
                message = "Parked on D" if phase == "parked" else f"Interrupted {phase}"
                info["hold"] = f"{message} · {record['reason']}"
                return info
            if "checks" not in state:
                file = tape.base / "companions" / f"{k}.json"
                previous = read(file) if file.is_file() else {}
                # Old summaries/status are not evidence. Reuse only bound checks.
                state["checks"] = previous.get("checks", {})
            info["archive_online"] = self.archive.is_dir()
            if self.number == 15:
                self._history(tape, info, summary)
            else:
                self._read(tape, info, state)
        except (OSError, ValueError, KeyError, IndexError, TypeError, RuntimeError, zipfile.BadZipFile) as exc:
            info["hold"] = f"Check {k} evidence ({type(exc).__name__}) {exc}"
            summary["review"] = info["hold"]
        if "deliver" in info["done"] and not info["hold"]:
            for key in affected:
                self._review(key)
        return info

    def _history(self, tape, info, summary):
        """Frozen release predates Hansen receipts. Check member inventories only."""
        k = tape.name
        if k not in self.historical:
            info["hold"] = "Historical Apollo 15 is read-only. No frozen delivery recorded."
            return
        item = self.historical[k]
        summary.update(authority=item["timing"], get=f"{item['get_start_s']} to {item['get_stop_s']}")
        delivered = rows(tape.path / "channels.tsv")
        expected = {r["final_wav"].replace(chr(92), "/") for r in delivered}
        if not expected or len(expected) != len(delivered) or any(r["tape"] != k for r in delivered):
            raise ValueError("Incomplete historical channel key")
        info.update(started=True, channels=sorted(int(r["delivered_channel"][2:]) for r in delivered))
        info["done"].append("deliver")
        with zipfile.ZipFile(self.dest / "final" / f"{k}.zip") as z:
            audio = [i.filename for i in z.infolist() if i.filename.lower().endswith(".wav") and i.file_size > 44]
        if len(audio) != len(expected) or set(audio) != expected:
            raise ValueError("Historical ZIP differs from the frozen delivery key")
        info["delivered"] = True
        info["done"].append("archive")

    def _read(self, local, info, state):
        import mission_queue
        from flutter_planning import inventory

        k = local.name
        summary = state["summary"]
        finished = info["done"]
        archived = Tape(self.dest / "metadata", k)
        marker = journal(local)
        has_receipt = (archived.path / "archive.json").is_file()
        tape = archived if has_receipt and not local.path.exists() else local
        self.tapes[k] = tape
        original = local.audio(self.work, ORIGINAL)
        originals = {row["archived_wav"]: row for row in rows(tape.path / "originals.tsv")}
        info["started"] = bool(originals or original.is_dir() or has_receipt or marker.exists())
        for name, row in originals.items():
            match = re.search(r"_CH(\d+)_", name)
            if not match or Path(name).name != name or not name.startswith(k + "_"):
                raise ValueError(f"Unexpected original name {name}")
            info["channels"].append(int(match[1]))
            info["size"] += int(row["bytes"])
        info["channels"].sort()
        if len(set(info["channels"])) != len(originals):
            raise ValueError("Duplicate original channels")
        if not info["started"]:
            if info["source"]:
                item = mission_queue.size(tape, self.work)
                if item:
                    info["size"] = item[1]
                    return
            summary["survey"] = "unavailable"
            info["hold"] = (f"Source ZIP unavailable {Path(info['source_path']).name}"
                            " (checked originals and incoming)")
            return
        for generation in (ORIGINAL, *AUDIO, "final", ".denoise-staging"):
            folder = local.audio(self.work, generation)
            if folder.is_dir():
                size = 0
                # A concurrent channel may have just committed its staging WAV.
                # This is telemetry only. Capacity uses registered PCM sizes.
                for path in folder.rglob("*.wav"):
                    with suppress(FileNotFoundError):
                        size += path.stat().st_size
                info["disk"][generation] = size
        manifest = tape.path / "originals.tsv"
        if manifest.is_file():
            info["ingested"] = manifest.stat().st_mtime

        plan_file = tape.path / "flutter/plan.json"
        flutter = read(plan_file) if plan_file.exists() else {}
        inv = flutter.get("inventory")
        if marker.is_file() or has_receipt:
            if not has_receipt:
                raise ValueError(f"Verified archive unavailable at {self.dest}")
            receipt = read(archived.path / "archive.json")
            if marker.is_file() and read(marker)["receipt"] != receipt:
                raise ValueError("Archive receipt differs from verified cleanup journal")
            from final_storage import inventory as archive_inventory
            index = archive_inventory(self.dest, archived, local, receipt)
            folder = self.dest / "final" / (k + ".zip" if index else k)
            if not delivery(tape, folder, originals, receipt, index=index):
                raise ValueError(f"Incomplete archived delivery {folder}")
            if digest(archived.path / "channels.tsv") != digest(tape.path / "channels.tsv"):
                raise ValueError("Local and archive delivery editions differ")
            finished.extend(FINISHED)
            # Without the journal, a crash may have interrupted the verification
            # pass. Resume archive before cleanup when working files remain.
            remaining = any(path.exists() for path, _, _ in cleanup_files(
                local, self.work, self.work / "final", receipt["files"]
            ))
            if marker.is_file() or not remaining:
                info["delivered"] = True
                finished.append("archive")
                if not remaining:
                    finished.append("finalize")
        elif delivery(tape, local.audio(self.work, "final"), originals):
            finished.extend(FINISHED)
        elif original.is_dir():
            inv = inventory(original)
            info["size"] = sum(r["bytes"] for r in inv["channels"])
            if not registered(tape, self.work, inv, originals):
                return  # adopt the complete WAV directory through the normal ingest validator
            finished.append("ingest")
        elif not (info["source"] or (flutter and local.audio(self.work, "defluttered_shared").is_dir())):
            raise ValueError(f"Original WAVs and source {info['source_path']} unavailable")

        if inv:
            info["duration"] = inv["duration_seconds"]
            info["source_hours"] = sum(r["frames"] / r["sample_rate"] for r in inv["channels"]) / 3600
        evidence = survey(tape, inv, state)
        state.pop("incomplete_survey", None)
        state["scans"] = evidence.pop("scans")
        summary.update(evidence)
        if "deliver" not in finished:
            if evidence["survey"] != "unknown":
                finished.append("irig-scan")
            elif state["scans"]:
                state["incomplete_survey"] = True
            alignment = tape.path / "capture-offsets.json"
            if alignment.is_file():
                capture = read(alignment)
                shifts = [capture["channels"][str(ch)]["delayed_frames"] for ch in info["channels"]]
                if (capture["tape"] == k and capture["action"] == "review" and not flutter
                        and capture.get("unresolved") and capture.get("recovery_method") in (None, "boundary-audio-v1")):
                    # Only the alignment worker may measure and publish the new evidence.
                    return
                if (capture["tape"] != k or capture["action"] not in ("reuse", "retrace")
                        or any(type(s) is not int for s in shifts)
                        or (capture["action"] == "retrace") != any(shifts)):
                    info["alignment_review"] = capture["tape"] == k and capture["action"] == "review"
                    raise ValueError(f"Capture alignment needs review at {alignment}")
                finished.append("align")
            import batch_scratch

            if (tape.processing / "scratch" / k).exists():
                batch_scratch.inspect(tape, self.work, info)
                if restoration_journal(tape).is_file() and "denoise" in info["cold"]:
                    info["cold"].remove("denoise")
                if info["cold"] and not getattr(self.args, "batch", None):
                    raise ValueError("Resume with --batch to restore intermediate audio from D")
            done = info["channel_done"] = channel_receipts(
                tape, self.work, info["channels"], originals, flutter, cold=info.get("cold", ())
            )
            finished.extend(name for name, items in done.items() if items == info["channels"])
            if (tape.path / "channel-map.json").is_file():
                from final_channel_key import load_tape_map

                load_tape_map(k, tape.base / "tapes")
                finished.append("mapping")
        if flutter:
            if (flutter["inventory"]["tape"] != k or not flutter["qualified"]
                    or not flutter["complete"] or not flutter["tape_level"]
                    or flutter["cleanup_version"] != "v2" or not flutter["full_tape"]):
                raise ValueError(f"Invalid shared selection {plan_file}")
            info["flutter_coverage"] = flutter["map"].get("coverage", flutter["map"].get("high_confidence_fraction"))
        if "deliver" in finished:
            if info["channels"] and all((tape.path / f"correction/CH{ch:02}.json").is_file()
                                        for ch in info["channels"]):
                finished.append("correct")
            else:
                info["bypass"].append("correct")
        elif "correct" not in finished and any(
                (tape.path / f"channels/CH{ch:02}/retime.json").is_file()
                and ch not in info["channel_done"].get("correct", ()) for ch in info["channels"]):
            # Never change the inputs of a partially published legacy 07b.
            info["bypass"].append("correct")
        if summary["survey"] in NATIVE:
            info["bypass"].append("genus-census")
        elif flutter or (summary["survey"] in ("mixed", "missing") and "align" in finished and census_ready(tape, self.work)):
            finished.append("genus-census")
        if flutter and flutter.get("qualification_method") == "irig-tone-v1":
            import interval_timing

            summary["survey"] = "mixed"
            if "transcribe" in finished and "deliver" not in finished:
                clock = interval_timing.reference(tape)
                if clock:
                    info["interval_clock"] = clock
                    finished.append("irig-rows")
                    # Use the measured 05b extent, not the original tape duration.
                    # The timing worker verifies all receipts again before selection.
                    if clock["authority"] == "native":
                        import reviewed_intervals

                        heads = read(interval_timing.folder(tape) / "head_rows.json")
                        duration = max(c["knots"][-1][0] for c in heads["channels"].values())
                        info["native_span_ready"] = interval_timing.short_edges(clock, duration) or (
                            not getattr(self.args, "sg_reference", None) and reviewed_intervals.record(tape).is_file())
                    if clock["intervals"]:
                        summary.update(verification="verified intervals", authority="intervals",
                                       verified_span_s=sum(b-a for a, b, _ in clock["intervals"]))
        self._timing(tape, state, info, flutter)

    def _timing(self, tape, state, info, flutter):
        import mission_queue

        if not (tape.path / "timing/plan.json").is_file():
            return
        plan, _ = tape.timing()
        clock = companions.native(tape)
        summary = state["summary"]
        if clock:
            info["native"] = True
            self.clocks[tape.name] = state["clock"] = clock
            summary.update(
                verification="verified", authority="native",
                verified_span_s=clock["stop"] - clock["start"], placement_p99_ms=clock.get("p99_ms"),
                **mission_queue.bounds(tape.base, clock["start"], clock["stop"]),
            )
        elif flutter.get("qualification_method") == "irig-b-waveform-v3":
            # Reenter the native timing verifier after an interrupted publication.
            if "deliver" in info["done"]:
                raise ValueError("Selected waveform timing lacks independent corrected IRIG verification")
            return
        elif plan["method"] == "sg_text_audio_pspline" and info["delivered"]:
            from interval_timing import reviewed_sg

            sg = reviewed_sg(tape)
            if sg:
                info["interval_clock"] = sg
                summary.update(authority="independent-sg", verification="verified intervals",
                               verified_span_s=sum(b-a for a, b, _ in sg["intervals"]))
            else:
                summary["authority"] = plan["method"]
        elif plan["method"] == "companion_speech_v1":
            evidence = plan["evidence"]
            references = [r["clock"]["tape"] for r in [evidence, *evidence.get("additional", [])]]
            solution = read(tape.path / "timing/curve.json")["validation"]
            if not solution["validated"]:
                raise ValueError("Unverified selected companion solution")
            summary.update(
                reference=", ".join(references), confirmed=", ".join(references),
                authority="companion", confidence="validated", anchors=solution["anchors"],
                measured=solution["coverage_s"], residual=str(solution["residual_ms"]),
                **mission_queue.bounds(tape.base, solution["groups"][0][0][1], solution["groups"][-1][-1][1]),
            )
            info["done"].append("companion")
        else:
            summary["authority"] = plan["method"]
        if not clock and "head_rows.json" not in plan["artifacts"]:
            # The fallback timing command also publishes measured rows. A
            # partially selected solution has not completed that command yet.
            info["needs_rows"] = True
            return
        if "timing" not in info["done"]:
            info["done"].append("timing")
        if "head_rows.json" in plan["artifacts"] and "irig-rows" not in info["done"]:
            info["done"].append("irig-rows")

    def status(self, key):
        if key in self.clocks:
            return "verified"
        return self.states[key]["summary"]["survey"]

    def _reference(self, key):
        info = self.info[key]
        if info.get("interval_clock"):
            return bool(info["interval_clock"]["intervals"]) and not info["hold"]
        return key in self.clocks and not info["hold"] and (
            info["delivered"] or {"flutter", "transcribe", "irig-rows"} <= set(info["done"])
        )

    def new_reference(self, key):
        """A completed search need not wait for a restart when another clock becomes usable."""
        attempted = self.states[key].get("companion_attempted", ())
        return any(p not in attempted and self._reference(p) for p in self.graph[key])

    def _describe(self, key, blocked):
        """Rebuild portable companion facts from this generation, never the previous latest stage."""
        state = self.states[key]
        summary = state["summary"]
        edges = self.graph[key]
        state["routes"] = {p: companions.route(self.status(key), self.status(p)) for p in edges}
        summary.update(
            candidates=", ".join(edges),
            estimated=", ".join(f"{p} {e['seconds']}" for p, e in edges.items() if e["seconds"] is not None),
            dependencies=", ".join(p for p in edges if not self._reference(p) and self.status(p) != "missing"),
        )
        state["unavailable"] = {p: blocked[p] for p in edges if p in blocked and not self._reference(p)}
        if self.info[key].get("native_span_ready"):
            summary["dependencies"] = ""
        summary.pop("review", None)
        if key in blocked:
            summary["review"] = blocked[key]
        elif state.get("holds"):
            summary["review"] = str(state["holds"])
        elif state["unavailable"] and self.status(key) == "missing" and "timing" not in self.info[key]["done"]:
            summary["review"] = " / ".join(f"{p} {reason}" for p, reason in state["unavailable"].items())
        if key not in self.clocks:
            return
        summary["dependencies"] = ""
        summary["authority"] = "native"
        for field in ("anchors", "residual", "confidence", "reference"):
            summary.pop(field, None)
        clock = self.clocks[key]
        overlaps = {
            p: min(clock["stop"], self.clocks[p]["stop"]) - max(clock["start"], self.clocks[p]["start"])
            for p in edges if p in self.clocks
        }
        measured = {p: v for p, v in overlaps.items() if v > 0}
        for p in edges:
            peer = self.states[p]["summary"]
            if p not in self.clocks and key in peer.get("confirmed", "").split(", "):
                measured[p] = peer.get("measured", "")
        summary.update(confirmed=", ".join(measured), measured=", ".join(f"{p} {v}" for p, v in measured.items()))
        if any(v <= 0 for v in overlaps.values()):
            summary["review"] = "Native clocks do not overlap"
        for p, check in state.get("checks", {}).items():
            if not self._current_check(key, p):
                continue
            info = check["agreement"]
            summary.update(anchors=info["anchors"], residual=str(info["residual"]),
                           confidence="verified" if info["verified"] else "review")
            if info["companion_intervals"]:
                summary.update(reference=p, authority="native + companion on checked edges")
            if not info["verified"]:
                summary["review"] = f"Insufficient clock agreement with {p}"

    def _current_check(self, key, peer):
        check = self.states[key].get("checks", {}).get(peer, {})
        evidence = check.get("evidence", {})
        clocks = (evidence.get("left"), evidence.get("right"))
        return bool(key in self.clocks and peer in self.clocks
                    and self.clocks[key] in clocks and self.clocks[peer] in clocks
                    and check.get("agreement") and evidence.get("solver") == self.solver)

    def _new_overlaps(self):
        # A newly calibrated pair can expose an overlap missed by provisional
        # workbook labels. Preserve all original edges, including disagreements.
        for left, right in combinations(self.clocks, 2):
            if right in self.graph[left]:
                continue
            heads = {self.info[k]["recorder"][:3].upper() for k in (left, right)}
            a, b = self.clocks[left], self.clocks[right]
            overlap = min(a["stop"], b["stop"]) - max(a["start"], b["start"])
            if heads == {"HR1", "HR2"} and overlap > 0:
                self.graph[left][right] = self.graph[right][left] = dict(assigned=False, seconds=None)

    def decisions(self, failures):
        """Return eligible work and exact scientific waits. No I/O or resource policy here."""
        self._new_overlaps()
        blocked = {k: v["hold"] for k, v in self.info.items() if v["hold"]}
        blocked.update(failures)
        requested, pending, native, references = (defaultdict(list) for _ in range(4))
        for k, edges in self.graph.items():
            self._describe(k, blocked)
            if self.info[k].get("native_span_ready"):
                continue
            if (k in blocked or self.status(k) not in ("missing", "mixed") or "timing" in self.info[k]["done"]):
                continue
            for rank, p in enumerate(edges):
                if self._reference(p):
                    references[k].append(p)
                elif p not in blocked and "timing" not in self.info[p]["done"]:
                    if self.status(p) == "unknown":
                        pending[k].append(p)
                        requested[p].append((2, rank, k))
                    elif self.status(p) in NATIVE or (self.status(p) == "mixed" and "irig-rows" not in self.info[p]["done"]):
                        native[k].append(p)
                        requested[p].append((3, rank, k))
                elif p not in blocked and p in self.clocks:
                    native[k].append(p)
                    requested[p].append((3, rank, k))

        decisions = []
        for k, info in self.info.items():
            done = set(info["done"])
            priority, rank = (4 if info["started"] else 5), 0
            reason = "Resume existing work" if info["started"] else "Catalog order"
            if requested[k]:
                priority, rank, _ = min(requested[k])
                by = ", ".join(consumer for _, _, consumer in sorted(requested[k]))
                reason = ("IRIG discovery requested by " if priority == 2 else "Native reference for ") + by

            def offer(stage, state="ready", why=None, **details):
                decisions.append(dict(tape=k, stage=stage, state=state, reason=why or reason,
                                      priority=priority, rank=rank, **details))

            if k in failures:
                continue
            if k in blocked:
                offer(next((s for s in FINISHED if s not in done), "archive"), "held", blocked[k])
                continue
            if self.number == 15:
                continue
            if "deliver" in done:
                if "archive" not in done:
                    if not info.get("archive_online", True):
                        offer("archive", "waiting", f"Archive unavailable {self.archive}")
                    elif not info["source"]:
                        offer("archive", "held", "Need the original source ZIP to verify archive provenance")
                    else:
                        offer("archive", why="Verify and publish delivery")
                elif "finalize" not in done:
                    offer("finalize", why="Reverify archive and reclaim working files")
                if info["delivered"] and k in self.clocks:
                    for p in self.graph[k]:
                        if (k < p and p in self.clocks and self.info[p]["delivered"] and p not in blocked
                                and not (self._current_check(k, p) and self._current_check(p, k))):
                            offer("cross-check", why=f"Check independent native clocks with {p}", peer=p)
                continue

            primary = self.status(k) in NATIVE
            if "ingest" not in done:
                offer("ingest")
            elif "irig-scan" not in done:
                offer("irig-scan")
            elif self.status(k) != "mixed" and pending[k] and not (native[k] or references[k]):
                stage = next((s for s in RESTORED if s not in done), "timing")
                offer(stage, "waiting", f"Waiting for {', '.join(pending[k])} original IRIG survey")
            elif "align" not in done:
                offer("align")
            elif "flutter" not in done:
                # The census reads originals using its own lock. It must finish
                # before the local map assessment can inspect published blocks.
                survey_due = (not primary and getattr(self.args, "genus_workers", None)
                              and (not getattr(self.args, "batch", None) or "crosstalk" in done)
                              and "genus-census" not in done)
                if survey_due:
                    offer("genus-census", why="Tone survey alongside restoration")
                if "denoise" not in done:
                    offer("denoise")
                elif "crosstalk" not in done:
                    offer("crosstalk")
                elif not survey_due:
                    offer("flutter")
            elif primary and "timing" not in done:
                offer("timing", why=reason if requested[k] else "Verify corrected native clock and GET")
            elif "transcribe" not in done:
                offer("transcribe")
            elif "correct" not in done and "correct" not in info["bypass"]:
                offer("correct", why="Check ASR terminology with Hansen and HGX")
            elif self.status(k) == "mixed" and "irig-rows" not in done:
                offer("irig-rows", why="Verify independent IRIG intervals and measure head rows")
            elif info.get("needs_rows"):
                offer("timing", why="Finish selected timing with measured head rows")
            elif "timing" not in done and info.get("native_span_ready"):
                offer("timing", why="Verify and select the independent native interval")
            elif "timing" not in done:
                peers = references[k]
                if pending[k]:
                    offer("timing", "waiting", f"Waiting for {', '.join(pending[k])} original IRIG survey")
                elif native[k]:
                    offer("timing", "waiting", f"Waiting for {', '.join(native[k])} verified clock, ASR and rows")
                elif k in self.reviews and self.reviews[k][0] == peers:
                    self.states[k]["summary"]["review"] = self.reviews[k][1]
                    offer("timing", "held", self.reviews[k][1])
                elif peers and self.states[k].get("companion_attempted") != peers:
                    offer("companion", why=f"Fit shared speech against {', '.join(peers)}", references=peers)
                elif (getattr(self.args, "batch", None) and self.status(k) == "missing"
                      and not getattr(self.args, "sg_reference", None)
                      and not getattr(self.args, "retry_reviews", False)):
                    # The batch timing worker has no calibration or external solution.
                    # Without an SG reference it can only rehash audio and return this hold.
                    why = "Tape-relative processing retained. Need qualified IRIG or SG evidence for GET."
                    offer("timing", "held", why)
                    self.states[k]["summary"].setdefault("review", why)
                else:
                    offer("timing", why="Attempt configured timing fallback or retain tape-relative work")
            elif "irig-rows" not in done:
                if primary:
                    offer("irig-rows", why="Measure head rows")
                else:
                    offer("timing", "held", "Missing measured head rows for selected timing")
            elif "retime" not in done:
                offer("retime")
            elif "mapping" not in done:
                offer("mapping")
            else:
                offer("deliver")
        return decisions
