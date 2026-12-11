import asyncio
from types import SimpleNamespace
from threading import Event

import pytest

from soil_color_orgc.service_admission import Admission
from soil_color_orgc.service_ops import OpsCounters
from soil_color_orgc.service_api import process_upload


def test_fifo_full_and_reuse():
    async def scenario():
        ops=OpsCounters()
        gate=Admission(1,2,1.,ops)
        assert await gate.acquire() is None
        first=asyncio.create_task(gate.acquire())
        await asyncio.sleep(0)
        second=asyncio.create_task(gate.acquire())
        await asyncio.sleep(0)
        assert ops.queue_depth==2
        assert await gate.acquire()=="queue_full"
        gate.release()
        assert await first is None
        assert not second.done()
        gate.release()
        assert await second is None
        gate.release()
        assert ops.active_uploads==0 and ops.queue_depth==0
        assert ops.queue_outcomes["admitted"]==2
        assert ops.queue_rejections["queue_full"]==1
        assert ops.queue_peak==2
        assert await gate.acquire() is None
        gate.release()
    asyncio.run(scenario())


def test_timeout_and_cancellation_during_handoff():
    async def scenario():
        ops=OpsCounters()
        gate=Admission(1,2,.02,ops)
        assert await gate.acquire() is None
        assert await gate.acquire()=="queue_timeout"
        assert ops.queue_depth==0 and ops.active_uploads==1
        queued=asyncio.create_task(gate.acquire())
        await asyncio.sleep(0)
        gate.release()
        queued.cancel()
        with pytest.raises(asyncio.CancelledError):
            await queued
        assert ops.queue_depth==0 and ops.active_uploads==0
        assert ops.queue_outcomes=={"admitted":0,"timeout":1,"cancelled":1}
        assert await gate.acquire() is None
        gate.release()
        assert ops.queue_rejections["queue_timeout"]==1
        text=ops.prometheus("experimental",1,2,.02)
        assert 'soilvision_queue_wait_seconds_count 2' in text
        assert 'soilvision_queue_depth 0' in text
    asyncio.run(scenario())


def test_body_not_read_before_admission_and_cancelled_worker_holds_slot():
    async def scenario():
        ops=OpsCounters()
        gate=Admission(1,1,1.,ops)
        read=asyncio.Event()
        entered=Event()
        finish=Event()
        class Request:
            headers={"content-type":"image/png"}
            app=SimpleNamespace(state=SimpleNamespace(admission=gate))
            async def stream(self):
                read.set()
                yield b"synthetic"
        def processor(*args):
            entered.set()
            assert finish.wait(3)
            return {"ok":True}
        assert await gate.acquire() is None
        task=asyncio.create_task(process_upload(Request(),processor))
        try:
            await asyncio.sleep(0)
            assert not read.is_set() and ops.queue_depth==1
            gate.release()
            await asyncio.wait_for(read.wait(),1)
            assert await asyncio.to_thread(entered.wait,1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert ops.active_uploads==1
            waiter=asyncio.create_task(gate.acquire())
            await asyncio.sleep(0)
            assert not waiter.done()
            finish.set()
            assert await asyncio.wait_for(waiter,1) is None
            gate.release()
            assert ops.active_uploads==0 and ops.queue_depth==0
        finally:
            finish.set()
    asyncio.run(scenario())
