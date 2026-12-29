"""Verified, uncompressed final ZIPs on O: and complete working deliveries on D:."""
import hashlib
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
import zipfile

from tape_metadata import encoded, put, read

ARCHIVE = Path("O:/30-track-audio")
WORKING = Path("D:/")


def working_root(destination):
    """Use the two-drive layout only at the production archive."""
    if (not re.fullmatch(r"Apollo_\d{2}_30-Track", destination.name)
            or destination.name == "Apollo_15_30-Track"
            or destination.parent.resolve() != ARCHIVE.resolve()):
        return None
    root = WORKING / destination.name / "final"
    if root.resolve() != root.absolute():
        raise ValueError(f"Redirected working delivery {root}")
    return root


def files(receipt):
    entries = dict(receipt["files"])
    if entries.keys() & receipt["delivery_receipts"].keys():
        raise ValueError("Duplicate delivery receipt")
    entries.update(receipt["delivery_receipts"])
    for key in entries:
        parts = PurePosixPath(key).parts
        if (len(parts) not in (1, 2) or (len(parts) == 2 and not re.fullmatch(r"CH\d\d", parts[0]))
                or not re.fullmatch(r"[\w. -]+", parts[-1]) or parts[-1] in (".", "..")
                or "/".join(parts) != key):
            raise ValueError(f"Unsafe delivery member {key}")
    return entries


def local_index(tape):
    return tape.processing / "jobs" / tape.name / "final_zip.json"


def _inspect(path, working, receipt, *, verify, status=None):
    """Check exact inventory on startup. Stream every member before publication and cleanup."""
    expected = files(receipt)
    index = {}
    name = receipt["final"]
    if path.resolve() != path.absolute() or (working and working.resolve() != working.absolute()):
        raise ValueError(f"Redirected delivery for {name}")
    if path.stem != name or (working and working.name != name):
        raise ValueError("Wrong working tape")
    try:
        with zipfile.ZipFile(path) as archive:
            if len(archive.infolist()) != len(expected):
                raise ValueError(f"Wrong member count in {path}")
            for number, (key, sha) in enumerate(expected.items(), 1):
                member = archive.getinfo(f"{name}/{key}")
                if (member.compress_type != zipfile.ZIP_STORED or member.flag_bits & 1
                        or member.file_size != member.compress_size):
                    raise ValueError(f"Wrong ZIP method or size for {member.filename}")
                if working:
                    source = working / key
                    if source.resolve() != source.absolute() or source.stat().st_size != member.file_size:
                        raise ValueError(f"Wrong working path or size for {source}")
                if verify or key == "channels.tsv":
                    if status:
                        status.progress(number-1, len(expected), key, unit="files")
                    with archive.open(member) as stream:
                        if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
                            raise ValueError(f"ZIP verification failed for {member.filename}")
                index[key] = [member.file_size, member.CRC]
    except (KeyError, zipfile.BadZipFile) as exc:
        raise ValueError(f"Invalid delivery ZIP {path}") from exc
    return dict(tape=name, method="ZIP_STORED", size=path.stat().st_size, members=index)


def inventory(destination, target, local, receipt):
    """Read the archive itself for scheduling, even with the working drive offline."""
    marker = target.path / "final_zip.json"
    saved = local_index(local)
    records = [p for p in (marker, saved) if p.is_file()]
    if not records:
        return None
    path = destination.resolve() / "final" / (target.name + ".zip")
    index = _inspect(path, None, receipt, verify=False)
    for record in records:
        if read(record) != index:
            raise ValueError(f"Changed delivery ZIP {path} against {record}")
    # A supplemental ZIP beside a legacy loose delivery has only a local
    # index. Continue checking the loose tree until its explicit migration.
    return index if marker in records else None


def publish(destination, target, working, receipt, status=None):
    """Publish once. Never overwrite a different delivery, even on interrupted runs."""
    path = destination.resolve() / "final" / (target.name + ".zip")
    if (path.resolve() != path.absolute() or working != working_root(destination) / target.name
            or target.name != receipt["final"]):
        raise ValueError("Wrong ZIP destination")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        if status:
            status.stage("Store final ZIP")
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            pending = Path(tmp) / path.name
            expected = files(receipt)
            with zipfile.ZipFile(pending, "x", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
                for number, key in enumerate(expected):
                    source = working / key
                    if source.resolve() != source.absolute() or not source.is_file():
                        raise ValueError(f"Missing or redirected working file {source}")
                    if status:
                        status.progress(number, len(expected), key, unit="files")
                    info = zipfile.ZipInfo.from_file(source, f"{target.name}/{key}")
                    info.compress_type = zipfile.ZIP_STORED
                    with source.open("rb") as src, archive.open(info, "w") as out:
                        shutil.copyfileobj(src, out, length=4 * 1024 * 1024)
            if status:
                status.stage("Verify final ZIP")
            index = _inspect(pending, working, receipt, verify=True, status=status)
            if path.exists():
                raise ValueError(f"Concurrent publication {path}")
            pending.rename(path)
    else:
        index = _inspect(path, working, receipt, verify=True, status=status)
    put(target.path / "final_zip.json", encoded(index))


def delivered(destination, target, receipt, *, verify=False, status=None, local=None):
    """Resolve existing loose archives too, without silently ignoring a missing ZIP."""
    marker = target.path / "final_zip.json"
    if not marker.is_file():
        return destination / "final" / target.name
    root = working_root(destination)
    if root is None:
        raise ValueError("Missing working delivery location")
    working = root / target.name
    path = destination.resolve() / "final" / (target.name + ".zip")
    index = _inspect(path, working, receipt, verify=verify, status=status)
    if index != read(marker):
        raise ValueError(f"Changed delivery ZIP {path}")
    if verify and local is not None:
        put(local_index(local), encoded(index))
    return working
