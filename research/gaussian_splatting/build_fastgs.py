"""Build the LichtFeld training rasterizer for the local NVIDIA card on Windows."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1
import json
import os
from pathlib import Path
import subprocess
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / ".local/lf"
REPO = "MrNeRF/LichtFeld-Studio"
REV = "a145543988d47c5a848aa9d47ad83d29c46dd2cb"  # v0.3.0
PREFIX = "src/training/rasterization/fastgs/"


def fetch():
    BUILD.mkdir(exist_ok=True, parents=True)
    index = BUILD / f"{REV}.json"
    if not index.exists():
        with urlopen(f"https://api.github.com/repos/{REPO}/git/trees/{REV}?recursive=1", timeout=45) as req:
            index.write_bytes(req.read())
    tree = json.loads(index.read_bytes())
    assert tree["sha"] == REV and not tree["truncated"]

    def source(item):
        rel = item["path"].removeprefix(PREFIX)
        if not rel.startswith(("rasterization/", "utils/")) or item["type"] != "blob":
            return
        dst = BUILD / REV / rel
        if not dst.resolve().is_relative_to((BUILD / REV).resolve()):
            raise ValueError(rel)
        dst.parent.mkdir(exist_ok=True, parents=True)
        if dst.exists():
            data = dst.read_bytes()
        else:
            with urlopen(f"https://raw.githubusercontent.com/{REPO}/{REV}/{item['path']}", timeout=45) as req:
                data = req.read()
        if sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != item["sha"]:
            raise ValueError(f"Unexpected source bytes for {rel}")
        if not dst.exists():
            dst.write_bytes(data)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(source, (i for i in tree["tree"] if i["path"].startswith(PREFIX))))


def compile_library():
    import torch

    base = Path(os.environ["ProgramFiles(x86)"])
    vs = base / "Microsoft Visual Studio/2022/BuildTools"
    vc = max((vs / "VC/Tools/MSVC").glob("14.*"))
    sdk = base / "Windows Kits/10"
    version = max((sdk / "Include").glob("10.*")).name
    cuda = Path(os.environ["CUDA_PATH"])
    env = dict(os.environ, VSCMD_VER="17.0", VSCMD_ARG_TGT_ARCH="x64",
               VSINSTALLDIR=str(vs) + "\\")
    env["PATH"] = f"{vc}/bin/Hostx64/x64;{sdk}/bin/{version}/x64;{env['PATH']}"
    env["INCLUDE"] = ";".join([f"{vc}/include"] + [f"{sdk}/Include/{version}/{p}"
                                                   for p in ("ucrt", "shared", "um", "winrt")])
    env["LIB"] = f"{vc}/lib/x64;{sdk}/Lib/{version}/ucrt/x64;{sdk}/Lib/{version}/um/x64"
    arch = "sm_%d%d" % torch.cuda.get_device_capability()
    src = BUILD / REV
    wrapper = Path(__file__).resolve().parent / "fastgs"
    nvcc = str(cuda / "bin/nvcc.exe")

    def run(args, name):
        log = BUILD / (name + ".log")
        with log.open("wb") as f:
            p = subprocess.run(args, cwd=BUILD, env=env, stdout=f, stderr=subprocess.STDOUT,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        if p.returncode:
            raise RuntimeError(log.read_text(errors="replace")[-3000:])

    def compile_file(path):
        obj = path.stem + ".obj"
        run([nvcc, "--use-local-env", "-arch=" + arch, "--std=c++20", "-O3",
             "--use_fast_math", "--expt-relaxed-constexpr", "-Xcompiler=/MD,/utf-8",
             "-I" + str(wrapper), "-I" + str(src / "utils"),
             "-I" + str(src / "rasterization/include"), "-c", str(path), "-o", obj], path.stem)
        return obj

    with ThreadPoolExecutor(4) as pool:
        units = [src / "rasterization/src" / name for name in
                 ("forward.cu", "backward.cu", "rasterization_api.cu")]
        objects = list(pool.map(compile_file, units + [wrapper / "bridge.cu"]))
    run([str(vc / "bin/Hostx64/x64/link.exe"), "/DLL", "/OUT:fastgs.dll", *objects,
         str(cuda / "lib/x64/cudart.lib")], "link")
    print(REV, arch, BUILD / "fastgs.dll")


if __name__ == "__main__":
    fetch()
    compile_library()
