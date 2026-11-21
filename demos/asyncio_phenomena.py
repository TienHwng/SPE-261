"""Demo: how bkitevsim's asyncio event loop (BkSysCoEventLoop) behaves.

Run from the repo root:
    uv run python -m demos.asyncio_phenomena            # all sections
    uv run python -m demos.asyncio_phenomena trace lost # only some sections
    uv run python -m demos.asyncio_phenomena --fixed    # run with our fixes (IS_FIXED=True)
    IS_FIXED=1 uv run python -m demos.asyncio_phenomena # same, via environment variable

The IS_FIXED flag lives in bkitevsim/fixes.py: False (default) = instructor's original
code, True = the team's fixes (switches marked [IS_FIXED] inside bkitevsim/).

Sections:
    trace     step-by-step trace of the loop on a 3-job M/M/1 (deterministic times)
    lost      server using wait_for()          -> jobs are silently lost
    dup       server using wait_for_multiple() -> jobs are served twice
    mm1       correct "mailbox" server vs M/M/1 theory, and asyncio vs sync dispatcher
    block     a blocking call / real asyncio.sleep inside one coroutine freezes everything
    timeout   wait_for(timeout=...) counts wall-clock seconds, not simulated time
    ladder    LadderQueue bucket index wraps after 1024 buckets -> events out of order

The demo only subclasses / uses bkitevsim's public API.
Terminal output uses `rich` (tables, panels, bars).
"""
from __future__ import annotations

import asyncio
import random
import statistics
import sys
import time
from collections import deque

from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table
from rich.text import Text

from bkitevsim.core import Event, BkSysCoEventLoop, BkSysCoLogicalProcess, BkSysLogicalProcess
from bkitevsim.dispatchers import SequentialEventDispatcher

from bkitevsim import fixes as fx  # IS_FIXED flag: instructor's code (False) vs our fixes (True)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

console = Console(highlight=False)

SRC, SRV, OTHER = 1, 2, 3
T0 = time.perf_counter()


def wall_ms() -> float:
    return (time.perf_counter() - T0) * 1000.0


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------
def header(num: int, title: str, subtitle: str = "") -> None:
    console.print()
    console.rule(f"[bold white on blue] {num} [/] [bold]{title}[/]", style="blue")
    if subtitle:
        console.print(Text(subtitle, style="dim italic"), justify="center")
    console.print()


def explain(*lines: str, title: str = "Lý do", style: str = "yellow") -> None:
    console.print(Panel("\n".join(lines), title=f"[bold]{title}[/]", title_align="left",
                        border_style=style, padding=(0, 2), expand=False))


def explain_mode(buggy: list[str], fixed: list[str]) -> None:
    """Explanation that depends on bkitevsim.fixes.IS_FIXED."""
    if fx.IS_FIXED:
        explain(*fixed, title="IS_FIXED = True · đã sửa", style="green")
    else:
        explain(*buggy, title="IS_FIXED = False · code gốc · lý do", style="yellow")


def bar(frac: float, width: int = 24, color: str = "red") -> Text:
    """Horizontal bar using eighth-blocks for sub-character precision."""
    frac = max(0.0, min(1.0, frac))
    eighths = round(frac * width * 8)
    full, rest = divmod(eighths, 8)
    t = Text("█" * full + (" ▏▎▍▌▋▊▉"[rest] if rest else ""), style=color)
    t.append("·" * (width - full - (1 if rest else 0)), style="grey30")
    return t


def ok(flag: bool, yes: str = "có", no: str = "KHÔNG") -> Text:
    return Text(f"✔ {yes}", style="bold green") if flag else Text(f"✘ {no}", style="bold red")


def wire(loop: BkSysCoEventLoop, *lps) -> None:
    for lp in lps:
        loop.register_lp(lp)
        lp.set_event_loop(loop)


# Trace rows collected during `trace` (wall_ms, sim_t, actor, message)
TRACE: list[tuple[float, float, str, str]] = []


def log(actor: str, sim_t: float, msg: str) -> None:
    TRACE.append((wall_ms(), sim_t, actor, msg))


ACTOR_STYLE = {"LOOP": "bold cyan", "Source": "bold green", "Server": "bold magenta"}


# ---------------------------------------------------------------------------
# Coroutine LPs
# ---------------------------------------------------------------------------
class Source(BkSysCoLogicalProcess):
    """Sends JOB events to the server. Inter-arrival times are given or Exp(lam)."""

    def __init__(self, lp_id, dst, n=None, lam=None, times=None, seed=1, verbose=False):
        super().__init__(lp_id)
        self.dst, self.n, self.lam, self.times = dst, n, lam, times
        self.rng = random.Random(seed)
        self.verbose = verbose
        self.sent = 0

    async def coroutine_run(self):
        loop = self._event_loop
        if self.times is not None:
            gaps, prev = [], 0.0
            for t in self.times:
                gaps.append(t - prev)
                prev = t
        else:
            gaps = (self.rng.expovariate(self.lam) for _ in range(self.n))
        for gap in gaps:
            if self.verbose:
                log("Source", loop.current_time, f"await advance_time({gap:.2f}) → ngủ [dim](WAITING_TIME)[/]")
            await self.advance_time(gap)
            jid = self.sent
            self.sent += 1
            if self.verbose:
                log("Source", loop.current_time, f"thức dậy, send_event([bold]JOB#{jid}[/]) cho Server")
            self.send_event(Event(loop.current_time, self.lp_id, self.dst, "JOB", payload=(jid, loop.current_time)))
        if self.verbose:
            log("Source", loop.current_time, "hết job, coroutine kết thúc")


class NaiveWaitForServer(BkSysCoLogicalProcess):
    """The 'obvious' server: wait_for(JOB), serve, repeat. Loses jobs."""

    def __init__(self, lp_id, mu, seed=2):
        super().__init__(lp_id)
        self.rng, self.mu = random.Random(seed), mu
        self.served = []

    async def coroutine_run(self):
        while True:
            ev = await self.wait_for("JOB")
            await self.advance_time(self.rng.expovariate(self.mu))
            self.served.append(ev.payload[0])


class NaiveMultipleServer(NaiveWaitForServer):
    """Same, but with wait_for_multiple([JOB]), which checks the pending buffer."""

    async def coroutine_run(self):
        while True:
            ev = await self.wait_for_multiple(["JOB"])
            await self.advance_time(self.rng.expovariate(self.mu))
            self.served.append(ev.payload[0])


class MailboxServer(BkSysCoLogicalProcess):
    """Correct pattern: handle_event() puts every JOB in our own FIFO; the
    coroutine only uses wait_for() as a wake-up signal and ignores its result."""

    def __init__(self, lp_id, mu=None, service=None, seed=2, verbose=False):
        super().__init__(lp_id)
        self.rng, self.mu, self.service = random.Random(seed), mu, service
        self.q = deque()
        self.done = []  # (jid, t_arrival, t_start, t_end)
        self.verbose = verbose
        self.area_q, self.last_t = 0.0, 0.0  # time-weighted queue length

    def _account(self, now):
        self.area_q += len(self.q) * (now - self.last_t)
        self.last_t = now

    def handle_event(self, event):
        self._account(event.timestamp)
        self.q.append(event.payload)
        if self.verbose:
            log("Server", event.timestamp, f"handle_event([bold]JOB#{event.payload[0]}[/]) → vào hàng đợi, len={len(self.q)}")

    async def coroutine_run(self):
        loop = self._event_loop
        while True:
            if not self.q:
                if self.verbose:
                    log("Server", loop.current_time, "hàng đợi rỗng → await wait_for('JOB') [dim](WAITING_EVENT)[/]")
                await self.wait_for("JOB")
                continue
            self._account(loop.current_time)
            jid, ta = self.q.popleft()
            start = loop.current_time
            s = self.service if self.service is not None else self.rng.expovariate(self.mu)
            if self.verbose:
                log("Server", loop.current_time,
                    f"bắt đầu phục vụ [bold]JOB#{jid}[/] (đến {ta:.2f}, chờ {start - ta:.2f}) → await advance_time({s:.2f})")
            await self.advance_time(s)
            self.done.append((jid, ta, start, loop.current_time))
            if self.verbose:
                log("Server", loop.current_time, f"xong [bold]JOB#{jid}[/] ✔")


class TracingLoop(BkSysCoEventLoop):
    """Records what the loop itself does: deliver events and advance time."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._on_event = lambda ev: log(
            "LOOP", self.current_time, f"lấy {ev.event_type} khỏi event queue → giao cho LP {ev.receiver_id}")

    def _advance_time_to_next_event(self):
        old = self.current_time
        ok_ = super()._advance_time_to_next_event()
        if ok_:
            log("LOOP", self.current_time,
                f"[reverse cyan] mọi coroutine đều đang chờ → NHẢY thời gian {old:.2f} → {self.current_time:.2f} [/]")
        else:
            log("LOOP", self.current_time, "[reverse red] không còn event/timer → dừng, huỷ các coroutine còn treo [/]")
        return ok_


# ---------------------------------------------------------------------------
# Synchronous (callback) M/M/1 for comparison
# ---------------------------------------------------------------------------
class SyncSource(BkSysLogicalProcess):
    def __init__(self, lp_id, dst, n, lam, seed=1):
        super().__init__(lp_id)
        self.dst, self.n, self.lam, self.rng, self.sent = dst, n, lam, random.Random(seed), 0

    def initialize(self):
        self.send_event(Event(self.rng.expovariate(self.lam), self.lp_id, self.lp_id, "GEN"))

    def handle_event(self, ev):
        t = ev.timestamp
        self.send_event(Event(t, self.lp_id, self.dst, "JOB", payload=(self.sent, t)))
        self.sent += 1
        if self.sent < self.n:
            self.send_event(Event(t + self.rng.expovariate(self.lam), self.lp_id, self.lp_id, "GEN"))


class SyncServer(BkSysLogicalProcess):
    def __init__(self, lp_id, mu, seed=2):
        super().__init__(lp_id)
        self.mu, self.rng, self.q, self.busy, self.done = mu, random.Random(seed), deque(), None, []

    def initialize(self):
        pass

    def _start(self, t):
        if self.busy is None and self.q:
            self.busy = (*self.q.popleft(), t)
            self.send_event(Event(t + self.rng.expovariate(self.mu), self.lp_id, self.lp_id, "DONE"))

    def handle_event(self, ev):
        t = ev.timestamp
        if ev.event_type == "JOB":
            self.q.append(ev.payload)
        else:
            jid, ta, ts = self.busy
            self.done.append((jid, ta, ts, t))
            self.busy = None
        self._start(t)


# ---------------------------------------------------------------------------
# Sections
# ---------------------------------------------------------------------------
def gantt(done, width: int = 56) -> Table:
    """Per-job timeline: ░ = waiting in queue, █ = in service."""
    horizon = max(e for *_, e in done)
    scale = width / horizon
    col = lambda t: round(t * scale)  # noqa: E731
    t = Table(box=box.SIMPLE_HEAD, show_edge=False, pad_edge=False)
    t.add_column("job", style="bold")
    t.add_column(f"0 {'sim time':─^{width - 4}} {horizon:g}", no_wrap=True)
    t.add_column("đến", justify="right")
    t.add_column("chờ", justify="right", style="yellow")
    t.add_column("xong", justify="right", style="green")
    for jid, a, s, e in done:
        line = Text(" " * col(a))
        line.append("░" * (col(s) - col(a)), style="yellow")
        line.append("█" * max(1, col(e) - col(s)), style="green")
        t.add_row(f"JOB#{jid}", line, f"{a:.2f}", f"{s - a:.2f}", f"{e:.2f}")
    return t


def sec_trace():
    header(1, "TRACE: event loop asyncio chạy 1 M/M/1 nhỏ",
           "job đến lúc 1.0, 1.5, 4.0 · thời gian phục vụ cố định 2.0")
    TRACE.clear()
    loop = TracingLoop(end_time=100, bucket_width=0.5)
    src = Source(SRC, SRV, times=[1.0, 1.5, 4.0], verbose=True)
    srv = MailboxServer(SRV, service=2.0, verbose=True)
    wire(loop, src, srv)
    st = loop.run()

    t = Table(box=box.ROUNDED, header_style="bold", title="Nhật ký từng bước",
              caption="[dim]wall = thời gian thật · sim = thời gian mô phỏng[/]")
    t.add_column("wall (ms)", justify="right", style="dim")
    t.add_column("sim", justify="right", style="bold yellow")
    t.add_column("ai", justify="center")
    t.add_column("hành động")
    prev_sim = None
    for w, s, actor, msg in TRACE:
        if prev_sim is not None and s != prev_sim:
            t.add_section()
        prev_sim = s
        t.add_row(f"{w:8.2f}", f"{s:5.2f}", Text(actor, style=ACTOR_STYLE[actor]), Text.from_markup(msg))
    console.print(t)

    console.print(Panel(gantt(srv.done), title="[bold]Dòng thời gian[/]  [yellow]░ chờ[/]  [green]█ phục vụ[/]",
                        title_align="left", border_style="green", expand=False))

    s = Table.grid(padding=(0, 2))
    s.add_column(style="bold")
    s.add_column()
    s.add_row("wall time", f"{st['wall_time'] * 1000:.2f} ms cho ~{max(e for *_, e in srv.done):g} đơn vị thời gian mô phỏng")
    for k, v in st.items():
        if k == "wall_time":
            continue
        warn = ("  [red]← không bao giờ được tăng[/]"
                if k in ("context_switches", "coroutines_scheduled") and not fx.IS_FIXED else "")
        s.add_row(k, f"{v}{warn}")
    console.print(Panel(s, title="[bold]stats của loop[/]", title_align="left", border_style="blue", expand=False))


def sec_lost():
    header(2, "MẤT JOB: server viết kiểu tự nhiên `ev = await wait_for('JOB')`",
           "5000 job mỗi mức ρ · μ = 1.0 · không có lỗi hay warning nào được báo")
    t = Table(box=box.ROUNDED, header_style="bold")
    for c, j in [("ρ", "right"), ("gửi", "right"), ("phục vụ", "right"), ("mất", "right"),
                 ("tỷ lệ mất", "right"), ("", "left"), ("ρ/(1+ρ)", "right")]:
        t.add_column(c, justify=j)
    for rho in (0.3, 0.5, 0.8, 0.95):
        loop = BkSysCoEventLoop(end_time=float("inf"))
        src = Source(SRC, SRV, n=5000, lam=rho, seed=11)
        srv = NaiveWaitForServer(SRV, mu=1.0, seed=12)
        wire(loop, src, srv)
        loop.run()
        lost = src.sent - len(srv.served)
        frac = lost / src.sent
        t.add_row(f"{rho:.2f}", f"{src.sent}", f"[green]{len(srv.served)}[/]", f"[bold red]{lost}[/]",
                  f"[bold red]{100 * frac:5.1f}%[/]", bar(frac, 30), f"[dim]{rho / (1 + rho) * 100:.1f}%[/]")
    console.print(t)
    explain_mode([
        "Job đến khi server đang [bold]advance_time[/] (bận) được giao qua [cyan]handle_event()[/]",
        "vào [cyan]_pending_events[/], nhưng [cyan]wait_for()[/] không bao giờ đọc buffer đó → job biến mất.",
        "Hệ thống trông như [bold]M/M/1/1[/] (loss) chứ không phải M/M/1: tỷ lệ mất ≈ ρ/(1+ρ) (cột cuối).",
    ], [
        "[cyan]wait_for()[/] lấy event trong [cyan]_pending_events[/] trước khi chờ, nên job đến lúc server",
        "bận vẫn được phục vụ → không mất job, hệ thống đúng là M/M/1 (cột ρ/(1+ρ) chỉ để so với bản lỗi).",
    ])


def sec_dup():
    header(3, "TRÙNG JOB: server dùng `wait_for_multiple(['JOB'])` (có đọc buffer)",
           "5000 job · ρ = 0.5 · μ = 1.0")
    loop = BkSysCoEventLoop(end_time=float("inf"))
    src = Source(SRC, SRV, n=5000, lam=0.5, seed=11)
    srv = NaiveMultipleServer(SRV, mu=1.0, seed=12)
    wire(loop, src, srv)
    loop.run()
    counts = {}
    for j in srv.served:
        counts[j] = counts.get(j, 0) + 1
    twice = sum(1 for c in counts.values() if c >= 2)
    never = src.sent - len(counts)

    t = Table(box=box.ROUNDED, show_header=False)
    t.add_column(style="bold")
    t.add_column(justify="right")
    t.add_column()
    n = max(src.sent, len(srv.served))
    t.add_row("job gửi đi", f"{src.sent}", bar(src.sent / n, 30, "blue"))
    t.add_row("lượt 'phục vụ'", f"{len(srv.served)}", bar(len(srv.served) / n, 30, "cyan"))
    t.add_row("job bị phục vụ ≥ 2 lần", f"[bold red]{twice}[/]", bar(twice / n, 30, "red"))
    t.add_row("job không được phục vụ", f"[bold red]{never}[/]", bar(never / n, 30, "red"))
    console.print(t)
    explain_mode([
        "Khi server ĐANG chờ, event vừa resolve future, vừa bị [cyan]handle_event()[/] mặc định",
        "nhét vào [cyan]_pending_events[/]. Lần chờ sau lấy lại đúng event đó từ buffer.",
    ], [
        "Event vừa resolve future thì bản sao của nó trong [cyan]_pending_events[/] bị bỏ đi,",
        "nên mỗi job được phục vụ đúng 1 lần.",
    ])


def run_coroutine_mm1(lam, mu, n, seed):
    loop = BkSysCoEventLoop(end_time=float("inf"))
    src = Source(SRC, SRV, n=n, lam=lam, seed=seed)
    srv = MailboxServer(SRV, mu=mu, seed=seed + 1)
    wire(loop, src, srv)
    st = loop.run()
    return srv.done, st["wall_time"], srv


def run_sync_mm1(lam, mu, n, seed, bucket_width=None):
    # LadderQueue maps t to bucket int(t/width) % 1024: once t > 1024*width the index
    # wraps and later events pop before earlier ones. Size buckets to cover the horizon.
    if bucket_width is None:
        bucket_width = 2.0 * n / lam / 1000.0
    d = SequentialEventDispatcher(end_time=float("inf"), bucket_width=bucket_width)
    src = SyncSource(SRC, SRV, n=n, lam=lam, seed=seed)
    srv = SyncServer(SRV, mu=mu, seed=seed + 1)
    d.register_lp(src)
    d.register_lp(srv)
    st = d.run()
    return srv.done, st["wall_time"]


def summarize(done, warm_frac=0.1):
    k = int(len(done) * warm_frac)
    d = done[k:]
    w = [e - a for _, a, _, e in d]
    wq = [s - a for _, a, s, _ in d]
    return statistics.fmean(w), statistics.fmean(wq)


def sec_mm1():
    mu, n, reps, rhos = 1.0, 20000, 5, (0.5, 0.8, 0.9)
    header(4, "ĐÚNG: server kiểu 'mailbox' → so với lý thuyết M/M/1, và asyncio vs sync",
           f"μ = {mu} · {n} job/lần · bỏ 10% đầu (warm-up) · {reps} lần lặp (seed khác nhau) · CI 95%")
    rows = []
    progress = Progress(SpinnerColumn(), TextColumn("[bold]{task.description}"), BarColumn(),
                        MofNCompleteColumn(), TimeElapsedColumn(), console=console, transient=True)
    with progress:
        task = progress.add_task("đang chạy", total=len(rhos) * reps)
        for rho in rhos:
            lam = rho * mu
            ws, wsync, same, wa, wsy = [], [], True, 0.0, 0.0
            for r in range(reps):
                progress.update(task, description=f"ρ={rho} · lần {r + 1}/{reps}")
                seed = 100 + 10 * r
                d1, t1, _ = run_coroutine_mm1(lam, mu, n, seed)
                d2, t2 = run_sync_mm1(lam, mu, n, seed)
                ws.append(summarize(d1)[0])
                wsync.append(summarize(d2)[0])
                same &= all(abs(x[3] - y[3]) < 1e-9 for x, y in zip(d1, d2)) and len(d1) == len(d2)
                wa += t1
                wsy += t2
                progress.advance(task)
            m = statistics.fmean(ws)
            h = 2.776 * statistics.stdev(ws) / reps ** 0.5  # t_{0.975,4}
            rows.append((rho, 1 / (mu - lam), m, h, statistics.fmean(wsync), same, wa / reps, wsy / reps))

    t = Table(box=box.ROUNDED, header_style="bold")
    t.add_column("ρ", justify="right")
    t.add_column("W lý thuyết", justify="right", style="cyan")
    t.add_column("W asyncio ± CI95", justify="right", no_wrap=True)
    t.add_column("∈ CI?", justify="center")
    t.add_column("W sync", justify="right")
    t.add_column("trùng sync?", justify="center")
    t.add_column("wall asyncio", justify="right", style="magenta")
    t.add_column("wall sync", justify="right", style="green")
    t.add_column("chậm hơn", justify="left", no_wrap=True)
    worst = max(wa / wsy for *_, wa, wsy in rows)
    for rho, theory, m, h, wsync, same, wa, wsy in rows:
        t.add_row(f"{rho:.2f}", f"{theory:.3f}", f"{m:.3f} ± {h:.3f}", ok(abs(m - theory) <= h, "có", "không"),
                  f"{wsync:.3f}", ok(same), f"{wa:.3f} s", f"{wsy:.3f} s",
                  Text.assemble(bar(wa / wsy / worst, 10, "magenta"), f" {wa / wsy:.1f}×"))
    console.print(t)
    explain(
        "[bold]trùng sync[/] = cùng seed thì thời điểm xong của từng job trùng khớp giữa 2 dispatcher",
        "→ phần logic mô phỏng đúng; khác nhau chỉ ở chi phí chạy (wall time).",
        "[dim](dispatcher sync ở đây dùng bucket_width = horizon/500, xem mục 7)[/]",
        title="Đọc bảng", style="green",
    )


def sec_ladder():
    header(7, "LADDERQUEUE QUAY VÒNG: dispatcher sync với bucket_width mặc định = 1.0",
           "M/M/1 · ρ = 0.8 · μ = 1.0 · W lý thuyết = 5.0")
    t = Table(box=box.ROUNDED, header_style="bold")
    t.add_column("số job", justify="right")
    t.add_column("sim chạy tới", justify="right")
    t.add_column("vượt 1024·width?", justify="center")
    t.add_column("W đo được", justify="right")
    t.add_column("job xong < đến", justify="right")
    t.add_column("", justify="left")
    for n in (300, 800, 2000, 20000):
        done, _ = run_sync_mm1(0.8, 1.0, n, seed=100, bucket_width=1.0)
        horizon = max(e for *_, e in done)
        neg = sum(1 for _, a, _, e in done if e < a)
        w = statistics.fmean(e - a for _, a, _, e in done)
        wrong = horizon > 1024
        t.add_row(f"{n}", f"t ≈ {horizon:,.0f}",
                  Text("vượt" if wrong else "chưa", style="dim") if fx.IS_FIXED else ok(not wrong, "chưa", "vượt"),
                  Text(f"{w:9.3f}", style="bold red" if abs(w - 5) > 2 else "green"),
                  Text(f"{neg}", style="bold red" if neg else "green"), bar(neg / n, 24))
    console.print(t)
    explain_mode([
        "Bucket = [cyan]int(t / bucket_width) % 1024[/]. Khi t > 1024·bucket_width, chỉ số quay về 0,",
        "event tương lai bị lấy ra trước → thời gian chạy lùi, kết quả sai mà [bold]không báo lỗi[/].",
        "Event loop asyncio ít bị hơn vì demo chỉ gửi event tại đúng thời điểm hiện tại và",
        "timer (advance_time) nằm trong heapq; nhưng event gửi vào tương lai cũng sẽ dính lỗi.",
    ], [
        "Bucket = [cyan]int(t // bucket_width)[/], không còn [cyan]% 1024[/] → event luôn ra đúng thứ tự",
        "thời gian, dù sim chạy xa bao nhiêu. Cột 'vượt 1024·width?' giờ chỉ còn để tham khảo.",
    ])


class Hog(BkSysCoLogicalProcess):
    def __init__(self, lp_id, mode, secs):
        super().__init__(lp_id)
        self.mode, self.secs = mode, secs

    async def coroutine_run(self):
        await self.advance_time(10.0)
        if self.mode == "time.sleep":
            time.sleep(self.secs)  # blocking call inside a coroutine
        elif self.mode == "asyncio.sleep":
            await asyncio.sleep(self.secs)  # real-time sleep: sim clock cannot move meanwhile
        elif self.mode == "cpu":
            x = 0
            for i in range(3_000_000):
                x += i * i


def sec_block():
    header(5, "CHẶN: 1 coroutine gọi lệnh blocking → cả mô phỏng đứng",
           "M/M/1 2000 job (ρ = 0.8) + 1 LP 'Hog' chặn 0.5 s ở sim t = 10")
    results = []
    with console.status("[bold]đang chạy 4 cấu hình…"):
        for mode in ("không có", "time.sleep", "asyncio.sleep", "cpu"):
            loop = BkSysCoEventLoop(end_time=float("inf"))
            src = Source(SRC, SRV, n=2000, lam=0.8, seed=5)
            srv = MailboxServer(SRV, mu=1.0, seed=6)
            lps = [src, srv] + ([Hog(OTHER, mode, 0.5)] if mode != "không có" else [])
            wire(loop, *lps)
            st = loop.run()
            results.append((mode, st["wall_time"], summarize(srv.done)[0]))
    base_w, base_wall = results[0][2], results[0][1]
    worst = max(r[1] for r in results)
    t = Table(box=box.ROUNDED, header_style="bold")
    t.add_column("Hog dùng", style="bold")
    t.add_column("wall", justify="right")
    t.add_column("", justify="left")
    t.add_column("so với gốc", justify="right")
    t.add_column("W mô phỏng", justify="right")
    t.add_column("W không đổi?", justify="center")
    for mode, wall, w in results:
        t.add_row(mode, f"{wall:.3f} s", bar(wall / worst, 28, "red" if wall > 1.5 * base_wall else "green"),
                  f"+{wall - base_wall:.3f} s" if mode != "không có" else "[dim]—[/]",
                  f"{w:.4f}", ok(abs(w - base_w) < 1e-12))
    console.print(t)
    explain(
        "Kết quả mô phỏng không đổi, nhưng thời gian chạy thật tăng: asyncio là [bold]cộng tác[/]",
        "(cooperative) trên 1 thread — coroutine không nhường (await) thì không ai chạy được.",
        "[cyan]asyncio.sleep[/] thật cũng không làm tiến thời gian mô phỏng: loop chỉ nhảy thời gian khi",
        "KHÔNG còn LP nào READY, nên nó quay vòng chờ (busy-wait) suốt 0.5 s.",
        "[dim]IS_FIXED không đổi mục này: đây là bản chất của lập lịch cộng tác, không phải bug.[/]",
    )


class Requester(BkSysCoLogicalProcess):
    def __init__(self, lp_id, timeout):
        super().__init__(lp_id)
        self.timeout, self.result = timeout, None

    async def coroutine_run(self):
        loop = self._event_loop
        self.send_event(Event(0.0, self.lp_id, OTHER, "REQ"))
        t0 = time.perf_counter()
        try:
            ev = await self.wait_for("REPLY", timeout=self.timeout)
            self.result = ("ok", f"nhận REPLY lúc sim t={ev.timestamp:.2f}")
        except BaseException as e:  # noqa: BLE001 - we want to see what really comes out
            self.result = ("err", f"{type(e).__name__}: {e}",
                           f"lúc sim t={loop.current_time:.2f}, sau {time.perf_counter() - t0:.2f} s thật")
            if isinstance(e, asyncio.CancelledError):
                raise


class Responder(BkSysCoLogicalProcess):
    def __init__(self, lp_id, reply_at, slow_wall):
        super().__init__(lp_id)
        self.reply_at, self.slow_wall = reply_at, slow_wall

    async def coroutine_run(self):
        steps = 10
        for _ in range(steps):  # do some simulated work in small steps
            await self.advance_time(self.reply_at / steps)
            time.sleep(self.slow_wall / steps)  # stands for a slow machine / heavy model
        self.send_event(Event(self._event_loop.current_time, self.lp_id, SRC, "REPLY"))


def sec_timeout():
    header(6, "TIMEOUT: wait_for('REPLY', timeout=1.0)",
           "ý định: 1.0 đơn vị thời gian MÔ PHỎNG")
    cases = [
        ("Reply lúc sim t=5 (TRỄ)", "máy nhanh", "timeout", 5.0, 0.0),
        ("Reply lúc sim t=0.5 (KỊP)", "máy chậm 1.5 s", "nhận REPLY", 0.5, 1.5),
    ]
    t = Table(box=box.ROUNDED, header_style="bold", show_lines=True)
    t.add_column("tình huống", style="bold")
    t.add_column("máy")
    t.add_column("mong đợi", style="cyan")
    t.add_column("thực tế")
    t.add_column("", justify="center")
    with console.status("[bold]đang chạy…"):
        for name, machine, expect, reply_at, slow in cases:
            loop = BkSysCoEventLoop(end_time=100)
            req, rsp = Requester(SRC, timeout=1.0), Responder(OTHER, reply_at, slow)
            wire(loop, req, rsp)
            loop.run()
            kind, *msg = req.result
            correct = (kind == "ok") if expect == "nhận REPLY" else msg[0].startswith("TimeoutError")
            got = Text(msg[0], style="green" if correct else "bold red")
            if len(msg) > 1:
                got.append(f"\n{msg[1]}", style="dim")
            t.add_row(name, machine, expect, got,
                      Text("✔ ĐÚNG", style="bold green") if correct else Text("✘ SAI", style="bold red"))
    console.print(t)
    explain_mode([
        "Timeout được tính bằng [bold]GIÂY THẬT[/] ([cyan]asyncio.wait_for[/]), không phải thời gian mô phỏng:",
        "reply trễ thì vẫn được nhận, reply kịp thì lại bị timeout — kết quả phụ thuộc tốc độ máy.",
        "Và khi timeout thật sự xảy ra, framework raise [cyan]EVENT_TIMEOUT_ERROR[/] — một tên chưa được",
        "định nghĩa → [bold red]NameError[/].",
    ], [
        "Timeout là một timer trên hàng đợi thời gian của loop (thời gian [bold]MÔ PHỎNG[/]): hết 1.0 đơn vị",
        "sim mà chưa có REPLY thì raise [cyan]asyncio.TimeoutError[/] đúng lúc sim t=1.0, máy nhanh hay chậm",
        "cũng vậy. Nếu REPLY đến trước, timer bị huỷ và gỡ khỏi hàng đợi.",
    ])


SECTIONS = {"trace": sec_trace, "lost": sec_lost, "dup": sec_dup, "mm1": sec_mm1,
            "block": sec_block, "timeout": sec_timeout, "ladder": sec_ladder}

if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.CRITICAL)  # keep framework logs out of the demo output
    args = sys.argv[1:]
    if "--fixed" in args:
        fx.set_fixed(True)
    if "--buggy" in args:
        fx.set_fixed(False)
    wanted = [a for a in args if not a.startswith("--")] or list(SECTIONS)
    unknown = [w for w in wanted if w not in SECTIONS]
    if unknown:
        console.print(f"[red]Không có mục:[/] {', '.join(unknown)}.  Chọn trong: [bold]{' '.join(SECTIONS)}[/]"
                      "  ·  cờ: [bold]--fixed[/] / [bold]--buggy[/]")
        sys.exit(2)

    mode = (Text("IS_FIXED = True  · chạy bản đã sửa (bkitevsim/fixes.py)", style="bold green") if fx.IS_FIXED
            else Text("IS_FIXED = False · chạy code gốc của thầy", style="bold yellow"))
    fixes = Table(box=None, show_header=False, padding=(0, 1))
    fixes.add_column(style="bold")
    fixes.add_column()
    fixes.add_column(style="dim")
    for key, where, desc in fx.FIXES:
        fixes.add_row("[green]✔[/]" if fx.IS_FIXED else "[yellow]✘[/]", f"{key} {where}", desc)
    console.print(Panel(Group(
        Text("bkitevsim · BkSysCoEventLoop", style="bold"),
        Text("các hiện tượng của event loop asyncio", style="dim"),
        Text("mục: " + "  ".join(wanted), style="cyan"),
        Text(""),
        mode,
        fixes,
    ), border_style="green" if fx.IS_FIXED else "yellow", expand=False, padding=(0, 3)))
    for name in wanted:
        SECTIONS[name]()
