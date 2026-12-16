"""Plot the two lander skyline comparisons from the horizon experiment."""

from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def plot(mission):
    folder = Path(__file__).resolve().parents[1] / "MISSION_DATA" / mission / "catalog/horizon"
    rows = np.loadtxt(folder / "profiles.tsv", skiprows=1, max_rows=2880, usecols=(1, 2, 3, 4, 9))
    canvas = Image.new("RGB", (1660, 900), "#101924")
    draw = ImageDraw.Draw(canvas)

    def label(x, y, text, size=22, color="#ecf2f7", anchor="lm", bold=False):
        font = ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", size)
        draw.text((x, y), text, anchor=anchor, font=font, fill=color)

    label(92, 56, f"Apollo {mission}   /   Horizon at the lunar module", 38, bold=True)
    label(92, 108, "Elevation angle above local horizontal, looking clockwise from north", 24, "#abc1d4")
    colors = ["#42dcc7", "#ffb35e", "#b2c6d6"]
    for i, title in enumerate(["Regional terrain", "Within 30 km", "Local terrain"]):
        x = 900 + i*240
        draw.line((x, 106, x+32, 106), fill=colors[i], width=4)
        label(x+44, 106, title, 21)
    for panel, height in enumerate([1.6, 32]):
        _, az, near, full, limit = rows[rows[:, 0] == height].T
        top = 213 + panel*335
        bottom = top+218
        lo = min(near.min(), full.min(), 0)
        hi = max(full.max(), 0)
        step = next(s for s in [.1, .2, .5, 1, 2, 5, 10, 20] if (hi-lo)/s <= 5)
        lo, hi = np.floor(lo/step)*step, np.ceil(hi/step)*step
        label(92, top-40, f"{height} m above ground", 25, bold=True)
        def y(v):
            return bottom-(v-lo)/(hi-lo)*(bottom-top)
        for v in np.arange(lo, hi+step/2, step):
            draw.line((100, y(v), 1540, y(v)), fill="#354556")
            label(83, y(v), f"{v:g}°", 18, "#b7cbdb", "rm")
        for i, name in enumerate(["N", "NE", "E", "SE", "S", "SW", "W", "NW", "N"]):
            x = 100 + i*180
            draw.line((x, top, x, bottom), fill="#354556")
            label(x, bottom+24, name, 20, "#b7cbdb", "mm")
        for curve, color, width in [(near, colors[2], 3), (limit, colors[1], 3), (full, colors[0], 3)]:
            draw.line(list(zip(100+az*4, y(curve))), fill=color, width=width)
    extent = "to mesh edge" if mission == "15" else "96 km sightlines"
    label(92, 856, f"LROC NAC + SLDEM2015   /   Spherical Moon, {extent}   /   Regional curve drawn last where lines overlap", 21, "#abc1d4")
    canvas.save(folder / "horizon.png")


if __name__ == "__main__":
    for mission in sys.argv[1:] or ["15", "16", "17", "11"]:
        plot(mission)
