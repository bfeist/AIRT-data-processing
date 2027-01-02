"""Draw one strip per indexed revolution with overlaps counted once."""

from pathlib import Path
import csv
from PIL import Image, ImageDraw, ImageFont

base = Path(__file__).resolve().parents[2] / "MISSION_DATA/15/catalog/trajectory"


def seconds(s):
    h, m, ss = map(float, s.split(":"))
    return h * 3600 + m * 60 + ss


def read(name):
    with (base / name).open(encoding="utf8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def draw():
    image = Image.new("RGB", (2400, 2130), "#101820")
    context = ImageDraw.Draw(image)
    white = "#e8f0f4"
    quiet = "#a2b9c9"
    colors = {"Gap": "#344452", "GRS": "#7b90eb", "Camera": "#efab58", "JPL": "#60d9bc"}

    def label(x, y, value, size=13, color=white, bold=False):
        font = ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", 2 * size)
        context.text((2 * x, 2 * y), str(value), fill=color, font=font)

    def rect(x, y, w, h, color):
        context.rectangle((2 * x, 2 * y, 2 * (x + w), 2 * (y + h)), fill=color)

    label(38, 22, "APOLLO 15    /    ENDEAVOUR", 13, colors["JPL"], True)
    label(38, 46, "Where we have orbital positions", 32, white, True)
    label(
        38,
        98,
        "36 full revolutions     ·     36 partial     ·     2 without samples     ·     83.0% of lunar orbit time",
        17,
    )
    for x, tag, caption in [
        (38, "JPL", "JPL orbit solution"),
        (255, "Camera", "Camera beyond JPL"),
        (516, "GRS", "Additional spectrometer data (provisional)"),
        (956, "Gap", "Gap"),
    ]:
        rect(x, 146, 22, 12, colors[tag])
        label(x + 30, 143, caption, 14)
    intervals = read("intervals.tsv")
    for n in [0, 1]:
        x = 38 + n * 578
        label(x, 186, "REV", 11, quiet, True)
        label(x + 42, 186, "START", 11, quiet, True)
        label(x + 458, 186, "END", 11, quiet, True)
        label(x + 495, 186, "COVER", 11, quiet, True)
    for i, r in enumerate(read("revolutions.tsv")):
        x = 38 + 578 * (i // 37)
        y = 212 + 21.3 * (i % 37)
        lo, hi = map(seconds, [r["start"], r["end"]])
        label(x, y - 1, str(i + 1).zfill(2), 13, white, True)
        rect(x + 42, y, 440, 12, colors["Gap"])
        for tag in ["GRS", "metric", "pan", "JPL"]:
            for row in intervals:
                if row["source"] != tag:
                    continue
                a = max(lo, seconds(row["start"]))
                b = min(hi, seconds(row["end"]))
                if b > a:
                    rect(
                        x + 42 + (a - lo) * 440 / (hi - lo),
                        y,
                        (b - a) * 440 / (hi - lo),
                        12,
                        colors.get(tag, colors["Camera"]),
                    )
        label(
            x + 495,
            y - 2,
            f"{float(r['percent']):.1f}%",
            13,
            white if float(r["percent"]) > 0 else colors["Camera"],
        )
    label(
        38,
        1016,
        "Each strip runs from one indexed revolution start to the next. Revolution 74 ends at trans-Earth injection.",
        14,
        quiet,
    )
    image.resize((1440, 1278), Image.Resampling.LANCZOS).save(base / "coverage.png")


if __name__ == "__main__":
    draw()
