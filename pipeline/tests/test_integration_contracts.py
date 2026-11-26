"""Cross-module contracts that must hold without Docker: SQL CHECK vocabularies vs the Python
Literals that write them, ledger columns, seeded routes vs registered adapters, the
normalise/lexicon/email modules agreeing on keys, and the 11 country packs (lexicons/countries.yaml)
agreeing with the schema, the lexicon files and the email/normalise domain tables.
(test_db_schema.py runs the live-DB version.)

The SQL side is the *effective* schema: the init migration's table bodies, overridden by any later
migration's ``alter table <t> ... add constraint ... check (...)`` (migrations are never edited).
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path
from typing import get_args

import httpx
import pytest
import respx

from bizhack.countries import check_country_packs, get_pack, load_country_packs
from bizhack.countries.model import ScriptCode
from bizhack.email import VerifyRequest, VerifyResult, candidates, classify_email
from bizhack.email.classify import EmailClass
from bizhack.email.institutional import SHARED_INSTITUTIONAL_DOMAINS, shared_institution
from bizhack.email.lexicons import is_freemail_domain
from bizhack.email.patterns import can_derive
from bizhack.email.tiering import TIERS, Provenance, contact_tier
from bizhack.email.verify import REOON_URL, VerifyStatus
from bizhack.gateway import PROVIDER_CALL_COLUMNS, Capability, InMemoryLedger, RouteTable, Settings
from bizhack.gateway.factory import build_adapters, build_gateway
from bizhack.gateway.ledger import CallStatus
from bizhack.lexicon import compile_condition, match_key
from bizhack.lexicon.matcher import Band
from bizhack.lexicon.model import (
    IcpClass,
    PageKind,
    default_lexicon_dir,
    load_condition,
    load_icp_map,
    load_personas,
)
from bizhack.lexicon.model import Tier as RoleTier
from bizhack.normalise import (
    find_personal_ids,
    name_keys,
    normalise_for_match,
    parse_social,
    site_key,
    to_latin,
)
from bizhack.normalise.ids import (
    RegistryScheme,
    bg_egn_check_digit,
    iso7064_mod11_10_check_digit,
    jmbg_check_digit,
    ro_cnp_check_digit,
)
from bizhack.normalise.text import LANGS, Script, detect_script
from bizhack.normalise.web import is_shared_host

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "supabase" / "migrations"
INIT_SQL = MIGRATIONS_DIR / "20261125000001_init.sql"
# Adapters routed in routes.yaml that other (not yet built) modules will register.
PENDING_ADAPTERS = {"linkedin_xray"}
LEX = default_lexicon_dir()
CONDITION_KEY = "kids_family_events"
PACKS = load_country_packs()
PACK_CODES = list(PACKS)
# org_identifier schemes the integration spec names for the country packs (all must be declared).
SPEC_SCHEMES = {
    "HR_OIB", "RS_MB", "RS_PIB", "BG_EIK", "BG_NEISPUO", "GR_AFM", "GR_GEMI", "GR_MM_SCH_CODE",
    "GR_DIAVGEIA_UID", "RO_CUI", "RO_ONRC_REG", "RO_SIIIR", "SI_MS", "XK_NUI", "AL_NIPT", "MK_EMBS",
    "BA_JIB", "ME_PIB",
}  # fmt: skip
# Source-key schemes written by discovery adapters (init migration comment on org_identifier).
SOURCE_SCHEMES = {"GMAPS_CID", "PLACE_ID", "DFS_ID", "OVERTURE_GERS", "OSM", "WIKIDATA", "FB_PAGE_ID",
                  "IG_USER", "ULAZNICE_ORG", "DOMAIN"}  # fmt: skip
COUNTRY_COLUMNS = [("org", "country"), ("source_record", "country"), ("persona_pack", "country"),
                   ("campaign", "country"), ("provider_route", "country")]  # fmt: skip


@cache
def _sql() -> str:
    return INIT_SQL.read_text(encoding="utf-8")


@cache
def _later_sql() -> tuple[str, ...]:
    """Every migration after the init one, in apply order."""
    return tuple(p.read_text(encoding="utf-8") for p in sorted(MIGRATIONS_DIR.glob("*.sql")) if p != INIT_SQL)


def _altered_checks(table: str, column: str, op: str) -> list[str]:
    """Bodies of ``check (<column> <op> ...)`` re-added by later migrations' ``alter table <table>``."""
    stmt = re.compile(rf"^alter table (?:only )?{table}\b(.*?);", re.S | re.M | re.I)
    body = re.compile(rf"add constraint \w+ check \((.*?{column}\s+{op}.*)\)\s*$", re.S | re.I)
    found = []
    for sql in _later_sql():
        for m in stmt.finditer(sql):
            found.extend(b.group(1) for b in body.finditer(m.group(1)))
    return found


def _table(name: str) -> str:
    m = re.search(rf"^create table {name} \((.*?)^\);", _sql(), re.S | re.M)
    assert m, f"table {name} not found in {INIT_SQL.name}"
    return m.group(1)


def _check_values(table: str, column: str) -> set[str]:
    """Values of the effective ``check (<column> in ('a', 'b', ...))``: the init table body unless a
    later migration re-adds that check."""
    m = re.search(rf"check \(\s*{column} in \(([^)]*)\)", _table(table))
    assert m, f"no IN-list check for {table}.{column}"
    values = set(re.findall(r"'([^']*)'", m.group(1)))
    for body in _altered_checks(table, column, "in"):
        lst = re.search(rf"{column}\s+in\s+\(([^)]*)\)", body)
        assert lst, body
        values = set(re.findall(r"'([^']*)'", lst.group(1)))
    return values


def _check_pattern(table: str, column: str, op: str = "~") -> str:
    """The regex of the effective ``check (<column> <op> '<regex>')`` (later migrations win)."""
    regex_re = rf"{column}\s+{re.escape(op)}\s+'([^']*)'"
    m = re.search(rf"check \([^\n]*?{regex_re}", _table(table))
    assert m, f"no {op} pattern check for {table}.{column}"
    pattern = m.group(1)
    for body in _altered_checks(table, column, re.escape(op)):
        pattern = re.search(regex_re, body).group(1)  # type: ignore[union-attr]
    return pattern


def _columns(table: str) -> list[str]:
    names = []
    for line in _table(table).splitlines():
        m = re.match(r"^\s{2}([a-z_]+)\s+(?:uuid|text|timestamptz|numeric|boolean|integer)\b", line)
        if m:
            names.append(m.group(1))
    return names


# --------------------------------------------------------------------------- SQL vs Python vocabularies


@pytest.mark.parametrize(
    ("table", "column"), [("contact_point", "tier"), ("lead", "tier"), ("campaign", "min_contact_tier")]
)
def test_contact_tiers_match_sql(table: str, column: str) -> None:
    assert _check_values(table, column) == set(TIERS)


def test_email_vocabularies_match_sql() -> None:
    assert _check_values("contact_point", "email_class") == set(get_args(EmailClass))
    assert _check_values("contact_point", "verify_status") == set(get_args(VerifyStatus))
    published = {"org_published", "registry", "org_social", "pattern"}
    assert published <= _check_values("contact_point", "provenance")
    assert published <= set(get_args(Provenance))


def test_ledger_matches_provider_call_table() -> None:
    assert tuple(_columns("provider_call")) == PROVIDER_CALL_COLUMNS
    assert _check_values("provider_call", "status") == set(get_args(CallStatus))


@pytest.mark.parametrize("table", ["org", "page"])
def test_script_column_takes_detect_script_output(table: str) -> None:
    assert _check_values(table, "script") == set(get_args(Script)) - {"none"}
    for name in ("Народни музеј", "Muzej grada", "Μουσείο Ακρόπολης", "Hotel Ξενία", "Читалище „Просвета“"):
        assert detect_script(name) in _check_values(table, "script")
    assert set(get_args(ScriptCode)) <= _check_values(table, "script")  # country pack scripts


def test_lexicon_vocabularies_fit_sql() -> None:
    assert _check_values("campaign_org", "prefilter_band") == set(get_args(Band))
    assert _check_values("person", "role_tier") == set(get_args(RoleTier))
    assert set(get_args(PageKind)) <= _check_values("page", "kind")
    assert _check_values("org", "icp_class") <= set(get_args(IcpClass))


def test_social_platforms_fit_sql() -> None:
    urls = [
        "https://www.facebook.com/muzejgrada",
        "https://instagram.com/muzej.grada",
        "https://www.tiktok.com/@muzej",
        "https://www.youtube.com/@muzej",
        "https://www.linkedin.com/company/muzej",
    ]
    platforms = {ref.platform for ref in map(parse_social, urls) if ref}
    assert len(platforms) == len(urls)
    assert platforms <= _check_values("social_profile", "platform")


def test_linkedin_modes_have_routes() -> None:
    modes = _check_values("campaign", "linkedin_mode") - {"off"}
    table = RouteTable.from_yaml(variables={"COMPILE_MODEL": "x/y"})
    assert all(table.resolve(Capability.LINKEDIN, mode) for mode in modes)


# --------------------------------------------------------------------------- gateway wiring


def test_every_routed_adapter_is_buildable() -> None:
    settings = Settings(
        _env_file=None, openrouter_api_key="k", serper_api_key="k", apify_token="k", reoon_api_key="k"
    )
    built = build_adapters(settings, httpx.AsyncClient())
    table = RouteTable.from_yaml(variables={"COMPILE_MODEL": "x/y"})
    route_keys = table.keys()  # RouteTable is not a mapping
    routed = {e.adapter for key in route_keys for e in table.chain(*key) if e.enabled}
    assert routed - set(built) == PENDING_ADAPTERS
    # Disabled entries may name adapters that are not built yet, but must say why (console note).
    for key in route_keys:
        for entry in table.chain(*key):
            if entry.adapter not in built and entry.adapter not in PENDING_ADAPTERS:
                assert not entry.enabled and entry.note, entry.key
    for cap, purpose in route_keys:
        for entry in table.chain(cap, purpose):
            if entry.adapter in built:
                assert built[entry.adapter].capability in (cap, None), entry.key


async def test_email_verify_through_factory_gateway() -> None:
    ledger = InMemoryLedger()
    async with httpx.AsyncClient() as client:
        gw = build_gateway(Settings(_env_file=None, reoon_api_key="secret"), client, ledger)
        with respx.mock(assert_all_called=True) as mock:
            mock.get(REOON_URL).mock(return_value=httpx.Response(200, json={"status": "safe"}))
            res = await gw.run(Capability.EMAIL_VERIFY, "s10", VerifyRequest(email="ana@muzej.hr"))
    assert isinstance(res.value, VerifyResult) and res.value.status == "valid"
    [row] = ledger.records
    assert (row.provider, row.capability, row.status) == ("reoon", "email_verify", "ok")
    assert row.unit_type == "checks"
    assert row.est_usd == pytest.approx(0.001)


# --------------------------------------------------------------------------- normalise <-> lexicon/email


@pytest.mark.parametrize(
    "text",
    [
        "Дечја радионица у Ђурђевцу",
        "Rođendaonica ĐURĐEVAC",
        "Ѓорѓи Ќосе — Ѕвезда",
        "Çerdhe për fëmijë",
        "Работилница за деца в читалището",
        "Εκδηλώσεις για παιδιά και οικογένειες στο ΚΔΑΠ",
        "Ateliere pentru copii şi familii în Ţara Bârsei",
        "Gyermekfoglalkozás a könyvtárban",
    ],
)
def test_lexicon_key_is_the_shared_normaliser(text: str) -> None:
    for mode in ("dj", "d"):
        assert match_key(text, dj_mode=mode) == normalise_for_match(text, dj_mode=mode)


def test_shared_host_schools_stay_separate_for_email() -> None:
    home_a = site_key("https://www.os-a.skole.hr/kontakt")
    home_b = site_key("https://os-b.skole.hr")
    assert home_a and home_b and home_a != home_b
    cls = classify_email("ured@os-a.skole.hr", org_site_key=home_a)
    assert cls.email_class == "role" and cls.domain_matches_org
    assert not classify_email("ured@os-a.skole.hr", org_site_key=home_b).domain_matches_org
    assert candidates("Ana", "Horvat", "os-a.skole.hr") == []  # CARNet AAI accounts are never guessed


def test_tiering_end_to_end_cyrillic_published_email() -> None:
    cls = classify_email(
        "jovana.petrovic@mgb.org.rs",
        org_site_key=site_key("https://mgb.org.rs"),
        person_names=["Јована Петровић"],
    )
    assert cls.email_class == "personal_work" and cls.person == "Јована Петровић"
    tier = contact_tier(True, cls.email_class, "org_published", "valid", has_phone_or_linkedin=False)
    assert tier == "A1" and tier in _check_values("lead", "tier")


# --------------------------------------------------------------------------- country packs <-> schema


def test_every_lexicon_country_has_a_pack() -> None:
    personas = load_personas(LEX / "personas.yaml")
    condition = load_condition(LEX / "conditions" / f"{CONDITION_KEY}.yaml")
    national = {c for e in load_icp_map(LEX / "icp_nace.yaml").icps.values() for c in e.national_codes}
    assert set(PACK_CODES) == {"RS", "HR", "BA", "ME", "MK", "SI", "AL", "XK", "BG", "GR", "RO"}
    assert set(personas.countries) == set(PACK_CODES)
    assert set(condition.country_groups) == set(PACK_CODES)
    assert national <= set(PACK_CODES)


@pytest.mark.parametrize(("table", "column"), COUNTRY_COLUMNS)
def test_country_columns_accept_every_pack(table: str, column: str) -> None:
    pattern = _check_pattern(table, column)
    assert all(re.search(pattern, code) for code in PACK_CODES), pattern
    assert not re.search(pattern, "Serbia") and not re.search(pattern, "gr")


def test_org_identifier_schemes_fit_sql() -> None:
    pattern = _check_pattern("org_identifier", "scheme")
    declared = {s.scheme for pack in PACKS.values() for s in pack.id_schemes}
    assert declared >= SPEC_SCHEMES, sorted(SPEC_SCHEMES - declared)
    assert set(get_args(RegistryScheme)) <= declared  # every registry ID normalise extracts has a scheme
    bad = sorted(s for s in declared | SOURCE_SCHEMES if not re.search(pattern, s))
    assert not bad, bad


def _personal_id(kind: str) -> str:
    """A checksum-valid personal ID of each kind normalise detects."""
    body, check = {
        "OIB": ("1234567890", iso7064_mod11_10_check_digit),
        "JMBG": ("010199071000", jmbg_check_digit),
        "EGN": ("750102001", bg_egn_check_digit),
        "CNP": ("175010240123", ro_cnp_check_digit),
    }[kind]
    return body + str(check(body))


@pytest.mark.parametrize(("kind", "country"), [("OIB", "HR"), ("JMBG", "RS"), ("EGN", "BG"), ("CNP", "RO")])
def test_person_name_check_rejects_every_personal_id(kind: str, country: str) -> None:
    value = _personal_id(kind)
    assert [m.kind for m in find_personal_ids(f"Ime Prezime {value}", country=country)] == [kind]
    pattern = _check_pattern("person", "full_name", "!~")
    assert re.search(pattern, f"Ime Prezime {value}"), (kind, pattern)
    assert not re.search(pattern, "Ana Horvat-Kovačević, tel. 091 234 5678")


# --------------------------------------------------------------------------- country packs <-> lexicons


def test_country_packs_have_no_cross_file_problems() -> None:
    assert check_country_packs() == []


@pytest.mark.parametrize("code", PACK_CODES)
def test_pack_lexicon_groups_exist_in_condition(code: str) -> None:
    pack = PACKS[code]
    condition = load_condition(LEX / "conditions" / f"{CONDITION_KEY}.yaml")
    assert set(pack.lexicon_groups) <= set(condition.groups)
    assert condition.country_groups[code] == pack.lexicon_groups
    compiled = compile_condition(condition, country=code)
    assert compiled.groups == tuple(pack.lexicon_groups)
    assert {t.group for t in compiled.terms} <= set(pack.lexicon_groups)
    assert {t.kind for t in compiled.terms} >= {"aud", "act", "strong", "neg"}


@pytest.mark.parametrize("code", PACK_CODES)
def test_pack_persona_pack_exists(code: str) -> None:
    personas = load_personas(LEX / "personas.yaml")
    pack = PACKS[code]
    assert pack.persona_pack in personas.countries
    tiers = {p.tier for p in personas.countries[pack.persona_pack].personas.values()}
    assert "T1" in tiers


@pytest.mark.parametrize("code", PACK_CODES)
def test_every_icp_has_maps_terms_in_every_pack(code: str) -> None:
    pack = PACKS[code]
    icp_keys = set(load_icp_map(LEX / "icp_nace.yaml").icps)
    assert set(pack.maps_search_terms) == icp_keys
    for icp in sorted(icp_keys):
        main = pack.maps_terms(icp, languages=[pack.main_language])
        assert any(detect_script(t) == pack.main_script for t in main), (code, icp, main)


# ----------------------------------------------------------------------- country packs <-> email/normalise


@pytest.mark.parametrize("code", PACK_CODES)
def test_pack_domains_agree_with_email_and_normalise(code: str) -> None:
    pack = PACKS[code]
    for domain in pack.freemail_extra:
        assert is_freemail_domain(domain) and not can_derive(domain), domain
        assert pack.domain_class(domain) == "freemail", domain
        assert classify_email(f"info@{domain}").is_freemail, domain
    for domain in pack.shared_institutional_domains:
        entry = shared_institution(domain)
        assert entry is not None and entry.country == code, domain
        assert is_shared_host(domain) and not is_freemail_domain(domain) and not can_derive(domain), domain
        assert pack.domain_class(domain) == "shared_institutional", domain
        assert not classify_email(f"info@{domain}", org_site_key=domain).domain_matches_org, domain
        # two bodies under the same shared host keep separate site keys
        assert site_key(f"https://a.{domain}/") != site_key(f"https://b.{domain}/"), domain


def test_email_shared_registry_is_declared_by_the_packs() -> None:
    for suffix, entry in SHARED_INSTITUTIONAL_DOMAINS.items():
        assert PACKS[entry.country].domain_class(suffix) == "shared_institutional", suffix
        assert is_shared_host(suffix), suffix


def test_free_mail_under_a_shared_network_stays_free_mail() -> None:
    si = get_pack("SI")
    assert si.domain_class("guest.arnes.si") == "freemail"  # more specific than shared arnes.si
    assert si.domain_class("os-x.splet.arnes.si") == "shared_institutional"
    assert classify_email("os.x@guest.arnes.si").is_freemail


@pytest.mark.parametrize("code", PACK_CODES)
def test_pack_normalise_lang_is_accepted_by_normalise_and_email(code: str) -> None:
    pack = PACKS[code]
    lang = pack.normalise_lang
    assert lang is None or lang in LANGS
    if pack.main_language in LANGS:
        assert lang == pack.main_language
    for native in (pack.name.native, *pack.name.native_alt):
        assert detect_script(to_latin(native, lang=lang)) in ("Latn", "none"), native
        assert name_keys(f"{native} {native}", lang=lang)["key_ascii_dj"].isascii()
    first, last = {
        "BG": ("Мария", "Иванова"),
        "GR": ("Γιώργος", "Παπαδόπουλος"),
        "RO": ("Ștefan", "Popescu"),
    }.get(code, ("Ana", "Petrović"))
    assert candidates(first, last, "muzej-primer.org", lang=lang)
