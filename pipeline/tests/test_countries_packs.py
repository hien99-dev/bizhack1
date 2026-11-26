"""Country packs (lexicons/countries.yaml): loading, required fields, cross-file consistency with the
condition / persona / ICP lexicons and the normalise module, accessors and model validation."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, get_args

import pytest
import yaml
from pydantic import ValidationError

from bizhack.countries import (
    ICP_CLASSES,
    SOURCE_KINDS,
    CountryPack,
    check_country_packs,
    country_codes,
    default_countries_path,
    get_pack,
    load_country_file,
    load_country_packs,
)
from bizhack.lexicon import default_lexicon_dir, load_condition, load_icp_map, load_personas
from bizhack.normalise import detect_script, parse_dates, site_key, to_e164
from bizhack.normalise.ids import RegistryScheme
from bizhack.normalise.phone import TARGET_REGIONS

ALL = ["RS", "HR", "BA", "ME", "MK", "SI", "AL", "XK", "BG", "GR", "RO"]
LEX = default_lexicon_dir()
ICPS = sorted(load_icp_map(LEX / "icp_nace.yaml").icps)

# One valid landline per country (libphonenumber metadata), national format.
PHONES = {
    "RS": "011 3234567", "HR": "01 4567 890", "BA": "030 212 345", "ME": "030 234 567", "MK": "02 3123 456",
    "SI": "01 234 56 78", "AL": "04 223 4567", "XK": "038 123 456", "BG": "02 987 6543", "GR": "210 1234567",
    "RO": "021 332 4547",
}  # fmt: skip
# 15 December 2026 as written in each date language.
DATES = {
    "sr": "15. децембра 2026.", "bs": "15. decembra 2026.", "cnr": "15. decembra 2026.",
    "hr": "15. prosinca 2026.", "sl": "15. decembra 2026", "mk": "15 декември 2026", "sq": "15 dhjetor 2026",
    "bg": "15 декември 2026 г.", "el": "15 Δεκεμβρίου 2026", "ro": "15 decembrie 2026",
    "hu": "2026. december 15.", "en": "15 December 2026",
}  # fmt: skip


def _pack_data(code: str) -> dict[str, Any]:
    with default_countries_path().open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)["countries"][code]


# --------------------------------------------------------------------------- loading + required fields


def test_all_eleven_countries_load() -> None:
    packs = load_country_packs()
    assert list(packs) == ALL
    assert country_codes() == ALL
    assert all(isinstance(p, CountryPack) and p.code == code for code, p in packs.items())
    assert load_country_packs() is load_country_packs()  # cached, read-only
    with pytest.raises(TypeError):
        packs["XX"] = packs["RS"]  # type: ignore[index]


def test_cross_file_consistency_has_no_problems() -> None:
    assert check_country_packs() == []


@pytest.mark.parametrize("code", ALL)
def test_every_country_has_required_fields(code: str) -> None:
    p = get_pack(code)
    assert p.name.en and p.name.native
    assert p.languages and p.scripts and p.date_languages and p.lexicon_groups
    assert p.phone_region == code and p.phone_region in TARGET_REGIONS
    assert p.persona_pack == code
    assert p.id_schemes and all(s.scheme.startswith(f"{code}_") for s in p.id_schemes)
    assert p.registry_sources, "at least one register"
    assert {s.kind for s in p.registry_sources} <= set(SOURCE_KINDS)
    assert all(s.url.startswith(("http://", "https://")) and s.licence for s in p.registry_sources)
    assert any(s.gives_persons for s in p.registry_sources), "a source of named decision-makers"
    assert p.event_portals, "at least one reverse-discovery channel"
    assert set(p.channel_priority.by_class) == set(ICP_CLASSES)
    assert p.egress_hint.region
    assert set(p.maps_search_terms) == set(ICPS)
    assert p.legal_note and p.notes


@pytest.mark.parametrize("code", ALL)
@pytest.mark.parametrize("icp", ICPS)
def test_every_icp_has_maps_terms_in_the_main_language(code: str, icp: str) -> None:
    p = get_pack(code)
    terms = p.maps_terms(icp, languages=[p.main_language])
    assert terms, (code, icp)
    assert all(detect_script(t) in p.scripts for t in terms)


@pytest.mark.parametrize("code", ALL)
def test_every_pack_script_is_used_by_maps_terms(code: str) -> None:
    p = get_pack(code)
    used = {detect_script(t) for icp in p.maps_search_terms for t in p.maps_terms(icp)}
    assert set(p.scripts) <= used


def test_maps_terms_use_local_scripts() -> None:
    assert "музей" in get_pack("BG").maps_terms("museum")
    assert "μουσείο" in get_pack("GR").maps_terms("museum")
    assert "muzeu" in get_pack("RO").maps_terms("museum")
    assert "muze" in get_pack("AL").maps_terms("museum")
    assert {"музеј", "muzej"} <= set(get_pack("RS").maps_terms("museum"))
    assert "вртић" in get_pack("RS").maps_terms("kindergarten")
    assert "детска градинка" in get_pack("MK").maps_terms("kindergarten")
    assert "νηπιαγωγείο" in get_pack("GR").maps_terms("kindergarten")
    assert "grădiniță" in get_pack("RO").maps_terms("kindergarten")
    assert "kopsht" in get_pack("XK").maps_terms("kindergarten")
    assert "vrtec" in get_pack("SI").maps_terms("kindergarten")
    assert "детска градина" in get_pack("BG").maps_terms("kindergarten")
    assert "читалище" in get_pack("BG").maps_terms("cultural_centre")
    assert "paidotopos" in get_pack("GR").maps_terms("play_centre", languages=["el"])  # Greeklish el-Latn
    assert get_pack("RO").maps_terms("kindergarten", languages=["hu"]) == ["óvoda", "bölcsőde"]


# --------------------------------------------------------------------------- lexicon / persona wiring


def test_lexicon_groups_match_condition_country_groups() -> None:
    cond = load_condition(LEX / "conditions" / "kids_family_events.yaml")
    for code in ALL:
        assert get_pack(code).lexicon_groups == cond.country_groups[code], code


def test_country_group_choices() -> None:
    bcms = {"sr_latn", "sr_cyrl", "ijekavian_cyrl", "hr", "bs_cnr", "ascii_variants"}
    groups = {c: set(get_pack(c).lexicon_groups) for c in ALL}
    assert groups["MK"] == {"mk", "sq", "intl"}
    assert get_pack("AL").lexicon_groups[0] == "sq" and get_pack("XK").lexicon_groups[0] == "sq"
    assert bcms | {"sq"} <= groups["ME"]
    assert bcms | {"hu"} <= groups["RS"]  # Vojvodina Hungarian
    assert bcms <= groups["XK"] and bcms <= groups["HR"] and bcms <= groups["BA"]
    assert groups["SI"] == {"sl", "intl"}
    assert groups["BG"] == {"bg", "bg_latn", "ru", "intl"}
    assert groups["GR"] == {"el", "el_greeklish", "intl"}
    assert groups["RO"] == {"ro", "hu", "intl"}


def test_persona_packs_exist_for_every_country() -> None:
    personas = load_personas(LEX / "personas.yaml")
    assert set(personas.countries) == set(ALL)
    for code in ALL:
        assert get_pack(code).persona_pack in personas.countries


# --------------------------------------------------------------------------- normalise contracts


@pytest.mark.parametrize("code", ALL)
def test_phone_region_parses_a_local_number(code: str) -> None:
    assert to_e164(PHONES[code], get_pack(code).phone_region) is not None


@pytest.mark.parametrize("code", ALL)
def test_date_languages_are_parsed(code: str) -> None:
    for lang in get_pack(code).date_languages:
        assert parse_dates(DATES[lang], date(2026, 11, 25)) == [date(2026, 12, 15)], (code, lang)


@pytest.mark.parametrize("code", ALL)
def test_shared_institutional_domains_keep_orgs_apart(code: str) -> None:
    for domain in get_pack(code).shared_institutional_domains:
        a, b = site_key(f"https://school-a.{domain}/"), site_key(f"https://school-b.{domain}/kontakt")
        assert a and b and a != b, domain


def test_registry_id_schemes_cover_the_normalise_detectors() -> None:
    declared = {s.scheme for code in ALL for s in get_pack(code).id_schemes}
    assert set(get_args(RegistryScheme)) <= declared
    assert {
        "HR_OIB",
        "RS_MB",
        "BG_EIK",
        "GR_AFM",
        "RO_CUI",
        "SI_MS",
        "XK_NUI",
        "AL_NIPT",
        "MK_EMBS",
    } <= declared


def test_domain_classes() -> None:
    gr, bg, ro = get_pack("GR"), get_pack("BG"), get_pack("RO")
    assert gr.domain_class("her.forthnet.gr") == "freemail"  # suffix rule (*.forthnet.gr)
    assert gr.domain_class("dim-x.att.sch.gr") == "shared_institutional"
    assert gr.domain_class("x.syzefxis.gov.gr") == "shared_institutional"
    assert gr.domain_class("mouseio.gr") is None
    assert bg.domain_class("ABV.BG") == "freemail"
    assert bg.domain_class("edu.mon.bg") == "shared_institutional"
    assert ro.domain_class("isjalba.ro") == "shared_institutional"
    assert ro.domain_class("yahoo.ro") == "freemail"
    for code in ALL:
        p = get_pack(code)
        assert not set(p.freemail_extra) & set(p.shared_institutional_domains)


# --------------------------------------------------------------------------- research transcription


@pytest.mark.parametrize(
    ("code", "keys"),
    [
        ("RS", {"apr_open_data", "apr_web_search", "moc_culture_datasets"}),
        (
            "HR",
            {"registar_udruga", "sudreg_open_api", "sudreg_web", "mzo_primary_schools", "mzo_kindergartens"},
        ),
        ("BA", {"bizreg_fbih", "bizreg_rs_apif", "bizreg_brcko", "opensanctions_ba"}),
        ("ME", {"crps_irms", "ngo_list"}),
        ("MK", {"crm", "data_gov_mk_municipal", "topograph_mk"}),
        ("SI", {"ajpes_prs_opsi", "ajpes_eprs"}),
        ("AL", {"qkb", "opencorporates_al"}),
        ("XK", {"arbk_open_data", "arbk_detail"}),
        (
            "BG",
            {
                "bg_cr_deeds",
                "chitalishta_map",
                "museum_register",
                "mpes_sports_clubs",
                "mon_institutions_register",
            },
        ),
        ("GR", {"mm_sch_units", "diavgeia_organizations", "diavgeia_search", "gemi_open_data"}),
        ("RO", {"onrc_open_data", "anaf_v9", "mf_taxpayers", "siiir_school_network", "ngo_register"}),
    ],
)
def test_registry_sources_from_research(code: str, keys: set[str]) -> None:
    assert keys <= {s.key for s in get_pack(code).registry_sources}


def test_registry_source_details() -> None:
    bg = get_pack("BG")
    deeds = bg.source("bg_cr_deeds")
    assert deeds.kind == "per_entity_api" and deeds.gives_persons
    assert deeds.url == "https://portal.registryagency.bg/CR/api/Deeds/{EIK}"
    assert "429" in deeds.notes and "550" in deeds.notes  # throttling + never store UBO fields
    assert bg.source("chitalishta_map").gives_persons
    assert [s.key for s in bg.sources_for("cultural_centre")][:2] == ["bg_cr_deeds", "chitalishta_map"]
    gr = get_pack("GR")
    assert gr.source("diavgeia_organizations").gives_persons
    assert not gr.source("mm_sch_units").gives_persons  # /api/workers is 401: principals not public
    assert "api_key" in gr.source("gemi_open_data").licence
    ro = get_pack("RO")
    assert ro.source("onrc_open_data").gives_persons and ro.source("onrc_open_data").licence == "CC BY 4.0"
    assert not ro.source("anaf_v9").gives_persons
    assert get_pack("HR").source("registar_udruga").gives_persons
    assert not get_pack("RS").source("apr_open_data").gives_persons
    assert get_pack("BA").source("opensanctions_ba").licence.startswith("CC BY-NC")
    with pytest.raises(ValueError, match="no registry source"):
        bg.source("nope")


def test_event_portals() -> None:
    names = {c: {e.name for e in get_pack(c).event_portals} for c in ALL}
    assert "bilet.bg" in names["BG"] and "Ulaznice.hr" in names["HR"] and "mojekarte.si" in names["SI"]
    assert "zilesinopti.ro Junior" in names["RO"] and "more.com kids" in names["GR"]
    assert "kupikartu.ba" in names["BA"]
    exposes = {e.name: e.exposes for c in ALL for e in get_pack(c).event_portals}
    assert exposes["bilet.bg"] == "organiser" and exposes["zilesinopti.ro Junior"] == "venue"
    assert exposes["bilete.ro kids"] == "producer_text"


@pytest.mark.parametrize(
    ("code", "icp", "icp_class", "mode"),
    [
        ("BG", "cultural_centre", "public", "fb_first"),  # chitalishta: no websites
        ("BG", "museum", "public", "website_first"),
        ("BG", "library", "public", "fb_first"),
        ("ME", "hotel", "private", "ig_first"),
        ("ME", "museum", "public", "website_first"),
        ("RS", "play_centre", "private", "ig_first"),
        ("RS", "museum", "public", "website_first"),
        ("HR", "ngo_association", "ngo_club", "fb_first"),
        ("AL", "hotel", "private", "website_first"),
        ("GR", "childrens_centre", "mixed", "fb_first"),
    ],
)
def test_channel_modes(code: str, icp: str, icp_class: str, mode: str) -> None:
    assert get_pack(code).channel_mode(icp, icp_class) == mode


def test_channel_orders_and_linkedin() -> None:
    assert get_pack("ME").channel_order(None, "private")[0] == "instagram"
    assert get_pack("AL").channel_order("hotel", "private") == ["website", "instagram", "facebook"]
    assert (
        get_pack("BG").channel_priority.reach_millions["facebook"]
        > get_pack("BG").channel_priority.reach_millions["instagram"]
    )
    assert get_pack("XK").channel_priority.linkedin == "very_weak"
    assert get_pack("BA").channel_priority.linkedin == "weak"
    assert get_pack("HR").channel_priority.linkedin == "strong"
    with pytest.raises(ValueError, match="unknown ICP class"):
        get_pack("RS").channel_order(None, "nope")


def test_egress_hints() -> None:
    gr = get_pack("GR").egress_hint
    assert gr.region == "GR" and gr.required and "culture.gov.gr" in gr.blocked_hosts
    assert "mm.sch.gr" in gr.tls_hosts
    for code in ("ME", "MK", "AL"):
        hint = get_pack(code).egress_hint
        assert hint.required and hint.blocked_hosts, code
    assert "ri.mon.bg" in get_pack("BG").egress_hint.browser_hosts
    assert "openapi.apr.gov.rs" in get_pack("RS").egress_hint.tls_hosts
    assert "sport.gov.ro" in get_pack("RO").egress_hint.browser_hosts
    assert not get_pack("RO").egress_hint.required


def test_free_mail_and_shared_domains_from_research() -> None:
    assert {"abv.bg", "mail.bg", "dir.bg"} <= set(get_pack("BG").freemail_extra)
    assert {"otenet.gr", "hol.gr", "forthnet.gr", "yahoo.gr"} <= set(get_pack("GR").freemail_extra)
    assert {"yahoo.ro", "rdslink.ro", "freemail.hu", "citromail.hu"} <= set(get_pack("RO").freemail_extra)
    assert get_pack("BG").shared_institutional_domains == ["edu.mon.bg"]
    assert "sch.gr" in get_pack("GR").shared_institutional_domains
    assert "sch.gr" not in get_pack("GR").freemail_extra  # never free-mail
    assert "skole.hr" in get_pack("HR").shared_institutional_domains
    assert "isjalba.ro" in get_pack("RO").shared_institutional_domains


def test_names_languages_scripts() -> None:
    assert get_pack("GR").name.native == "Ελλάδα" and get_pack("GR").scripts == ["Grek", "Latn"]
    assert get_pack("BG").name.native == "България" and get_pack("BG").main_script == "Cyrl"
    assert get_pack("RS").scripts == ["Cyrl", "Latn"]
    assert "hu" in get_pack("RO").languages and "hu" in get_pack("RS").languages
    assert "sq" in get_pack("MK").languages and "sq" in get_pack("ME").languages
    assert get_pack("ME").main_language == "cnr"


# --------------------------------------------------------------------------- API + validation


def test_get_pack_is_case_insensitive_and_strict() -> None:
    assert get_pack(" bg ").code == "BG"
    with pytest.raises(ValueError, match="no country pack"):
        get_pack("FR")
    with pytest.raises(ValueError, match="no maps_search_terms"):
        get_pack("BG").maps_terms("nope")


def test_load_from_explicit_path(tmp_path: Path) -> None:
    data = {"version": 1, "countries": {"bg": _pack_data("BG")}}
    p = tmp_path / "countries.yaml"
    p.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    packs = load_country_packs(p)
    assert list(packs) == ["BG"]
    assert get_pack("BG", path=p).maps_terms("museum") == get_pack("BG").maps_terms("museum")
    bad = tmp_path / "bad.yaml"
    bad.write_text("- a\n- b\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mapping"):
        load_country_file(bad)


def _validate(code: str, **changes: Any) -> CountryPack:
    data = _pack_data(code)
    for dotted, value in changes.items():
        target = data
        *path, last = dotted.split("__")
        for key in path:
            target = target[key]
        target[last] = value
    return CountryPack.model_validate(data)


@pytest.mark.parametrize(
    ("changes", "msg"),
    [
        ({"maps_search_terms__museum": {"bg-Latn": ["museum"]}}, "no 'bg' terms in the main script 'Cyrl'"),
        (
            {"maps_search_terms__museum": {"bg": ["музей"], "xx": ["museum"]}},
            "not one of the pack's languages",
        ),
        ({"maps_search_terms__museum": {"bg": ["museum"], "bg-Cyrl": ["museum"]}}, "script"),
        ({"maps_search_terms__museum": {"bg": ["μουσείο"]}}, "script"),
        ({"maps_search_terms__museum": {"BG": ["музей"]}}, "language tag|no 'bg' terms"),
        ({"freemail_extra": ["edu.mon.bg"]}, "both free-mail and shared"),
        ({"freemail_extra": ["ABV.BG"]}, "lower-case host"),
        ({"id_schemes": [{"scheme": "GR_AFM", "label": "x"}]}, "must start with 'BG_'"),
        ({"registry_sources": []}, "at least 1"),
        ({"channel_priority__by_class": {"public": ["facebook"]}}, "missing ICP classes"),
        ({"channel_priority__by_icp": {"museum": ["website", "website"]}}, "duplicate"),
        ({"egress_hint__region": "Europe"}, "egress region"),
        ({"languages": ["BG"]}, "ISO 639"),
        ({"phone_region": "bg"}, "alpha-2"),
        ({"scripts": ["Arab"]}, "Input should be"),
    ],
)
def test_pack_validation_errors(changes: dict[str, Any], msg: str) -> None:
    with pytest.raises(ValidationError, match=msg):
        _validate("BG", **changes)


def test_registry_source_validation() -> None:
    src = {
        "key": "x",
        "name": "n",
        "kind": "bulk",
        "url": "https://x.bg/",
        "gives_persons": False,
        "licence": "l",
    }
    with pytest.raises(ValidationError, match="snake_case"):
        _validate("BG", registry_sources=[{**src, "key": "Bad-Key"}])
    with pytest.raises(ValidationError, match="http"):
        _validate("BG", registry_sources=[{**src, "url": "ftp://x"}])
    with pytest.raises(ValidationError, match="Input should be"):
        _validate("BG", registry_sources=[{**src, "kind": "scrape"}])
    with pytest.raises(ValidationError, match="duplicate registry source keys"):
        _validate("BG", registry_sources=[src, src])


def test_check_reports_drift() -> None:
    packs = dict(load_country_packs())
    data = _pack_data("BG")
    data["lexicon_groups"] = ["bg"]
    data["persona_pack"] = "FR"
    del data["maps_search_terms"]["museum"]
    data["registry_sources"][0]["icps"] = ["nope"]
    packs["BG"] = CountryPack.model_validate(data)
    problems = check_country_packs(packs)
    assert any("lexicon_groups" in p for p in problems)
    assert any("persona_pack" in p for p in problems)
    assert any("missing ['museum']" in p for p in problems)
    assert any("unknown ICPs ['nope']" in p for p in problems)
    del packs["RO"]
    assert any("without a country pack: ['RO']" in p for p in check_country_packs(packs))
