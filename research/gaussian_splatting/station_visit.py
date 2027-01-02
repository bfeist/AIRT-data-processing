"""Pack the station survey into a self-contained offline viewer."""
import base64
import json
import cv2
import numpy as np

from hadley_scene import table
from station_pan import BASE, DEST, directions

NAMES = {
    11662: "First sampling stop", 11666: "Fragments in shadow", 11670: "Genesis Rock",
    11675: "Gnomon and soil", 11678: "Disturbed ground", 11682: "Boulder and gnomon",
    11686: "Boulder flank", 11690: "Film damage", 12206: "Northern slope",
    12212: "Rover approach", 12218: "Western slope", 12233: "Late sampling",
}


def encode(binary):
    return base64.b64encode(binary).decode()


def jpeg(path, width, quality):
    image = cv2.imread(str(path))
    thumb = cv2.resize(image, (width, round(width*image.shape[0]/image.shape[1])), interpolation=3)
    ok, data = cv2.imencode(".jpg", thumb, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError(path)
    return encode(data)


def read(name):
    return json.loads((DEST/name).read_bytes())


def pack(key, result):
    with np.load(DEST/f"{key}.npz") as src:
        positions = src["observations"][:, :3]
        rgb, sigma = src["rgb"], src["sigma"].ravel()
    assert len(rgb) == result["points"]
    # Preserve all candidates, including fragments behind the anchor camera.
    step = float(np.max(abs(positions)))/32765
    packed = np.zeros((len(rgb), 10), "u1")
    packed[:, :6] = np.rint(positions/step).astype("<i2").view("u1")
    packed[:, 6:9] = rgb
    width = float(sigma.max())/255
    packed[:, 9] = np.rint(sigma/width).clip(1, 255)
    target = np.median(positions[positions[:, 2] > .1], axis=0)
    return dict(data=encode(packed.tobytes()), step=step, width=width, target=target.tolist())


def build():
    reserved = {min(r["frames"]): r for r in read("reserved.json")}
    models, metadata = {}, {}
    for key, name in NAMES.items():
        report = read(f"{key}.json")
        held = reserved[key]
        data = dict(name=name, frames=report["frames"], anchor=report["anchor"], points=report["points"],
                    held=held["held"], before=held["test_before"], after=held["test_after"])
        metadata[key] = data
        models[key] = dict(**data, **pack(key, report))
    (DEST/"models.json").write_text(json.dumps(metadata, indent=2)+"\n", newline="\n")
    poses = directions()
    photos = {}
    for row in table(BASE/"scans.tsv"):
        n = int(row["id"][-5:])
        photos[n] = dict(time=row["get"], name=row["id"], pose=poses.get(n),
                         group=next((k for k, m in metadata.items() if n in m["frames"]), None),
                         image=jpeg(BASE/"images"/(row["id"]+".jpg"), 880, 88))
    frames = read("timed.json")
    for frame in frames:
        frame["image"] = jpeg(DEST/"tv"/f"{frame['id']}.jpg", 480, 84)
    assert len(photos) == 69 and len(models) == 12 and len(frames) == 1013
    rover = (DEST.parent/"spur/Spur.html").read_text(encoding="utf8")
    data = dict(spur=rover, models=models, photos=photos, tv=frames, pan=encode((DEST/"pan.jpg").read_bytes()),
                ridge=encode((DEST/"ridge.jpg").read_bytes()), sources=encode((DEST/"sources.jpg").read_bytes()))
    from pathlib import Path
    page = Path(__file__).with_name("station_visit.html").read_text(encoding="utf8")
    payload = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    (DEST/"Station7.html").write_text(page.replace("STATION_DATA", payload),
                                      encoding="utf8", newline="\n")
    print("Packed", (DEST/"Station7.html").stat().st_size)


if __name__ == "__main__":
    build()
