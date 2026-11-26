"""S10 contact decisions: merge, foreign-domain filter, classification, person linking, MX status, tiers."""

from __future__ import annotations

from uuid import uuid4

from bizhack.contacts import Observation, PersonRef, decide, email_allowed, merge, verify_status_for

SITE = "igraonica-zeka.rs"
MILICA = PersonRef(id=uuid4(), full_name="Milica Jovanović", role_tier="T1", persona_key="owner")
ANA = PersonRef(id=uuid4(), full_name="Ana Petrović", role_tier="T2", persona_key="playroom_manager")


def _decide(obs, persons=(MILICA, ANA), mx=None, **kw):
    return decide(
        obs, list(persons), org_site_key=SITE, org_name="Igraonica Zeka", region="RS", lang="sr",
        mx={SITE: True} if mx is None else mx, **kw,
    )  # fmt: skip


def test_merge_prefers_person_linked_and_published_rows() -> None:
    merged = merge(
        [
            Observation("email", "Info@Igraonica-Zeka.rs", "vendor:maps", None),
            Observation("email", "info@igraonica-zeka.rs", "org_published", "https://igraonica-zeka.rs/"),
            Observation("phone", "021 456 7890", "org_published", "https://igraonica-zeka.rs/"),
            Observation("phone", "+381214567890", "vendor:maps"),
            Observation("phone", "not a phone", "org_published"),
        ],
        "RS",
    )
    assert [(o.channel, o.value, o.provenance) for o in merged] == [
        ("email", "info@igraonica-zeka.rs", "org_published"),
        ("phone", "+381214567890", "org_published"),
    ]
    assert merged[0].source_url == "https://igraonica-zeka.rs/"


def test_decide_links_classifies_and_tiers() -> None:
    url = "https://igraonica-zeka.rs/kontakt"
    out = _decide(
        [
            Observation("email", "milica.jovanovic@igraonica-zeka.rs", "org_published", url),
            Observation("email", "info@igraonica-zeka.rs", "org_published", url),
            Observation("email", "zeka.rodjendani@gmail.com", "org_published", url),
            Observation("email", "office@webstudio-primer.rs", "org_published", "https://igraonica-zeka.rs/"),
            Observation("phone", "+381645551234", "org_published", url),
        ]
    )
    by_value = {d.value: d for d in out}
    assert "office@webstudio-primer.rs" not in by_value  # the web agency's footer address
    milica = by_value["milica.jovanovic@igraonica-zeka.rs"]
    assert (milica.email_class, milica.person_id, milica.verify_status) == (
        "personal_work",
        MILICA.id,
        "unknown",
    )
    assert milica.tier == "C"  # own work email, but not verified: no A1 without a verifier
    info = by_value["info@igraonica-zeka.rs"]
    assert (info.email_class, info.person_id, info.tier) == ("role", None, "C")
    gmail = by_value["zeka.rodjendani@gmail.com"]
    assert (gmail.email_class, gmail.verify_status, gmail.tier, gmail.is_freemail) == (
        "org_freemail", "freemail_published", "B2", True,
    )  # fmt: skip
    phone = by_value["+381645551234"]
    assert (phone.channel, phone.tier, phone.email_class) == ("phone", "C", None)


def test_verified_statuses_reach_a1_and_b1() -> None:
    url = "https://igraonica-zeka.rs/kontakt"
    out = _decide(
        [
            Observation("email", "milica.jovanovic@igraonica-zeka.rs", "org_published", url),
            Observation("email", "info@igraonica-zeka.rs", "org_published", url),
        ],
        verified={"milica.jovanovic@igraonica-zeka.rs": "valid", "info@igraonica-zeka.rs": "valid"},
    )
    assert [d.tier for d in out] == ["A1", "B1"]


def test_no_mx_marks_invalid_and_dns_failure_not_checked() -> None:
    obs = [Observation("email", "info@igraonica-zeka.rs", "org_published")]
    assert _decide(obs, mx={SITE: False})[0].verify_status == "invalid"
    assert _decide(obs, mx={SITE: None})[0].verify_status == "not_checked"
    assert verify_status_for("a@gmail.com", {}, {}) == "freemail_published"


def test_without_named_people_everything_is_d() -> None:
    out = _decide(
        [
            Observation("email", "info@igraonica-zeka.rs", "org_published"),
            Observation("phone", "+381214567890"),
        ],
        persons=(),
    )
    assert [d.tier for d in out] == ["D", "D"]


def test_email_allowed_rules() -> None:
    assert email_allowed("info@igraonica-zeka.rs", SITE, False)
    assert email_allowed("info@mail.igraonica-zeka.rs", SITE, False)
    assert email_allowed("zeka@gmail.com", SITE, False)
    assert not email_allowed("info@other.rs", SITE, False)
    assert email_allowed("info@other.rs", SITE, True)  # printed next to a person by S9
    assert email_allowed("info@other.rs", None, False)  # no website: nothing to compare against
    assert not email_allowed("broken", SITE, False)


def test_person_id_from_observation_wins_over_name_linking() -> None:
    [d] = _decide([Observation("email", "kontakt@igraonica-zeka.rs", "org_published", person_id=ANA.id)])
    assert d.person_id == ANA.id
