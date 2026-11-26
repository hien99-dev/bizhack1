"""Procrastinate app: the Postgres-native job queue.

Run a worker with ``uv run procrastinate --app bizhack.db.queue.app worker``.
The connection string is read from ``DATABASE_URL`` when the pool connects, not at import.
"""

from __future__ import annotations

import os

from procrastinate import App, PsycopgConnector

from bizhack.db.conn import database_url

# Modules that define @app.task functions; each stage module is appended here as it is built.
TASK_MODULES: tuple[str, ...] = ()

DEFAULT_QUEUE_POOL_MAX_SIZE = 3

app = App(
    connector=PsycopgConnector(
        conninfo=database_url,  # psycopg_pool resolves callables lazily
        min_size=1,
        max_size=int(os.environ.get("QUEUE_POOL_MAX_SIZE", "").strip() or DEFAULT_QUEUE_POOL_MAX_SIZE),
    ),
    import_paths=list(TASK_MODULES),
)
