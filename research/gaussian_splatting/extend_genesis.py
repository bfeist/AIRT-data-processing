"""Test new local surface support with reciprocal, masked patch matches."""

import torch
import torch.nn.functional as nn

from fastgs_api import rasterize


def rays(camera, uv):
    matrix, _, _, _, fx, fy, cx, cy = camera
    return torch.stack(((uv[..., 0]-cx)/fx, (uv[..., 1]-cy)/fy,
                        torch.ones_like(uv[..., 0])), -1) @ matrix[:3, :3]


def project(camera, xyz):
    matrix, center, _, _, fx, fy, cx, cy = camera
    x, y, z = ((xyz-center) @ matrix[:3, :3].T).unbind(-1)
    return torch.stack((x*fx/z+cx, y*fy/z+cy), -1)


def patches(view):
    camera, image, mask = view
    # A patch is usable only if its entire neighbourhood passes the mask.
    valid = nn.avg_pool2d(mask.float()[None], 17, 1, 8)[0] >= .9999
    return camera, image.mean(0)[None, None], valid


def sample(src, uv):
    _, img, valid = src
    grid = 2*uv/valid.shape[0]-1
    values = nn.grid_sample(img, grid.reshape(1, -1, grid.size(-2), 2), align_corners=False)
    gray = values.reshape(grid.shape[:-1])
    diff = gray-gray.mean(-1, keepdim=True)
    return nn.normalize(diff, dim=-1, eps=.04)


def eligible(src, uv):
    size = src[2].shape[0]
    x, y = uv.long().clamp(0, size-1).unbind(-1)
    return src[2][y, x]


def match(src, dst, uv):
    """Correlate a 5 by 5 pattern on frontoparallel planes in the 11671 frame."""
    planes = torch.linspace(.22, .76, 361, device=uv.device)
    delta = torch.arange(-6, 7, 3, device=uv.device)
    window = uv[:, None, :] + torch.cartesian_prod(delta, delta)
    ref = sample(src, window)
    center = src[0][1]
    d = rays(src[0], window)
    d = d/d[..., 2:]
    dist = planes.reciprocal()-center[2]
    xyz = center + d[:, None]*dist[None, :, None, None]
    projected = project(dst[0], xyz)
    coords = projected[:, :, 12]
    corr = (sample(dst, projected)*ref[:, None]).sum(-1)
    corr.masked_fill_(~eligible(dst, coords), -1)
    peak, index = corr.max(1)
    separate = (planes[None]-planes[index, None]).abs() > .02
    runner = torch.where(separate, corr, -1.).amax(1)
    good = (peak > .85) & (peak-runner > .08) & (index > 0) & (index < len(planes)-1)
    i = torch.arange(len(index), device=index.device)
    return good, coords[i, index], xyz[i, index, 12], peak


def extend(seed, data, pairs):
    # Sample new areas in the first camera. Never grow the cloud using a lone ray.
    prepared = {k: patches(v) for k, v in data.items()}
    blocks = []
    for a, b in pairs:
        first, second = prepared[a], prepared[b]
        model = list(seed)
        if blocks:
            extra = torch.cat(blocks)[:, :3]
            n = len(extra)
            model = [torch.cat((t, t[:1].expand(n, *t.shape[1:]))) for t in seed]
            model[0][-n:] = extra
            model[1][-n:] = (extra[:, 2:]*1.65/first[0][4]).log()
        _, opacity = rasterize(model, first[0])
        y, x = torch.where((first[2] & (opacity < .3))[::2, ::2])
        candidates = torch.stack((x, y), -1)*2+.5
        count = 0
        for uv in candidates.split(1024):
            if not len(uv):
                continue
            good, other, xyz, peak = match(first, second, uv)
            uv, other, xyz, peak = uv[good], other[good], xyz[good], peak[good]
            if not len(uv):
                continue
            reverse, back, point, _ = match(second, first, other)
            keep = reverse & ((back-uv).norm(dim=-1) < 1.) & ((point-xyz).norm(dim=-1) < .015)
            rgb = data[a][1][:, uv[:, 1].long(), uv[:, 0].long()].T
            row = torch.cat((xyz, rgb, uv, other, peak[:, None],
                             torch.full_like(peak[:, None], a), torch.full_like(peak[:, None], b)), 1)
            if keep.any():
                blocks.append(row[keep])
                count += int(keep.sum())
        print("Extension", a, b, len(candidates), count, flush=True)
    return torch.cat(blocks).cpu().numpy()
