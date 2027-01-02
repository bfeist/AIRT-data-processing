"""Fit static colour on the Genesis stereo depths with LichtFeld's FastGS."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
import pycolmap
import torch

from build_fastgs import REV
from fastgs_api import check, rasterize
from extend_genesis import extend
from genesis import F
from hadley_scene import OUT
from visit import samples

DC = .28209479177387814
HELD = 11674


def gpu(a):
    return torch.as_tensor(np.ascontiguousarray(a), device="cuda", dtype=torch.float32)


def views(folder):
    reconstruction = pycolmap.Reconstruction(str(folder/"sparse/0"))
    result = {}
    for im in sorted(reconstruction.images.values(), key=lambda item: item.name):
        image = cv2.imread(str(folder/"images"/im.name))
        mask = cv2.imread(str(folder/"masks"/(Path(im.name).stem+".png")), 0)
        w, h = im.camera.width, im.camera.height
        assert mask.shape == image.shape[:2] == (h, w) and im.camera.model_name == "PINHOLE"
        matrix = np.eye(4)
        matrix[:3] = im.cam_from_world().matrix()
        cam = (gpu(matrix), gpu(im.projection_center()), w, h, *im.camera.params)
        result[int(Path(im.name).stem[-5:])] = (cam, gpu(image[..., ::-1].transpose(2, 0, 1))/255,
                                               gpu(mask) > 0)
    assert set(result) == set(range(11670, 11675))
    return result


def initialize(xyz, rgb):
    n = len(xyz)
    q = np.zeros((n, 4))
    q[:, 0] = 1
    return [gpu(xyz), gpu(np.log(1.65*xyz[:, 2:]/F).repeat(3, axis=1)), gpu(q),
            gpu(np.full(n, np.log(24.))), (gpu(rgb)/255-.5)/DC]


def score(model, data):
    result = {}
    for key, (cam, target, mask) in data.items():
        rgb, alpha = rasterize(model, cam)
        valid = mask & (alpha >= .98)
        delta = (rgb[:, valid]/alpha[valid] - target[:, valid])
        if not valid.any() or not torch.isfinite(delta).all():
            raise ValueError(f"Bad render {key}")
        result[key] = dict(mask=int(mask.sum()), compared=int(valid.sum()),
                           mae_255=round(delta.abs().mean().item()*255, 3),
                           psnr_db=round(-10*delta.square().mean().log10().item(), 3))
    return result


def fit(seed, data, epochs):
    # Accumulate one gradient per photograph. Keep stereo support, footprint and
    # opacity fixed so the evaluation pixels are identical before and after.
    model = [*seed[:4], seed[4].clone()]
    colour = model[4]
    opt = torch.optim.Adam([colour], lr=.03)
    for epoch in range(epochs):
        grad = torch.zeros_like(colour)
        for cam, target, mask in data.values():
            rgb, alpha = rasterize(model, cam)
            valid = mask & (alpha >= .98)
            a = alpha.clamp_min(.98)
            residual = rgb/a - target
            # Mean squared error with a fixed denominator per image.
            upstream = (2*residual/a) * valid / target.numel()
            grad.add_(rasterize(model, cam, (upstream, torch.zeros_like(alpha)))[4])
        colour.grad = grad/len(data)
        opt.step()
        colour.clamp_(-.5/DC, .5/DC)
    return model


def pixels(model):
    return ((model[4]*DC+.5)*255).round().clamp(0, 255).byte().cpu().numpy()


def run(out, epochs):
    out.mkdir(parents=True, exist_ok=True)
    report = dict(rev=REV, gpu=torch.cuda.get_device_name(), gradient=check(),
                  epochs=epochs, held_colour=HELD, alpha_min=.98)
    xyz, rgb, _, _, _ = samples(OUT/"genesis")
    seed = initialize(xyz, rgb)
    report["points"] = len(xyz)
    data = views(OUT/"station7/datasets/Genesis-static")
    report["seed"] = score(seed, data)
    print("Seed", report["seed"], flush=True)
    for n in (2, 4, 5):
        train = dict(list(data.items())[:n])
        model = fit(seed, train, epochs)
        if not torch.isfinite(model[4]).all():
            raise ValueError("Non-finite colour")
        learned = pixels(model)
        np.save(out/f"rgb{n}.npy", learned)
        report[f"fit{n}"] = score(initialize(xyz, learned), data)
        print(n, report[f"fit{n}"], flush=True)
    train = {k: v for k, v in data.items() if k != HELD}
    for n, pairs in [(4, [(11670, 11673), (11670, 11672), (11673, 11670), (11672, 11670)]),
                     (5, [(11673, 11674), (11674, 11673), (11670, 11674)])]:
        if n == 5:
            train = data
        extra = extend(seed, train, pairs)
        np.save(out/f"extra{n}.npy", extra)
        xyz = np.concatenate([xyz, extra[:, :3]])
        rgb = np.concatenate([rgb, np.rint(extra[:, 3:6]*255).astype("u1")])
        seed = initialize(xyz, rgb)
        trained = pixels(fit(seed, train, epochs))
        np.save(out/f"wide{n}.npy", trained)
        report[f"wide{n}"] = dict(points=len(xyz), scores=score(initialize(xyz, trained), data))
        print(report[f"wide{n}"], flush=True)
    (out/"result.json").write_text(json.dumps(report, indent=2)+"\n", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT/"fastgs-wide")
    parser.add_argument("--epochs", type=int, default=32)
    args = parser.parse_args()
    run(args.out, args.epochs)
