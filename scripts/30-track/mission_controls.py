"""Session-specific keyboard commands and the in-process mission display."""
import os
from pathlib import Path
import re
import sys
import time
from uuid import uuid4

from tape_metadata import ROOT, put, read


KEYS = {"[": "local-down", "]": "local-up", "-": "remote-down", "+": "remote-up", "s": "drain"}


def request_resume(processing, names):
    """Send a one-shot request to the current rolling owner, never a future run."""
    state = read(processing / "mission.json")
    session = state.get("resume_session")
    if (state["mission"] != processing.name or not session or not re.fullmatch("[a-f0-9]{32}", session)
            or time.time() - state["updated"] > 45):
        raise ValueError("No live rolling scheduler accepting resume requests. Check the runner version and status.")
    names = list(dict.fromkeys(names))
    for name in names:
        if state["tapes"].get(name, {}).get("state") not in ("held", "failed"):
            raise ValueError(f"Expected a held or failed tape in {processing.name}: {name}")
    folder = processing / "controls" / session
    put(folder / f"{time.time_ns()}-{uuid4().hex}.resume", "\n".join(names).encode())
    print("Requested receipt check for", ", ".join(names))


def resume_requests(processing, session):
    for path in sorted((processing / "controls" / session).glob("*.resume")):
        try:
            if not re.fullmatch(r"\d+-[a-f0-9]{32}\.resume", path.name) or path.resolve() != path.absolute():
                continue
            names = path.read_bytes().splitlines()
            path.unlink()
        except OSError:
            continue
        for name in names:
            if name.isascii():
                yield name.decode()


def request(root, state, key):
    session = state.get("control_session")
    if key == "=":
        key = "+"
    if (key not in KEYS or not session or not re.fullmatch("[a-f0-9]{32}", session)
            or not re.fullmatch(r"Apollo_\d{2}", state["mission"])
            or time.time() - state["updated"] > 45 or state["state"] != "running"):
        return False
    folder = root / "_processing" / state["mission"] / "controls" / session
    put(folder / f"{time.time_ns()}-{uuid4().hex}.cmd", KEYS[key].encode())
    return True


def commands(processing, session):
    folder = processing / "controls" / session
    actions = {value.encode(): key for key, value in KEYS.items()}
    for path in sorted(folder.glob("*.cmd")):
        if not re.fullmatch(r"\d+-[a-f0-9]{32}\.cmd", path.name) or path.resolve() != path.absolute():
            continue
        try:
            key = actions.get(path.read_bytes())
            path.unlink()
        except OSError:
            continue
        if key:
            yield key


def targets(local, remote, *, allow_idle=False):
    """Apply a complete atomic pair or retain the last valid limits."""
    path = os.environ.get("AIRT_BATCH_LIMITS")
    if path:
        try:
            pair = read(Path(path))
            a, b = pair["local"], pair["genus"]
            if type(a) is type(b) is int and int(not allow_idle) <= a <= 16 and 0 <= b <= 16:
                return a, b
        except (OSError, ValueError, TypeError, KeyError):
            pass
    return local, remote


class Panel:
    def __init__(self, number):
        import dashboard

        self.dashboard = dashboard
        self.ops = dashboard.Operations(dashboard.Monitor([], [], ROOT, Path("O:/30-track-audio")), number)
        self.console = dashboard.Console(legacy_windows=False)
        self.ascii = "utf" not in (sys.stdout.encoding or "").lower()
        self.size = None
        self.console.show_cursor(False)

    def draw(self, refresh):
        key = self.dashboard.keystroke()
        if key == "q":
            return False
        if key and self.ops.state and not request(ROOT, self.ops.state, key):
            self.ops.nav.key(key, self.ops.state)
        size = os.get_terminal_size(sys.stdout.fileno())
        if refresh or key or size != self.size:
            self.size = size
            if not self.ops.nav.paused or key == "r":
                self.ops.refresh()
            self.console.width = max(1, size.columns - 1)
            frame = self.ops.display(self.console.width, size.lines, self.ascii)
            with self.console.capture() as output:
                self.console.print(frame)
            self.dashboard.write_frame(sys.stdout, output.get().splitlines()[:size.lines])
        return True

    def close(self):
        self.console.show_cursor(True)
        print()
