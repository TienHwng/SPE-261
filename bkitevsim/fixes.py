"""IS_FIXED flag: run the instructor's original bkitevsim code or the team's bug fixes.

    IS_FIXED = False  -> instructor's original code (default)
    IS_FIXED = True   -> team's fixes

Set the flag BEFORE building the simulation (later ones win):
    1. environment variable:  IS_FIXED=1 uv run python -m <module>
    2. in code, before creating Simulation / BkSysCoEventLoop / dispatchers / queues:
           from bkitevsim import fixes
           fixes.set_fixed(True)

How the framework uses it
-------------------------
The instructor's code is kept line for line. Every buggy method starts with a
two-line switch marked `# [IS_FIXED]` that forwards to a `_..._fixed` twin when
the flag is on; with the flag off the original body runs unchanged
(`grep -rn "\\[IS_FIXED\\]" bkitevsim` lists every switch).

Objects read the flag ONCE, when they are constructed (BkSysCoEventLoop,
LadderQueue, PriorityQueue); coroutine LPs follow their event loop. Changing the
flag in the middle of a run therefore has no effect on that run. The import-cycle
fix (F12) is decided at import time, so only the environment variable controls it.

The FIXES table below is the list of bugs; tests/test_bkitevsim_fixes.py
reproduces each one (it fails with IS_FIXED=0 and passes with IS_FIXED=1).
"""
from __future__ import annotations

import os

_TRUE = {"1", "true", "yes", "on"}

IS_FIXED: bool = os.environ.get("IS_FIXED", "").strip().lower() in _TRUE


def set_fixed(on: bool) -> None:
    """Choose fixed (True) or original (False) code for objects created from now on."""
    global IS_FIXED
    IS_FIXED = bool(on)


def is_fixed() -> bool:
    return IS_FIXED


# (id, where, what goes wrong in the original -> what the fix does)
FIXES = [
    ("F1", "BkSysCoLogicalProcess.wait_for",
     "mất event: event đến lúc LP chưa chờ chỉ nằm trong buffer, wait_for không đọc buffer "
     "-> wait_for đọc buffer trước khi chờ"),
    ("F2", "BkSysCoLogicalProcess.wait_for / wait_for_multiple",
     "event bị trả 2 lần: event đánh thức future cũng bị handle_event đưa vào buffer "
     "-> bỏ bản sao trong buffer"),
    ("F3", "BkSysCoEventLoop.wait_for_event, BkSysCoLogicalProcess.wait_for_multiple",
     "timeout= đếm giây ĐỒNG HỒ THẬT; khi hết hạn thì NameError (EVENT_TIMEOUT_ERROR) "
     "hoặc RuntimeError -> timeout tính bằng thời gian MÔ PHỎNG, raise asyncio.TimeoutError"),
    ("F4", "BkSysCoEventLoop._run_async",
     "nhiều task trong 1 LP (asyncio.gather / TaskGroup) làm vòng lặp treo vĩnh viễn: trạng thái "
     "READY là của cả LP, task con xong thì LP 'READY' mãi, thời gian không bao giờ tiến "
     "-> chỉ tiến thời gian khi hàng ready của asyncio thật sự rỗng"),
    ("F5", "BkSysCoEventLoop._process_events_at_current_time",
     "1 event đánh thức MỌI task của LP đang chờ cùng loại (c worker nhận cùng 1 job) "
     "-> mỗi event chỉ giao cho 1 waiter (FIFO)"),
    ("F6", "BkSysCoEventLoop.schedule_event",
     "event có timestamp trong quá khứ vẫn được giao, LVT của LP bị lùi (vi phạm causality) "
     "-> raise ValueError"),
    ("F7", "BkSysCoEventLoop._process_events_at_current_time, _run_async",
     "exception trong handle_event hoặc trong coroutine của LP bị nuốt (chỉ log), mô phỏng chạy "
     "tiếp với số liệu sai -> exception được ném ra khỏi run()"),
    ("F8", "BkSysCoEventLoop.wait_until_time / _create_lp_tasks",
     "stats['context_switches'] và ['coroutines_scheduled'] luôn bằng 0 -> được đếm"),
    ("F9", "BkSysCoEventLoop._run_async",
     "thông báo kết thúc bị đảo: hết LP vẫn báo 'stranded', còn LP thì báo 'All LPs terminated' "
     "-> báo đúng"),
    ("F10", "BkSysCoEventLoop._advance_time_to_next_event",
     "đọc thẳng cấu trúc bên trong của LadderQueue (_buckets, _heap) -> chỉ dùng peek_priority(); "
     "bỏ qua timer đã huỷ"),
    ("F11", "LadderQueue._get_bucket_index",
     "chỉ số bucket % 1024: sau t = 1024*bucket_width event bị lấy ra SAI THỨ TỰ thời gian "
     "-> bỏ % 1024"),
    ("F12", "queues/ladder_queue.py, queues/priority_queue.py",
     "`import bkitevsim.queues` trước bkitevsim.core bị lỗi import vòng -> import Event trễ"),
]

__all__ = ["IS_FIXED", "set_fixed", "is_fixed", "FIXES"]
