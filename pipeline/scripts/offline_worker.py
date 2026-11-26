"""Offline command worker: the console's campaign commands run the REAL campaign runner (S0..S11,
real Gateway, ledger, cache, CSV), but every provider call is answered from the recorded fixtures of
tests/test_campaign_e2e.py through respx: Apify kaix Maps + Instagram, OpenRouter and the orgs'
websites (any other URL gets a 404). No API keys are read, nothing leaves the machine, $0 spend.

Use it to demo or develop the console against a throwaway database without spending money:

    BIZHACK_ENV_FILE= DATABASE_URL=postgresql://... uv run python scripts/offline_worker.py [--once]

Every campaign it runs gets the same fictional Novi Sad fixture universe (Igraonica Zeka, Time 2 Play,
Hotel Dunavski Cvet, ...), whatever areas / ICPs the console asked for. Never point it at a database
with real campaign data: the fixture verdicts and LLM cache rows would mix with real ones.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import os
import signal
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

# Never read pipeline/.env and never carry real provider keys into this process.
os.environ["BIZHACK_ENV_FILE"] = ""
for _key in (
    "OPENROUTER_API_KEY", "APIFY_TOKEN", "REOON_API_KEY", "SERPER_API_KEY", "DATAFORSEO_PASSWORD",
    "SCRAPECREATORS_API_KEY", "GOOGLE_API_KEY",
):  # fmt: skip
    os.environ.pop(_key, None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

import httpx  # noqa: E402
import respx  # noqa: E402
import test_campaign_e2e as fx  # noqa: E402  (fixtures + mocks of the offline end-to-end test)
from psycopg_pool import AsyncConnectionPool  # noqa: E402

from bizhack.campaign import commands as campaign_commands  # noqa: E402
from bizhack.campaign.runner import RunConfig  # noqa: E402
from bizhack.campaign.runtime import Runtime  # noqa: E402
from bizhack.commands import CommandWorker  # noqa: E402
from bizhack.commands import handlers as command_handlers  # noqa: E402
from bizhack.gateway import Settings  # noqa: E402


async def main(url: str, once: bool) -> None:
    pool: AsyncConnectionPool = AsyncConnectionPool(url, min_size=1, max_size=6, open=False)
    await pool.open()
    try:
        with respx.mock(assert_all_called=False) as router:
            mocks = fx.Mocks(router, fx.LLM())

            @asynccontextmanager
            async def runtime() -> AsyncIterator[Runtime]:
                async with httpx.AsyncClient() as client:
                    gateway = fx.make_gateway(client, pool)
                    yield Runtime(url=url, pool=pool, gateway=gateway, settings=Settings(), client=client)

            def hook(cfg: RunConfig) -> RunConfig:
                cfg.today, cfg.mx_lookup = fx.TODAY, fx.fake_mx
                return cfg

            command_handlers.reset_registry()
            campaign_commands.set_runtime_factory(runtime, hook)
            campaign_commands.register()
            worker = CommandWorker(url, poll_interval_s=2.0, retry_backoff_s=0)
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGINT, signal.SIGTERM):
                with contextlib.suppress(NotImplementedError, RuntimeError):
                    loop.add_signal_handler(sig, worker.stop)
            print("offline worker: fixtures only (no keys, no network); waiting for commands", flush=True)
            if once:
                await worker.run_once()
            else:
                await worker.run_forever()
            s = worker.stats
            kaix, ig, llm = mocks.paid_calls()
            print(
                f"commands: {s.done} done, {s.failed} failed; mocked calls: kaix {kaix}, instagram {ig}, "
                f"openrouter {llm}",
                flush=True,
            )
    finally:
        campaign_commands.set_runtime_factory(None)
        await pool.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--once", action="store_true", help="process pending commands, then exit")
    args = parser.parse_args()
    db_url = os.environ.get("DATABASE_URL", "")
    if not db_url or ":54330/" in db_url:
        sys.exit("set DATABASE_URL to a THROWAWAY database (not the compose DB on 54330)")
    asyncio.run(main(db_url, args.once))
