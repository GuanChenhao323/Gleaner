"""Bounded dispatch through the production reading coordinator."""

import asyncio
from collections import Counter
from types import SimpleNamespace

import pytest

from gleaner.core.protocol_reading import ProtocolReading


def session(origin):
    return SimpleNamespace(monitor=SimpleNamespace(policy=SimpleNamespace(origin=origin)))


async def test_global_and_site_limits_leave_capacity_for_other_sites():
    protocol = ProtocolReading(None)
    protocol.sessions = {i: session("slow" if i < 12 else f"site-{i % 2}") for i in range(24)}
    release, full = asyncio.Event(), asyncio.Event()
    active, peak, calls = Counter(), Counter(), []

    async def check(bound):
        origin = bound.monitor.policy.origin
        calls.append(bound)
        active[origin] += 1
        peak[origin] = max(peak[origin], active[origin])
        peak["total"] = max(peak["total"], active.total())
        if active.total() == 8:
            full.set()
        try:
            await release.wait()
        finally:
            active[origin] -= 1

    protocol.check = check
    task = asyncio.create_task(protocol.tick())
    try:
        await asyncio.wait_for(full.wait(), 2)
        assert active["slow"] == 4
        assert active.total() == 8
        await protocol.tick()  # A second host tick must not duplicate work.
        assert len(calls) == 8
    finally:
        release.set()
        await asyncio.wait_for(task, 2)
    assert len(calls) == len({id(bound) for bound in calls}) == 24
    assert peak["total"] == 8 and max(v for k, v in peak.items() if k != "total") <= 4
    assert active.total() == 0


async def test_cancel_joins_checks_and_releases_dispatcher():
    protocol = ProtocolReading(None, concurrency=2)
    protocol.sessions = {i: session("site") for i in range(5)}
    entered, release = asyncio.Event(), asyncio.Event()
    active = 0

    async def check(bound):
        nonlocal active
        active += 1
        if active == 2:
            entered.set()
        try:
            await release.wait()
        finally:
            active -= 1

    protocol.check = check
    task = asyncio.create_task(protocol.tick())
    await asyncio.wait_for(entered.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert active == 0 and not protocol._lock.locked()
    release.set()
    await asyncio.wait_for(protocol.tick(), 2)
    assert active == 0


async def test_failed_check_does_not_stop_other_pages_or_expose_content(caplog):
    protocol = ProtocolReading(None, concurrency=1)
    bad, good = session("site"), session("site")
    protocol.sessions = {1: bad, 2: good}
    completed = []

    async def check(bound):
        if bound is bad:
            raise RuntimeError("PRIVATE_COOKIE_AND_HTML")
        completed.append(bound)

    protocol.check = check
    await protocol.tick()
    assert completed == [good]
    assert "local page check failed" in caplog.text
    assert "PRIVATE_COOKIE_AND_HTML" not in caplog.text


@pytest.mark.parametrize(
    "limits", [{"concurrency": 0}, {"concurrency": True}, {"per_origin_concurrency": 0}]
)
def test_invalid_limits(limits):
    with pytest.raises(ValueError):
        ProtocolReading(None, **limits)
