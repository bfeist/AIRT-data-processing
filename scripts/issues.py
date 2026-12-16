"""Review outstanding mission work and refresh TODO.md on unscoped runs."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIELDS = "id areas status issue evidence next_step closure_check verified_by".split()


def read_issues(root=ROOT):
    seen = set()
    paths = sorted(root.glob("MISSION_DATA/*/review/issues.tsv"))
    if not paths:
        raise ValueError("No mission issue registers found")
    for path in paths:
        mission = path.parents[1].name
        with path.open(encoding="utf8", newline="") as stream:
            rows = csv.DictReader(stream, delimiter="\t")
            if rows.fieldnames != FIELDS:
                raise ValueError(f"Invalid header in {path}")
            for row in rows:
                key = mission, row["id"]
                if (key in seen or None in row or
                        any(not (row[k] or "").strip() for k in FIELDS) or
                        row["status"] not in {"open", "blocked", "verified"} or
                        (row["status"] == "verified") != (row["verified_by"] != "-")):
                    raise ValueError(f"Invalid or duplicate issue at {path}:{rows.line_num}")
                seen.add(key)
                yield mission, row


def refresh_todo(root=ROOT):
    """Keep a single readable index of the mission registers, including blocked work."""
    missions = defaultdict(list)
    for mission, row in read_issues(root):
        if row["status"] != "verified":
            missions[mission].append(row)
    order = sorted(missions, key=lambda m: (len(m), m))
    total = sum(map(len, missions.values()))
    blocked = sum(row["status"] == "blocked" for rows in missions.values() for row in rows)
    lines = [
        "# Project to-do list", "",
        f"**{total - blocked} open · {blocked} blocked**", "",
        " · ".join(f"[Apollo {m} ({len(missions[m])})](#apollo-{m})" for m in order), "",
        "Each mission register holds the evidence, closure checks and completed work. "
        "Edit the register and run `uv run python scripts/issues.py` to refresh this page.", "",
    ]
    for mission in order:
        lines += [f"## Apollo {mission}", "",
                  f"[Mission register](MISSION_DATA/{mission}/review/issues.tsv)", "",
                  "| ID | Status | Task | Next step |", "| --- | --- | --- | --- |"]
        for row in missions[mission]:
            cells = (row[k].replace("|", r"\|").replace("\n", " ")
                     for k in ("id", "status", "issue", "next_step"))
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")
    target = root / "TODO.md"
    data = "\n".join(lines).encode()
    if not target.exists() or target.read_bytes() != data:
        target.write_bytes(data)


def review(scope=None, root=ROOT):
    known = False
    unresolved = 0
    for mission, row in read_issues(root):
        if scope and (scope[0] != mission or scope[1] not in row["areas"].split(",")):
            continue
        known = True
        if row["status"] != "verified":
            unresolved += 1
            print(f"{mission}/{row['id']} [{row['status']}] {row['issue']}")
            print(f"  Evidence  {row['evidence']}\n  Next      {row['next_step']}")
            print(f"  Verify    {row['closure_check']}")
    if scope and not known:
        raise ValueError("Unknown mission or area. Check the issue register.")
    print(f"{unresolved} unresolved")
    return int(bool(scope and unresolved))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-clear", nargs=2, metavar=("MISSION", "AREA"))
    scope = parser.parse_args().require_clear
    if scope is None:
        refresh_todo()
    raise SystemExit(review(scope))
