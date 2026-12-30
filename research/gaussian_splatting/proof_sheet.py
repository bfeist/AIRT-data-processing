"""Assemble a labelled comparison of reference and displaced renders."""

from PIL import Image, ImageDraw, ImageFont


def clock(seconds):
    minutes, s = divmod(round(seconds, 3), 60)
    h, m = divmod(int(minutes), 60)
    return f"{h:03d}:{m:02d}:{s:06.3f}"


def sheet(out, times):
    bg = "#050910"
    white, pale, accent = "#eff5fc", "#a3b7ca", "#ffbc72"
    page = Image.new("RGB", (1560, 1200), bg)
    draw = ImageDraw.Draw(page)

    def label(x, y, text, size, colour=white, bold=False):
        try:
            font = ImageFont.truetype("segoeuib.ttf" if bold else "segoeui.ttf", size)
        except OSError:
            font = ImageFont.load_default(size)
        draw.text((x, y), text, font=font, fill=colour, anchor="lt")

    label(54, 38, "APOLLO 15     /     EVA 2     /     STATION 7", 22, accent, True)
    label(52, 80, "Mons Hadley through two cameras", 48, bold=True)
    label(54, 157, "From Station 7", 26, bold=True)
    label(884, 157, "From a virtual camera", 26, bold=True)
    label(54, 195, "Shared trial viewpoint   ·   22° to 48° bearing", 20, pale)
    label(884, 195, "Offset from Station 7   ·   8.1 km east, 3 km north, 6 km up", 20, pale)
    for i, (frame, text) in enumerate([
        (0, "LRO and Kaguya elevation model"),
        (2, f"GET ~{clock(times[1])[:9]}    /    Irwin    ·    AS15-90-12208 and 12209"),
        (4, f"GET {clock(times[3])}    /    Rover TV    ·    Return sweep"),
    ]):
        top = 242 + i*295
        draw.line((54, top, 1506, top), fill="#243649", width=2)
        label(54, top+17, text, 22, accent, True)
        for name, x, y, width in (("view", 44, top+48, 760), ("side", 880, top+6, 572)):
            with Image.open(out / f"{name}{frame}.png") as tile:
                page.paste(tile.resize((width, round(width*tile.height/tile.width)),
                                       Image.Resampling.LANCZOS), (x, y))
    draw.rectangle((54, 1143, 74, 1163), fill="#6886a3")
    label(90, 1141, "Blue shows relief where no historical image was used. Grey and colour show the latest accepted observation.", 22, pale)
    page.save(out / "comparison.jpg", quality=94, subsampling=0)
