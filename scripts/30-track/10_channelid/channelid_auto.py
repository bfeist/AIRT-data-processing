"""Automatic identification for verified, photographed reverse Hansen layouts."""
import hashlib
import json
import math
import re
import time
from collections import Counter
from contextlib import nullcontext
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

import channelid_evidence as ce
import channelid_llm as llm
import channelid_report as report
import channelid_shared as shared
import channelid_solve as cv
from mission_process import Drained, draining
from strata_gpu import gpu
from tape_metadata import digest, encoded, portable, put, read, rows

LAYOUT = "reverse-30-irig01-annotation30-odd-early"
VERSION = "timed-speech-v1"


def inputs(tape, sheet):
    if (sheet.get("layout") != LAYOUT or sheet["tape"] != tape.name
            or set(map(int, sheet["tracks"])) != set(range(1, 31))):
        raise ValueError("Need a qualified reverse recorder sheet for this tape")
    heads = read(tape.path / "timing/head_rows.json")
    sources = {}
    for item in rows(tape.path / "originals.tsv"):
        name = item["archived_wav"]
        identity = report.parse_filename(name)
        if not identity or identity["head"] != sheet["head"] or not name.startswith(tape.name + "_"):
            raise ValueError("Recorder sheet and originals disagree")
        d = identity["channel"]
        folder = f"CH{d:02}"
        selected = tape.path / "channels" / folder
        timed = tape.receipts("retimed") / folder / "timed_transcript.json"
        receipt = read(timed)
        transcript = selected / "transcript.json"
        binding = receipt["inputs"]
        state = binding["transcript_state"]
        selected_hash = digest(transcript)
        if (str(d) in sources or receipt["status"] != "complete" or not state["chunks"]
                or state["aligned_chunks"] != state["chunks"]
                or binding["shared_plan"]["channel"] != d
                or binding["transcript_settings"] != selected_hash
                or binding["timing_map_sha256"] != digest(timed.parent / "timing_map.npz")
                or binding["retime_record_sha256"] != digest(timed.parent / "retime.json")
                or binding["shared_plan"]["head_row_shift"]["knots"] != heads["channels"][str(d)]["knots"]
                or digest(timed.with_suffix(".tsv")) != receipt["tsv_sha256"]
                or read(selected / "flutter.json")["source"]["path"] != name):
            raise ValueError(f"Invalid timed transcript or source for {folder}")
        sources[str(d)] = dict(source_filename=name, original_sha256=item["sha256"],
                               selected_sha256=selected_hash, transcript_sha256=state["sha256"],
                               timed_sha256=receipt["tsv_sha256"], receipt_sha256=digest(timed))
    if not sources:
        raise ValueError("Missing registered originals")
    return dict(version=VERSION, sources=sources, sheet=sheet,
                timing=digest(tape.path / "timing/plan.json"),
                rows=digest(tape.path / "timing/head_rows.json"))


def segments(path, original):
    out = []
    current = None
    for row in rows(path):
        if row["kind"] == "segment":
            current = None
            if ce.is_noise(original[int(row["segment"])]):
                continue
            current = dict(t=float(row["tape_start_s"]), text=row["text"].strip(), words=[])
            out.append(current)
        elif current is not None and row["tape_start_s"]:
            current["words"].append((float(row["tape_start_s"]), row["text"]))
    freq = Counter(s["text"].lower() for s in out)
    return [s for s in out if freq[s["text"].lower()] <= 25 or len(s["text"]) > 40]


def evidence(tape, manifest, status):
    segs, provenance = {}, {}
    for key in status.track(sorted(manifest["sources"], key=int), lambda k: f"CH{int(k):02}"):
        d = int(key)
        folder = f"CH{d:02}"
        source = manifest["sources"][key]
        transcript = read(tape.path / "channels" / folder / "transcript.json")
        if transcript["state"]["sha256"] != source["transcript_sha256"]:
            raise ValueError(f"Changed transcript {folder}")
        provenance[key] = dict(source, content_sha256=transcript["identity"]["content_sha256"])
        path = tape.receipts("retimed") / folder / "timed_transcript.tsv"
        segs[d] = segments(path, transcript["segments"])
    ev = ce.from_segments(tape.name, manifest["sheet"]["head"], provenance, segs)
    ev["version"] = VERSION
    return ev


def assess(prompt, path, model):
    if path.exists():
        record = read(path)
    else:
        record, _ = llm.assess(prompt, path, model=model)
    if (record["key"] != llm.prompt_key(prompt, model) or record["prompt"] != prompt
            or record["model"] != model or record["meta"]["finish_reason"] != "stop"
            or record["meta"]["model"] != model or record["parsed"] != llm.parse(record["content"])):
        raise ValueError(f"Changed assessment {path}")
    return record["parsed"]


def prepare(tape, sheet, workers, status):
    status.stage("10 distinctive speech")
    manifest = inputs(tape, sheet)
    base = tape.processing / "channel_id" / tape.name
    root = base / hashlib.sha256(encoded(manifest)).hexdigest()[:20]
    put(root / "inputs.json", encoded(manifest))
    path = root / "evidence.json"
    if not path.exists():
        ev = evidence(tape, manifest, status)
        put(path, json.dumps(ev, ensure_ascii=False, indent=1).encode() + b"\n")
    put(root / "evidence.sha256", (digest(path) + "\n").encode())
    ev = read(path)
    if set(ev["channels"]) != set(manifest["sources"]) or ev["tape"] != tape.name:
        raise ValueError("Wrong evidence inventory")
    tracks = {int(k): dict(sheet=x["label"], position=x["position"], role=x.get("role", ""))
              for k, x in sheet["tracks"].items()}
    status.stage("10 checking HGX")
    model = llm.preferred_model()
    try:
        answers, files = assess_channels(tape, sheet, tracks, base, ev, workers, status, model)
    except llm.HGXUnavailable:
        if draining():
            raise Drained()
        # Restart from this backend's own keys. Never mix model votes in a map.
        status.stage("10 HGX unavailable, switching to Strata")
        answers, files = assess_channels(tape, sheet, tracks, base, ev, workers, status, llm.model_id())
    return root, manifest, ev, answers, files


def assess_channels(tape, sheet, tracks, base, ev, workers, status, model):
    host = "HGX" if model == llm.HGX_MODEL else "Strata"
    answers, files, requests = {}, {}, {}
    for k, stats in ev["channels"].items():
        prompt = llm.build_prompt(sheet["sheet"], tracks, stats, stats["excerpt"])
        path = base / "glm" / (llm.prompt_key(prompt, model) + ".json")
        files[k] = path
        # Multiple quiet channels can produce byte-identical prompts. Submit once.
        requests.setdefault((prompt, path), []).append(k)
    todo = []
    for (prompt, path), keys in requests.items():
        if path.exists():
            answers.update(dict.fromkeys(keys, assess(prompt, path, model)))
        else:
            todo.append((keys, prompt, path))
    reused = len(answers)
    limit = min(2, workers)
    pending = {}
    starts = {}
    latency = []

    def live_metrics():
        return dict(request_count=len(latency),
                    latency_seconds=sum(latency) / len(latency) if latency else None)

    access = gpu(tape, status, load=True) if todo and host == "Strata" else nullcontext()
    with access, ThreadPoolExecutor(limit) as pool:
        status.stage("10 assess " + model)
        while todo or pending:
            while todo and len(pending) < limit and not draining():
                keys, prompt, path = todo.pop(0)
                started = time.monotonic()
                job = pool.submit(assess, prompt, path, model)
                starts[job] = started
                pending[job] = keys
            status.publish(done=len(answers), total=len(files), baseline=reused,
                           hosts={host: dict(active=len(pending), limit=limit)},
                           channel_hosts={f"CH{int(k):02}": host for keys in pending.values() for k in keys},
                           completed_channels=[f"CH{int(k):02}" for k in answers],
                           detail=" ".join(f"CH{int(keys[0]):02}" for keys in pending.values()), **live_metrics())
            if not pending:
                raise Drained()
            ready, _ = wait(pending, return_when=FIRST_COMPLETED)
            for job in ready:
                latency.append(time.monotonic() - starts.pop(job))
                answers.update(dict.fromkeys(pending.pop(job), job.result()))
    status.publish(done=len(files), total=len(files), hosts={}, detail="verified", channel_hosts={},
                   completed_channels=[f"CH{int(k):02}" for k in answers], **live_metrics())
    return {int(k): answers[k] for k in files}, files


def sheet_run(examples, tracks):
    """Longest ordered sequence of spoken channel numbers and exact sheet positions."""
    best, run = [], []
    for seconds, text in examples:
        # Never pair a channel number with the position of the next readout.
        for clause in re.split(r"\bchannel\s+", text, flags=re.I)[1:]:
            pair = re.match(r"(\d{1,2})\b.*?\bposition\s+(\d+)\b(?![.,]\d)", clause, re.I)
            if not pair:
                continue
            track, position = map(int, pair.groups())
            expected = re.fullmatch(r"POS\s+(\d+)", tracks.get(track, {}).get("position") or "", re.I)
            if not expected or int(expected[1]) != position:
                run = []
                continue
            if run and (track != run[-1]["track"] + 1 or not 0 <= seconds - run[-1]["seconds"] <= 15):
                run = []
            run.append(dict(seconds=seconds, track=track, position=position))
            if len(run) > len(best):
                best = run.copy()
    return best


def readout_tiebreak(item, sets, group, tracks):
    """Recheck a clock-anchored near tie where the winner discards the readout."""
    anchors = item["ev"]["anchors"]
    d, _ = cv.anchor_of(anchors)
    # The readout and model already contribute to the fit. Cap the extra
    # evidence from exact sheet matches at 2:1, however long the sequence.
    bonus = math.log(2)
    if d is None or anchors["share"] < 2 / 3 or group["margin"] >= bonus:
        return None
    scores = item["S"]
    first, second = group["best"], group["runner"]
    start = shared.D0_RANGE[scores[first].argmax()]
    if start != d + 1 or shared.D0_RANGE[scores[second].argmax()] != d:
        return None
    row = item["rows"].get(d)
    if not row or row["intervals"] < shared.crow.MIN_INTERVALS or set(row["sequence"]) != {"L"}:
        return None
    top = item["answers"][d]["candidates"][0]
    if top["channel"] != 30 or top["p"] < .5:
        return None
    examples = anchors.get("examples", {})
    matches = sheet_run(examples.get(str(d), []), tracks)
    if len(matches) < 4 or any(len(sheet_run(lines, tracks)) >= 4
                               for key, lines in examples.items() if int(key) != d):
        return None
    # With CH01 fixed to the verified clock, each gap set has exactly one
    # permitted start. Only layouts putting recorded CH30 on d get a vote.
    scores[:, shared.D0_RANGE.index(d)] += bonus
    return dict(previous_d0=start, previous_missing=list(sets[first]),
                previous_margin_nats=round(group["margin"], 4), bonus_nats=round(bonus, 4),
                matches=matches)


def solve(ev, answers, tracks, heads, clock, model, carriers=None):
    """Reuse the v2 per-reel likelihood, conditioning on the verified clock."""
    measured = {}
    for d in answers:
        entry = heads["channels"][str(d)]
        seq = entry["rows"]
        basis = entry.get("basis", ["unknown"] * len(seq))
        direct = Counter(r for r, b in zip(seq, basis, strict=True) if b == "measured" and r in "EL")
        if direct:
            row, n = direct.most_common(1)[0]
            measured[d] = dict(row=row, intervals=direct.total(), sequence=seq,
                               share=n / direct.total(), changes=len(set(seq) & set("EL")) > 1)
    if clock is not None and (clock not in answers or heads["timecode_channel"] != clock):
        raise ValueError("Clock and head rows disagree")
    item = shared.combine(ev["tape"], ev, answers, model, None, measured, heads["anchors"], carriers or {})
    # Sustained dominant-copy evidence gets at most one direct bin's weight.
    # Sparse holds and neighbour or map inferences carry no independent vote.
    for d in answers:
        entry = heads["channels"][str(d)]
        if (d not in measured and entry["basis"].count("mixed-dominant") >= 2
                and len(set(entry["rows"])) == 1 and entry["rows"][0] in "EL"):
            info = dict(row=entry["rows"][0], intervals=4, share=1, changes=False)
            item["lp"][d] += shared.crow.row_logp(info) / 4
            item["notes"][d] = "weak dominant-copy row constraint"
    sets = shared.missing_sets()
    if clock is not None:
        item["lp"][clock][1] = 0
        item["notes"][clock] = "verified time code"
        sets = [m for m in sets if 1 not in m]
    scores = shared.tape_table(item, sets)
    if clock is not None:
        # A finite floor keeps diagnostics and marginalization finite.
        for i, gaps in enumerate(sets):
            for j, start in enumerate(shared.D0_RANGE):
                if shared.mapping(start, gaps, [clock])[clock] != 1:
                    scores[i, j] = -1e6
        if scores.max() <= -1e6:
            raise ValueError("No anchored reverse mapping")
    item["S"] = scores
    group = shared.group_fit([item], sets)
    recovery = readout_tiebreak(item, sets, group, tracks) if clock is not None else None
    if recovery:
        group = shared.group_fit([item], sets)
    fit = shared.solve_tape(item, sets, group, tracks, conditional=True)
    solution = shared.as_solution(item, fit, "tape", ev["tape"], group, sets)
    safe = {d: dict(x, sheet=x["label"], label=re.sub("[^A-Za-z0-9]+", "_", x["label"]).strip("_"))
            for d, x in tracks.items()}
    result = report.tape_map(ev["tape"], ev, answers, solution, model, tracks=safe)
    if recovery:
        result["anchor"]["sheet_tiebreak"] = recovery
    result.update(version=shared.SHARED_VERSION, shared=solution["shared"],
                  row_measurements=measured, interval_s=heads["interval_s"])
    for k, channel in result["channels"].items():
        d = int(k)
        entry = heads["channels"][k]
        basis = entry["basis"]
        seq = entry["rows"]
        direct = basis.count("measured")
        track = channel["true_channel"]
        warnings = []
        if d != clock:
            if direct < len(seq):
                warnings.append(f"{direct}/{len(seq)} directly measured intervals")
            if any("mixed" in b for b in basis):
                warnings.append("mixed signals")
            if len(set(seq) & set("EL")) > 1:
                warnings.append("row changes, possible track switch")
            if track and ("E" if track % 2 == 0 else "L") in seq:
                warnings.append("row conflict")
            if channel["agreement"] not in ("confirmed", "supported"):
                warnings.append("speech does not identify fitted track")
            if not track:
                warnings.append("outside recorded span, speech may be bleed")
            if (direct < 2 or "row conflict" in warnings or not track
                    or (direct < len(seq) / 2 and "mixed signals" in warnings)):
                channel["confidence"] = "low"
            elif warnings and channel["confidence"] == "high":
                channel["confidence"] = "medium"
        channel.update(rows=seq, basis=basis, warnings=warnings, row_flags=entry.get("flags", []))
    result["true_channels"] = report.true_view(safe, result["channels"], fit["missing"])
    return result


def measured_conflict(channel):
    """Count a channel against the layout only on a direct majority.

    An inferred row is not an independent observation. Keep any disagreement
    visible on the channel even if only a minority of windows disagree.
    """
    if "row conflict" not in channel["warnings"]:
        return False
    opposite = "E" if channel["true_channel"] % 2 == 0 else "L"
    votes = Counter(row for row, basis in zip(channel["rows"], channel["basis"], strict=True)
                    if basis == "measured" and row in ("E", "L"))
    return votes[opposite] > votes.total() / 2


def validate(result, clock):
    channels = result["channels"]
    # A recovered readout cannot itself supply the third independent confirmation.
    required = 4 if "sheet_tiebreak" in result["anchor"] else 3
    if ((clock is not None and channels[str(clock)]["true_channel"] != 1)
            or (clock is None and result["anchor"]["consistent"] is not True)
            or result["confidence"] == "low"
            or result["anchor"]["consistent"] is False or result["confirmed"] < required
            or sum(measured_conflict(c) for c in channels.values()) > len(channels) / 5):
        raise ValueError("Insufficient independent support for automatic mapping. Review stage 10 evidence")


def markdown(result):
    fit = result["shared"]
    lines = [f"# {result['tape']} {result['head']} channel identification", "", result["rule"], ""]
    recovery = result["anchor"].get("sheet_tiebreak")
    if recovery:
        pairs = ", ".join(f"{m['track']}/{m['position']} at {m['seconds']} s" for m in recovery["matches"])
        lines.extend([
            f"Before checking the sheet, CH{recovery['previous_d0']:02} as annotation with gaps "
            f"{recovery['previous_missing']} led by {recovery['previous_margin_nats']} nats. "
            f"CH{fit['d0']:02} gained {recovery['bonus_nats']} nats for consecutive track/position matches "
            f"({pairs}).", ""])
    lines.extend([
             f"Model {result['model']}. Probabilities condition on reverse geometry and available anchors.",
             f"The selected gap pattern has probability {fit['group_missing_posterior']:.3f}. "
             f"The next pattern skips {fit['group_runner_up']} and trails by {fit['group_margin_nats']} nats.",
             "Confidence also considers mixed signals, sparse measurements and disagreement.",
             f"Each row letter covers {result['interval_s']:.3f} seconds. E is early and L is late.",
             "Model summaries are hypotheses. See channel-map.json for candidates and interval evidence.", "",
             "| Delivered | Recorded | Position | Confidence | p | Rows | Warnings | Model summary |",
             "|---|---|---|---|---:|---|---|---|"])
    for k, c in result["channels"].items():
        name = f"{c['true_channel']} {c['true_sheet']}" if c["true_channel"] else "Unmapped"
        summary = c["glm_summary"].replace("|", "/").replace("\n", " ")
        lines.append(f"| CH{int(k):02} | {name} | {c['true_position'] or ''} | {c['confidence']} | "
                     f"{c['posterior']} | {c['rows']} | {', '.join(c['warnings'])} | {summary} |")
    lines.extend(["", "## Other physical assignments above the reporting threshold", ""])
    for k, c in result["channels"].items():
        for track, probability in c["alternatives"]:
            lines.append(f"- CH{int(k):02} could read track {track} (p = {probability}).")
    return "\n".join(lines) + "\n"


def clock_anchor(tape, plan, heads):
    """Use a verified physical timecode track even when only part of it decodes."""
    evidence = plan.get("evidence", {})
    if plan["method"] == "irig_timecode_frame_anchored":
        return evidence["timecode_channel"], evidence.get("strict_frames")
    native = evidence.get("native")
    if (plan["method"] != "interval_timing_v1" or not native
            or native.get("authority") != "native" or not native.get("intervals")):
        return None, None
    import interval_timing

    if (interval_timing.reference(tape) != native
            or digest(tape.path / "timing/head_rows.json") != native["rows"]):
        raise ValueError("Changed interval clock or measured rows")
    path = interval_timing.folder(tape) / "decode.json"
    if digest(path) != native["decode"]:
        raise ValueError("Changed interval decode")
    decode = read(path)
    if decode["channel"] != heads["timecode_channel"]:
        raise ValueError("Interval clock and head rows disagree")
    return decode["channel"], decode["strict"]


def identify(tape, sheet_path, workers, status, work=None):
    selected = tape.path / "channel-map.json"
    directory = tape.path / "identification"
    if selected.exists():
        existing = read(selected)
        if "automatic" not in existing:
            return
        status.stage("10 verify selection")
        manifest = read(directory / "inputs.json")
        sheet = read(sheet_path) if sheet_path.is_file() else manifest["sheet"]
        # encoded() made absolute paths portable when saving inputs.json.
        if (portable(inputs(tape, sheet)) != manifest
                or digest(directory / "inputs.json") != existing["automatic"]["inputs"]
                or digest(directory / "assessments.json") != existing["automatic"]["assessments"]
                or digest(directory / "evidence.json") != existing["automatic"]["evidence"]
                or encoded(existing) != encoded(read(directory / (tape.name + ".json")))):
            raise ValueError("Changed automatic identification inputs or selection")
        tape.mapping(directory, directory / "report.md")
        return
    if not sheet_path.is_file():
        raise ValueError("Need --maps or --assessments or qualified catalog track sheet before delivery")
    plan, _ = tape.timing()
    heads = read(tape.path / "timing/head_rows.json")
    clock, strict = clock_anchor(tape, plan, heads)
    sheet = read(sheet_path)
    root, manifest, ev, answers, files = prepare(tape, sheet, workers, status)
    status.stage("10 solve")
    records = {k: read(path) for k, path in files.items()}
    model = next(iter(records.values()))["model"]
    tracks = {int(k): v for k, v in sheet["tracks"].items()}
    carriers = {}
    if clock is None:
        carriers = {d: shared.crow.carrier(tape.name, d, root=work / "defluttered_shared")
                    for d in (28, 29, 30) if d in answers}
        if not carriers or None in carriers.values():
            raise ValueError("Need carrier evidence or reviewed map")
    result = solve(ev, answers, tracks, heads, clock, model, carriers)
    result["carrier_db"] = carriers
    result["irig"] = dict(channel=clock, strict=strict)
    bundle = dict(system=llm.SYSTEM, records={k: {field: r[field] for field in
                  ("model", "key", "prompt_version", "prompt", "content", "meta", "parsed")}
                  for k, r in records.items()})
    blobs = {"inputs": encoded(manifest), "evidence": (root / "evidence.json").read_bytes(),
             "assessments": json.dumps(bundle, ensure_ascii=False, indent=1, allow_nan=False).encode() + b"\n"}
    result["automatic"] = {k: hashlib.sha256(v).hexdigest() for k, v in blobs.items()}
    validate(result, clock)
    if inputs(tape, read(sheet_path)) != manifest:
        raise ValueError("Inputs changed during identification")
    dest = directory / (tape.name + ".json")
    if dest.exists():
        result["created"] = read(dest)["created"]
    for key, data in blobs.items():
        put(directory / (key + ".json"), data)
    put(dest, encoded(result))
    put(directory / "report.md", markdown(result).encode())
    tape.mapping(directory, directory / "report.md")
