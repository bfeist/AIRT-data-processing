"""Recognize pending interval reviews. Never authorize timing or delivery."""

from pathlib import Path

from tape_metadata import digest, read


def current_inputs(tape, work, channels, expected, reviewed):
    """Check the inventory against receipts. Any change goes back to the full worker."""
    import irig_rows

    saved = tape.receipts("defluttered_shared")
    audio = tape.audio(work, "defluttered_shared")
    entries = []
    for ch in channels:
        folder = f"CH{ch:02}"
        wav = audio / folder / "deflutter.wav"
        receipt = saved / folder / "review.json"
        local = wav.with_name("review.json")
        if not receipt.is_file():
            receipt = local
        sha = digest(receipt)
        if local.is_file() and digest(local) != sha:
            return False
        row = read(receipt)
        if (row["tape"] != tape.name or row["channel"] != ch or row["status"] != "complete"
                or wav.stat().st_mtime_ns > reviewed):
            return False
        entries.append(dict(channel=ch, origin_s=row["start_seconds"], duration_s=row["duration_seconds"],
                            review_path=str(receipt), review_sha256=sha))
    return irig_rows.key(irig_rows.inventory(tape, entries, relative=True)) == expected


def unresolved_rows(tape, work, channels):
    """Recognize the recipient row gate before launching another identical speech search."""
    import irig_dominance
    import irig_rows

    root = tape.processing / "irig_rows" / tape.name
    for path in root.glob("*/*/decisions.json"):
        try:
            data = read(path)
            source = path.parent.parent
            identity = read(source / "identity.json")
            if (identity["clock"] is not None or data["holds"]
                    or data["algorithm"] != digest(Path(irig_rows.__file__))
                    or data["dominance"] != digest(Path(irig_dominance.__file__))
                    or data["inputs"] != irig_rows.key(identity) or source.name != data["inputs"][:20]
                    or path.parent.name != irig_rows.key(data)[:20]
                    or path.with_name("head_rows.json").exists()):
                continue
            missing = [f"CH{ch:02}" for ch in channels if "?" in data["channels"][str(ch)]["rows"]]
            if (missing and current_inputs(tape, work, channels, data["inputs"], path.stat().st_mtime_ns)
                    and data["checkpoints"] == {p.name: digest(p) for p in source.glob("*.json")}):
                return f"Recipient head rows unresolved on {', '.join(missing)}. See {path}"
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            continue


def pending(tapes, info, work, key, peers, solver):
    """Only reuse a finished *negative* search with unchanged inputs and no new peers."""
    import interval_timing
    import irig_rows

    tape = tapes[key]
    clock = info[key]["interval_clock"]
    root = tape.processing / "interval_candidates" / key
    algorithm = digest(Path(interval_timing.__file__))
    for path in sorted(root.glob("*/review.json")):
        try:
            review = read(path)
            data = review["binding"]
            if (data["solver"] != algorithm or data["sg"] or data["native"] != clock
                    or irig_rows.key(data)[:20] != path.parent.name
                    or irig_rows.key(data["inputs"]) != clock["inputs"]
                    or interval_timing.short_edges(clock, data["inputs"]["duration"])):
                continue
            matches = data["companions"]
            if not matches and not peers and tape.base.name == "Apollo_08":
                import journal_edges

                if journal_edges.eligible(tape, clock, data["inputs"]["duration"]):
                    # A negative native search predating journal checks is stale.
                    report, _ = journal_edges.report_path(tape, path.parent)
                    if not report.is_file() or read(report)["result"]["passed"]:
                        continue
            previous = [m["binding"]["clock"]["tape"] for m in matches]
            if [p for p in previous if p in peers] != peers:
                continue
            for peer, match in zip(previous, matches):
                bound = match["binding"]
                reference = info[peer].get("interval_clock")
                if peer not in peers:
                    # Delivery retires the working WAVs. Its unchanged native clock
                    # still identifies a failed search but cannot supply new audio.
                    if "deliver" not in info[peer]["done"] or info[peer]["hold"]:
                        break
                    reference = interval_timing.reference(tapes[peer])
                if (match["validation"]["validated"] or bound["solver"] != solver
                        or bound["interval_solver"] != algorithm or bound["inputs"] != data["inputs"]
                        or bound["rows"] != clock["rows"]
                        or bound["clock"] != reference
                        or bound["reference_files"]["inventory"] != bound["clock"]["inputs"]):
                    break
            else:
                plan = read(path.with_name("plan.json"))
                if (plan["status"] != "complete" or plan["tape"] != key
                        or plan["review_flags"]["unsupported"] != review["unsupported"]
                        or not review["unsupported"]
                        or any(digest(path.with_name(f)) != plan["artifacts"][f]
                               for f in ("curve.json", "timing_map.npz"))):
                    continue
                if all(current_inputs(tapes[k], work, info[k]["channels"], info[k]["interval_clock"]["inputs"],
                                      path.stat().st_mtime_ns) for k in (key, *peers)):
                    seconds = sum(b - a for a, b in review["unsupported"])
                    return f"Timing review unchanged · {seconds:.1f}s unsupported. See {path}"
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            continue  # Incomplete or stale candidate. Run normal verification.
