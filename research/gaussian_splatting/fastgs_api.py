"""Degree-zero LichtFeld FastGS on CUDA tensors, default stream only."""
import ctypes as ct
from functools import lru_cache
import os

import torch

from build_fastgs import BUILD


@lru_cache
def library():
    with os.add_dll_directory(os.path.join(os.environ["CUDA_PATH"], "bin")):
        dll = ct.CDLL(str(BUILD / "fastgs.dll"))
    dll.rasterize.argtypes = [ct.c_int]*3 + [ct.c_float]*4 + [ct.POINTER(ct.c_void_p), ct.c_int]
    dll.rasterize.restype = ct.c_char_p
    return dll


def rasterize(model, camera, upstream=None):
    """Return premultiplied CHW RGB and HW alpha, or gradients by replay."""
    xyz, log_sigma, quaternion, logit, sh0 = model
    w2c, center, w, h, fx, fy, cx, cy = camera
    n = len(xyz)
    shapes = [(n, 3), (n, 3), (n, 4), (n,), (n, 3), (4, 4), (3,)]
    if min(n, w, h, fx, fy) <= 0 or torch.cuda.current_stream() != torch.cuda.default_stream():
        raise ValueError("Invalid raster dimensions or stream")
    tensors = [*model, w2c, center]
    shapes.extend([(3, h, w), (h, w)])
    outputs = [xyz.new_zeros(s) for s in shapes[-2:]]
    tensors.extend(outputs)
    if upstream is not None:
        if len(upstream) != 2:
            raise ValueError("Expected RGB and alpha adjoints")
        outputs = [torch.zeros_like(t) for t in model]
        tensors.extend([*upstream, *outputs])
        shapes.extend(shapes[-2:] + shapes[:5])
    for t, shape in zip(tensors, shapes, strict=True):
        if (t.shape != shape or t.dtype != torch.float32 or not t.is_contiguous()
                or not t.is_cuda or t.device.index != torch.cuda.current_device()):
            raise ValueError(f"Expected contiguous CUDA float32 {shape}, got {t.shape} {t.device} {t.dtype}")
    pointers = (ct.c_void_p * len(tensors))(*(t.data_ptr() for t in tensors))
    error = library().rasterize(n, w, h, fx, fy, cx, cy, pointers, upstream is not None)
    if error:
        raise RuntimeError(error.decode(errors="replace"))
    return outputs


def check():
    """Check the pixel convention and SH derivative against a central difference."""
    def gpu(data):
        return torch.tensor(data, dtype=torch.float32, device="cuda")

    model = [gpu([[0, 0, 2]]), gpu([[-3]*3]), gpu([[1, 0, 0, 0]]), gpu([1]), gpu([[0]*3])]
    camera = (torch.eye(4, device="cuda"), gpu([0]*3), 64, 48, 80., 80., 25.5, 21.5)
    rgb, alpha = rasterize(model, camera)
    assert int(alpha.argmax()) == 21*64 + 25
    assert torch.allclose(rgb, alpha[None]*.5, atol=1e-5)
    g = torch.zeros_like(rgb)
    g[0, 21, 25] = 1
    grads = rasterize(model, camera, (g, torch.zeros_like(alpha)))
    analytic = grads[4][0, 0].item()
    values = []
    for x in (-.01, .01):
        model[4][0, 0] = x
        values.append(rasterize(model, camera)[0][0, 21, 25].item())
    numeric = (values[1] - values[0])/.02
    if abs(analytic - numeric) > 1e-4 or numeric < .1:
        raise ValueError((analytic, numeric))
    return dict(analytic=analytic, finite_difference=numeric)


if __name__ == "__main__":
    print(check())
