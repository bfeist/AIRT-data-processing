"""Standalone read-only probe run over the dashboard's existing SSH connection."""
import json
import os
from pathlib import Path


def cursors(root):
    result = {}
    for folder in root.glob("job.*/hints/*/CH??"):
        job = folder.parents[2]
        key = folder.relative_to(job / "hints")
        checkpoint = job / "work" / key / "checkpoint.json"
        partial = folder / "cleanup.partial"
        try:
            if checkpoint.is_file():
                phase, path = "render", checkpoint
                cursor = json.loads(path.read_bytes())["cursor"]
            elif partial.is_file():
                phase, path = "scan", partial
                with path.open("rb") as stream:
                    stream.seek(max(0, path.stat().st_size - 256 * 1024))
                    lines = stream.read(256 * 1024).split(b"\n")
                cursor = json.loads(lines[-2])["start_frame"] + 30 * 8000
            else:
                continue
            stamp = path.stat().st_mtime
            name = key.as_posix()
            if name not in result or stamp > result[name][0]:
                result[name] = (stamp, phase, cursor)
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            continue  # The worker may publish or remove its directory at any time.
    return result


def worker_pids(root):
    """Match the compute process, excluding the SSH lease watcher and uv."""
    result = {}
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            job = Path(os.readlink(proc / "cwd"))
            if job.parent != root or not job.name.startswith("job."):
                continue
            if (proc / "comm").read_text().strip() != "python":
                continue
            for folder in job.glob("hints/*/CH??"):
                result[folder.relative_to(job / "hints").as_posix()] = int(proc.name)
        except OSError:
            continue
    return result


if __name__ == "__main__":
    root = Path.home() / ".local/share/airt"
    print(json.dumps(dict(denoise=cursors(root), pids=worker_pids(root))))
