"""Command-line entry point: ``bizhack <group> <command>``.

Sub-apps are mounted from their packages, so each package owns its commands:

- ``bizhack db ...``                 bizhack.db.cli (``app``)
- ``bizhack worker commands``        bizhack.commands.cli (``register_worker``)
- ``bizhack campaign ...``           bizhack.campaign.cli, when that package exists

Plugin convention (``OPTIONAL_SUBAPPS``): a module may expose ``app: typer.Typer`` (mounted as
``bizhack <name>``) and/or ``register_worker(worker_app)`` (adds ``bizhack worker <cmd>``).
"""

from __future__ import annotations

import importlib
from types import ModuleType

import typer

from bizhack.commands import cli as commands_cli
from bizhack.db import cli as db_cli

app = typer.Typer(help="BizHack lead-gen pipeline CLI", no_args_is_help=True)
worker_app = typer.Typer(help="Long-running workers.", no_args_is_help=True)

# (module, mount name) of packages other agents add later; skipped while the package is missing.
OPTIONAL_SUBAPPS: tuple[tuple[str, str], ...] = (("bizhack.campaign.cli", "campaign"),)


@app.callback()
def main() -> None:
    """BizHack lead-gen pipeline."""


@app.command()
def version() -> None:
    """Print the package version."""
    from importlib.metadata import version as v

    typer.echo(v("bizhack"))


def _import_optional(module: str) -> ModuleType | None:
    """Import ``module``; None only when it (or its package) does not exist yet."""
    try:
        return importlib.import_module(module)
    except ModuleNotFoundError as exc:
        if exc.name is not None and (module == exc.name or module.startswith(exc.name + ".")):
            return None
        raise


def mount(module: ModuleType, name: str | None) -> None:
    sub = getattr(module, "app", None)
    if isinstance(sub, typer.Typer) and name:
        app.add_typer(sub, name=name)
    register = getattr(module, "register_worker", None)
    if callable(register):
        register(worker_app)


mount(db_cli, "db")
mount(commands_cli, None)
for _module, _name in OPTIONAL_SUBAPPS:
    if (_mod := _import_optional(_module)) is not None:
        mount(_mod, _name)
app.add_typer(worker_app, name="worker")


if __name__ == "__main__":
    app()
