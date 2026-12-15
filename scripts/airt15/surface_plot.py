"""Plot the three rover routes in the valley orthophoto coordinate system."""

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from surface import CATALOG, STAGE

STATIONS = [
    [(8975, "1", 18, -25), (10456, "2", -45, 5), (14499, "3", -46, -18)],
    [(5460, "6", 20, 0), (9495, "6A", -65, 5), (11017, "7", -40, -38),
     (14764, "4", 21, -19), (17914, "8", -22, -47)],
    [(6117, "9", 16, 8), (7164, "9A", -45, 24), (10596, "10", -54, -43)],
]


def plot(out):
    meta = json.loads((out / "map.json").read_bytes())
    layer = meta["layers"][0]
    tracks = json.loads((out / "rover.json").read_bytes())
    x0, z0 = layer["northWestXZ"]
    # 6 m per overview texel, plot a 6 x 7.2 km window on the landing site.
    left, top = round((-3600-x0)/6), round((-1300-z0)/6)
    base = Image.open(out / "valley/overview.jpg").crop((left, top, left+1000, top+1200))
    canvas = Image.new("RGB", (1000, 1370), "#121820")
    canvas.paste(base, (0, 125))
    draw = ImageDraw.Draw(canvas)
    colors = ["#ffcb50", "#67e7ff", "#ff839a"]

    def label(x, y, s, size=21, color="white", stroke=0):
        font = ImageFont.truetype("arialbd.ttf", size)
        draw.text((x, y), s, font=font, fill=color, stroke_width=stroke, stroke_fill="#101520")

    def xy(x, z):
        return round((x-x0)/6-left), round((z-z0)/6-top+125)

    label(30, 15, "Apollo 15   /   Hadley–Apennine", 39)
    label(30, 78, "ROVER TRAVERSES", 18, "#b1c1d0")
    for i, track in enumerate(tracks):
        color = colors[i]
        label(260+i*140, 74, f"EVA {i+1}", 23, color)
        positions = {t-track["zeroGET"]: xy(x, z) for t, x, z, visible in track["points"] if visible}
        line = list(positions.values())
        draw.line(line, fill="#11151b", width=7, joint="curve")
        draw.line(line, fill=color, width=3, joint="curve")
        for stamp, name, dx, dy in STATIONS[i]:
            x, y = positions[stamp]
            draw.ellipse((x-7, y-7, x+7, y+7), fill=color, outline="#11151b", width=2)
            label(x+dx, y+dy, name, 24, color, 3)
    x, y = xy(0, 0)
    draw.rectangle((x-6, y-6, x+6, y+6), fill="white", outline="black", width=2)
    label(x+19, y-40, "Falcon", 24, stroke=3)
    label(73, 585, "Hadley Rille", 22, stroke=3)
    label(860, 76, "NORTH  ↑", 19)
    draw.line((35, 1280, 202, 1280), fill="black", width=9)
    draw.line((35, 1280, 202, 1280), fill="white", width=4)
    label(220, 1266, "1 km", 22, stroke=3)
    label(25, 1337, "LROC  /  NASA, GSFC, Arizona State University     •     M1121209902     •     Reconstructed routes", 17, "#b1c1d0")
    canvas.save(CATALOG / "traverse.jpg", quality=94, subsampling=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=STAGE)
    plot(parser.parse_args().out)
