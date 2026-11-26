"""MX lookups with a fake async resolver: punycode, null MX, caching, transient errors."""

from __future__ import annotations

from types import SimpleNamespace

import dns.exception
import dns.name
import dns.resolver
import pytest

from bizhack.email.mx import MxLookupError, clear_mx_cache, has_mx, lookup_mx, mx_provider


class FakeResolver:
    def __init__(self, answers: dict[str, list[tuple[int, str]] | Exception]) -> None:
        self.answers = answers
        self.queries: list[tuple[str, str]] = []

    async def resolve(self, qname: str, rdtype: str = "A", **kwargs):
        self.queries.append((qname, rdtype))
        found = self.answers.get(qname, dns.resolver.NXDOMAIN())
        if isinstance(found, Exception):
            raise found
        return [SimpleNamespace(preference=p, exchange=dns.name.from_text(h)) for p, h in found]


@pytest.fixture(autouse=True)
def _fresh_cache():
    clear_mx_cache()
    yield
    clear_mx_cache()


async def test_has_mx_and_provider():
    resolver = FakeResolver({"muzej.hr": [(10, "alt1.aspmx.l.google.com."), (1, "ASPMX.L.GOOGLE.COM.")]})
    info = await lookup_mx("Muzej.HR", resolver=resolver)
    assert info.hosts == ("aspmx.l.google.com", "alt1.aspmx.l.google.com")
    assert info.provider == "google"
    assert await has_mx("muzej.hr", resolver=resolver)


async def test_idn_domain_is_queried_as_punycode():
    resolver = FakeResolver({"xn--e1ado2a4h.xn--90a3ac": [(10, "mail.xn--e1ado2a4h.xn--90a3ac.")]})
    assert await has_mx("музеј.срб", resolver=resolver)
    assert resolver.queries == [("xn--e1ado2a4h.xn--90a3ac", "MX")]
    assert (await lookup_mx("музеј.срб", resolver=resolver)).provider == "other"


@pytest.mark.parametrize(
    "answer",
    [dns.resolver.NXDOMAIN(), dns.resolver.NoAnswer(), [(0, ".")]],  # missing, no MX, null MX (RFC 7505)
)
async def test_no_usable_mx(answer):
    resolver = FakeResolver({"nema.hr": answer})
    assert not await has_mx("nema.hr", resolver=resolver)


async def test_results_are_cached():
    resolver = FakeResolver({"muzej.hr": [(10, "mx.muzej.hr.")], "nema.hr": dns.resolver.NXDOMAIN()})
    for _ in range(3):
        assert await has_mx("muzej.hr", resolver=resolver)
        assert not await has_mx("nema.hr", resolver=resolver)
    assert resolver.queries == [("muzej.hr", "MX"), ("nema.hr", "MX")]


async def test_cache_ttl_expiry():
    resolver = FakeResolver({"muzej.hr": [(10, "mx.muzej.hr.")]})
    await lookup_mx("muzej.hr", resolver=resolver, ttl_s=0)
    await lookup_mx("muzej.hr", resolver=resolver, ttl_s=0)
    assert len(resolver.queries) == 2


@pytest.mark.parametrize("exc", [dns.exception.Timeout(), dns.resolver.NoNameservers()])
async def test_transient_errors_raise_and_are_not_cached(exc):
    resolver = FakeResolver({"muzej.hr": exc})
    with pytest.raises(MxLookupError):
        await has_mx("muzej.hr", resolver=resolver)
    resolver.answers["muzej.hr"] = [(10, "mx.muzej.hr.")]
    assert await has_mx("muzej.hr", resolver=resolver)


async def test_invalid_domain_skips_dns():
    resolver = FakeResolver({})
    assert not await has_mx("not a domain", resolver=resolver)
    assert resolver.queries == []


@pytest.mark.parametrize(
    ("hosts", "expected"),
    [
        (["muzej-hr.mail.protection.outlook.com"], "microsoft"),
        (["mx.zoho.eu"], "zoho"),
        (["mx.carnet.hr"], "carnet"),
        (["mail.muzej.hr"], "other"),
        ([], None),
    ],
)
def test_mx_provider(hosts, expected):
    assert mx_provider(hosts) == expected
