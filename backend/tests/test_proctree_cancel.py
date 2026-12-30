"""Regression tests for proctree.run_argv cancellation semantics on Python 3.11.

1. External cancellation arriving on the same event-loop turn that
   proc.communicate() completes must NOT be swallowed (CPython 3.11
   asyncio.wait_for race, GH-84787 / GH-98504).
2. Cancelling run_argv() while a subprocess is running must kill and
   reap the child process instead of leaking it.
"""
from __future__ import annotations

import asyncio
import sys

import pytest

from ccpipe import proctree


async def test_run_argv_does_not_swallow_cancel_on_completion_race(monkeypatch):
    loop = asyncio.get_running_loop()
    started = asyncio.Event()
    done_fut: asyncio.Future[tuple[bytes, bytes]] = loop.create_future()

    class FakeProc:
        returncode = 0

        async def communicate(self):
            started.set()
            return await done_fut

        def kill(self):
            pass

        async def wait(self):
            return self.returncode

    async def fake_exec(*_args, **_kwargs):
        return FakeProc()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

    task = asyncio.create_task(proctree.run_argv(["fake"], timeout=5.0))
    await started.wait()

    # Resolve communicate() and cancel the caller on the exact same loop turn.
    done_fut.set_result((b"ok\n", b""))
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task


async def test_run_argv_kills_and_reaps_subprocess_on_cancel(monkeypatch):
    real_exec = asyncio.create_subprocess_exec
    spawned: list[asyncio.subprocess.Process] = []
    ready = asyncio.Event()

    async def tracking_exec(*args, **kwargs):
        proc = await real_exec(*args, **kwargs)
        spawned.append(proc)
        ready.set()
        return proc

    monkeypatch.setattr(asyncio, "create_subprocess_exec", tracking_exec)

    task = asyncio.create_task(
        proctree.run_argv([sys.executable, "-c", "import time; time.sleep(30)"], timeout=30.0)
    )
    await ready.wait()
    proc = spawned[0]
    assert proc.returncode is None

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert proc.returncode is not None, (
        f"subprocess pid={proc.pid} was not killed/reaped on cancel (returncode={proc.returncode!r})"
    )
