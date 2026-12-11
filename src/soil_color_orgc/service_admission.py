"""Bounded FIFO asynchronous admission, shared by all image endpoints.

One event loop / one process. No image bodies read by this gate. A semaphore
reservation is returned on waiter cancellation, including cancellation during
handoff, by asyncio.BoundedSemaphore. Never call from another thread.
"""
import asyncio
from time import monotonic


class Admission:
    def __init__(self, active, waiting, timeout, ops):
        if active<1 or waiting<0 or timeout<=0:
            raise ValueError("Invalid admission policy")
        self.slots=asyncio.BoundedSemaphore(active)
        self.max_waiting=waiting
        self.timeout=timeout
        self.waiting=0
        self.ops=ops

    async def acquire(self):
        # asyncio Semaphore respects earlier pending waiters. No suspension
        # between checking availability and immediate acquisition on this loop.
        if not self.slots.locked():
            await self.slots.acquire()
            self.ops.upload_started()
            return None
        if self.waiting>=self.max_waiting:
            self.ops.upload_rejected("queue_full")
            return "queue_full"
        self.waiting+=1
        self.ops.queue_entered()
        start=monotonic()
        outcome="cancelled"
        try:
            async with asyncio.timeout(self.timeout):
                await self.slots.acquire()
            outcome="admitted"
            self.ops.upload_started()
            return None
        except TimeoutError:
            outcome="timeout"
            self.ops.upload_rejected("queue_timeout")
            return "queue_timeout"
        finally:
            self.waiting-=1
            self.ops.queue_left(outcome,monotonic()-start)

    def release(self):
        self.slots.release()
        self.ops.upload_finished()
