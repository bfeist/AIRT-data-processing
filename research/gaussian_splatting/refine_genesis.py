"""Compare bounded geometry updates with a matched colour-only continuation."""
import argparse
import json
from pathlib import Path

import numpy as np
import torch

from fastgs_api import rasterize
from fit_genesis import DC, HELD, gpu, initialize, pixels, views
from hadley_scene import OUT
from visit import samples


def refine(seed, data, paired, move, epochs):
    model = [seed[0].clone(), *seed[1:4], seed[4].clone()]
    xyz, colour = model[0], model[4]
    delta = torch.zeros_like(xyz)
    # In the 11671 frame, one parameter is depth along a fixed ray. The
    # remaining two allow sub-pixel lateral corrections near the sample.
    rays = seed[0]/seed[0][:, 2:]
    opt = torch.optim.Adam([dict(params=[colour], lr=.012), dict(params=[delta], lr=.16)])
    for _ in range(epochs):
        delta.grad, colour.grad = torch.zeros_like(delta), torch.zeros_like(colour)
        for cam, target, mask in data.values():
            rgb, alpha = rasterize(model, cam)
            a = alpha.clamp_min(.98)
            valid = mask & (alpha >= .98)
            upstream = (2*(rgb/a-target)/a)*valid/(len(data)*target.numel())
            da = -(upstream*rgb).sum(0)/a
            dx, _, _, _, dc = rasterize(model, cam, (upstream, da))
            colour.grad.add_(dc)
            if move:
                delta.grad[:, :2].add_(dx[:, :2]*.001)
                delta.grad[:, 2].add_((dx*rays).sum(1)*.01)
        opt.step()
        colour.clamp_(-.5/DC, .5/DC)
        delta.clamp_(-1, 1)
        delta[~paired] = 0
        xyz.copy_(seed[0]+rays*(delta[:, 2:]*.01))
        xyz[:, :2].add_(delta[:, :2]*.001)
    if not torch.isfinite(delta).all() or not torch.isfinite(colour).all():
        raise ValueError("Non-finite optimization")
    return initialize(xyz.cpu().numpy(), pixels(model))


def compare(models, view):
    cam, target, mask = view
    renders = [rasterize(m, cam) for m in models]
    areas = [mask & (alpha >= .98) for _, alpha in renders]
    common = torch.stack(areas).all(0)
    new = areas[1] & ~areas[0]
    result = dict(common=int(common.sum()), covered=[int(a.sum()) for a in areas],
                  new=int(new.sum()), mae_255=[], new_mae_255=[])
    for i, (rgb, alpha) in enumerate(renders):
        error = ((rgb/alpha.clamp_min(.01)-target)*255).abs()
        result["mae_255"].append(round(error[:, common].mean().item(), 3))
        if i in (1, 2):
            result["new_mae_255"].append(round(error[:, new].mean().item(), 3))
    return result


def run(out):
    data = views(OUT/"station7/datasets/Genesis-static")
    train = {k: v for k, v in data.items() if k != HELD}
    xyz, rgb, flags, _, _ = samples(OUT/"genesis")
    seed = initialize(xyz, rgb)
    extra = np.load(out/"extra4.npy")
    xyz = np.vstack([xyz, extra[:, :3]])
    paired = gpu(np.r_[flags == 1, np.ones(len(extra))]).bool()
    wide = initialize(xyz, np.load(out/"wide4.npy"))
    control, moved = [refine(wide, train, paired, move, 32) for move in (False, True)]
    result = dict(order=["stereo", "wide4", "colour_continuation", "bounded_xyz"],
                  epochs=32, scores={k: compare([seed, wide, control, moved], v) for k, v in data.items()})
    result["shift_mm"] = np.percentile((moved[0]-wide[0]).norm(dim=1).cpu().numpy()*1000,
                                        [50, 95, 100]).round(4).tolist()
    np.savez_compressed(out/"refinement.npz", xyz=moved[0].cpu().numpy(),
                        colour=pixels(moved), control=pixels(control))
    print(result)
    (out/"refinement.json").write_text(json.dumps(result, indent=2)+"\n", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT/"fastgs-wide")
    run(parser.parse_args().out)
