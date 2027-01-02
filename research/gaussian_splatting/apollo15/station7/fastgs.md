# Genesis Rock from five camera positions

[Open the offline comparison](FastGS.html) · [Original before collection](../Genesis.html) · [Photos and masks](README.md) · [Training scores](result.json) · [Geometry trial](refinement.json)

The generated page and support archive stay out of Git. Restore both from
Britannia before running the packed viewer provenance check. From the repository
root in PowerShell, run the following to verify and copy missing files.

```powershell
$archive = 'N:/Projects/Apollo/Mission Data/Apollo 15/Processing records/Gaussian splatting/Genesis FastGS v0.3.0'
$dest = 'research/gaussian_splatting/apollo15/station7'
$hashes = @{
    'FastGS.html' = 'a5d65d44c5df0fb08ee1a3d075cca280c4ab2ad27c03bee5be03ec18c7748c46'
    'support.npz' = '25b86d4c10896f12b7a83dd841cc92f0df9138bf083cc0b352882cafbdce349f'
}
foreach ($name in $hashes.Keys) {
    $source = Join-Path $archive $name
    $target = Join-Path $dest $name
    if ((Get-FileHash -LiteralPath $source).Hash -ne $hashes[$name]) { throw $source }
    if (!(Test-Path -LiteralPath $target)) { Copy-Item -LiteralPath $source -Destination $target }
    if ((Get-FileHash -LiteralPath $target).Hash -ne $hashes[$name]) { throw $target }
}
```

![FastGS view from between Scott’s positions, with new coverage at the left and gaps in shadow](FastGS.jpg)

Drag sideways, scroll closer and use **Original** and **FastGS** without moving the camera. Select **Evidence** to see the additional matches in green. Blue marks original stereo, gold marks estimated depths and purple marks the tripod outline. **Stereo only** hides gold and purple. Dark background shows missing coverage.

FastGS combines five scans from different times. The original pair, 11670 and 11671, shows the site before collection. Three [masked photographs](genesis_masks.jpg) contribute later surface detail. Even with masks, shadows, tracks and changed ground can leak through. Only the original scene is a candidate for the earlier time. The scale and [gnomon discrepancy](../genesis.md) remain. No astronaut motion, TV projection or LRO registration is inferred here. See the [mission timeline](https://www.nasa.gov/wp-content/uploads/2023/04/sp-4029.pdf) on pp. 204–209 and the [exposure register](scans.tsv) for estimated times.

## What the extra photographs buy

The stereo seed has 339,688 points. Four views add 4,026 candidates and including 11674 adds another 2,809. The resulting 346,523 splats extend the left edge in patches. Gaps remain in the gnomon and rock shadows. Additional observations of the same ground improve some views and soften others.

We reserved 11674 from the first colour fits and extra depth search. The five-view COLMAP pose solution already uses its features, so this is an appearance test at a known pose. The initial stereo colour comes from the first pair. We compare unpremultiplied RGB where the photographic mask passes and rendered alpha reaches 0.98. Each fit uses 32 full passes with Adam and degree-zero colour. Scores include 8-bit colour quantization.

| Fit | Eligible pixels covered in 11674 | Mean absolute RGB error out of 255 | PSNR in dB |
| --- | ---: | ---: | ---: |
| Original stereo | 762,841 | 40.905 | 12.663 |
| 11670–71 | 762,841 | 38.569 | 13.164 |
| 11670–73 | 762,841 | 34.992 | 13.941 |
| 11670–73 with more depth matches | 767,897 | 34.852 | 13.967 |
| All five with more depth matches, in training | 781,110 | 28.195 | 15.768 |

The first three rows use identical pixels. The fourth covers 90.71% of the 846,568 eligible pixels, up from 90.11%. The 5,056 added pixels average 18.5 error. The fifth row measures fit only. On 11671 the four-view colour fit worsens error from 15.556 to 19.670. These figures support keeping both modes.

The [depth search](../../extend_genesis.py) checks undercovered pixels in pairs against 361 inverse-depth planes in the original frame. A 5 by 5 sample pattern must pass an eroded mask at its centre in each image. Peak normalized correlation must exceed 0.85 with a margin over alternatives. Reverse matches must return within a pixel and 15 estimated mm. This can still select repeat textures or moved material. The new matches need independent ground controls before merging with another camera group.

A further 32 passes tested moving paired points by up to 10 estimated mm along the depth axis with 1 mm lateral adjustments per axis. On 697,024 common pixels the colour-only continuation scored 34.170 against 34.049 with movement. Moving points reduced coverage from 767,897 to 704,274. The published comparison preserves the triangulated positions. In the geometry trial, `new_mae_255` covers only the two fixed extended fits in order.

## Local build and reproduction

We built the [LichtFeld Studio v0.3.0 FastGS rasterizer](https://github.com/MrNeRF/LichtFeld-Studio/tree/a145543988d47c5a848aa9d47ad83d29c46dd2cb/src/training/rasterization/fastgs) from source, including [forward and backward](https://raw.githubusercontent.com/MrNeRF/LichtFeld-Studio/v0.3.0/src/training/rasterization/fastgs/rasterization/include/rasterization_api.h). Credit to the LichtFeld Studio authors, GPL-3.0-or-later. The [build script](../../build_fastgs.py) checks the upstream Git blobs and compiles the unmodified rasterization units. A local allocator supplies per-frame scratch memory. The [Python API](../../fastgs_api.py) passes CUDA tensors to a C bridge. A replay of each forward pass provides the backward buffers. The training loop, masks, stereo expansion and PyTorch optimizer are local research code. This build excludes the desktop application and its automated training strategies.

Tested on Windows with VS 2022 Build Tools, MSVC 14.44, Windows SDK 10.0.26100.0, CUDA 12.8, CUDA PyTorch and an RTX 4090. The build uses the default VS Build Tools location and CUDA_PATH. Restore [the stereo seed](../../README.md#run-locally), [Genesis-static](README.md#reproduce) and the five staged scans first. Run from the repository root. GPU sums may vary slightly between runs.

```powershell
uv run python research/gaussian_splatting/build_fastgs.py
uv run python research/gaussian_splatting/fastgs_api.py
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/fit_genesis.py
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/refine_genesis.py
uv run --with pycolmap==4.2.1 python research/gaussian_splatting/fastgs_visit.py
uv run python -m pytest -q tests/test_fastgs_genesis.py
```

The centre-pixel derivative was 0.20622784 against a finite difference of 0.20622760. The offline viewer uses the approximate CPU renderer. The movie uses the compiled GPU renderer. A Node harness with simulated controls exercised switching, filters, photos, movement and reset. Browser interaction remains unverified.

The [support archive](support.npz) records original rectified pixels, evidence flags, original and trained RGB, and an extra row per new point. Extra columns give XYZ, initial RGB in 0–1, first and second image x/y in COLMAP coordinates, forward correlation and both frame numbers. The first 4,026 extra rows exclude 11674. Flag 5 identifies added points. The output folder is `.local/gaussian_splatting/fastgs-wide`. The PLY, 240-frame silent movie, support data and trial arrays were archived and hash-checked in `N:/Projects/Apollo/Mission Data/Apollo 15/Processing records/Gaussian splatting/Genesis FastGS v0.3.0/`. The compiled library stays in `.local/lf`.
