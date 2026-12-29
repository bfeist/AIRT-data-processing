"""Unattended Apollo 8 T205 text-correction trial. Never modifies the source delivery."""
import argparse
import csv
import gzip
import statistics
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import random
import re
import time

import apollo8_hansen as source

WORK = source.WORK / "automatic"
RECORD = source.RECORD / "automatic"
EFFORTS = ("low", "medium", "high")
SYSTEM = source.SYSTEM + "\n\n" + (source.RECORD/"afj.txt").read_text(encoding="utf8")


def select():
    """Choose fresh cases independent of model results. Reject nearby copies across loops."""
    original = source.read(source.RECORD/"trials.json")["cases"]
    times = [float(c["get"]) for c in original]
    seen = {source.norm(c["target"]) for c in original}
    rng = random.Random(8205)
    cases = []

    def add(case, category):
        t, text = float(case["get"]), source.norm(case["target"])
        if text in seen or any(abs(u-t) < 30 for u in times):
            return
        seen.add(text)
        times.append(t)
        cases.append(dict(category=category, **case))

    pool = [c for group in source.read(source.WORK/"groups.json").values() for c in group]
    rng.shuffle(pool)
    for c in pool:
        add(c, "acronym")
        if len(cases) == 64:
            break
    channels = {}
    pool = []
    for ch in source.read(source.WORK/"inputs.json")["counts"]:
        trs, segs = source.read(source.WORK/f"{ch}.json")
        channels[ch] = (trs, [t[0] for t in trs], segs)
        for i, s in enumerate(segs):
            if s and s[5] and 1 < s[2]-s[1] <= 12 and 5 <= len(s[0].split()) <= 32:
                pool.append((ch, i))
    rng.shuffle(pool)
    for ch, i in pool:
        trs, clock, segs = channels[ch]
        text, a, b, wav, end, get = segs[i]
        start = max(0, bisect_right(clock, a-.4)-1)
        group = [t for t in trs[start:bisect_right(clock, b+.25)] if t[0] >= a-9]
        h = " ".join(t[1] for t in group)
        if not h or len(h.split()) > 60:
            continue
        before = segs[i-1] if i else None
        after = segs[i+1] if i+1 < len(segs) else None
        add(dict(id=f"{ch}-{i}", target=text, wav=wav, end=end, get=get, hansen=h,
                 before=before[0] if before and a-before[2] < 6 else "",
                 after=after[0] if after and after[1]-b < 6 else "",
                 sync=[[t[2], t[3]] for t in group]), "random")
        if len(cases) == 192:
            break
    assert len(cases) == 192
    return cases


def cache_key(c, effort, paired):
    fields = ["before", "target", "after"] + (["hansen"] if paired else [])
    prompt = json.dumps({k: c[k] for k in fields})
    payload = json.dumps([source.llm.HGX_MODEL, SYSTEM, source.FORMAT, prompt, effort])
    return hashlib.sha256(payload.encode()).hexdigest(), prompt


def request(c, effort, paired):
    key, prompt = cache_key(c, effort, paired)
    path = WORK/f"{key}.json"
    if path.is_file():
        return source.read(path)
    errors = []
    for attempt, limit in enumerate((12000, 18000, 24000)):
        try:
            content, _, meta = source.llm.stream(prompt, model=source.llm.HGX_MODEL, system=SYSTEM,
                                                max_tokens=limit, response_format=source.FORMAT,
                                                reasoning_effort=effort, timeout=65)
            if meta["finish_reason"] != "stop":
                raise ValueError("incomplete")
            answer = json.loads(content)
            if not all(isinstance(answer.get(k), str) for k in ("old", "new", "reason")):
                raise ValueError("schema")
            result = dict(key=key, meta=meta, answer=answer, errors=errors)
            temp = path.with_suffix(".tmp")
            source.save(temp, result)
            temp.replace(path)
            return result
        except (ValueError, OSError, AttributeError, source.llm.BackendError) as exc:
            errors.append(str(exc) if type(exc) is ValueError and str(exc) in ("schema", "incomplete")
                          else type(exc).__name__)
            if attempt < 2:
                time.sleep(2**attempt)
    return dict(key=key, errors=errors)


def run(cases, workers, levels=EFFORTS):
    if not 1 <= workers <= 16:
        raise ValueError("Use one to sixteen workers on the VPN")
    WORK.mkdir(exist_ok=True, parents=True)
    tasks = [(c, e, p) for c in cases for e in levels for p in (False, True)]
    random.Random(8).shuffle(tasks)
    tasks = [task for task in tasks if not (WORK/(cache_key(*task)[0]+".json")).exists()]
    start = time.monotonic()
    with ThreadPoolExecutor(workers) as pool:
        jobs = {pool.submit(request, c, e, p): (c["id"], e, p) for c, e, p in tasks}
        for i, job in enumerate(as_completed(jobs), 1):
            r = job.result()
            meta = r.get("meta", {})
            print(i, round(time.monotonic()-start, 2), *jobs[job], meta.get("elapsed_s"),
                  meta.get("usage", {}).get("completion_tokens"), r["errors"], flush=True)


# Preserve the ASR token boundaries and word timings. Never substitute a number.
NUMBER = set("zero oh one two three four five six seven eight nine niner ten eleven twelve thirteen "
             "fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty "
             "seventy eighty ninety hundred thousand million decimal point plus minus".split())
VOCAB = set(re.findall(r"\b[A-Za-z][A-Za-z&-]+\b", SYSTEM.split("Crew and control\n")[1]))
TERMS = {w.casefold(): w for w in VOCAB if len(w) >= 3 and w not in {"and", "the", "of", "time"}}


def proposed(text, answer):
    """Return the amended sentence only for one exact token substitution."""
    old, new = answer.get("old"), answer.get("new")
    if not old or not new or text.count(old) != 1:
        return None
    if not re.fullmatch(r"[A-Za-z][A-Za-z&-]+", old) or old.casefold() in NUMBER:
        return None
    term = TERMS.get(new.casefold())
    if not term or term.casefold() == old.casefold():
        return None
    start = text.index(old)
    end = start+len(old)
    if re.search(r"[\w&'-]$", text[:start]) or re.match(r"[\w&'-]", text[end:]):
        return None
    return text[:start]+term+text[end:]


def decide(text, responses):
    """Require matching edits from both prompts at two or more reasoning settings."""
    votes = {}
    for effort in EFFORTS:
        pair = [proposed(text, responses.get(effort, {}).get(arm, {}).get("answer", {}))
                for arm in ("base", "paired")]
        if pair[0] and pair[0] == pair[1]:
            votes[effort] = pair[0]
    winners = {v for v in votes.values() if list(votes.values()).count(v) >= 2}
    return next(iter(winners), text), votes


def needs_high(case, responses):
    """Only a split between low and medium can be resolved by a third vote."""
    _, votes = decide(case["target"], responses)
    return votes.get("low") != votes.get("medium")


def cached(c, levels=EFFORTS):
    responses = {e: {} for e in EFFORTS}
    for e in levels:
        for p, arm in enumerate(("base", "paired")):
            key, _ = cache_key(c, e, p)
            path = WORK/f"{key}.json"
            if path.is_file():
                responses[e][arm] = source.read(path)
    return responses


def decisions(records):
    for c, responses in records:
        edited, votes = decide(c["target"], responses)
        yield [c["category"], c["id"], c["wav"], c["end"], c["get"], c["target"], edited,
               *[votes.get(e, "") for e in EFFORTS]]


def write_table(path, records):
    with path.open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(["sample", "id", "wav_start_s", "wav_end_s", "get_start_s", "original",
                         "automatic", *EFFORTS])
        writer.writerows(decisions(records))


def adaptive(case, responses):
    if needs_high(case, responses):
        return responses
    return {**responses, "high": {}}


def export(cases, out, benchmark=False):
    """Freeze trial responses separately from the edited segment table."""
    records = []
    for case in cases:
        first = cached(case, EFFORTS[:2])
        records.append((case, cached(case) if benchmark or needs_high(case, first) else first))
    out.mkdir(parents=True, exist_ok=False)
    data = dict(benchmark=benchmark, system=SYSTEM, model=source.llm.HGX_MODEL, format=source.FORMAT, records=records)
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    (out/"responses.json.gz").write_bytes(gzip.compress(encoded, mtime=0))
    write_table(out/"segments.tsv", records)
    return records


def verify(folder):
    """Replay every decision offline and match case IDs, segment text and clocks to delivery."""
    data = json.loads(gzip.decompress((folder/"responses.json.gz").read_bytes()))
    if (data["system"], data["model"], data["format"]) != (SYSTEM, source.llm.HGX_MODEL, source.FORMAT):
        raise ValueError("Unexpected prompt or model")
    records = data["records"]
    ids = {case["id"] for case, _ in records}
    assert len(ids) == len(records) == 192
    sources = source.read(source.RECORD/"inputs.json")["hashes"]
    delivered = {}
    for ch in sorted({key.split("-")[0] for key in ids}):
        path = source.FINAL/ch/"timed_transcript.tsv"
        if source.sha(path) != sources[str(path)]:
            raise ValueError(path)
        for r in source.rows(path):
            key = ch+"-"+r["segment"]
            if r["kind"] == "segment" and key in ids:
                delivered[key] = [r[k] for k in ("text", "start_s", "end_s", "get_start_s")]
    for c, responses in records:
        assert decide(c["target"], responses)[0] == decide(c["target"], adaptive(c, responses))[0]
        assert delivered[c["id"]] == [c[k] for k in ("target", "wav", "end", "get")]
        for e, pair in responses.items():
            for arm, r in pair.items():
                assert r["key"] == cache_key(c, e, arm == "paired")[0]
                meta = r["meta"]
                assert meta["finish_reason"] == "stop" and meta["backend"] == "hgx"
                assert meta["model"] == data["model"]
    with (folder/"segments.tsv").open(encoding="utf8", newline="") as f:
        table = list(csv.reader(f, delimiter="\t"))[1:]
    assert table == list(decisions(records))
    for row in table:
        assert re.findall(r"\d+", row[5]) == re.findall(r"\d+", row[6])
        assert len(row[5].split()) == len(row[6].split())
    return records


def report(records):
    split = sum(needs_high(c, d) for c, d in records)
    print("High effort needed", split, "of", len(records), "requests", 4*len(records)+2*split)
    for e in EFFORTS:
        results = [r for _, pairs in records for r in pairs[e].values()]
        if not results:
            continue
        latency = [r["meta"]["elapsed_s"] for r in results]
        usage = [r["meta"]["usage"] for r in results]
        reasoning = [u["completion_tokens_details"]["reasoning_tokens"] for u in usage
                     if "reasoning_tokens" in u.get("completion_tokens_details", {})]
        print(e, len(results), "median seconds", round(statistics.median(latency), 2),
              "median completion tokens", statistics.median(u["completion_tokens"] for u in usage),
              "median reasoning tokens", statistics.median(reasoning) if reasoning else "unknown")
    for group in ("acronym", "random"):
        subset = [row for row in decisions(records) if row[0] == group]
        print(group, len(subset), "edits", sum(r[5] != r[6] for r in subset),
              "by effort", [sum(bool(r[k]) for r in subset) for k in (7, 8, 9)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["run", "verify"])
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--benchmark", action="store_true", help="Collect all high responses for comparison")
    args = parser.parse_args()
    if args.mode == "verify":
        report(verify(args.out or RECORD))
    else:
        if not args.out or args.out.exists():
            parser.error("Choose a new directory for --out")
        if not (source.WORK/"groups.json").exists():
            source.prepare()
            source.select()
        cases = select()
        run(cases, args.workers, EFFORTS[:2])
        split = [c for c in cases if needs_high(c, cached(c, EFFORTS[:2]))]
        run(cases if args.benchmark else split, args.workers, ("high",))
        export(cases, args.out, args.benchmark)
        report(verify(args.out))
