"""Render short visual event hypotheses separately from SG-fit DVD reviews."""

from video_dvd_check import check
from video_dvd_review import OUT, render
from video_sources import CATALOG, read_table


def trial(row):
    a, b, cue, get, rate = (
        float(row[k])
        for k in ("in_s", "out_s", "cue_s", "event_get_s", "file_per_get")
    )
    if not a <= cue < b or rate <= 0:
        raise ValueError(row)
    return dict(
        row,
        get_start_s=round(get + (a - cue) / rate, 6),
        get_end_s=round(get + (b - cue) / rate, 6),
        status="trial",
    )


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    names = []
    for item in read_table(CATALOG / "dvd_picture_trials.tsv"):
        row = trial(item)
        path = render(row)
        if path is None:
            raise SystemExit(f"Failed to render {row['source']}")
        check((row, path))
        names.append(path.name)
    (OUT / "Apollo 15 picture trials.m3u8").write_text(
        "#EXTM3U\n" + "".join(name + "\n" for name in names),
        encoding="utf8",
        newline="\n",
    )
