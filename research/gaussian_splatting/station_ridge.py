"""Use the outbound anchored TV sweep as another source on the LRO ridge."""
import json
import warnings
import cv2
import numpy as np

from hadley_scene import RAW, field, ply, render, sample_view, scan, write_view
from station_pan import DEST


def run():
    xyz, axes, scale, seen, base, nac, stats = field()
    frames = json.loads((DEST/"timed.json").read_bytes())
    train = list(range(239, 251))
    tests = list(range(263, 271))
    photos = np.zeros(len(xyz), np.uint16)
    film = base.copy()
    for n in (12209, 12208):
        image, info = scan(RAW, str(n))
        _, valid, pixels = sample_view(image, info, xyz)
        keep = valid & seen
        photos[keep] = n
        film[keep] = pixels[keep]
    def tv(k):
        frame = frames[k]
        image = cv2.imread(str(DEST/"tv"/f"{k}.jpg"))
        _, valid, pixels = sample_view(image, frame, xyz)
        return valid & seen, pixels
    stack = []
    for k in train:
        assert frames[k]["flags"] == [1, 1]
        valid, pixels = tv(k)
        stack.append(np.where(valid[:, None], pixels.astype("f"), np.nan))
    stack = np.stack(stack)
    count = np.isfinite(stack[..., 0]).sum(0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        median = np.nanmedian(stack, axis=0)
    supported = count >= 3
    added = supported & (photos == 0)
    result = dict(train=train, seen=int(seen.sum()), film=int((photos > 0).sum()),
                  tv=int(supported.sum()), added=int(added.sum()), test={})
    for k in tests:
        valid, pixels = tv(k)
        test = {}
        for name, mask in [("shared", valid & supported & (photos > 0)), ("added", valid & added)]:
            if mask.sum() < 100:
                continue
            target = pixels[mask].mean(1)
            test[name] = dict(count=int(mask.sum()), tv_r=round(float(np.corrcoef(target, median[mask].mean(1))[0, 1]), 4))
            if name == "shared":
                test[name]["photo_r"] = round(float(np.corrcoef(target, film[mask].mean(1))[0, 1]), 4)
        result["test"][k] = test
    hybrid = film.copy()
    # Keep both the original samples and the exposure-matched display value.
    shared = supported & (photos > 0)
    shift = np.median(film[shared] - median[shared], axis=0)
    result["tv_shift_rgb"] = shift.tolist()
    hybrid[added] = (median[added]+shift).round().clip(0, 255)
    ply(DEST/"ridge.ply", xyz, axes, scale, hybrid)
    np.savez_compressed(DEST/"ridge.npz", photos=photos, tv=np.isfinite(stack[..., 0]),
                        nac=nac, added=added, median=median[added])
    support = np.full_like(film, [19, 37, 53])
    support[photos > 0] = [166, 185, 207]
    support[added] = [251, 171, 68]
    for name, rgb in [("ridge", hybrid), ("sources", support)]:
        view = render(xyz, axes*scale[:, :, None], rgb, [35, 6.1, 0, 2230], (1100, 380))
        write_view(DEST/(name+".jpg"), view)
    (DEST/"ridge.json").write_text(json.dumps(result, indent=2)+"\n", newline="\n")
    print(result)


if __name__ == "__main__":
    run()
