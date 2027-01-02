"""Shared checklist headings and applicability. Mission registers own the progress."""

from collections import Counter


ALL = set(range(7, 18))
LANDINGS = {11, 12, 14, 15, 16, 17}
LUNAR = LANDINGS | {8, 10, 13}

SECTIONS = {
    "Sources and historical record": {
        "SOURCES": ("Source inventory and preservation", ALL),
        "CREDITS": ("Website credits for people and sources", ALL),
        "ZERO": ("GET zero and UTC reference", ALL),
        "DOCS": ("Mission reports, logs and manuals", ALL),
        "STOOKE": ("Read Phil Stooke’s research and check his data", ALL),
        "PLAN": ("As-flown flight plan and page scans", ALL),
        "DEBRIEF": ("Crew and systems debrief documents", ALL),
    },
    "Audio and mission clocks": {
        "MCC": ("30-track restoration of available reels", ALL),
        "GAPS": ("Missing 30-track reels and timing gaps", ALL),
        "LOOPS": ("MOCR transcripts, activity and waveforms", ALL),
        "SG": ("Space-to-ground and PAO audio", ALL),
        "NARA": ("NARA recordings and overlap checks", ALL),
        "PLAY": ("Live playback, replays and gap map", ALL),
        "ONBOARD": ("Onboard and other independent audio", ALL),
    },
    "Transcripts and commentary": {
        "PRINT": ("TEC, PAO and onboard transcripts", ALL),
        "AFJ": ("Flight Journal (AFJ) speech and commentary", ALL),
        "ALSJ": ("Surface Journal (ALSJ) speech and commentary", LANDINGS | {13}),
        "WORDS": ("Merged dialogue, speakers and GET", ALL),
        "COMMENTS": ("Timed commentary with debrief excerpts", ALL),
    },
    "Flight and navigation": {
        "EVENTS": ("Milestones, mission stages and crew status", ALL),
        "SPEED": ("Speed and distance from commentary", ALL),
        "EPHEMERIS": ("Orbital data, state vectors and ephemerides", ALL),
        "PATH": ("Full-flight 3D trajectory", ALL),
        "ORBIT": ("Lunar revolutions and AOS/LOS times", LUNAR - {13}),
        "BIO": ("Heart rate and metabolic data", ALL),
    },
    "Photography": {
        "SCANS": ("Flight scan inventory and frame IDs", ALL),
        "SPACEPHOTO": ("Crew photography from space", ALL),
        "PHOTOS": ("Photo timing, captions and gallery", ALL),
        "SUPPORT": ("Crew, launch and recovery photos", ALL),
        "ORBITPHOTO": ("Locate lunar photos on the 3D Moon", LUNAR),
        "CAMERA": ("Mapping and panoramic images and orbit data", {15, 16, 17}),
    },
    "Lunar surface and science": {
        "LROC": ("LROC temporal traverse extraction", LANDINGS),
        "TRACK": ("EVA tracks, stations and rover timing", LANDINGS),
        "TERRAIN": ("3D terrain, imagery and horizons", LANDINGS),
        "PIN": ("Match surface photos and refine GET", LANDINGS),
        "FRAME": ("Place TV and film frames on horizons", LANDINGS),
        "ROCK": ("Sample inventory and documents", LANDINGS),
        "BAGS": ("Sample bags, stations and GET", LANDINGS),
        "PAPERS": ("Geology references and publications", LANDINGS),
    },
    "Video and film": {
        "DVD": ("Spacecraft Films DVD extraction", ALL),
        "SYNC": ("DVD audio matching and picture sync", ALL),
        "TV": ("Original downlinks and JSC coverage", ALL),
        "NEWS": ("BBC, CBS and other broadcasts", ALL),
        "FILM": ("Stephen Slater and 16 mm reel sync", ALL),
        "EDIT": ("Main 16 mm Premiere sequence", ALL),
        "CLIPS": ("Site clips from the master edit", ALL),
    },
    "Delivery": {
        "EXPORT": ("Site indexes, media and playback QA", ALL),
    },
}

MARKS = {"Verified": "✓", "Partial": "◐", "Source": "S", "Open": "□", "Blocked": "!"}


def collect(registers):
    """One mission-owned row per applicable subject. A missing row is never N/A."""
    missions = {}
    for number, rows in registers.items():
        if not any("checklist" in row for row in rows):
            continue
        n = int(number)
        expected = {key for section in SECTIONS.values()
                    for key, (_, scope) in section.items() if n in scope}
        items = {}
        for row in rows:
            tag = row["checklist"]
            if tag == "-" and not row["id"].startswith("DATA-"):
                continue
            key, _, progress = tag.partition("/")
            if (key not in expected or key in items or tag.endswith("/") or
                    progress not in ("", "source", "partial")):
                raise ValueError(f"Invalid or duplicate checklist tag for Apollo {n}: {tag}")
            status = row["status"]
            if status == "open" and progress:
                status = progress
            items[key] = status.capitalize(), row
        if expected - items.keys():
            raise ValueError(f"Missing checklist items for Apollo {n}: {sorted(expected - items.keys())}")
        missions[n] = items
    return missions


def render(missions):
    numbers = sorted(missions)
    links = [f"[{n}](#apollo-{n})" for n in numbers]
    lines = [
        "# Apollo mission data checklist", "",
        "Read across to compare missions. Select a mission number for its evidence and next steps.", "",
        "**✓** Verified · **◐** Partly processed · **S** Source on hand · **□** Still to check "
        "· **!** Blocked · **—** Does not apply", "",
        "A source can be an incomplete collection. Partial includes pilots and older editions. "
        "An open box means no reviewed result was recorded here. "
        "Each check covers just the named task.", "",
        "[Detailed issues](../TODO.md) · [Processing guide](../docs/mission_exports.md) · "
        "[How this stays current](../AGENTS.md#outstanding-work-across-sessions)", "",
        "## Compare missions", "",
    ]
    for title, section in SECTIONS.items():
        lines += ["| " + title + " | " + " | ".join(links) + " |",
                  "| --- |" + " :---: |" * len(numbers)]
        for key, (name, scope) in section.items():
            cells = [MARKS[missions[n][key][0]] if n in scope else "—" for n in numbers]
            lines.append("| " + " | ".join([name, *cells]) + " |")
        lines.append("")
    lines += [
        "## Reading the mission notes", "",
        "GET is elapsed time from range zero. SG is space-to-ground audio. MOCR refers to Mission "
        "Control loops. AFJ and ALSJ are the Flight and Lunar Surface Journals. "
        "AOS and LOS mark signal acquisition and loss. A verified 30-track edition covers the reels "
        "available for that delivery. The next row tracks outstanding transfers and timing work.", "",
        "The [orbital data and space photography guide](../docs/mission_exports.md#orbital-data-and-space-photography) "
        "explains how to check SPICE coverage and use timed images where it runs out. "
        "An orbit at insertion or a camera position at one exposure covers a single instant. "
        "A full 3D path needs time-tagged positions for each vehicle.", "",
        "Paths start in the mission folder. The external collection on N is under "
        "`Projects/Apollo/Mission Data`. O holds tape and film masters. V holds the DVDs. "
        "AiRT2 indexes are in `public/<mission>/indexes` in the app repository.", "",
        "Agents update the underlying mission records and regenerate this page with "
        "`uv run python scripts/issues.py`. Direct edits here are overwritten.", "",
    ]
    for n in numbers:
        items = missions[n]
        counts = Counter(status for status, _ in items.values())
        details = (f"../TODO.md#apollo-{n}" if any(
            not row["id"].startswith("DATA-") and status != "Verified"
            for status, row in items.values()) else "../TODO.md")
        lines += [f"## Apollo {n}", "",
                  " · ".join(f"**{counts[s]}** {s.lower() if s != 'Source' else 'source located'}"
                             for s in MARKS), "",
                  f"[Mission folder]({n}/) · [Detailed issues]({details}) · "
                  "[Compare missions](#compare-missions)", "",
                  "| Task | Status | Evidence or next step |", "| --- | --- | --- |"]
        for section in SECTIONS.values():
            for key, (name, scope) in section.items():
                if n not in scope:
                    continue
                status, row = items[key]
                # Detailed issues can have multi-page evidence and mission-relative links.
                # Keep the short decision here and the full record in its original context.
                if row["checklist_note"] != "-":
                    detail = row["checklist_note"]
                elif status == "Verified":
                    detail = row["verified_by"]
                elif row["id"].startswith("DATA-"):
                    detail = row["evidence"] + " " if status != "Open" else ""
                    detail += row["next_step"]
                else:
                    detail = row["issue"] + f" (`{row['id']}`)"
                detail = detail.replace("|", r"\|").replace("\n", " ")
                lines.append(f"| {name} | {MARKS[status]} {status} | {detail} |")
        lines.append("")
    return "\n".join(lines).encode()
