"""The normal browser lease and authenticated page check share one saved Moodle item."""

import asyncio
import hashlib
import json
import uuid
from dataclasses import replace

import httpx
import pytest
import test_reading_sources as reading_tests
from monitoring_helpers import Stream, cookie
from test_browser_capture import batch
from test_monitoring_moodle import page
from test_resident_monitoring import resident

from gleaner.monitoring.host import LocalPageHost
from gleaner.monitoring.models import SafeResponse
from gleaner.monitoring.transport import HTTPXTransport
from gleaner.net.http import Headers, Request

setup = reading_tests.setup

URL = "https://moodle.must.edu.mo/mod/assign/view.php?id=7"


async def source_fixture(
    setup, *, account="account-a", device="device-a", number=7, session_id=None
):
    reading, _, native, db = setup
    url = URL.replace("id=7", f"id={number}")
    req = batch(f"scope-{number}", (f"assignment:{number}",))
    req["device_id"] = device
    req["binding"].update(
        adapter="moodle", origin="https://moodle.must.edu.mo", account_key=account
    )
    target = req["targets"][0]
    target["locator"].update(url=url, frame_url=url)
    target.update(supported=False, enabled=False)
    target["recipe"].pop("selector")
    target["recipe"].update(adapter="moodle", version=2, strategy="snapshot", url=url)
    target["raw"] = {
        "title": f"Lab {number}",
        "text": "Original",
        "fields": {"course": "", "subtype": "moodle_assignment"},
    }
    req["reading"] = {
        "version": 1,
        "url": url,
        "query": f"lab {number}",
        "source": "moodle",
        "match_scope": "content",
        "intent": {
            "version": 2,
            "query": f"lab {number}",
            "kind": "auto",
            "target": f"lab {number}",
            "fields": [],
        },
        "view": {},
        "choice": "",
        "binding": req["binding"],
        "resident": resident(),
    }
    if session_id:
        req["reading"]["resident"]["session_id"] = session_id
    receipt = await native.capture(1, req)
    sid = receipt["reading_source_id"]
    job = (await reading.claim(1, {"device_id": req["device_id"]}))["job"]
    payload = {
        "schema_version": 1,
        "status": "success",
        "device_id": job["device_id"],
        "lease": job["lease"],
        "revision": job["revision"],
        "account_key": req["binding"]["account_key"],
        "resident": req["reading"]["resident"],
        "snapshot": {"binding": req["binding"], "targets": req["targets"]},
    }
    await reading.result(1, job["id"], payload)
    await db.execute("UPDATE reading_sources SET next_at=0 WHERE id=?", sid)
    return (
        await reading.own(1, sid),
        receipt["results"][0]["item_id"],
        req["reading"]["resident"]["page_id"],
    )


@pytest.mark.parametrize("case", ["changed", "wrong_account", "missing_intro"])
async def test_browser_protocol_handoff_real_contract(setup, tmp_path, case):
    reading, _, _, db = setup
    row, iid, pid = await source_fixture(setup)
    host = LocalPageHost(reading, tmp_path, 0, "a" * 32)
    await host.server.start()
    params = {"source_id": row["id"], "device_id": row["device_id"], "revision": row["revision"]}

    async def control(action, **fields):
        data = {**params, "action": action, **fields}
        req = Request(
            "POST",
            "/api/v1/page-control-ticket",
            headers=Headers({"Origin": host.origin}),
            body=json.dumps(data).encode(),
        )
        req.context["auth_via"] = "bearer"
        ticket = (await host.ticket(req, {"id": 1})).json()
        req = Request(
            "POST",
            "/api/monitor/v2/session",
            headers=Headers(
                {
                    "Origin": host.origin,
                    "Host": f"127.0.0.1:{host.server.port}",
                    "Content-Type": "application/json",
                    "X-Gleaner-Page-Ticket": ticket["ticket"],
                }
            ),
            body=json.dumps(data).encode(),
        )
        answer = await host.handle(req)
        assert answer.status == 200, answer.json()
        assert (await host.handle(req)).status == 401
        return answer.json()

    try:
        proof = hashlib.sha256(f"{host.epoch}|{row['id']}|moodle|42".encode()).hexdigest()
        await control("authorize", account_proof=proof, epoch=host.epoch)
        bound = reading.protocol.sessions[row["id"]]
        await reading.heartbeat(1, {"device_id": row["device_id"], "pages": {pid: "absent"}})
        await reading.protocol.tick()
        assert await db.fetchval("SELECT COUNT(*) FROM reading_jobs") == 1
        await control(
            "supply",
            cookies=[cookie()],
            epoch=host.epoch,
            auth_revision=0,
            request_id=str(uuid.uuid4()),
            reason="initial",
        )
        orig = bound.monitor.transport

        class Fixture:
            async def fetch(self, plan, lease):
                text = page(title="Lab 7", text="Updated").replace(
                    b"id=42", b"id=43" if case == "wrong_account" else b"id=42"
                )
                if case == "missing_intro":
                    text = text.replace(
                        b'<div id="intro"><div class="no-overflow">Updated</div></div>',
                        b'<div class="activity-dates"><p><strong>Due:</strong> 2027-06-12</p></div>',
                    )
                return SafeResponse(200, URL, "text/html", text)

        bound.monitor.transport = Fixture()
        try:
            assert (await reading.claim(1, {"device_id": row["device_id"]}))["job"] is None
            await reading.protocol.tick()
        finally:
            bound.monitor.transport = orig
        after = await reading.own(1, row["id"])
        if case == "missing_intro":
            assert after["last_result"] == "protocol_unsupported"
            assert await db.fetchval("SELECT body FROM items WHERE id=?", iid) == "Original"
        elif case == "wrong_account":
            assert after["last_result"] == "protocol_account_required"
            assert await db.fetchval("SELECT body FROM items WHERE id=?", iid) == "Original"
        else:
            assert after["last_result"] == "changed"
            assert await db.fetchval("SELECT body FROM items WHERE id=?", iid) == "Updated"
            await reading.heartbeat(1, {"device_id": row["device_id"], "pages": {pid: "present"}})
            await db.execute("UPDATE reading_sources SET next_at=0 WHERE id=?", row["id"])
            assert (await reading.claim(1, {"device_id": row["device_id"]}))["job"]
    finally:
        await host.close()


async def test_restart_restores_task_and_rate_budget_without_reactivating_revoked_session(
    setup, tmp_path
):
    reading, _, _, _ = setup
    row, _, _ = await source_fixture(setup)
    first = LocalPageHost(reading, tmp_path, 0, "a" * 32)
    await first.start()
    proof = hashlib.sha256(f"{first.epoch}|{row['id']}|moodle|42".encode()).hexdigest()
    common = {"revision": row["revision"], "device_id": row["device_id"]}
    try:
        state = await first.session(
            row, {**common, "action": "authorize", "epoch": first.epoch, "account_proof": proof}
        )
        task_id = state["task_id"]
        bound = reading.protocol.sessions[row["id"]]
        bound.monitor.access_not_before = 2_040_000_000
        bound.monitor.next_due_at = 2_040_000_600
        bound.monitor.pause()
        await first.session(
            row, {**common, "action": "revoke", "epoch": first.epoch, "auth_revision": 0}
        )
    finally:
        await first.close()
    second = LocalPageHost(reading, tmp_path, 0, "a" * 32)
    await second.start()
    try:
        restored = reading.protocol.sessions[row["id"]]
        status = await second.session(row, {**common, "action": "status"})
        assert status["state"] == "revoked" and status["epoch"] != first.epoch
        assert status["task_id"] == task_id and not restored.monitor.task.enabled
        assert (
            restored.monitor.next_due_at == 2_040_000_600
            and restored.monitor.access_not_before == 2_040_000_000
        )
        assert not restored.proof and not restored.available(row)
    finally:
        await second.close()


@pytest.mark.parametrize("change", ["none", "revoke", "pause"])
async def test_host_loop_checks_same_site_pages_while_one_response_waits(setup, tmp_path, change):
    reading, _, _, db = setup
    host = LocalPageHost(reading, tmp_path, 0, "a" * 32)
    waiting, release, healthy = asyncio.Event(), asyncio.Event(), asyncio.Event()
    starts, fixtures = [], []
    session_id = str(uuid.uuid4())

    async def resolver(hostname, port):
        return ["1.1.1.1"]

    async def send(request):
        await request.extensions["trace"]("http11.send_request_headers.started", {})
        await request.extensions["trace"]("http11.send_request_headers.complete", {})
        if request.url.path == "/robots.txt":
            return httpx.Response(
                200,
                headers={"Content-Type": "text/plain"},
                stream=Stream(b"User-agent: *\nAllow: /\n"),
            )
        number = int(request.url.params["id"])
        starts.append(asyncio.get_running_loop().time())
        if number == 7:
            waiting.set()
            await release.wait()
        else:
            healthy.set()
        body = page(title=f"Lab {number}", text="Updated").replace(
            b"cmid-7", f"cmid-{number}".encode()
        )
        return httpx.Response(200, headers={"Content-Type": "text/html"}, stream=Stream(body))

    try:
        for number in (7, 8):
            row, iid, pid = await source_fixture(setup, number=number, session_id=session_id)
            await db.execute("UPDATE reading_sources SET next_at=2000000000 WHERE id=?", row["id"])
            proof = hashlib.sha256(f"{host.epoch}|{row['id']}|moodle|42".encode()).hexdigest()
            bound = host.build(row, proof)
            monitor = bound.monitor
            monitor.auth.import_cookies(
                bound.task.auth_context_id,
                [cookie()],
                backend_epoch=host.epoch,
                expected_revision=0,
                request_id=str(uuid.uuid4()),
            )
            old = monitor.transport
            # Accelerate the registered two-second gap without removing pacing.
            assert old.policy.host_gap_s == 2
            monitor.transport = HTTPXTransport(
                replace(old.policy, host_gap_s=0.02),
                monitor.auth,
                pacing=old.pacing,
                resolver=resolver,
                engine=httpx.MockTransport(send),
            )
            await old.close()
            fixtures.append((row, iid, pid, bound))
        assert fixtures[0][3].monitor.transport.pacing is fixtures[1][3].monitor.transport.pacing
        await reading.heartbeat(
            1, {"device_id": "device-a", "pages": {f[2]: "absent" for f in fixtures}}
        )
        await db.execute("UPDATE reading_sources SET next_at=0")
        for row, _, _, bound in fixtures:
            current = await reading.own(1, row["id"])
            assert current["revision"] == bound.revision, current
            assert reading.due(current, 2000000000), current
            assert await reading.protocol.eligible(current, 0), current
        # Exercise the actual host loop, not the experiment's SiteScheduler.
        host.worker = asyncio.create_task(host.run())
        await asyncio.wait_for(waiting.wait(), 2)
        await asyncio.wait_for(healthy.wait(), 2)
        for _ in range(200):
            if fixtures[1][3].active is None:
                break
            await asyncio.sleep(0.01)
        assert fixtures[1][3].active is None
        assert await db.fetchval("SELECT body FROM items WHERE id=?", fixtures[1][1]) == "Updated"
        first = fixtures[0][3]
        assert first.active is not None
        if change == "revoke":
            ctx = first.monitor.auth.context(first.task.auth_context_id)
            await first.monitor.auth.revoke(ctx.auth_id, ctx.revision)
        elif change == "pause":
            first.monitor.pause()
        # A second tick must not start duplicate requests while the first is active.
        await reading.protocol.tick()
        assert len(starts) == 2 and starts[1] - starts[0] >= 0.02
        release.set()
        for _ in range(200):
            if all(bound.active is None for _, _, _, bound in fixtures):
                break
            await asyncio.sleep(0.01)
        assert all(bound.active is None for _, _, _, bound in fixtures)
        for index, (_row, iid, _, bound) in enumerate(fixtures):
            expected = "Original" if index == 0 and change != "none" else "Updated"
            assert await db.fetchval("SELECT body FROM items WHERE id=?", iid) == expected
            assert bound.monitor.pending is None
        assert await db.fetchval("SELECT COUNT(*) FROM reading_jobs") == 4
    finally:
        release.set()
        await host.close()
