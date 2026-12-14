"""Contain each stage and its process pools in a separate interrupt domain."""

import os
from pathlib import Path
import signal
import subprocess
import sys


DRAINED = 75


class Drained(Exception):
    """The stage left unassigned work for a later mission run."""


def draining():
    path = os.environ.get("AIRT_STAGE_DRAIN")
    return bool(path and Path(path).exists())


def check_drain():
    if draining():
        raise Drained()


class WindowsJob:
    """Use a non-inheritable kill-on-close Job so a crashed owner leaves no pool."""

    def __init__(self):
        import ctypes as c
        from ctypes import wintypes as w

        class Limits(c.Structure):
            _fields_ = [
                ("process_time", c.c_int64), ("job_time", c.c_int64), ("flags", w.DWORD),
                ("min_set", c.c_size_t), ("max_set", c.c_size_t), ("active", w.DWORD),
                ("affinity", c.c_size_t), ("priority", w.DWORD), ("scheduling", w.DWORD),
            ]

        class Extended(c.Structure):
            _fields_ = [("basic", Limits), ("io", c.c_uint64 * 6), ("memory", c.c_size_t * 4)]

        kernel = c.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.restype = w.HANDLE
        kernel.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, w.LPVOID, w.DWORD]
        kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        kernel.CloseHandle.argtypes = [w.HANDLE]
        self.kernel = kernel
        self.handle = kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise c.WinError(c.get_last_error())
        limits = Extended()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not kernel.SetInformationJobObject(self.handle, 9, c.byref(limits), c.sizeof(limits)):
            error = c.WinError(c.get_last_error())
            self.close()
            raise error

    def assign(self, process):
        import ctypes as c
        if not self.kernel.AssignProcessToJobObject(self.handle, int(process._handle)):
            raise c.WinError(c.get_last_error())

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


class Stage:
    def __init__(self, command, env, log):
        self.job = WindowsJob() if os.name == "nt" else None
        self.process = None
        self.marker = log.with_suffix(".drain").resolve()
        self.drain_sent = False
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open("xb") as stream:
                self.process = subprocess.Popen(
                    [sys.executable, "-u", str(Path(__file__).resolve()), *command],
                    env=dict(env, AIRT_STAGE_DRAIN=str(self.marker)),
                    stdout=stream, stderr=subprocess.STDOUT, stdin=subprocess.PIPE,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if self.job else 0,
                    start_new_session=not self.job,
                )
            if self.job:
                self.job.assign(self.process)
            # The child cannot start work before it belongs to the job.
            with self.process.stdin as pipe:
                pipe.write(b"1")
        except BaseException:
            if self.process:
                self.process.kill()
                self.process.wait()
            if self.job:
                self.job.close()
            raise

    def drain(self):
        if not self.drain_sent:
            self.marker.touch()
            self.drain_sent = True

    def poll(self):
        code = self.process.poll()
        if code is not None and self.job:
            self.job.close()
        return code

    def stop(self):
        if self.job:
            self.job.close()
        elif self.process.poll() is None:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        self.process.wait()


if __name__ == "__main__":
    import runpy

    if sys.stdin.buffer.read(1) != b"1":
        sys.exit(1)
    sys.argv = sys.argv[1:]
    runpy.run_path(sys.argv[0], run_name="__main__")
