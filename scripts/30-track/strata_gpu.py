"""Coordinate the production 30-track GPU with the local Strata Desktop runtime."""
from contextlib import contextmanager, ExitStack
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.parse import urlsplit


class HandoffError(RuntimeError):
    """A diagnostic safe to print in the stage log."""


def transition(request, instance, model, load, *, deadline):
    """Confirm identity, wait for idle admission, and verify the actual engine state."""
    def state():
        telemetry = request("GET", "/v1/telemetry")
        if (telemetry["instance"]["id"] != instance or telemetry["model"]["id"] != model
                or type(telemetry["model"]["loaded"]) is not bool):
            raise HandoffError("Strata instance or model changed")
        return telemetry["model"]["loaded"]

    if state() == load:
        return "ready" if load else "already unloaded"
    action = "load" if load else "unload"
    while True:
        status = request("GET", "/v1/status")
        if status["service"] != "strata" or status["model"] != model or not status["auto_load"]:
            raise HandoffError("Expected the restartable Strata model")
        if not status["activity"]["in_flight"]:
            if state() == load:
                break
            try:
                request("POST", "/v1/" + action, {"model": model})
                break
            except BlockingIOError:
                pass  # Another request arrived after the idle check.
        if time.monotonic() >= deadline:
            raise HandoffError("Strata is busy. Its pending requests were left intact")
        time.sleep(1)
    if state() != load:
        raise HandoffError("Strata did not confirm " + action)
    return "loaded" if load else "unloaded"


def managed(root, profile, model, load):
    # Run in Strata's bundled interpreter. The installed client uses its own
    # profile for authentication. No key enters a job file, argv or stdout.
    sys.path.insert(0, root)
    from strata_control import profiles, readiness, runtime

    owner = runtime.status(profile)
    if owner.get("state") == "stopped" and not load:
        return "profile stopped"
    if not (owner.get("state") == "ready" and owner.get("api_identity_verified")
            and owner.get("launch_attested")):
        raise HandoffError("Start the Strata Desktop profile " + profile)
    url = urlsplit(owner["api_url"])
    if url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port:
        raise HandoffError("Expected a loopback Strata runtime")
    path, _, revision = profiles.resolve(profile)
    if revision != owner["profile_revision"]:
        raise HandoffError("Strata profile changed since startup")
    credential = readiness._credential(path.read_bytes())

    def request(method, route, body=None):
        try:
            return readiness._request(url.hostname, url.port, method, route, credential,
                                      180 if body else 10, body)
        except readiness.ReadinessError as exc:
            if str(exc) == "probe_http_409":
                raise BlockingIOError from None
            raise

    return transition(request, owner["instance_id"], model, load, deadline=time.monotonic() + 120)


def switch(load):
    import channelid_llm as llm

    launcher = shutil.which("strata.cmd")
    if not launcher:
        raise RuntimeError("Strata Terminal is missing from PATH")
    root = Path(launcher).resolve().parent.parent
    profile = os.environ.get("AIRT_STRATA_PROFILE", "app-1")
    action = "load" if load else "unload"
    command = [str(root / "python/python.exe"), "-I", str(Path(__file__).resolve()),
               str(root), profile, llm.model_id(), action]
    try:
        result = subprocess.run(command, capture_output=True, timeout=330, text=True,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Strata {action} timed out. Check the local runtime") from None
    if result.returncode:
        raise RuntimeError(f"Strata {action} failed for {profile}. " + result.stdout.strip())
    if load:
        llm.probe()  # Confirm that the inference gateway also sees the model.
    return result.stdout.strip()


@contextmanager
def gpu(tape, status, *, load):
    from flutter_plan_store import planning_lock
    from mission_process import check_drain
    from tape_metadata import ROOT

    if tape.base.parent != ROOT:
        yield  # Isolated workspaces do not manage the production workstation.
        return
    label = "10 Strata" if load else "06 Whisper"
    if status:
        status.stage(label + " waiting for GPU")
    with ExitStack() as stack:
        while True:
            check_drain()
            try:
                stack.enter_context(planning_lock(tape.processing.parent / "strata-whisper-gpu"))
                break
            except ValueError as exc:
                if not str(exc).startswith("Another planner"):
                    raise
                time.sleep(1)
        if status:
            status.stage(label + (" loading model" if load else " unloading Strata"))
        print(f"{label} · Strata {switch(load)}", flush=True)
        check_drain()
        yield


if __name__ == "__main__":
    _, root, profile, model, action = sys.argv
    try:
        if action not in ("load", "unload"):
            raise ValueError("Invalid Strata operation")
        print(managed(root, profile, model, action == "load"))
    except Exception as exc:
        # Only our own diagnostics cross the interpreter boundary.
        print(str(exc) if isinstance(exc, HandoffError) else type(exc).__name__)
        sys.exit(1)
