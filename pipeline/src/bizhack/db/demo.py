"""Small deterministic FICTIONAL dataset for UI development (``bizhack db seed-demo``).

3 campaigns (RS running, HR done, GR paused), 60 orgs with Latin, Cyrillic and Greek names,
verdicts with evidence quotes, people, contact points across tiers (incl. flagged free-mail),
26 leads, 200 provider_call rows over the last 14 days, crawled pages with blob text, a few
commands and manual tasks. Every org, domain (``*.example``), name, phone and email is invented.

Ids are uuid5 values, so the same rows get the same ids on every load. Demo rows are marked
(campaign.created_by = DEMO_USER, org.prov.demo, source_record.adapter_version = 'demo',
provider_call.request_hash 'demo:*', blob keys 'demo/*', domain_fact '*.example'), which is how
``--reset`` removes them without touching real data.
"""

from __future__ import annotations

import hashlib
import random
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from bizhack.countries import load_country_packs
from bizhack.email.tiering import contact_tier
from bizhack.normalise import detect_script, normalise_for_match, org_name_key, site_key, to_e164, to_latin
from bizhack.storage.base import compress, sha256_hex

NAMESPACE = uuid.UUID("6f1c2a8e-3d4b-5e6f-8a9b-0c1d2e3f4a5b")
DEMO_USER = uuid.uuid5(NAMESPACE, "user/demo")
CONDITION_KEY = "kids_family_events"
CONDITION_TEXT = "runs events or activities for kids or families"
PROMPT_VERSION = "qualify@demo-v1"
SEED = 20261126

type Conn = psycopg.Connection[Any]


class DemoAlreadyLoaded(RuntimeError):
    """Demo rows exist and reset was not requested."""


def did(*parts: object) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, "/".join(str(p) for p in parts))


# ----------------------------------------------------------------------------------------- data

CITY_GEO = {
    "Novi Sad": (45.2671, 19.8335),
    "Beograd": (44.8125, 20.4612),
    "Zagreb": (45.8150, 15.9819),
    "Split": (43.5081, 16.4402),
    "Rijeka": (45.3271, 14.4422),
    "Αθήνα": (37.9838, 23.7275),
    "Θεσσαλονίκη": (40.6401, 22.9444),
}
LANG = {"RS": "sr", "HR": "hr", "GR": "el"}  # page.lang
TRANSLIT = {"RS": "sr", "HR": "sr", "GR": "el"}  # normalise.to_latin lang (HR is Latin already)
PHONE_PREFIX = {
    "Novi Sad": "+381 21 555",
    "Beograd": "+381 11 555",
    "Zagreb": "+385 1 555",
    "Split": "+385 21 555",
    "Rijeka": "+385 51 555",
    "Αθήνα": "+30 210 555",
    "Θεσσαλονίκη": "+30 2310 55",
}
ICP_CLASS = {
    "play_centre": "private",
    "hotel": "private",
    "library": "public",
    "museum": "public",
    "cultural_centre": "ngo_club",
}


@dataclass(frozen=True)
class OrgSpec:
    key: str
    name: str
    city: str
    icp: str
    site: str  # "own" | "wix" | "none"
    ig: bool
    fb: bool
    outcome: str  # campaign_org status, or lead1 / lead2 / lead_d (lead_ready with 1-2 / org-level leads)


@dataclass(frozen=True)
class CampaignSpec:
    key: str
    country: str
    name: str
    icp_keys: tuple[str, ...]
    personas: tuple[str, ...]
    status: str
    lead_target: int
    budget_usd: float
    max_cpl_usd: float | None
    linkedin_mode: str
    areas: tuple[str, ...]
    max_places: int | None
    started_days_ago: int
    orgs: tuple[OrgSpec, ...]
    levers: dict[str, bool] = field(default_factory=dict)


def _o(key: str, name: str, city: str, icp: str, site: str, ig: bool, fb: bool, outcome: str) -> OrgSpec:
    return OrgSpec(key, name, city, icp, site, ig, fb, outcome)


NS, BG = "Novi Sad", "Beograd"
RS_ORGS = (
    _o("zeka", "Igraonica Zeka", NS, "play_centre", "own", True, True, "lead2"),
    _o("mali-medo", "Играоница Мали Медо", BG, "play_centre", "own", True, False, "lead1"),
    _o("baloncic", "Rođendaonica Balončić", NS, "play_centre", "wix", True, False, "lead1"),
    _o("sareni-svet", "Играоница Шарени свет", NS, "play_centre", "none", True, False, "lead_d"),
    _o("lavirint", "Igraonica Lavirint Kids", BG, "play_centre", "own", True, False, "email_pending"),
    _o("carobna-suma", "Rođendaonica Čarobna šuma", BG, "play_centre", "own", True, False, "people_pending"),
    _o("zvezdica", "Играоница Звездица", BG, "play_centre", "own", True, False, "qualifying"),
    _o("skok", "Kids Park Skok", NS, "play_centre", "own", True, True, "lead2"),
    _o("pcelica", "Igraonica Pčelica", BG, "play_centre", "none", True, False, "social_pending"),
    _o("kockica", "Rođendaonica Kockica", NS, "play_centre", "own", True, False, "uncertain"),
    _o("bubamara", "Играоница Бубамара", NS, "play_centre", "own", True, False, "fetched"),
    _o("djurdjevak", "Fun Zone Đurđevak", BG, "play_centre", "own", True, True, "lead1"),
    _o("masta", "Igraonica Mašta", BG, "play_centre", "own", False, False, "candidate"),
    _o("zirafa", "Rođendaonica Žirafa", NS, "play_centre", "own", True, False, "released"),
    _o("lopta", "Играоница Лопта", BG, "play_centre", "none", True, False, "candidate"),
    _o("duga", "Igraonica Duga", NS, "play_centre", "wix", True, False, "no_contact"),
    _o("dunavski-cvet", "Hotel Dunavski Cvet", NS, "hotel", "own", False, True, "lead2"),
    _o("petrovaradin", "Хотел Петроварадин Парк", NS, "hotel", "own", False, False, "lead1"),
    _o("savski-kej", "Hotel Savski Kej", BG, "hotel", "own", False, False, "rejected"),
    _o("avala-vista", "Garni hotel Avala Vista", BG, "hotel", "own", False, False, "rejected"),
    _o("fruska", "Hotel Fruška Resort", NS, "hotel", "own", True, True, "qualified"),
    _o("kalemegdan", "Хотел Калемегдан Плаза", BG, "hotel", "own", False, False, "parked"),
    _o("zlatna-ribica", "Hotel Zlatna Ribica Family", BG, "hotel", "own", True, False, "lead1"),
    _o("ribnjak", "Hotel Ribnjak", NS, "hotel", "own", False, False, "candidate"),
    _o("vrdnik", "Spa hotel Vrdnik Breeze", NS, "hotel", "own", False, True, "prefiltered"),
    _o("ada-lake", "Hotel Ada Lake", BG, "hotel", "own", False, False, "failed"),
    _o("stari-grad", "Хотел Стари град", BG, "hotel", "own", False, False, "candidate"),
    _o("tvrdjava", "Hotel Tvrđava Inn", NS, "hotel", "own", False, False, "released"),
)
ZG, ST, RI = "Zagreb", "Split", "Rijeka"
HR_ORGS = (
    _o("kl-lipa", "Knjižnica Lipa", ZG, "library", "own", False, True, "lead2"),
    _o("kl-maslacak", "Gradska knjižnica Maslačak", ST, "library", "own", False, True, "lead1"),
    _o("muzej-vrtuljak", "Muzej igračaka Vrtuljak", RI, "museum", "own", True, True, "lead2"),
    _o("muzej-kockalica", "Dječji muzej Kockalica", ZG, "museum", "own", True, False, "lead1"),
    _o("kl-sjeverni-vjetar", "Knjižnica Sjeverni vjetar", RI, "library", "own", False, False, "lead1"),
    _o("kl-trnjanska", "Knjižnica Trnjanska zvijezda", ZG, "library", "own", False, True, "lead_d"),
    _o("muzej-mora", "Muzej mora i djece", ST, "museum", "own", False, False, "no_contact"),
    _o("kl-stube", "Knjižnica Stube", ST, "library", "own", False, False, "rejected"),
    _o("muzej-mlina", "Muzej starog mlina", RI, "museum", "own", False, False, "rejected"),
    _o("kl-vrbik", "Knjižnica Vrbik", ZG, "library", "own", False, False, "uncertain"),
    _o("kl-marjanski", "Knjižnica Marjanski put", ST, "library", "own", False, False, "rejected"),
    _o("muzej-tik-tak", "Muzej satova Tik-Tak", ZG, "museum", "own", False, False, "parked"),
    _o("kl-kantrida", "Knjižnica Kantrida", RI, "library", "own", False, False, "no_contact"),
    _o("muzej-ulja", "Muzej maslinova ulja", ST, "museum", "own", False, False, "rejected"),
    _o("kl-dubrava", "Knjižnica Dubrava Mala", ZG, "library", "own", False, True, "lead1"),
    _o("muzej-tehnike", "Muzej male tehnike", RI, "museum", "own", False, False, "rejected"),
)
ATH, THE = "Αθήνα", "Θεσσαλονίκη"
GR_ORGS = (
    _o("asteraki", "Παιδότοπος Αστεράκι", ATH, "play_centre", "own", True, True, "lead1"),
    _o("charoumeni-avli", "Παιδότοπος Χαρούμενη Αυλή", THE, "play_centre", "own", True, False, "lead1"),
    _o("iliachtida", "Πολιτιστικός Σύλλογος Ηλιαχτίδα", ATH, "cultural_centre", "none", False, True, "lead1"),
    _o(
        "mikroi-exerevnites",
        "Παιδότοπος Μικροί Εξερευνητές",
        ATH,
        "play_centre",
        "own",
        True,
        False,
        "lead_d",
    ),
    _o("lyra", "Πολιτιστικό Κέντρο Λύρα", THE, "cultural_centre", "own", False, True, "lead1"),
    _o("pinelies", "Παιδότοπος Πινελιές", THE, "play_centre", "own", True, False, "qualifying"),
    _o("kyma", "Πολιτιστικός Σύλλογος Κύμα", ATH, "cultural_centre", "none", False, True, "released"),
    _o("trenaki", "Παιδότοπος Τρενάκι", ATH, "play_centre", "own", True, False, "candidate"),
    _o("ourania", "Πολιτιστικό Κέντρο Ουρανία", THE, "cultural_centre", "own", False, False, "candidate"),
    _o("papagalos", "Παιδότοπος Παπαγάλος", ATH, "play_centre", "none", True, False, "social_pending"),
    _o("platanos", "Πολιτιστικός Σύλλογος Πλάτανος", THE, "cultural_centre", "own", False, True, "rejected"),
    _o("fountoukaki", "Παιδότοπος Φουντουκάκι", THE, "play_centre", "own", True, False, "fetched"),
    _o("elia", "Πολιτιστικός Σύλλογος Ελιά", ATH, "cultural_centre", "own", False, True, "uncertain"),
    _o("balonia", "Παιδότοπος Μπαλόνια", ATH, "play_centre", "own", True, False, "candidate"),
    _o("akropoli-kids", "Παιδότοπος Ακρόπολη Kids", ATH, "play_centre", "own", True, False, "released"),
    _o(
        "lefkos-pyrgos",
        "Πολιτιστικό Κέντρο Λευκός Πύργος",
        THE,
        "cultural_centre",
        "own",
        False,
        False,
        "candidate",
    ),
)

CAMPAIGNS = (
    CampaignSpec(
        key="rs-pilot",
        country="RS",
        name="RS igraonice i hoteli — Novi Sad i Beograd",
        icp_keys=("play_centre", "hotel"),
        personas=("owner", "head", "playroom_manager", "marketing_pr", "program_events"),
        status="running",
        lead_target=40,
        budget_usd=25.0,
        max_cpl_usd=1.0,
        linkedin_mode="off",
        areas=(NS, BG),
        max_places=400,
        started_days_ago=13,
        orgs=RS_ORGS,
        levers={"social_rescue": True, "llm_escalation": False},
    ),
    CampaignSpec(
        key="hr-libraries",
        country="HR",
        name="HR knjižnice i muzeji — dječje radionice",
        icp_keys=("library", "museum"),
        personas=("head", "children_librarian", "museum_educator"),
        status="done",
        lead_target=7,
        budget_usd=15.0,
        max_cpl_usd=None,
        linkedin_mode="xray",
        areas=(ZG, ST, RI),
        max_places=None,
        started_days_ago=13,
        orgs=HR_ORGS,
        levers={"social_rescue": False, "registry_text": True},
    ),
    CampaignSpec(
        key="gr-play",
        country="GR",
        name="GR παιδότοποι & σύλλογοι — Αθήνα / Θεσσαλονίκη",
        icp_keys=("play_centre", "cultural_centre"),
        personas=("owner", "head", "association_head", "program_events"),
        status="paused",
        lead_target=20,
        budget_usd=10.0,
        max_cpl_usd=0.8,
        linkedin_mode="off",
        areas=(ATH, THE),
        max_places=250,
        started_days_ago=8,
        orgs=GR_ORGS,
        levers={"social_rescue": True},
    ),
)

# (full name, persona_key, role_raw, plan) per lead; plan in A1 | B1 | B2 | C.
PEOPLE: dict[str, tuple[tuple[str, str, str, str], ...]] = {
    "zeka": (
        ("Milica Zekić", "owner", "vlasnica", "A1"),
        ("Stefan Ilić", "playroom_manager", "menadžer igraonice", "B1"),
    ),
    "mali-medo": (("Драгана Медић", "owner", "власница", "B2"),),
    "baloncic": (("Jelena Balać", "owner", "vlasnica", "C"),),
    "skok": (
        ("Nikola Skokić", "head", "direktor", "A1"),
        ("Ana Lazić", "program_events", "koordinatorka animacije", "B2"),
    ),
    "djurdjevak": (("Marko Đurić", "marketing_pr", "menadžer marketinga", "B1"),),
    "dunavski-cvet": (
        ("Vesna Dunđerski", "head", "generalna direktorka", "A1"),
        ("Petar Cvetić", "program_events", "koordinator događaja", "B1"),
    ),
    "petrovaradin": (("Бранко Петровић", "head", "директор", "A1"),),
    "zlatna-ribica": (("Ivana Ribić", "marketing_pr", "menadžerka marketinga", "B2"),),
    "kl-lipa": (
        ("Marija Lipovac", "head", "ravnateljica", "A1"),
        ("Ivan Horvat", "children_librarian", "dječji knjižničar", "A1"),
    ),
    "kl-maslacak": (("Ante Maslać", "head", "ravnatelj", "B1"),),
    "muzej-vrtuljak": (
        ("Petra Vrtić", "head", "ravnateljica", "A1"),
        ("Luka Kovač", "museum_educator", "muzejski pedagog", "B1"),
    ),
    "muzej-kockalica": (("Sanja Kocka", "museum_educator", "muzejska pedagoginja", "B2"),),
    "kl-sjeverni-vjetar": (("Tomislav Vjetrić", "head", "ravnatelj", "C"),),
    "kl-dubrava": (("Katarina Dubravac", "children_librarian", "dječja knjižničarka", "B1"),),
    "asteraki": (("Μαρία Αστεριάδη", "owner", "Ιδιοκτήτρια", "B2"),),
    "charoumeni-avli": (("Γιώργος Αυλωνίτης", "owner", "Ιδιοκτήτης", "B1"),),
    "iliachtida": (("Ελένη Ηλιοπούλου", "association_head", "Πρόεδρος", "C"),),
    "lyra": (("Νίκος Λυράκης", "program_events", "Υπεύθυνος Εκδηλώσεων", "A1"),),
}
ROLE_TIER = {
    "owner": "T1",
    "head": "T1",
    "association_head": "T1",
    "playroom_manager": "T2",
    "marketing_pr": "T2",
    "program_events": "T2",
    "children_librarian": "T2",
    "museum_educator": "T2",
}
QUOTES = {
    "RS": (
        (
            "Organizujemo dečje rođendane i kreativne radionice svakog vikenda.",
            "We host kids' birthday parties and creative workshops every weekend.",
        ),
        (
            "Субота: креативна радионица за децу од 4 до 10 година.",
            "Saturday: creative workshop for children aged 4 to 10.",
        ),
        (
            "Porodični nedeljni brunch uz animaciju za decu.",
            "Family Sunday brunch with entertainment for kids.",
        ),
        (
            "Novogodišnja predstava za decu i roditelje 27. decembra.",
            "New Year show for children and parents on 27 December.",
        ),
    ),
    "HR": (
        ("Pričaonica za djecu svake subote u 10 sati.", "Story time for children every Saturday at 10."),
        (
            "Ljetne obiteljske radionice u dvorištu knjižnice.",
            "Summer family workshops in the library courtyard.",
        ),
        (
            "Noć muzeja: obiteljski program i radionice za djecu.",
            "Museum night: family programme and kids' workshops.",
        ),
        (
            "Dječji tjedan donosi predstave i radionice za vrtiće.",
            "Children's week brings shows and workshops for kindergartens.",
        ),
    ),
    "GR": (
        (
            "Πάρτι γενεθλίων και εργαστήρια για παιδιά κάθε Σαββατοκύριακο.",
            "Birthday parties and workshops for kids every weekend.",
        ),
        (
            "Θεατρικό εργαστήρι για παιδιά 5-12 ετών κάθε Τετάρτη.",
            "Theatre workshop for children aged 5-12 every Wednesday.",
        ),
        (
            "Οικογενειακή γιορτή στην πλατεία με μουσική και παιχνίδια.",
            "Family celebration in the square with music and games.",
        ),
    ),
}
REJECT_QUOTES = {
    "RS": (
        "Poslovni hotel sa konferencijskim salama u centru grada.",
        "Business hotel with conference rooms downtown.",
    ),
    "HR": (
        "Radno vrijeme čitaonice: radnim danom od 8 do 20 sati.",
        "Reading room opening hours: weekdays 8 to 20.",
    ),
    "GR": (
        "Η γραμματεία του συλλόγου λειτουργεί καθημερινά 9:00-14:00.",
        "The association's office is open daily 9:00-14:00.",
    ),
}

LEAD_OUTCOMES = ("lead1", "lead2", "lead_d")
# Days ago in which a campaign's rows last changed / its ledger rows fall, by campaign status.
ACTIVE_WINDOW = {"running": (0.05, 6.0), "done": (8.0, 9.0), "paused": (3.0, 5.0)}
LAST_UPDATE_DAYS = {"running": 0.04, "done": 8.0, "paused": 3.0}
QUALIFIED = (*LEAD_OUTCOMES, "qualified", "people_pending", "email_pending", "no_contact")
CRAWLED = (*QUALIFIED, "fetched", "prefiltered", "qualifying", "uncertain", "parked", "rejected")
NO_VERDICT_STATUS = ("candidate", "released", "fetching", "fetched", "prefiltered", "qualifying", "failed")


def _status(outcome: str) -> str:
    return "lead_ready" if outcome in LEAD_OUTCOMES else outcome


def _verdict_for(outcome: str) -> str | None:
    if outcome in QUALIFIED:
        return "yes"
    return {
        "rejected": "no",
        "uncertain": "uncertain",
        "parked": "no_signal",
        "social_pending": "uncertain",
    }.get(outcome)


# ----------------------------------------------------------------------------------------- builder


class _Rows:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {}

    def add(self, table: str, **row: Any) -> dict[str, Any]:
        self.tables.setdefault(table, []).append(row)
        return row


def _phone(city: str, n: int) -> str:
    e164 = to_e164(f"{PHONE_PREFIX[city]} {n:04d}")
    assert e164, city
    return e164


def _domain(spec: OrgSpec, country: str) -> tuple[str | None, str | None]:
    if spec.site == "own":
        return f"https://www.{spec.key}.{country.lower()}.example/", f"{spec.key}.{country.lower()}.example"
    if spec.site == "wix":
        slug = spec.key.replace("-", "")
        return f"https://{slug}.wixsite.com/{slug}", None
    return None, None


def build(anchor: datetime) -> _Rows:
    """All demo rows (deterministic for a given anchor time)."""
    rng = random.Random(SEED)
    rows = _Rows()
    packs = load_country_packs()
    ts = lambda days, hours=0.0: anchor - timedelta(days=days, hours=hours)  # noqa: E731
    phone_no = 100

    for camp in CAMPAIGNS:
        cid = did("campaign", camp.key)
        pack = packs[camp.country]
        started = ts(camp.started_days_ago, 3)
        rows.add(
            "campaign",
            id=cid,
            name=camp.name,
            country=camp.country,
            icp_keys=list(camp.icp_keys),
            condition_text=CONDITION_TEXT,
            condition_key=CONDITION_KEY,
            personas=Jsonb(list(camp.personas)),
            lead_target=camp.lead_target,
            lead_unit="org",
            budget_usd=camp.budget_usd,
            max_cpl_usd=camp.max_cpl_usd,
            recency_months=12,
            linkedin_mode=camp.linkedin_mode,
            levers=Jsonb(camp.levers),
            status=camp.status,
            current_spec_version=1,
            created_by=DEMO_USER,
            approved_by=DEMO_USER,
            approved_at=started,
            max_people_per_org=2,
            areas=list(camp.areas),
            max_places=camp.max_places,
            deadline=(anchor.date() + timedelta(days=30))
            if camp.status != "done"
            else anchor.date() - timedelta(days=1),
            created_at=started - timedelta(hours=2),
            updated_at=ts(LAST_UPDATE_DAYS[camp.status]),
        )
        rows.add(
            "campaign_spec",
            id=did("spec", camp.key),
            campaign_id=cid,
            version=1,
            icp_mapping=Jsonb(
                {icp: {"maps_search_terms": pack.maps_search_terms.get(icp, {})} for icp in camp.icp_keys}
            ),
            lexicon=Jsonb(
                {"condition_key": CONDITION_KEY, "source": "lexicons/conditions/kids_family_events.yaml"}
            ),
            rubric=Jsonb(
                {
                    "yes": "dated kids/family event or activity within the recency window",
                    "no": ">= 6 months of dated coverage without one",
                }
            ),
            persona_map=Jsonb({p: ROLE_TIER.get(p, "T2") for p in camp.personas}),
            feasibility=Jsonb({"universe": len(camp.orgs) * 6, "max_feasible_leads": len(camp.orgs) * 2}),
            compiled_by="demo",
            created_at=started - timedelta(hours=1),
            approved_at=started,
            approved_by=DEMO_USER,
        )
        rows.add(
            "command",
            id=did("cmd", camp.key, "start"),
            kind="campaign.start",
            campaign_id=cid,
            payload=Jsonb({}),
            status="done",
            attempts=1,
            result=Jsonb({"status": "running"}),
            created_by="demo",
            created_at=started,
            started_at=started,
            finished_at=started,
        )

        quotes = QUOTES[camp.country]
        for i, spec in enumerate(camp.orgs):
            oid = did("org", camp.country, spec.key)
            lat0, lng0 = CITY_GEO[spec.city]
            lat, lng = lat0 + rng.uniform(-0.03, 0.03), lng0 + rng.uniform(-0.04, 0.04)
            url, domain = _domain(spec, camp.country)
            phone_no += 1
            phone = _phone(spec.city, phone_no)
            script = detect_script(spec.name)
            key = org_name_key(spec.name, camp.country)
            seen_days = camp.started_days_ago - rng.uniform(0, 0.5)
            street = "Οδός" if camp.country == "GR" else "Ulica"
            rows.add(
                "org",
                id=oid,
                country=camp.country,
                org_kind="location" if spec.icp == "hotel" else "legal_entity",
                icp_class=ICP_CLASS[spec.icp],
                icp_types=[spec.icp],
                name_orig=spec.name,
                script=None if script == "none" else script,
                name_latn=to_latin(spec.name, TRANSLIT[camp.country]),
                key_ascii_dj=normalise_for_match(spec.name, dj_mode="dj"),
                key_ascii_d=normalise_for_match(spec.name, dj_mode="d"),
                acronym_keys=list(key.acronyms),
                municipality=spec.city,
                city=spec.city,
                address=f"{street} {spec.key.split('-')[0].title()} {i + 3}",
                geom=f"SRID=4326;POINT({lng:.6f} {lat:.6f})",
                website_url=url,
                website_domain=domain,
                site_key=site_key(url) if url else None,
                has_own_domain=(spec.site == "own") if url else None,
                phones_e164=[phone],
                prov=Jsonb({"demo": True}),
                first_seen=ts(seen_days),
                refreshed_at=ts(seen_days),
                created_at=ts(seen_days),
                updated_at=ts(seen_days),
            )
            maps = camp.country != "HR"
            src = rows.add(
                "source_record",
                id=did("src", oid),
                adapter="kaix" if maps else "hr_registry_libraries",
                adapter_version="demo",
                source_key=f"demo-{spec.key}",
                country=camp.country,
                licence=None if maps else "open data (demo)",
                kind="maps" if maps else "registry",
                payload=Jsonb({"title": spec.name, "website": url, "phone": phone, "city": spec.city}),
                payload_hash=sha256_hex(f"{spec.key}|{url}|{phone}".encode()),
                fetched_at=ts(seen_days),
                org_id=oid,
                match_method="new",
                match_score=1.0,
            )
            if maps:
                rows.add(
                    "org_identifier",
                    id=did("oid", oid, "PLACE_ID"),
                    org_id=oid,
                    scheme="PLACE_ID",
                    value=f"ChIJdemo{hashlib.md5(spec.key.encode()).hexdigest()[:16]}",
                    source_record_id=src["id"],
                )
                rows.add(
                    "org_identifier",
                    id=did("oid", oid, "GMAPS_CID"),
                    org_id=oid,
                    scheme="GMAPS_CID",
                    value=str(10**17 + int(hashlib.md5(spec.key.encode()).hexdigest()[:12], 16)),
                    source_record_id=src["id"],
                )
            else:
                rows.add(
                    "org_identifier",
                    id=did("oid", oid, "HR_OIB"),
                    org_id=oid,
                    scheme="HR_OIB",
                    value=f"{99000000000 + i * 7919:011d}",
                    source_record_id=src["id"],
                )
            handle = spec.key.replace("-", "_")
            if spec.ig:
                rows.add(
                    "social_profile",
                    id=did("sp", oid, "ig"),
                    org_id=oid,
                    platform="instagram",
                    handle=f"{handle}_demo",
                    url=f"https://www.instagram.com/{handle}_demo/",
                    match_method="website_link" if url else "maps_listing",
                    match_score=0.95,
                    followers=rng.randint(300, 9000),
                    last_post_at=ts(rng.uniform(0, 20)),
                    fetched_at=ts(rng.uniform(0, 5)),
                    payload_key=f"demo/social/instagram/{handle}.json",
                )
            if spec.fb:
                rows.add(
                    "social_profile",
                    id=did("sp", oid, "fb"),
                    org_id=oid,
                    platform="facebook",
                    handle=f"{handle}.demo",
                    url=f"https://www.facebook.com/{handle}.demo",
                    match_method="website_link" if url else "maps_listing",
                    match_score=0.9,
                    payload_key=f"demo/social/facebook/{handle}.json",
                )

            outcome = spec.outcome
            status = _status(outcome)
            released = status != "candidate"
            coid = did("co", cid, oid)
            co = rows.add(
                "campaign_org",
                id=coid,
                campaign_id=cid,
                org_id=oid,
                status=status,
                p_qual=round(rng.uniform(0.35, 0.9), 2),
                p_contact=round(rng.uniform(0.3, 0.8), 2),
                est_cost_usd=round(rng.uniform(0.002, 0.03), 4),
                priority=round(rng.uniform(5, 40), 2),
                wave_no=1 if released else None,
                prefilter_band=None
                if outcome in NO_VERDICT_STATUS[:4]
                else ("strong" if outcome in QUALIFIED else "weak" if outcome != "rejected" else "none"),
                verdict_id=None,
                cost_usd=0,
                attempts=2 if outcome == "failed" else (1 if released else 0),
                last_error_class="fetch_timeout" if outcome == "failed" else None,
                released_at=ts(camp.started_days_ago - 0.5) if released else None,
                created_at=ts(seen_days),
                updated_at=ts(rng.uniform(*ACTIVE_WINDOW[camp.status])),
            )

            # Crawled pages (+ blob text) for orgs with a website that got that far.
            page_ids: list[uuid.UUID] = []
            if url and outcome in CRAWLED:
                quote = quotes[i % len(quotes)] if outcome != "rejected" else REJECT_QUOTES[camp.country]
                second = ("events", "dogadjaji") if outcome != "rejected" else ("about", "o-nama")
                for kind, path in (("home", ""), second):
                    text = f"{spec.name}\n\n{quote[0]}\n\n{spec.city} · {phone}"
                    if kind == "home":
                        text = f"{spec.name} — {spec.city}\n\nKontakt: {phone}"
                    content_hash = sha256_hex(text.encode())
                    pid = did("page", oid, kind)
                    page_ids.append(pid)
                    key_ = f"demo/page-text/{content_hash}.txt"
                    rows.add(
                        "blob",
                        key=key_,
                        content=compress(text.encode()),
                        content_type="text/plain; charset=utf-8",
                        size_bytes=len(text.encode()),
                        sha256=content_hash,
                        expires_at=anchor + timedelta(days=90),
                    )
                    rows.add(
                        "page",
                        id=pid,
                        org_id=oid,
                        url_canonical=(url.rstrip("/") + "/" + path).rstrip("/"),
                        final_url=url + path,
                        kind=kind,
                        http_status=200,
                        content_hash=content_hash,
                        script=detect_script(quote[0])
                        if kind != "home"
                        else (None if script == "none" else script),
                        lang=LANG[camp.country],
                        render_mode="http",
                        text_len=len(text),
                        storage_key=key_,
                        fetched_at=ts(camp.started_days_ago - 1),
                        expires_at=anchor + timedelta(days=90),
                    )
                    rows.add(
                        "page_signal",
                        page_id=pid,
                        emails=[f"info@{domain}"] if domain and kind == "home" else [],
                        phones=[phone],
                        socials=[],
                        extractor_version="demo",
                    )

            # Verdict + evidence.
            verdict = _verdict_for(outcome)
            if verdict is not None:
                vid = did("verdict", oid, CONDITION_KEY)
                quote = (
                    quotes[i % len(quotes)]
                    if verdict in ("yes", "uncertain")
                    else REJECT_QUOTES[camp.country]
                )
                ev_date = (anchor - timedelta(days=rng.randint(5, 80))).date() if verdict == "yes" else None
                channel = "web" if url else ("ig" if spec.ig else "fb")
                rows.add(
                    "verdict",
                    id=vid,
                    org_id=oid,
                    condition_key=CONDITION_KEY,
                    evidence_hash=sha256_hex(quote[0].encode()),
                    prompt_version=PROMPT_VERSION,
                    model_id="z-ai/glm-5.3-flash",
                    verdict=verdict,
                    evidence_tier="A"
                    if verdict == "yes" and channel == "web"
                    else ("B" if verdict == "yes" else None),
                    confidence=round(
                        rng.uniform(0.78, 0.97) if verdict in ("yes", "no") else rng.uniform(0.4, 0.6), 2
                    ),
                    audience=["children", "families"] if verdict == "yes" else [],
                    event_types=["workshop", "birthday_party"] if verdict == "yes" else [],
                    last_event_date=ev_date,
                    coverage_months=round(rng.uniform(3, 14), 1),
                    rationale={
                        "yes": "Dated kids/family activities on the site within the recency window.",
                        "no": "Twelve months of dated pages show no kids or family activity.",
                        "uncertain": "Mentions kids' activities but nothing dated.",
                        "no_signal": "No relevant text on the crawled pages.",
                    }[verdict],
                    tokens_in=rng.randint(1800, 3200),
                    tokens_out=rng.randint(120, 260),
                    cost_usd=0,
                    created_at=ts(rng.uniform(0.5, camp.started_days_ago - 1)),
                )
                co["verdict_id"] = vid
                if verdict != "no_signal":
                    n_ev = 1 if verdict != "yes" else rng.randint(1, 3)
                    for r in range(n_ev):
                        q = quote if r == 0 else quotes[(i + r) % len(quotes)]
                        rows.add(
                            "evidence",
                            id=did("ev", vid, r),
                            verdict_id=vid,
                            channel=channel,
                            url=(url + ("dogadjaji" if r == 0 else f"vesti/{r}"))
                            if url
                            else f"https://www.instagram.com/p/demo{spec.key[:6]}{r}/",
                            quote_orig=q[0],
                            quote_en=q[1],
                            event_date=(ev_date - timedelta(days=30 * r)) if ev_date else None,
                            verified=not (verdict == "yes" and r == 2),
                            rank=r,
                            page_id=page_ids[1] if page_ids and r == 0 else None,
                        )

            # People, contacts, leads.
            if outcome in LEAD_OUTCOMES or outcome == "email_pending":
                _people_and_leads(rows, rng, camp, cid, spec, oid, domain, phone, outcome, anchor)

    _ledger(rows, rng, anchor)
    _extras(rows, anchor)
    return rows


def _people_and_leads(
    rows: _Rows,
    rng: random.Random,
    camp: CampaignSpec,
    cid: uuid.UUID,
    spec: OrgSpec,
    oid: uuid.UUID,
    domain: str | None,
    phone: str,
    outcome: str,
    anchor: datetime,
) -> None:
    lang = TRANSLIT[camp.country]
    created = anchor - timedelta(days=rng.uniform(*ACTIVE_WINDOW[camp.status]))
    freemail = "gmail.com" if camp.country != "GR" else "yahoo.gr"
    slug = spec.key.replace("-", "")
    # Org-level contacts: role mailbox (or free-mail without a domain) and the published phone.
    org_email = f"info@{domain}" if domain else f"{slug}.demo@{freemail}"
    org_email_id = did("cp", oid, "org-email")
    rows.add(
        "contact_point",
        id=org_email_id,
        org_id=oid,
        person_id=None,
        channel="email",
        value=org_email,
        value_norm=org_email.lower(),
        email_class="role" if domain else "org_freemail",
        provenance="org_published",
        source_url=f"https://www.{domain}/kontakt" if domain else None,
        verify_status="not_checked" if domain else "freemail_published",
        tier="D",
        observed_at=created,
    )
    rows.add(
        "contact_point",
        id=did("cp", oid, "org-phone"),
        org_id=oid,
        person_id=None,
        channel="phone",
        value=phone,
        value_norm=phone,
        provenance="org_published",
        tier="D",
        observed_at=created,
    )

    if outcome == "lead_d":
        rows.add(
            "lead",
            id=did("lead", cid, oid, "org"),
            campaign_id=cid,
            org_id=oid,
            person_id=None,
            best_contact_id=org_email_id,
            tier="D",
            persona_key=None,
            score=0.35,
            counted=True,
            count_reason="org-level contact only",
            qa_status="pending",
            status="ready",
            created_at=created,
            updated_at=created,
        )
        return
    people = PEOPLE.get(spec.key, ())
    if outcome == "email_pending":
        people = (("Jovan Lavirić", "owner", "vlasnik", "C"),)
    for n, (full_name, persona, role_raw, plan) in enumerate(people):
        pid = did("person", oid, full_name)
        keys = normalise_for_match(full_name, dj_mode="dj")
        rows.add(
            "person",
            id=pid,
            org_id=oid,
            campaign_id=cid,
            full_name=full_name,
            name_latn=to_latin(full_name, lang),
            name_key=keys,
            name_keys=[keys],
            role_raw=role_raw,
            role_norm=persona,
            persona_key=persona,
            role_tier=ROLE_TIER.get(persona, "T2"),
            source_type="org_social" if plan == "C" and spec.ig else "org_site",
            source_url=f"https://www.{domain}/o-nama"
            if domain
            else f"https://www.instagram.com/{slug}_demo/",
            last_confirmed=created,
            first_seen=created,
            created_at=created,
        )
        first, last = (to_latin(p, lang).lower() for p in (full_name.split()[0], full_name.split()[-1]))
        first = normalise_for_match(first, greek="elot")
        last = normalise_for_match(last, greek="elot")
        email: tuple[str, str, str, str] | None = None  # (value, class, provenance, verify_status)
        if plan == "A1" and domain:
            email = (f"{first}.{last}@{domain}", "personal_work", "org_published", "valid")
        elif plan == "B1" and domain:
            email = (f"{'dogadjaji' if n else 'ured'}@{domain}", "role", "org_published", "valid")
        elif plan == "B2":
            email = (f"{first}.{slug}.demo@{freemail}", "org_freemail", "org_published", "freemail_published")
        person_phone = _phone(
            spec.city, 9000 + int(hashlib.md5(full_name.encode()).hexdigest()[:3], 16) % 999
        )
        has_phone = plan == "C" or n == 0
        tier = contact_tier(
            True,
            email[1] if email else None,
            email[2] if email else None,  # type: ignore[arg-type]
            email[3] if email else None,
            has_phone,
        )
        assert tier == plan or (plan == "C" and tier == "C"), (spec.key, plan, tier)
        best: uuid.UUID | None = None
        if email:
            best = did("cp", pid, "email")
            rows.add(
                "contact_point",
                id=best,
                org_id=oid,
                person_id=pid,
                channel="email",
                value=email[0],
                value_norm=email[0].lower(),
                email_class=email[1],
                provenance=email[2],
                source_url=f"https://www.{domain}/kontakt"
                if domain
                else f"https://www.instagram.com/{slug}_demo/",
                excerpt=f"{role_raw}: {full_name}, {email[0]}",
                verify_status=email[3],
                verifier="reoon" if email[3] == "valid" else None,
                verified_at=created if email[3] == "valid" else None,
                tier=tier,
                observed_at=created,
            )
        if has_phone:
            ph = did("cp", pid, "phone")
            rows.add(
                "contact_point",
                id=ph,
                org_id=oid,
                person_id=pid,
                channel="phone",
                value=person_phone,
                value_norm=person_phone,
                provenance="org_published" if domain else "org_social",
                tier="C",
                observed_at=created,
            )
            best = best or ph
        if outcome == "email_pending":
            continue
        qa = "pass" if camp.status == "done" else ("pending" if n else rng.choice(("pass", "pending")))
        status = "exported" if camp.status == "done" and n == 0 else "ready"
        rows.add(
            "lead",
            id=did("lead", cid, oid, pid),
            campaign_id=cid,
            org_id=oid,
            person_id=pid,
            best_contact_id=best,
            tier=tier,
            persona_key=persona,
            score=round(rng.uniform(0.6, 0.95), 2),
            counted=n == 0,
            count_reason="first lead at org" if n == 0 else "additional persona",
            qa_status=qa,
            status=status,
            exported_at=anchor - timedelta(days=2) if status == "exported" else None,
            created_at=created + timedelta(minutes=5 * n),
            updated_at=created + timedelta(minutes=5 * n),
        )
        if plan == "C" and camp.linkedin_mode == "xray":
            rows.add(
                "manual_task",
                id=did("task", pid),
                kind="linkedin",
                status="open",
                campaign_id=cid,
                org_id=oid,
                lead_id=did("lead", cid, oid, pid),
                person_id=pid,
                payload=Jsonb({"query": f'site:linkedin.com/in "{full_name}" "{spec.name}"'}),
                created_at=created,
            )


# provider_call mix per campaign: stage -> (count, capability, purpose, provider, adapter, unit_type).
LEDGER_PLAN = {
    "rs-pilot": (("discovery", 6), ("qualify", 60), ("social", 22), ("people", 20), ("email", 12)),
    "hr-libraries": (("qualify", 30), ("people", 12), ("email", 13)),
    "gr-play": (("discovery", 3), ("qualify", 12), ("social", 6), ("people", 4)),
}
STAGE_CALL = {
    "discovery": ("discovery", "maps", "apify", "apify_actor", "items"),
    "qualify": ("llm", "qualify", "openrouter", "openrouter", "tokens"),
    "social": ("social_profile", "instagram", "apify", "apify_actor", "items"),
    "people": ("llm", "extract_people", "openrouter", "openrouter", "tokens"),
    "email": ("email_verify", "default", "reoon", "reoon", "checks"),
}


def _ledger(rows: _Rows, rng: random.Random, anchor: datetime) -> None:
    by_campaign: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for co in rows.tables["campaign_org"]:
        by_campaign.setdefault(co["campaign_id"], []).append(co)
    org_cost: dict[uuid.UUID, float] = {}
    n = 0
    for camp in CAMPAIGNS:
        cid = did("campaign", camp.key)
        members = by_campaign[cid]
        window = (
            (0.1, camp.started_days_ago)
            if camp.status == "running"
            else ((9, 13.5) if camp.status == "done" else (3, camp.started_days_ago))
        )
        stage_orgs = {
            "discovery": [None],
            "qualify": [m for m in members if m["verdict_id"] or m["status"] == "qualifying"],
            "social": [m for m in members if m["status"] in ("social_pending", "lead_ready", "uncertain")],
            "people": [
                m
                for m in members
                if m["status"] in ("lead_ready", "email_pending", "people_pending", "no_contact")
            ],
            "email": [m for m in members if m["status"] in ("lead_ready", "email_pending")],
        }
        for stage, count in LEDGER_PLAN[camp.key]:
            capability, purpose, provider, adapter, unit_type = STAGE_CALL[stage]
            for _ in range(count):
                n += 1
                member = rng.choice(stage_orgs[stage] or [None])
                org_id = member["org_id"] if member else None
                status, cache_hit, error_class = "ok", False, None
                roll = rng.random()
                if stage == "qualify" and roll < 0.05:
                    status, error_class = "fallback", "schema_invalid"
                elif roll < 0.03:
                    status, error_class = "error", "timeout"
                elif stage in ("qualify", "people") and roll > 0.9:
                    cache_hit = True
                if stage == "discovery":
                    units = rng.randint(60, 180)
                    est = round(units * 0.00017, 6)
                    actual = round(est * rng.uniform(0.7, 1.0), 6)
                    model = "kaix~google-maps-places-scraper"
                elif stage == "social":
                    units = rng.randint(1, 13)
                    est = round(0.0023 * units, 6)
                    actual = round(est * rng.uniform(0.8, 1.1), 6)
                    model = "apify~instagram-profile-scraper"
                elif stage == "email":
                    units, est, actual, model = 1, 0.001, 0.001, ""
                else:
                    units = rng.randint(1500, 3600)
                    price = 0.00000016 if stage == "qualify" else 0.0000004
                    est = round(units * price, 6)
                    actual = round(est * rng.uniform(0.85, 1.05), 6)
                    model = "z-ai/glm-5.3-flash" if stage == "qualify" else "google/gemini-3.1-flash-lite"
                if cache_hit:
                    est, actual = 0.0, 0.0
                if status == "error":
                    actual = 0.0
                rows.add(
                    "provider_call",
                    id=did("pc", n),
                    ts=anchor - timedelta(days=rng.uniform(*window)),
                    provider=provider,
                    adapter=adapter,
                    adapter_version="demo",
                    capability=capability,
                    purpose=purpose,
                    campaign_id=cid,
                    org_id=org_id,
                    stage=stage,
                    units=units,
                    unit_type=unit_type,
                    est_usd=est,
                    actual_usd=actual,
                    request_hash=f"demo:{n:04d}:{model}",
                    cache_hit=cache_hit,
                    status=status,
                    error_class=error_class,
                    latency_ms=rng.randint(300, 2500) if stage != "discovery" else rng.randint(40000, 180000),
                    external_run_id=f"demo-run-{n:04d}" if provider == "apify" else None,
                )
                if org_id is not None:
                    org_cost[org_id] = org_cost.get(org_id, 0.0) + (actual or est)
    for co in rows.tables["campaign_org"]:
        co["cost_usd"] = round(org_cost.get(co["org_id"], 0.0), 6)
    by_org = {r["org_id"]: r for r in rows.tables.get("verdict", [])}
    for org_id, v in by_org.items():
        v["cost_usd"] = round(org_cost.get(org_id, 0.0) * 0.1, 6)


def _extras(rows: _Rows, anchor: datetime) -> None:
    rs = did("campaign", "rs-pilot")
    gr = did("campaign", "gr-play")
    t = anchor - timedelta(days=12)
    rows.add(
        "command",
        id=did("cmd", "rs-pilot", "release"),
        kind="campaign.release",
        campaign_id=rs,
        payload=Jsonb({"n": 20}),
        status="done",
        attempts=1,
        result=Jsonb({"released": 20, "requested": 20}),
        created_by="demo",
        created_at=t,
        started_at=t,
        finished_at=t,
    )
    t = anchor - timedelta(days=3)
    rows.add(
        "command",
        id=did("cmd", "gr-play", "pause"),
        kind="campaign.pause",
        campaign_id=gr,
        payload=Jsonb({}),
        status="done",
        attempts=1,
        result=Jsonb({"status": "paused", "previous_status": "running", "changed": True}),
        created_by="demo",
        created_at=t,
        started_at=t,
        finished_at=t,
    )
    domains = sorted({r["website_domain"] for r in rows.tables["org"] if r["website_domain"]})
    for i, d in enumerate(domains[:12]):
        rows.add(
            "domain_fact",
            id=did("domain", d),
            domain=d,
            mx_hosts=[f"mx{1 + i % 2}.mail.example"],
            mx_provider="demo-mx",
            is_freemail=False,
            catch_all=i % 5 == 0,
            email_pattern="{first}.{last}",
            pattern_support_n=1 + i % 3,
            checked_at=anchor - timedelta(days=i % 7),
        )


# ----------------------------------------------------------------------------------------- load

INSERT_ORDER = (
    "campaign",
    "campaign_spec",
    "org",
    "source_record",
    "org_identifier",
    "social_profile",
    "blob",
    "page",
    "page_signal",
    "verdict",
    "evidence",
    "campaign_org",
    "person",
    "contact_point",
    "lead",
    "manual_task",
    "provider_call",
    "command",
    "domain_fact",
)


def demo_loaded(conn: Conn) -> bool:
    row = conn.execute("select exists (select from campaign where created_by = %s)", (DEMO_USER,)).fetchone()
    return bool(row and row[0])


def delete_demo(conn: Conn) -> None:
    """Remove every demo row (by marker); real data is never touched."""
    conn.execute("delete from provider_call where request_hash like 'demo:%%'")
    conn.execute(
        "delete from command where campaign_id in (select id from campaign where created_by = %s)",
        (DEMO_USER,),
    )
    conn.execute("delete from campaign where created_by = %s", (DEMO_USER,))
    conn.execute("delete from social_profile where payload_key like 'demo/%%'")
    conn.execute("delete from source_record where adapter_version = 'demo'")
    conn.execute("delete from org where prov @> '{\"demo\": true}'")
    conn.execute("delete from blob where key like 'demo/%%'")
    conn.execute("delete from domain_fact where domain like '%%.example'")


def seed_demo(conn: Conn, *, reset: bool = False, anchor: datetime | None = None) -> dict[str, int]:
    """Insert the demo dataset in one transaction; returns row counts per table.

    Raises ``DemoAlreadyLoaded`` when demo rows exist and ``reset`` is false.
    """
    anchor = anchor or datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    rows = build(anchor)
    with conn.transaction():
        if demo_loaded(conn):
            if not reset:
                raise DemoAlreadyLoaded("demo data is already loaded")
            delete_demo(conn)
        elif reset:
            delete_demo(conn)  # stray rows from an interrupted load
        conn.execute(
            """
            insert into condition (condition_key, text, version)
            values (%s, %s, 1) on conflict (condition_key) do nothing
            """,
            (CONDITION_KEY, CONDITION_TEXT),
        )
        # verdict_id is set after verdicts exist (campaign_org is inserted after verdict anyway).
        for table in INSERT_ORDER:
            batch = rows.tables.get(table, [])
            if not batch:
                continue
            groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
            for r in batch:
                groups.setdefault(tuple(r), []).append(r)
            for cols, group in groups.items():
                with conn.cursor() as cur:
                    cur.executemany(
                        f"insert into {table} ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))})",
                        [tuple(r[c] for c in cols) for r in group],
                    )
        conn.execute(
            "update app_settings set workspace_name = %s, default_country = 'RS' where id",
            ("BizHack (demo data)",),
        )
    return {t: len(rows.tables.get(t, [])) for t in INSERT_ORDER if rows.tables.get(t)}


def demo_summary() -> dict[str, Any]:
    """Counts of the dataset (without a database), for docs and tests."""
    rows = build(datetime(2026, 1, 1, tzinfo=UTC))
    return {t: len(v) for t, v in rows.tables.items()}


__all__ = [
    "DEMO_USER",
    "DemoAlreadyLoaded",
    "build",
    "delete_demo",
    "demo_loaded",
    "demo_summary",
    "seed_demo",
]
