"""Build a polar height mesh from the native valley and SLDEM2015."""
import numpy as np

from motion import CACHE
from hadley import OBSERVER, Stereo, sources
from station7 import CAT, h


def generate():
    local = Stereo("APOLLO15_2", "E260N0036")
    regional = sources(False)
    eye = local.heights(*np.array(OBSERVER)[:, None])[0].item()+1.6
    bias = h.read(CAT / "horizon/results.json")["biasMetres"]
    # Preserve the full angular resolution of the skyline at this site's pivot.
    bearing = np.linspace(-178, 178, 2226)
    distances = np.r_[np.geomspace(.4, 250, 82), np.arange(250, 1500, 10),
                      np.geomspace(1500, 13000, 180), np.arange(13000, 35000, 78),
                      np.geomspace(35000, 95000, 100)]
    rows = []
    for a in np.array_split(bearing, 30):
        lon, lat = h.destination(OBSERVER, a[:, None], distances)
        x, y = h.pixel(lon, lat)
        coarse = h.sample(regional, x, y+15360)*1000+bias
        fine, _ = local.heights(lon, lat)
        # Smooth the join before reaching the valley edges.
        col = (lon-OBSERVER[0])*h.DEG*np.cos(np.radians(26))/5+local.grid.lm[0]
        row = (OBSERVER[1]-lat)*h.DEG/5+local.grid.lm[1]
        height, width = local.grid.pixels.shape
        weight = np.clip(np.minimum.reduce([col, row, width-col, height-row])/100, 0, 1)
        terrain = np.where(np.isfinite(fine), weight*fine+(1-weight)*coarse, coarse)
        r = h.R+terrain
        y = r*np.cos(distances/h.R)-(h.R+eye)
        horizontal = r*np.sin(distances/h.R)
        rows.append(np.degrees(np.arctan2(y, horizontal)))
    slopes = np.vstack(rows)
    if not np.isfinite(slopes).all():
        raise ValueError("Missing coverage")
    # Encode elevation angles at 0.003 degree precision to keep sub-metre detail.
    np.rint(slopes*330).astype("<i2").tofile(CACHE/"mesh.bin")
    meta = dict(columns=len(bearing), radii=distances.round(4).tolist(),
                skyline=slopes.max(axis=1).round(4).tolist())
    h.write_json(CACHE/"mesh.json", meta)
    print("Skyline range", slopes.max(axis=1).min(), slopes.max(axis=1).max())
    ridge = np.loadtxt(CAT/"spatial_media/ridge.tsv", skiprows=1)
    err = abs(np.interp(ridge[:, 0], bearing, slopes.max(axis=1))-ridge[:, 1])
    print("Mesh vs regional median, p95, max", np.percentile(err, [50, 95, 100]))
    ortho = h.Raster("NAC_DTM_APOLLO15_M111571816_50CM.IMG", OBSERVER)
    crop = ortho.window(*np.rint(ortho.lm-384).astype(int), 768, 768)
    med = np.median(crop)
    dev = np.std(crop)
    print("NAC", med, dev)
    ortho.photo(-192, -192, 768, (med, dev*1.35)).save(CACHE/"ground.jpg", quality=93)


if __name__ == "__main__":
    generate()
