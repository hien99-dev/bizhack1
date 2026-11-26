"""Wire adapters and a Gateway from Settings (adapters without credentials are left out)."""

from __future__ import annotations

from collections.abc import Mapping

import httpx

from bizhack.email.verify import ReoonVerifier
from bizhack.gateway.adapters.apify import ApifyActorAdapter
from bizhack.gateway.adapters.base import Adapter
from bizhack.gateway.adapters.instagram import InstagramProfileAdapter
from bizhack.gateway.adapters.kaix import KaixMapsAdapter
from bizhack.gateway.adapters.openrouter import OpenRouterAdapter
from bizhack.gateway.adapters.serp import ApifyScraperlinkSerp, SerperAdapter
from bizhack.gateway.budget import BudgetPolicy
from bizhack.gateway.cache import Cache
from bizhack.gateway.ledger import Ledger
from bizhack.gateway.router import Gateway
from bizhack.gateway.routes import RouteTable
from bizhack.gateway.settings import Settings
from bizhack.gateway.types import Capability


def build_adapters(settings: Settings, client: httpx.AsyncClient) -> dict[str, Adapter]:
    adapters: list[Adapter] = []
    if settings.openrouter_api_key:
        adapters.append(
            OpenRouterAdapter(
                client, settings.openrouter_api_key.get_secret_value(), base_url=settings.openrouter_base_url
            )
        )
    if settings.serper_api_key:
        adapters.append(SerperAdapter(client, settings.serper_api_key.get_secret_value()))
    if settings.apify_token:
        token = settings.apify_token.get_secret_value()
        apify = ApifyActorAdapter(client, token)
        # Maps sweeps of a large city can run longer than the default 10-minute poll budget.
        long_runs = ApifyActorAdapter(client, token, max_polls=360)
        adapters += [
            apify,
            ApifyScraperlinkSerp(apify),
            KaixMapsAdapter(long_runs),
            InstagramProfileAdapter(apify),
        ]
    if settings.reoon_api_key:
        adapters.append(ReoonVerifier(client, settings.reoon_api_key.get_secret_value()))
    return {a.name: a for a in adapters}


def route_variables(settings: Settings) -> dict[str, str]:
    """Values for ``${...}`` placeholders in routes.yaml."""
    return {"COMPILE_MODEL": settings.compile_model} if settings.compile_model else {}


def build_gateway(
    settings: Settings,
    client: httpx.AsyncClient,
    ledger: Ledger,
    *,
    cache: Cache | Mapping[Capability, Cache] | None = None,
    budget: BudgetPolicy | None = None,
    routes: RouteTable | None = None,
) -> Gateway:
    routes = routes or RouteTable.from_yaml(variables=route_variables(settings))
    return Gateway(routes, build_adapters(settings, client), ledger, cache=cache, budget=budget)
