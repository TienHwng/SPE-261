"""Small OS helpers: 1 ms timer, CPU pinning, process CPU time, core count.

Written for Windows (the team's machines). The Linux branches are best effort.
"""
from __future__ import annotations

import ctypes
import functools
import os
import subprocess
import sys

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    _kernel32.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
    _kernel32.SetProcessAffinityMask.restype = wintypes.BOOL
    _kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    _kernel32.GetProcessTimes.restype = wintypes.BOOL


def use_1ms_timer() -> bool:
    """Ask Windows for 1 ms timer resolution.

    Without this, asyncio.sleep, time.sleep and Java's Thread.sleep are rounded
    up to the 15.6 ms system tick, which would swamp a 100 ms I/O wait with
    noise. Windows 11 applies it per process, so every server and the load
    generator must call it.
    """
    if not IS_WINDOWS:
        return False
    return ctypes.WinDLL("winmm").timeBeginPeriod(1) == 0


def pin_process(process_handle: int | None, logical_cpus: list[int]) -> None:
    """Pin a process to the given logical CPUs. None means the current process.

    On Windows `process_handle` is Popen._handle; on Linux it is a pid.
    """
    if IS_WINDOWS:
        handle = _kernel32.GetCurrentProcess() if process_handle is None else int(process_handle)
        mask = 0
        for cpu in logical_cpus:
            mask |= 1 << cpu
        if not _kernel32.SetProcessAffinityMask(handle, mask):
            raise OSError(ctypes.get_last_error(), "SetProcessAffinityMask failed")
    else:
        os.sched_setaffinity(0 if process_handle is None else process_handle, logical_cpus)


def get_process_cpu_s(process_handle: int) -> float:
    """User + kernel CPU seconds used so far by another process (all threads)."""
    if not IS_WINDOWS:
        raise NotImplementedError("process CPU time is only implemented for Windows")
    created, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
    ok = _kernel32.GetProcessTimes(int(process_handle), ctypes.byref(created), ctypes.byref(exited),
                                   ctypes.byref(kernel), ctypes.byref(user))
    if not ok:
        raise OSError(ctypes.get_last_error(), "GetProcessTimes failed")
    total_100ns = 0
    for t in (kernel, user):
        total_100ns += (t.dwHighDateTime << 32) | t.dwLowDateTime
    return total_100ns / 1e7


@functools.cache  # asks PowerShell, which takes ~0.5 s
def count_physical_cores() -> int:
    if IS_WINDOWS:
        command = "(Get-CimInstance Win32_Processor | Measure-Object NumberOfCores -Sum).Sum"
        out = subprocess.run(["powershell", "-NoProfile", "-Command", command],
                             capture_output=True, text=True, check=True).stdout
        return int(out.strip())
    return len(os.sched_getaffinity(0))  # rough: counts logical CPUs


def logical_cpus_of_cores(core_indexes: list[int]) -> list[int]:
    """One logical CPU per physical core, so two of our threads never share a core.

    With hyper-threading Windows numbers the two siblings of core i as 2i and 2i+1.
    """
    logical_count = os.cpu_count() or 1
    has_hyperthreading = logical_count == 2 * count_physical_cores()
    if has_hyperthreading:
        return [2 * i for i in core_indexes]
    return list(core_indexes)
