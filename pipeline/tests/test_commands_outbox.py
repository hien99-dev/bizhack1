"""bizhack.commands: outbox primitives, built-in handlers, runner hook, worker loop and CLI."""

from __future__ import annotations

import asyncio
import sys
import types
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import psycopg
import pytest
from psycopg import AsyncConnection, errors
from typer.testing import CliRunner

from bizhack.commands import (
    COMMAND_KINDS,
    CommandWorker,
    claim_next,
    complete,
    enqueue,
    fail,
    get_command,
    load_plugins,
    register_campaign_runner,
    register_handler,
    requeue_stale,
)
from bizhack.commands import handlers as h
from bizhack.commands import worker as worker_mod

pytestmark = pytest.mark.db


@pytest.fixture(autouse=True)
def _clean_registry() -> Iterator[None]:
    h.reset_registry()
    yield
    h.reset_registry()


@pytest.fixture
def db_url(pg_fresh_db: Any) -> str:
    return pg_fresh_db(migrated=True)


@pytest.fixture
async def aconn(db_url: str) -> AsyncIterator[AsyncConnection[Any]]:
    async with await AsyncConnection.connect(db_url, autocommit=True) as conn:
        yield conn


def _campaign(url: str, status: str = "draft", budget: float = 10.0) -> uuid.UUID:
    with psycopg.connect(url) as conn:
        row = conn.execute(
            """
            insert into campaign (name, country, icp_keys, condition_text, lead_target, budget_usd, status)
            values ('c', 'RS', '{play_centre}', 'kids events', 10, %s, %s) returning id
            """,
            (budget, status),
        ).fetchone()
    assert row is not None
    return row[0]


def _status(url: str, campaign_id: uuid.UUID) -> str:
    with psycopg.connect(url) as conn:
        row = conn.execute("select status from campaign where id = %s", (campaign_id,)).fetchone()
    assert row is not None
    return row[0]


def _org(url: str, campaign_id: uuid.UUID, n: int) -> list[uuid.UUID]:
    ids = []
    with psycopg.connect(url) as conn:
        for i in range(n):
            oid = conn.execute(
                "insert into org (country, name_orig) values ('RS', %s) returning id", (f"Org {i}",)
            ).fetchone()[0]  # type: ignore[index]
            conn.execute(
                "insert into campaign_org (campaign_id, org_id, priority) values (%s, %s, %s)",
                (campaign_id, oid, float(i)),
            )
            ids.append(oid)
    return ids


async def _run(url: str, **kw: Any) -> CommandWorker:
    worker = CommandWorker(url, retry_backoff_s=0, **kw)
    await worker.run_once()
    return worker


# ---------------------------------------------------------------------------------------------- outbox


async def test_enqueue_notifies_on_commit(db_url: str, aconn: AsyncConnection[Any]) -> None:
    cid = _campaign(db_url)
    async with await AsyncConnection.connect(db_url, autocommit=True) as listener:
        await listener.execute("listen bizhack_command")
        command_id = await enqueue(aconn, "campaign.start", campaign_id=cid, created_by="test")
        notes = [n async for n in listener.notifies(timeout=5, stop_after=1)]
    assert [(n.channel, n.payload) for n in notes] == [("bizhack_command", str(command_id))]
    cmd = await get_command(aconn, command_id)
    assert cmd is not None and (cmd.status, cmd.attempts, cmd.created_by, cmd.payload) == (
        "pending",
        0,
        "test",
        {},
    )
    with pytest.raises(ValueError, match="unknown command kind"):
        await enqueue(aconn, "campaign.explode", campaign_id=cid)


async def test_command_constraints(db_url: str, aconn: AsyncConnection[Any]) -> None:
    cid = _campaign(db_url)
    with pytest.raises(errors.CheckViolation):
        await aconn.execute("insert into command (kind) values ('campaign.start')")
    with pytest.raises(errors.CheckViolation):
        await aconn.execute("insert into command (kind, campaign_id) values ('org.rerun_stage', %s)", (cid,))
    with pytest.raises(errors.CheckViolation):
        await aconn.execute(
            "insert into command (kind, campaign_id, payload) values ('campaign.start', %s, '[]')", (cid,)
        )
    assert set(COMMAND_KINDS) == set(h.BUILTIN_HANDLERS)


async def test_claim_is_fifo_and_skip_locked(db_url: str, aconn: AsyncConnection[Any]) -> None:
    cid = _campaign(db_url)
    first = await enqueue(aconn, "campaign.pause", campaign_id=cid)
    second = await enqueue(aconn, "campaign.resume", campaign_id=cid)
    async with await AsyncConnection.connect(db_url) as tx_conn:  # holds its row lock until commit
        claimed = await claim_next(tx_conn)
        assert (
            claimed is not None
            and claimed.id == first
            and claimed.status == "running"
            and claimed.attempts == 1
        )
        other = await claim_next(aconn)
        assert other is not None and other.id == second
        assert await claim_next(aconn) is None
        await tx_conn.commit()
    await complete(aconn, first, {"ok": True})
    done = await get_command(aconn, first)
    assert done is not None and done.status == "done" and done.result == {"ok": True} and done.finished_at
    assert await fail(aconn, second, "boom", retry=True) == "pending"
    # Backoff: a retried command is not claimable until attempts x backoff seconds passed.
    assert await claim_next(aconn, retry_backoff_s=3600) is None
    again = await claim_next(aconn, retry_backoff_s=0)
    assert again is not None and again.id == second and again.attempts == 2
    assert await fail(aconn, second, "boom again") == "failed"
    assert (await get_command(aconn, second)).error == "boom again"  # type: ignore[union-attr]


async def test_claim_filters_by_kind(db_url: str, aconn: AsyncConnection[Any]) -> None:
    cid = _campaign(db_url)
    await enqueue(aconn, "campaign.pause", campaign_id=cid)
    rel = await enqueue(aconn, "campaign.release", campaign_id=cid, payload={"n": 1})
    got = await claim_next(aconn, kinds=("campaign.release",))
    assert got is not None and got.id == rel


async def test_reaper_requeues_or_fails_stale_running(db_url: str, aconn: AsyncConnection[Any]) -> None:
    cid = _campaign(db_url)
    a = await enqueue(aconn, "campaign.pause", campaign_id=cid)
    b = await enqueue(aconn, "campaign.resume", campaign_id=cid)
    await aconn.execute(
        "update command set status = 'running', started_at = now() - interval '1 hour', "
        "attempts = case when id = %s then 1 else 3 end",
        (a,),
    )
    assert await requeue_stale(aconn, older_than_s=60, max_attempts=3) == 2
    ca, cb = await get_command(aconn, a), await get_command(aconn, b)
    assert ca is not None and ca.status == "pending" and "reaped" in (ca.error or "")
    assert cb is not None and cb.status == "failed" and cb.finished_at is not None


# ---------------------------------------------------------------------------------------------- handlers


async def test_status_transitions(db_url: str, aconn: AsyncConnection[Any]) -> None:
    cid = _campaign(db_url, "approved")
    ids = [
        await enqueue(aconn, k, campaign_id=cid)
        for k in ("campaign.start", "campaign.pause", "campaign.pause", "campaign.resume", "campaign.cancel")
    ]
    worker = await _run(db_url)
    results = [(await get_command(aconn, i)) for i in ids]
    assert [c.status for c in results] == ["done"] * 5  # type: ignore[union-attr]
    start, pause, pause2, resume, cancel = (c.result for c in results)  # type: ignore[union-attr]
    assert start == {"status": "running", "previous_status": "approved", "note": "no runner registered"}
    assert pause == {"status": "paused", "previous_status": "running", "changed": True}
    assert pause2 == {"status": "paused", "changed": False}
    assert resume["status"] == "running" and resume["note"] == "no runner registered"  # type: ignore[index]
    assert cancel["status"] == "done" and cancel["cancelled"] is True  # type: ignore[index]
    assert _status(db_url, cid) == "done"
    assert worker.stats.done == 5 and worker.stats.failed == 0


async def test_invalid_transitions_fail_without_retry(db_url: str, aconn: AsyncConnection[Any]) -> None:
    done = _campaign(db_url, "done")
    broke = _campaign(db_url, "paused", budget=1.0)
    await aconn.execute(
        "insert into provider_call (provider, adapter, adapter_version, capability, purpose, campaign_id, "
        "unit_type, est_usd, request_hash, status) "
        "values ('x', 'x', '1', 'llm', 'qualify', %s, 'tokens', 1.5, 'h', 'ok')",
        (broke,),
    )
    a = await enqueue(aconn, "campaign.start", campaign_id=done)
    b = await enqueue(aconn, "campaign.resume", campaign_id=broke)
    c = await enqueue(aconn, "campaign.pause", campaign_id=_campaign(db_url, "draft"))
    await _run(db_url)
    ca, cb, cc = [await get_command(aconn, i) for i in (a, b, c)]
    assert ca.status == "failed" and ca.attempts == 1 and "cannot start" in ca.error  # type: ignore[union-attr,operator]
    assert cb.status == "failed" and "budget exhausted" in cb.error  # type: ignore[union-attr,operator]
    assert cc.status == "failed" and "cannot pause" in cc.error  # type: ignore[union-attr,operator]
    assert _status(db_url, broke) == "paused"


async def test_cancel_fails_other_pending_commands(db_url: str, aconn: AsyncConnection[Any]) -> None:
    cid = _campaign(db_url, "running")
    cancel = await enqueue(aconn, "campaign.cancel", campaign_id=cid)
    later = await enqueue(aconn, "campaign.release", campaign_id=cid, payload={"n": 5})
    await _run(db_url)
    assert (await get_command(aconn, cancel)).result["pending_commands_cancelled"] == 1  # type: ignore[union-attr,index]
    lc = await get_command(aconn, later)
    assert lc is not None and lc.status == "failed" and lc.error == "campaign cancelled"


async def test_release_and_rerun_stage(db_url: str, aconn: AsyncConnection[Any]) -> None:
    cid = _campaign(db_url, "running")
    orgs = _org(db_url, cid, 5)
    rel = await enqueue(aconn, "campaign.release", campaign_id=cid, payload={"n": 2})
    bad = await enqueue(aconn, "campaign.release", campaign_id=cid, payload={"n": "lots"})
    rerun = await enqueue(
        aconn, "org.rerun_stage", campaign_id=cid, org_id=orgs[0], payload={"stage": "crawl"}
    )
    unknown = await enqueue(
        aconn, "org.rerun_stage", campaign_id=cid, org_id=orgs[1], payload={"stage": "nope"}
    )
    await _run(db_url)
    assert (await get_command(aconn, rel)).result == {"released": 2, "requested": 2}  # type: ignore[union-attr]
    with psycopg.connect(db_url) as conn:
        released = conn.execute(
            "select org_id from campaign_org where status = 'released' and released_at is not null "
            "order by priority desc"
        ).fetchall()
    assert [r[0] for r in released] == [orgs[4], orgs[3], orgs[0]]  # top-2 by priority + the crawl re-run
    assert (await get_command(aconn, bad)).status == "failed"  # type: ignore[union-attr]
    assert (await get_command(aconn, rerun)).result == {"stage": "crawl", "status": "released"}  # type: ignore[union-attr]
    assert "unknown stage" in (await get_command(aconn, unknown)).error  # type: ignore[union-attr,operator]


async def test_compile_placeholder_and_custom_handler(db_url: str, aconn: AsyncConnection[Any]) -> None:
    cid = _campaign(db_url)
    first = await enqueue(aconn, "campaign.compile", campaign_id=cid)
    await _run(db_url)
    assert (await get_command(aconn, first)).result == {"note": "no handler registered for campaign.compile"}  # type: ignore[union-attr]

    seen: list[Any] = []

    async def compile_cmd(ctx: h.CommandContext) -> dict[str, Any]:
        await ctx.conn.execute(
            "update campaign set current_spec_version = 1 where id = %s", (ctx.command.campaign_id,)
        )
        seen.append(ctx.command.payload)
        return {"spec_version": 1, "campaign": ctx.command.campaign_id}

    register_handler("campaign.compile", compile_cmd)
    second = await enqueue(aconn, "campaign.compile", campaign_id=cid, payload={"why": "test"})
    await _run(db_url)
    assert seen == [{"why": "test"}]
    assert (await get_command(aconn, second)).result == {"spec_version": 1, "campaign": str(cid)}  # type: ignore[union-attr]
    with pytest.raises(ValueError):
        register_handler("campaign.nope", compile_cmd)


async def test_handler_writes_roll_back_on_error(db_url: str, aconn: AsyncConnection[Any]) -> None:
    cid = _campaign(db_url)

    async def broken(ctx: h.CommandContext) -> None:
        await ctx.conn.execute(
            "update campaign set name = 'changed' where id = %s", (ctx.command.campaign_id,)
        )
        raise RuntimeError("transient")

    register_handler("campaign.compile", broken)
    cmd = await enqueue(aconn, "campaign.compile", campaign_id=cid)
    worker = await _run(db_url, max_attempts=3)
    got = await get_command(aconn, cmd)
    assert (
        got is not None
        and got.status == "failed"
        and got.attempts == 3
        and "RuntimeError: transient" in got.error
    )  # type: ignore[operator]
    assert worker.stats.retried == 2 and worker.stats.failed == 1
    with psycopg.connect(db_url) as conn:
        assert conn.execute("select name from campaign where id = %s", (cid,)).fetchone() == ("c",)


async def test_campaign_runner_called_after_commit(db_url: str, aconn: AsyncConnection[Any]) -> None:
    cid = _campaign(db_url, "approved")
    seen: list[str] = []

    def runner(ctx: h.CommandContext) -> dict[str, Any]:  # sync hooks are fine too
        seen.append(_status(db_url, ctx.command.campaign_id))  # another connection sees the commit
        return {"enqueued": 3}

    register_campaign_runner(runner)
    cmd = await enqueue(aconn, "campaign.start", campaign_id=cid)
    await _run(db_url)
    assert seen == ["running"]
    assert (await get_command(aconn, cmd)).result == {  # type: ignore[union-attr]
        "status": "running",
        "previous_status": "approved",
        "runner": "called",
        "runner_result": {"enqueued": 3},
    }


async def test_background_runner_records_outcome(db_url: str, aconn: AsyncConnection[Any]) -> None:
    cid = _campaign(db_url, "paused")
    gate = asyncio.Event()

    async def runner(ctx: h.CommandContext) -> dict[str, Any]:
        cur = await ctx.conn.execute("select status from campaign where id = %s", (ctx.command.campaign_id,))
        status = (await cur.fetchone())[0]  # type: ignore[index]
        gate.set()
        return {"saw": status}

    register_campaign_runner(runner, background=True)
    cmd = await enqueue(aconn, "campaign.resume", campaign_id=cid)
    await _run(db_url)  # run_once waits for background runners
    assert gate.is_set()
    got = await get_command(aconn, cmd)
    assert got is not None and got.status == "done" and got.result["runner"] == "background"  # type: ignore[index]
    assert got.result["runner_outcome"] == {"ok": True, "result": {"saw": "running"}}  # type: ignore[index]


async def test_worker_wakes_on_notify(db_url: str, aconn: AsyncConnection[Any]) -> None:
    cid = _campaign(db_url, "running")
    worker = CommandWorker(db_url, poll_interval_s=30)  # polling alone would take 30 s
    task = asyncio.create_task(worker.run_forever())
    await asyncio.sleep(0.5)
    cmd = await enqueue(aconn, "campaign.pause", campaign_id=cid)
    try:
        for _ in range(100):
            got = await get_command(aconn, cmd)
            if got is not None and got.status == "done":
                break
            await asyncio.sleep(0.05)
        assert got is not None and got.status == "done"
    finally:
        worker.stop()
        await asyncio.wait_for(task, 5)  # stop() is honoured within ~1 s
    assert _status(db_url, cid) == "paused"


# ---------------------------------------------------------------------------------------------- plugins + CLI


def test_load_plugins(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = types.ModuleType("bizhack_test_plugin")
    calls: list[str] = []
    mod.__dict__["registered"] = calls
    monkeypatch.setitem(sys.modules, "bizhack_test_plugin", mod)
    monkeypatch.setenv(worker_mod.PLUGINS_ENV, "bizhack_test_plugin, ")
    # the default plugin (bizhack.campaign.commands, the campaign runner) loads first
    assert load_plugins() == ["bizhack.campaign.commands", "bizhack_test_plugin"]
    monkeypatch.setattr(worker_mod, "DEFAULT_PLUGIN_MODULES", ("bizhack_no_such_default_plugin",))
    assert load_plugins() == ["bizhack_test_plugin"]  # a missing default plugin is skipped
    with pytest.raises(ModuleNotFoundError):
        load_plugins(["bizhack_no_such_plugin_xyz"])


def test_cli_worker_commands_once(db_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from bizhack.cli import app

    cid = _campaign(db_url, "approved")
    with psycopg.connect(db_url) as conn:
        conn.execute("insert into command (kind, campaign_id) values ('campaign.start', %s)", (cid,))
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.delenv(worker_mod.PLUGINS_ENV, raising=False)
    monkeypatch.setattr(worker_mod, "DEFAULT_PLUGIN_MODULES", ())  # no campaign runner: status only
    res = CliRunner().invoke(app, ["worker", "commands", "--once"])
    assert res.exit_code == 0, res.output
    assert "campaign runner: none" in res.output and "commands: 1 done, 0 failed" in res.output
    assert _status(db_url, cid) == "running"
