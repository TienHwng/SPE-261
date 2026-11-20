# Copyright (C) 2026 pdnguyen of HCMC University of Technology VNU-HCM
#
# BkitTEvSim release
# Source Code License Grant: The authors hereby grant to Licensee
# personal permission to use and modify the Licensed Source Code
# for the sole purpose of studying while attending the course CO3007.
#
# Coroutine Logical Process module for BkitTEvSim Simulation Framework
#
"""
BkSys Co-Simulation Logical Process and Event Loop for PDES.

This module provides the BkSysCoLogicalProcess base class and BkSysCoEventLoop
for coroutine-based simulation using cooperative multitasking.
"""
from __future__ import annotations
import time
import logging
import asyncio
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict
import typing as tp

from .event import Event
from .logical_process import BkSysLogicalProcess, BkSysLogicalProcessState
from bkitevsim.queues import PriorityQueue
from bkitevsim import fixes as _fixes

logger = logging.getLogger(__name__)

T = tp.TypeVar('T')


class BkSysFuture(asyncio.Future):
    """BkSys-specific future implementation using asyncio.Future."""
    pass

# Constants for wait return conditions
FIRST_COMPLETED = asyncio.FIRST_COMPLETED
FIRST_EXCEPTION = asyncio.FIRST_EXCEPTION
ALL_COMPLETED = asyncio.ALL_COMPLETED

# Error types (re-exported from asyncio)
CANCELLED_ERROR = asyncio.CancelledError
TIMEOUT_ERROR = asyncio.TimeoutError


class BkSysCoLPStatus(Enum):
    """Status of a coroutine-based LP.
    
    Attributes:
        READY: LP is ready to run.
        WAITING_EVENT: LP is waiting for an event.
        WAITING_TIME: LP is waiting for virtual time to advance.
        SUSPENDED: LP is suspended.
        TERMINATED: LP has terminated.
    """
    READY = "ready"
    WAITING_EVENT = "waiting_event"
    WAITING_TIME = "waiting_time"
    SUSPENDED = "suspended"
    TERMINATED = "terminated"


class BkSysCoEventLoop:
    """
    Single-threaded coroutine-based event loop for PDES.
    
    This event loop runs LogicalProcess coroutines cooperatively.
    Each LP is a coroutine that yields control via await statements.
    The loop manages a priority queue of events and runs ready coroutines.
    Uses LadderQueue internally for parallel-capable priority queue operations.
    
    Attributes:
        end_time: Simulation end time.
        current_time: Current simulation time.
        stats: Dictionary containing simulation statistics.
    """
    
    def __init__(self, end_time: float = float('inf'), bucket_width: float = 1.0):
        """Initialize the BkSysCoEventLoop.
        
        Args:
            end_time: Simulation end time. Defaults to infinity.
            bucket_width: Bucket width for priority queue. Defaults to 1.0.
        """
        self.end_time = end_time
        self._current_time = 0.0
        self._running = False
        
        # Event queue using PDES LadderQueue
        self._event_queue = PriorityQueue[Event](bucket_width=bucket_width)
        self._sequence = 0
        
        # LP coroutines and their state
        self._lp_coroutines: tp.Dict[int, tp.Any] = {}  # Can be callable or Task
        self._lp_instances: tp.Dict[int, BkSysLogicalProcess] = {}  # Store LP instances for handle_event
        self._lp_status: tp.Dict[int, BkSysCoLPStatus] = {}
        self._lp_waiting_for: tp.Dict[int, tp.Any] = {}
        
        # Event waiters: event_type -> list of (lp_id, future)
        self._event_waiters: tp.Dict[str, tp.List[tuple]] = defaultdict(list)
        
        # Time waiters: priority queue of (target_time, lp_id, future)
        self._time_waiters = PriorityQueue[tuple](bucket_width=bucket_width)
        
        # Statistics
        self.stats = {
            "events_processed": 0,
            "coroutines_scheduled": 0,
            "context_switches": 0,
            "wall_time": 0.0
        }
        
        # Callbacks
        self._on_event: tp.Optional[tp.Callable[[Event], None]] = None
        self._on_lp_complete: tp.Optional[tp.Callable[[int], None]] = None

        # [IS_FIXED] flag read once, at construction; coroutine LPs follow their loop
        self._fixed = _fixes.IS_FIXED
    
    @property
    def current_time(self) -> float:
        """Get current simulation time.
        
        Returns:
            Current simulation time.
        """
        return self._current_time
    
    def register_lp(self, lp: BkSysLogicalProcess) -> None:
        """Register a LogicalProcess coroutine.
        
        Args:
            lp: The LogicalProcess to register.
            
        Raises:
            ValueError: If registered LP is duplicate.
        """
        if lp.lp_id in self._lp_coroutines:
            raise ValueError(f"LP {lp.lp_id} already registered")
        
        # Store the LP instance for handle_event delivery
        self._lp_instances[lp.lp_id] = lp
        
        # Store the coroutine factory (not the task yet - no running loop)
        self._lp_coroutines[lp.lp_id] = lp.coroutine_run
        self._lp_status[lp.lp_id] = BkSysCoLPStatus.READY
        
        logger.debug(f"Registered coroutine LP {lp.lp_id}")
    
    def _create_lp_tasks(self) -> None:
        """Create tasks for all registered LPs (call when loop is running).
        
        Args: None
        """
        if self._fixed:  # [IS_FIXED] F8
            return self._create_lp_tasks_fixed()
        for lp_id, coro_factory in list(self._lp_coroutines.items()):
            if callable(coro_factory):
                coro = coro_factory()
                task = asyncio.create_task(coro)
                self._lp_coroutines[lp_id] = task
    
    def schedule_event(self, event: Event) -> None:
        """Schedule an event for delivery at its timestamp.
        
        Args:
            event: The event to schedule.
        """
        if self._fixed:  # [IS_FIXED] F6
            return self._schedule_event_fixed(event)
        self._event_queue.push(event)
        # Waiters are notified in _process_events_at_current_time when the event's timestamp is reached
    
    def schedule_event_at(self, timestamp: float, event: Event) -> None:
        """Schedule an event at a specific timestamp (for LP use).
        
        Args:
            timestamp: The timestamp for the event.
            event: The event to schedule.
        """
        event.timestamp = timestamp
        self.schedule_event(event)
    
    def create_future(self):
        """Create a new PDES future.
        
        Returns:
            A new BkSysFuture instance.
        """
        return BkSysFuture()
    
    async def wait_for_event(self, lp_id: int, event_type: str, timeout: float = None) -> Event:
        """Coroutine wait for a specific event type.
        Elaspse time control until an event of the given type arrives.
        
        Args:
            lp_id: ID of the LP waiting for the event.
            event_type: Type of event to wait for.
            timeout: Optional timeout in seconds.
            
        Returns:
            The received event.
            
        Raises:
            TIMEOUT_ERROR: If timeout expires before event arrives.
        """
        if self._fixed:  # [IS_FIXED] F3
            return await self._wait_for_event_fixed(lp_id, event_type, timeout)
        future = self.create_future()
        self._event_waiters[event_type].append((lp_id, future))
        self._lp_status[lp_id] = BkSysCoLPStatus.WAITING_EVENT
        self._lp_waiting_for[lp_id] = event_type
        
        try:
            if timeout:
                event = await asyncio.wait_for(future, timeout=timeout)
            else:
                event = await future
            self._lp_status[lp_id] = BkSysCoLPStatus.READY
            return event
        except TIMEOUT_ERROR:
            self._lp_status[lp_id] = BkSysCoLPStatus.READY
            # Remove from waiters
            waiters = self._event_waiters[event_type]
            self._event_waiters[event_type] = [(lid, f) for lid, f in waiters if lid != lp_id]
            raise EVENT_TIMEOUT_ERROR(f"Timeout waiting for event type '{event_type}'")
    
    async def wait_until_time(self, lp_id: int, target_time: float) -> float:
        """Coroutine wait until virtual time reaches target_time.
        Elaspse time control until the simulation time advances.
        
        Args:
            lp_id: ID of the LP waiting for time.
            target_time: Target virtual time to wait for.
            
        Returns:
            Current virtual time (>= target_time).
        """
        if self._fixed:  # [IS_FIXED] F8
            return await self._wait_until_time_fixed(lp_id, target_time)
        if target_time <= self._current_time:
            return self._current_time
        
        future = self.create_future()
        self._time_waiters.push((target_time, lp_id, future), priority=target_time)
        self._lp_status[lp_id] = BkSysCoLPStatus.WAITING_TIME
        self._lp_waiting_for[lp_id] = target_time
        
        try:
            await future
            return self._current_time
        finally:
            self._lp_status[lp_id] = BkSysCoLPStatus.READY
    
    async def advance_time(self, lp_id: int, delta: float) -> float:
        """Advance virtual time by delta and yield control.
        
        Args:
            lp_id: ID of the LP advancing time.
            delta: Time delta to advance.
            
        Returns:
            Elapsed new virtual time.
        """
        target = self._current_time + delta
        return await self.wait_until_time(lp_id, target)
    
    def _advance_time_to_next_event(self) -> bool:
        """Advance simulation time to the next event or time waiter.
        
        Returns:
            True if time advanced, False otherwise.
        """
        if self._fixed:  # [IS_FIXED] F10
            return self._advance_time_to_next_event_fixed()
        # Get next event time peek priority from event queue
        next_event_time = self._event_queue.peek_priority()
        
        # Fallback: if peek_priority returns None
        #           but queue has items, scan buckets directly
        if next_event_time is None and (self._event_queue.size() > 0 
           or hasattr(self._event_queue._queue, '_buckets')):
            # Scan all buckets to find minimum timestamp
            min_ts = None
            for bucket in self._event_queue._queue._buckets.values():
                if bucket:
                    ts = bucket[0][0]
                    if min_ts is None or ts < min_ts:
                        min_ts = ts
            if min_ts is not None and min_ts <= self.end_time:
                next_event_time = min_ts

        # Verify next_event_time existance and is within end_time
        if next_event_time is None and hasattr(self._event_queue, '_heap') and self._event_queue._heap:
            next_event_time = self._event_queue._heap[0][0]
        
        next_waiter_time = None
        if not self._time_waiters.is_empty():
            next_waiter = self._time_waiters.peek()
            if next_waiter:
                next_waiter_time = next_waiter[0]
        
        # Get next_time as the minimum valid time
        next_time = None
        if next_event_time is not None and next_event_time <= self.end_time:
            next_time = next_event_time
        if next_waiter_time is not None and next_waiter_time <= self.end_time:
            if next_time is None or next_waiter_time < next_time:
                next_time = next_waiter_time
        
        if next_time is None:
            return False
        
        # Resolve time waiters
        while not self._time_waiters.is_empty():
            waiter = self._time_waiters.peek()
            if waiter is None:
                break
            wait_time = waiter[0]
            if wait_time > next_time:
                break
            _, lp_id, future = self._time_waiters.pop()
            self._current_time = wait_time
            if not future.done():
                future.set_result(wait_time)
                self._lp_status[lp_id] = BkSysCoLPStatus.READY
        
        self._current_time = next_time
        return True
    
    def _process_events_at_current_time(self) -> int:
        """Process all events at current time.
        
        Returns:
            Number of events processed.
        """
        if self._fixed:  # [IS_FIXED] F5, F7
            return self._process_events_at_current_time_fixed()
        # check existed events at current time (non-empty event queue)            
        count = 0
        while not self._event_queue.is_empty():
            next_priority = self._event_queue.peek_priority()
            if next_priority is None or next_priority > self._current_time:
                break
            event = self._event_queue.pop()
            if event is None:
                break
            if self._on_event:
                self._on_event(event)
            
            # Deliver event to targeted Logical Process holding handle_event
            lp_instance = self._lp_instances.get(event.receiver_id)
            if lp_instance and hasattr(lp_instance, 'handle_event'):
                try:
                    # Sync LP's local virtual time to event timestamp (like SequentialEventDispatcher does)
                    old_lvt = lp_instance.local_virt_time
                    lp_instance.set_local_virt_time(event.timestamp)
                    
                    # Log synchronization for visualization
                    logger.debug(f"SYNC: LP {event.receiver_id} LVT {old_lvt:.3f} -> {event.timestamp:.3f} (GVT={self._current_time:.3f})")
                    
                    lp_instance.handle_event(event)
                except Exception as e:
                    logger.error(f"Error in handle_event for LP {event.receiver_id}: {e}")
            
            # After delivering, check if any LPs are waiting for this event type
            waiters = self._event_waiters.get(event.event_type, [])
            for lp_id, future in waiters:
                if lp_id == event.receiver_id and not future.done():
                    future.set_result(event)
                    self._lp_status[lp_id] = BkSysCoLPStatus.READY
            
            # Remove fulfilled waiters
            self._event_waiters[event.event_type] = [
                (lid, f) for lid, f in waiters
                if lid != event.receiver_id or not f.done()
            ]
            
            count += 1
            self.stats["events_processed"] += 1
        
        return count
    
    def run(self, max_iterations: int = None) -> tp.Dict:
        """Run the coroutine event loop.
        
        Args:
            max_iterations: Optional maximum number of iterations.
            
        Returns:
            Dictionary with simulation statistics.
        """
        return asyncio.run(self._run_async(max_iterations))
    
    async def _run_async(self, max_iterations: int = None) -> tp.Dict:
        """Async implementation of the event loop.
        
        Args:
            max_iterations: Optional maximum number of iterations.
            
        Returns:
            Dictionary with simulation statistics.
        """
        if self._fixed:  # [IS_FIXED] F4, F7, F9
            return await self._run_async_fixed(max_iterations)
        # Create tasks for all registered LPs
        self._create_lp_tasks()
        
        self._running = True
        start_wall = time.perf_counter()
        iteration = 0
        
        logger.info(f"Starting coroutine event loop (end_time={self.end_time})")
        
        try:
            # Let coroutines run once to initialize events
            await asyncio.sleep(0)
            
            while self._running:
                if max_iterations and iteration >= max_iterations:
                    logger.info(f"Reached max iterations ({max_iterations})")
                    break
                
                # Check for tasks and status
                for lp_id, task in list(self._lp_coroutines.items()):
                    if isinstance(task, asyncio.Task) and task.done():
                        if self._lp_status.get(lp_id) != BkSysCoLPStatus.TERMINATED:
                            logger.debug(f"LP {lp_id} task completed")
                            self._lp_status[lp_id] = BkSysCoLPStatus.TERMINATED
                            try:
                                task.result()
                            except Exception as e:
                                logger.error(f"LP {lp_id} task failed: {e}")
                
                # Process all events at current time
                processed = self._process_events_at_current_time()
                if processed > 0:
                    logger.debug(f"Processed {processed} events at time {self._current_time}")
                
                # After processing events, elapse new events to progress time
                if processed > 0:
                    # Elapse a few iterations to allow coroutines to run
                    for _ in range(3):
                        await asyncio.sleep(0)
                    continue
                
                # Check  ready coroutines
                ready_lps = [
                    lp_id for lp_id, status in self._lp_status.items()
                    if status == BkSysCoLPStatus.READY
                ]
                if ready_lps:
                    # After processing coroutines, elapse new events to progress time
                    for _ in range(3):
                        await asyncio.sleep(0)
                    continue
                
                # No events and no ready coroutines, process time advancement
                time_advanced = self._advance_time_to_next_event()
                if not time_advanced:
                    alive_lps = [lp_id for lp_id, status in self._lp_status.items()
                             if status != BkSysCoLPStatus.TERMINATED]
                    if alive_lps:
                        logger.info("All LPs terminated - simulation complete")
                    else:
                        logger.warning(
                            "No events or timers left before end_time; "
                            f"stranded LPs: "
                            f"{ {lp_id: self._lp_waiting_for.get(lp_id) for lp_id in alive_lps} }")
                    break

                # After processing time advancement, elapse new events to progress time
                for _ in range(3):
                    await asyncio.sleep(0)
                logger.debug(f"Advanced time to {self._current_time}")

                # Update next iteration                
                iteration += 1

        except Exception as e:
            logger.error(f"Event loop error: {e}")
            raise
        finally:
            self._running = False
            pending = [t for t in self._lp_coroutines.values()
                       if isinstance(t, asyncio.Task) and not t.done()]
            for t in pending:
                t.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            self.stats["wall_time"] = time.perf_counter() - start_wall
            logger.info(f"Coroutine event loop finished. "
                       f"Events: {self.stats['events_processed']}, "
                       f"Switches: {self.stats['context_switches']}, "
                       f"Wall time: {self.stats['wall_time']:.4f}s")
        
        return self.get_stats()
    
    def _run_ready_coroutines(self) -> None:
        """Run one step of each ready coroutine.

        Args: None
        """
        ready_lps = [lp_id for lp_id, status in self._lp_status.items()
                    if status == BkSysCoLPStatus.READY]
        
        for lp_id in ready_lps:
            task = self._lp_coroutines.get(lp_id)
            if task and not task.done():
                try:
                    if task.done():
                        self._lp_status[lp_id] = BkSysCoLPStatus.TERMINATED
                        if self._on_lp_complete:
                            self._on_lp_complete(lp_id)
                        self.stats["coroutines_scheduled"] += 1
                except Exception as e:
                    logger.error(f"Coroutine LP {lp_id} error: {e}")
                    self._lp_status[lp_id] = BkSysCoLPStatus.TERMINATED
    
    def get_stats(self) -> tp.Dict:
        """Get simulation statistics.
        
        Returns:
            Dictionary with simulation statistics.
        """
        return dict(self.stats)
    
    def stop(self) -> None:
        """Stop the event loop.
        
        Args: None
        """
        self._running = False

    # ======================================================================
    # [IS_FIXED] Fixed versions. Used only when the loop was built with
    # IS_FIXED = True (see bkitevsim/fixes.py); the originals above are untouched.
    # ======================================================================
    def _create_lp_tasks_fixed(self) -> None:
        """F8: same as the original, and counts stats['coroutines_scheduled']."""
        for lp_id, coro_factory in list(self._lp_coroutines.items()):
            if callable(coro_factory):
                task = asyncio.create_task(coro_factory())
                self._lp_coroutines[lp_id] = task
                self.stats["coroutines_scheduled"] += 1

    def _schedule_event_fixed(self, event: Event) -> None:
        """F6: refuse events in the simulated past (causality violation)."""
        if event.timestamp < self._current_time:
            raise ValueError(
                f"Causality violation: {event!r} is scheduled at t={event.timestamp} "
                f"but simulated time is already t={self._current_time}")
        self._event_queue.push(event)

    def _start_sim_timer(self, lp_id: int, timeout: tp.Optional[float]):
        """F3: a future that the loop resolves when SIMULATED time reaches now + timeout."""
        if not timeout:  # same meaning as the original `if timeout:`
            return None
        timer = self.create_future()
        deadline = self._current_time + timeout
        self._time_waiters.push((deadline, lp_id, timer), priority=deadline)
        return timer

    @staticmethod
    def _cancel_sim_timer(timer) -> None:
        # A cancelled timer is skipped (lazily dropped) by _advance_time_to_next_event_fixed,
        # so it does not make the loop jump to its deadline.
        if timer is not None and not timer.done():
            timer.cancel()

    async def _wait_for_event_fixed(self, lp_id: int, event_type: str,
                                    timeout: float = None) -> Event:
        """F3: timeout counted in SIMULATED time, raises TIMEOUT_ERROR (asyncio.TimeoutError).

        Original: asyncio.wait_for() counts wall-clock seconds, and when it fires the
        code raises the undefined name EVENT_TIMEOUT_ERROR -> NameError.
        """
        future = self.create_future()
        self._event_waiters[event_type].append((lp_id, future))
        self._lp_status[lp_id] = BkSysCoLPStatus.WAITING_EVENT
        self._lp_waiting_for[lp_id] = event_type
        timer = self._start_sim_timer(lp_id, timeout)
        try:
            if timer is None:
                event = await future
            else:
                await asyncio.wait({future, timer}, return_when=FIRST_COMPLETED)
                if not future.done():
                    raise TIMEOUT_ERROR(f"Timeout waiting for event type '{event_type}' "
                                        f"after {timeout} simulated time units")
                event = future.result()
            self.stats["context_switches"] += 1  # F8: the LP is resumed
            return event
        finally:
            self._lp_status[lp_id] = BkSysCoLPStatus.READY
            self._cancel_sim_timer(timer)
            if not future.done():
                future.cancel()
                self._event_waiters[event_type] = [
                    (lid, f) for lid, f in self._event_waiters[event_type] if f is not future]

    async def _wait_until_time_fixed(self, lp_id: int, target_time: float) -> float:
        """F8: same as the original, and counts stats['context_switches']."""
        if target_time <= self._current_time:
            return self._current_time
        future = self.create_future()
        self._time_waiters.push((target_time, lp_id, future), priority=target_time)
        self._lp_status[lp_id] = BkSysCoLPStatus.WAITING_TIME
        self._lp_waiting_for[lp_id] = target_time
        try:
            await future
            self.stats["context_switches"] += 1
            return self._current_time
        finally:
            self._lp_status[lp_id] = BkSysCoLPStatus.READY

    def _drop_cancelled_time_waiters(self) -> None:
        while not self._time_waiters.is_empty():
            _, _, future = self._time_waiters.peek()
            if not future.done():
                return
            self._time_waiters.pop()

    def _advance_time_to_next_event_fixed(self) -> bool:
        """F10: next time = min(next event, next live timer) using only the public
        PriorityQueue API (the original also scanned LadderQueue._buckets / _heap)."""
        self._drop_cancelled_time_waiters()
        next_event_time = self._event_queue.peek_priority()
        next_waiter_time = None if self._time_waiters.is_empty() else self._time_waiters.peek()[0]

        next_time = None
        if next_event_time is not None and next_event_time <= self.end_time:
            next_time = next_event_time
        if next_waiter_time is not None and next_waiter_time <= self.end_time:
            if next_time is None or next_waiter_time < next_time:
                next_time = next_waiter_time
        if next_time is None:
            return False

        self._current_time = next_time
        while not self._time_waiters.is_empty() and self._time_waiters.peek()[0] <= next_time:
            _, lp_id, future = self._time_waiters.pop()
            if not future.done():
                future.set_result(next_time)
                self._lp_status[lp_id] = BkSysCoLPStatus.READY
        return True

    def _process_events_at_current_time_fixed(self) -> int:
        """F5: each event wakes at most ONE waiter of its receiver (FIFO), not all of them.
        F7: an exception raised by handle_event propagates out of run()."""
        count = 0
        while not self._event_queue.is_empty():
            next_priority = self._event_queue.peek_priority()
            if next_priority is None or next_priority > self._current_time:
                break
            event = self._event_queue.pop()
            if event is None:
                break
            if self._on_event:
                self._on_event(event)

            lp_instance = self._lp_instances.get(event.receiver_id)
            if lp_instance is not None:
                lp_instance.set_local_virt_time(event.timestamp)
                logger.debug(f"SYNC: LP {event.receiver_id} -> {event.timestamp:.3f} "
                             f"(GVT={self._current_time:.3f})")
                lp_instance.handle_event(event)  # F7: not wrapped in try/except
            else:
                logger.warning(f"No LP {event.receiver_id} registered, dropping {event!r}")

            waiters = self._event_waiters.get(event.event_type, [])
            for i, (lp_id, future) in enumerate(waiters):
                if lp_id == event.receiver_id and not future.done():
                    future.set_result(event)
                    self._lp_status[lp_id] = BkSysCoLPStatus.READY
                    del waiters[i]
                    break  # F5: one waiter per event
            self._event_waiters[event.event_type] = [(lid, f) for lid, f in waiters
                                                     if not f.done()]
            count += 1
            self.stats["events_processed"] += 1
        return count

    async def _settle(self, max_passes: int = 1_000_000) -> None:
        """F4: yield to asyncio until NO callback is ready, i.e. every task of every LP
        is blocked. Only then is it safe to advance simulated time.

        The original yields exactly 3 times and decides 'blocked' from one status per
        LP, which is wrong as soon as an LP runs several tasks (gather / TaskGroup /
        create_task): a finished child sets the LP to READY forever and the loop
        spins without advancing time.
        """
        ready = getattr(asyncio.get_running_loop(), "_ready", None)
        if ready is None:  # non-CPython loop without a ready queue: original heuristic
            for _ in range(3):
                await asyncio.sleep(0)
            return
        for _ in range(max_passes):
            await asyncio.sleep(0)
            if not ready:
                return
        raise RuntimeError("LP coroutines never became idle: is an LP busy-looping on "
                           "asyncio.sleep(0) instead of waiting in simulated time?")

    def _reap_finished_tasks(self) -> None:
        """F7: an LP coroutine that raised stops the simulation with that exception."""
        for lp_id, task in list(self._lp_coroutines.items()):
            if isinstance(task, asyncio.Task) and task.done() \
                    and self._lp_status.get(lp_id) != BkSysCoLPStatus.TERMINATED:
                self._lp_status[lp_id] = BkSysCoLPStatus.TERMINATED
                if self._on_lp_complete:
                    self._on_lp_complete(lp_id)
                if not task.cancelled() and task.exception() is not None:
                    raise RuntimeError(f"LP {lp_id} coroutine failed") from task.exception()

    def _log_end(self) -> None:
        """F9: correct end-of-run message (the original condition is inverted)."""
        alive = {lp_id: self._lp_waiting_for.get(lp_id)
                 for lp_id, task in self._lp_coroutines.items()
                 if isinstance(task, asyncio.Task) and not task.done()}
        if not alive:
            logger.info("All LPs terminated - simulation complete")
            return
        stranded = {lp_id: w for lp_id, w in alive.items()
                    if self._lp_status.get(lp_id) == BkSysCoLPStatus.WAITING_EVENT}
        if stranded:
            logger.warning(f"No events or timers left before end_time={self.end_time}; "
                           f"LPs waiting for events that will never arrive: {stranded}")
        else:
            logger.info(f"Reached end_time={self.end_time} - simulation complete "
                        f"(LPs still waiting: {alive})")

    async def _run_async_fixed(self, max_iterations: int = None) -> tp.Dict:
        """F4 + F7 + F9. One iteration:
            1. let every coroutine run until all are blocked        (_settle)
            2. deliver every event at the current time; if any, go to 1
            3. otherwise jump to the next event / timer; if none, stop
        """
        self._create_lp_tasks()
        self._running = True
        start_wall = time.perf_counter()
        iteration = 0
        logger.info(f"Starting coroutine event loop (end_time={self.end_time}, IS_FIXED)")
        try:
            await self._settle()
            while self._running:
                if max_iterations and iteration >= max_iterations:
                    logger.info(f"Reached max iterations ({max_iterations})")
                    break
                self._reap_finished_tasks()
                if self._process_events_at_current_time() > 0:
                    await self._settle()
                    continue
                if not self._advance_time_to_next_event():
                    self._log_end()
                    break
                logger.debug(f"Advanced time to {self._current_time}")
                await self._settle()
                iteration += 1
            self._reap_finished_tasks()
        finally:
            self._running = False
            pending = [t for t in self._lp_coroutines.values()
                       if isinstance(t, asyncio.Task) and not t.done()]
            for t in pending:
                t.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            self.stats["wall_time"] = time.perf_counter() - start_wall
            logger.info(f"Coroutine event loop finished. "
                        f"Events: {self.stats['events_processed']}, "
                        f"Switches: {self.stats['context_switches']}, "
                        f"Wall time: {self.stats['wall_time']:.4f}s")
        return self.get_stats()


class BkSysCoLogicalProcess(BkSysLogicalProcess):
    """
    Base class for Coroutine BkSysLogicalProcesses.
    Events are delivered via handle_event().
    The default handle_event implementation buffers events.
    
    Attributes:
        _event_loop: Reference to the associated BkSysCoEventLoop.
        _lookahead: Lookahead time for event scheduling.
    """

    def __init__(self, lp_id: int, initial_state: tp.Optional[BkSysLogicalProcessState] = None, **kwargs):
        """Initialize a BkSysCoLogicalProcess.
        
        Args:
            lp_id: Unique identifier for this logical process.
            initial_state: Optional initial state.
            **kwargs: Additional keyword arguments. Supports 'lookahead'.
        """
        super().__init__(lp_id, initial_state)
        self._event_loop: tp.Optional[BkSysCoEventLoop] = None
        self._lookahead = kwargs.get('lookahead', 0.001)
        self._pending_events: tp.List[Event] = []  # Buffer for events received while not waiting
    
    def set_event_loop(self, event_loop: BkSysCoEventLoop) -> None:
        """Set the event loop reference (called by dispatcher).
        
        Args:
            event_loop: The BkSysCoEventLoop to associate with this LP.
        """
        self._event_loop = event_loop
    
    def send_event(self, event: Event) -> None:
        """Send an event through the event loop.
        
        Args:
            event: The event to send.
        """
        if self._event_loop:
            self._event_loop.schedule_event(event)
        else:
            # Fallback to base class behavior
            super().send_event(event)
    
    
    def _create_future(self):
        """Create a new PDES future via the event loop.
        
        Returns:
            A new BkSysFuture instance.
            
        Raises:
            RuntimeError: If event loop is not set.
        """
        if not self._event_loop:
            raise RuntimeError("Event loop not set")
        return self._event_loop.create_future()
    
    async def advance_time(self, delta: float) -> float:
        """Advance virtual time by delta.
        
        Args:
            delta: Time delta to advance.
            
        Returns:
            New current virtual time.
            
        Raises:
            RuntimeError: If event loop is not set.
        """
        if not self._event_loop:
            raise RuntimeError("Event loop not set")
        return await self._event_loop.advance_time(self.lp_id, delta)
    
    def elapse_virt_time(self, delta: float) -> float:
        """Elapse the Local Virtual Time by a delta (local to this LP).
        
        Args:
            delta: Time delta to elapse (must be non-negative).
            
        Returns:
            New local virtual time.
            
        Raises:
            ValueError: If delta is negative.
        """
        if delta < 0:
            raise ValueError("Delta must be non-negative")
        self.local_virt_time += delta
        return self.local_virt_time
    
    def handle_event(self, event: Event) -> None:
        """Handle an incoming event by buffering it for wait_for consumption.
        The event is buffered and will be consumed by wait_for/wait_for_multiple.
        
        Args:
            event: The event to handle.
        """
        self._pending_events.append(event)
    
    async def wait_for(self, event_type: str, timeout: float = None) -> Event:
        """Wait for an event of the given type and wrap the event loop's wait_for_event.
        
        Args:
            event_type: Type of event to wait for.
            timeout: Optional timeout in wall-clock seconds.
            
        Returns:
            The received event.
            
        Raises:
            TIMEOUT_ERROR: If timeout expires before event arrives.
            RuntimeError: If event loop is not set.
        """
        if self._event_loop is not None and self._event_loop._fixed:  # [IS_FIXED] F1, F2
            return await self._wait_for_fixed(event_type, timeout)
        if not self._event_loop:
            raise RuntimeError("Event loop not set")
        return await self._event_loop.wait_for_event(self.lp_id, event_type, timeout)
    
    async def wait_until(self, target_time: float) -> float:
        """Wait until virtual time reaches target_time.
        
        Args:
            target_time: Target virtual time to wait for.
            
        Returns:
            Current virtual time (which will be >= target_time).
            
        Raises:
            RuntimeError: If event loop is not set.
        """
        if not self._event_loop:
            raise RuntimeError("Event loop not set")
        return await self._event_loop.wait_until_time(self.lp_id, target_time)
    
    async def wait_for_multiple(self, event_types: tp.List[str], timeout: float = None) -> Event:
        """Wait for any of multiple event types.
        
        Args:
            event_types: List of event types to wait for.
            timeout: Optional timeout in wall-clock seconds.
            
        Returns:
            The first received event.
            
        Raises:
            TIMEOUT_ERROR: If timeout expires before any event arrives.
            RuntimeError: If event loop is not set.
        """
        if self._event_loop is not None and self._event_loop._fixed:  # [IS_FIXED] F2, F3
            return await self._wait_for_multiple_fixed(event_types, timeout)
        if not self._event_loop:
            raise RuntimeError("Event loop not set")
        
        # Check pending event
        for i, pending_event in enumerate(self._pending_events):
            if pending_event.event_type in event_types:
                self._pending_events.pop(i)
                return pending_event
        
        # Check future 
        futures = []
        for et in event_types:
            future = self._event_loop.create_future()
            self._event_loop._event_waiters[et].append((self.lp_id, future))
            futures.append((et, future))
        
        self._event_loop._lp_status[self.lp_id] = BkSysCoLPStatus.WAITING_EVENT
        self._event_loop._lp_waiting_for[self.lp_id] = event_types
        
        try:
            # Extract future objects
            future_objects = [f for _, f in futures]
            if timeout:
                done, pending = await asyncio.wait(future_objects, timeout=timeout, return_when=FIRST_COMPLETED)
            else:
                done, pending = await asyncio.wait(future_objects, return_when=FIRST_COMPLETED)
            
            # Cancel pending futures
            for et, future in futures:
                if future not in done:
                    future.cancel()
            
            # Clean up waiters
            for et, future in futures:
                waiters = self._event_loop._event_waiters[et]
                self._event_loop._event_waiters[et] = [(lid, f) for lid, f in waiters if lid != self.lp_id]
            
            self._event_loop._lp_status[self.lp_id] = BkSysCoLPStatus.READY
            
            # Return the completed event
            # Buffer any additional completed events
            completed_events = []
            for future in done:
                if not future.cancelled():
                    completed_events.append(future.result())
            
            if completed_events:
                # Return the first event
                event = completed_events[0]
                # Buffer the rest
                for buffered_event in completed_events[1:]:
                    self._pending_events.append(buffered_event)
                return event
            
            raise RuntimeError("No future completed")
            
        except TIMEOUT_ERROR:
            self._event_loop._lp_status[self.lp_id] = BkSysCoLPStatus.READY
            for et, future in futures:
                waiters = self._event_loop._event_waiters[et]
                self._event_loop._event_waiters[et] = [(lid, f) for lid, f in waiters if lid != self.lp_id]
            raise
    
    # ======================================================================
    # [IS_FIXED] Fixed versions, used when this LP's event loop has IS_FIXED = True.
    # ======================================================================
    def _discard_pending(self, event: Event) -> None:
        """Remove one specific event (by identity) from the pending buffer, if present."""
        for i, pending_event in enumerate(self._pending_events):
            if pending_event is event:
                del self._pending_events[i]
                return

    async def _wait_for_fixed(self, event_type: str, timeout: float = None) -> Event:
        """F1: an event that arrived while this LP was not waiting is taken from the
        buffer instead of being lost. F2: the buffered copy of the event that woke us
        is dropped, so it is not returned a second time. F3: see wait_for_event."""
        for i, pending_event in enumerate(self._pending_events):
            if pending_event.event_type == event_type:
                return self._pending_events.pop(i)
        event = await self._event_loop.wait_for_event(self.lp_id, event_type, timeout)
        self._discard_pending(event)
        return event

    async def _wait_for_multiple_fixed(self, event_types: tp.List[str],
                                       timeout: float = None) -> Event:
        """F2: no duplicate (buffered copy dropped). F3: timeout in SIMULATED time and
        raises TIMEOUT_ERROR (the original's asyncio.wait(timeout=) is wall-clock and
        then hits RuntimeError("No future completed")). Results ordered by timestamp
        (the original read them from an unordered set)."""
        loop = self._event_loop
        for i, pending_event in enumerate(self._pending_events):
            if pending_event.event_type in event_types:
                return self._pending_events.pop(i)

        futures = []
        for et in event_types:
            future = loop.create_future()
            loop._event_waiters[et].append((self.lp_id, future))
            futures.append((et, future))
        loop._lp_status[self.lp_id] = BkSysCoLPStatus.WAITING_EVENT
        loop._lp_waiting_for[self.lp_id] = event_types
        timer = loop._start_sim_timer(self.lp_id, timeout)
        try:
            waitset = [f for _, f in futures] + ([timer] if timer is not None else [])
            await asyncio.wait(waitset, return_when=FIRST_COMPLETED)
            events = sorted((f.result() for _, f in futures if f.done() and not f.cancelled()),
                            key=lambda e: e.timestamp)
            if not events:
                raise TIMEOUT_ERROR(f"Timeout waiting for event types {event_types} "
                                    f"after {timeout} simulated time units")
            loop.stats["context_switches"] += 1
            event = events[0]
            self._discard_pending(event)
            for other in events[1:]:
                if not any(p is other for p in self._pending_events):
                    self._pending_events.append(other)
            return event
        finally:
            loop._lp_status[self.lp_id] = BkSysCoLPStatus.READY
            loop._cancel_sim_timer(timer)
            for et, future in futures:
                if not future.done():
                    future.cancel()
                loop._event_waiters[et] = [(lid, f) for lid, f in loop._event_waiters[et]
                                           if f is not future]

    # Abstract method implementations
    def initialize(self) -> None:
        """Initialize is handled by coroutine_run."""
        pass
    
    def coroutine_run(self) -> tp.Awaitable[None]:
        """Main coroutine - must be implemented by subclasses."""
        raise NotImplementedError


# Export commonly used types
__all__ = [
    "BkSysCoLPStatus",
    "BkSysCoEventLoop",
    "BkSysCoLogicalProcess",
    "BkSysFuture",
    "CANCELLED_ERROR",
    "TIMEOUT_ERROR",
    "FIRST_COMPLETED",
    "FIRST_EXCEPTION",
    "ALL_COMPLETED",
]