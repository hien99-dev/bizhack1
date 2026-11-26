"""BG/GR/RO free-mail and ISP domains, org/role local-part words, and MX provider labels."""

from __future__ import annotations

import pytest

from bizhack.email import FREEMAIL_DOMAINS, ROLE_LOCALPARTS, classify_email, is_freemail_domain
from bizhack.email.mx import mx_provider


@pytest.mark.parametrize(
    "domain",
    [
        # Bulgaria
        "abv.bg", "mail.bg", "dir.bg", "gbg.bg", "yahoo.bg", "mail.orbitel.bg", "mbox.digsys.bg",
        "mbox.contakt.bg",
        # Greece (incl. the forthnet/otenet city subdomains)
        "otenet.gr", "hol.gr", "forthnet.gr", "ath.forthnet.gr", "her.forthnet.gr", "the.forthnet.gr",
        "freemail.gr", "mail.gr", "in.gr", "tellas.gr", "cyta.gr", "yahoo.gr", "hotmail.gr",
        "outlook.com.gr", "windowslive.com", "live.com", "msn.com",
        # Romania
        "yahoo.com", "yahoo.ro", "rdslink.ro", "rdsmail.ro", "clicknet.ro", "k.ro", "xnet.ro", "home.ro",
        "email.ro", "freemail.hu", "citromail.hu",
        # other Balkan packs (already present, kept)
        "siol.net", "t-2.net", "amis.net", "bih.net.ba", "t-com.me", "t-home.mk", "abissnet.al",
    ],
)  # fmt: skip
def test_bg_gr_ro_freemail_domains(domain):
    assert is_freemail_domain(domain)


@pytest.mark.parametrize(
    "domain",
    [
        "orbitel.bg",  # operator corporate parents of legacy mailbox hosts
        "digsys.bg",
        "mon.bg",
        "edu.mon.bg",  # shared state domain, not free-mail
        "sch.gr",
        "nip-x.thess.sch.gr",
        "a.syzefxis.gov.gr",
        "isjalba.ro",
        "gmail.bg",  # register typo: needs an MX check, not a free-mail flag
        "rds.ro",
        "muzei-plovdiv.bg",
    ],
)
def test_not_freemail(domain):
    assert not is_freemail_domain(domain)


def test_lexicon_contents_bg_gr_ro():
    assert {"abv.bg", "otenet.gr", "hol.gr", "rdslink.ro", "yahoo.ro"} <= FREEMAIL_DOMAINS
    assert {"kantselaria", "grammateia", "secretariat", "director", "contabilitate"} <= ROLE_LOCALPARTS


@pytest.mark.parametrize(
    ("email", "people", "expected"),
    [
        # BG chitalishta / schools on abv.bg (research: ~33% chitalishte-style local parts)
        ("chitalishte_razlog@abv.bg", None, "org_freemail"),
        ("nch_svetlina1906@abv.bg", None, "org_freemail"),
        ("nadejda_1962.citalicte@abv.bg", None, "org_freemail"),  # research example
        ("4italishte_svetlina@abv.bg", None, "org_freemail"),  # chat-Latin 4 = ч
        ("chitalishtesvetlina@mail.bg", None, "org_freemail"),
        ("ou_hristo_botev@abv.bg", None, "org_freemail"),
        ("dg_slanchice@abv.bg", None, "org_freemail"),
        ("ivan.petrov@abv.bg", None, "personal_freemail"),
        ("nadezhda.ivanova@abv.bg", ["Надежда Иванова"], "personal_freemail"),
        ("kantselaria@abv.bg", None, "org_freemail"),
        # GR private units / associations on free-mail
        ("kdap.xamogelo@gmail.com", None, "org_freemail"),
        ("syllogos.goneon@yahoo.gr", None, "org_freemail"),
        ("nipiagogeio.asteria@hotmail.gr", None, "org_freemail"),
        ("dkranid@otenet.gr", None, "org_freemail"),  # single token: org's generic box
        ("g.papadopoulos@otenet.gr", None, "personal_freemail"),
        ("giorgos.papadopoulos@gmail.com", ["Γεώργιος Παπαδόπουλος"], "personal_freemail"),
        ("grammateia.dimou@ath.forthnet.gr", None, "org_freemail"),
        # RO schools and libraries on Yahoo
        ("scoala_gimnaziala_nr1@yahoo.com", None, "org_freemail"),
        ("scoalagimnazialanr1vaslui@yahoo.com", None, "org_freemail"),
        ("liceul.teoretic.x@yahoo.ro", None, "org_freemail"),
        ("gradinita_pp3@yahoo.com", None, "org_freemail"),
        ("biblioteca.comunala@yahoo.com", None, "org_freemail"),
        ("caminul.cultural.x@gmail.com", None, "org_freemail"),
        ("asociatia.copiilor@yahoo.com", None, "org_freemail"),
        ("ion.popescu@yahoo.com", None, "personal_freemail"),
        ("ana.stefanescu@yahoo.com", ["Ana-Maria Ștefănescu"], "personal_freemail"),
        # own domains: role words in BG/GR/RO
        ("kantselaria@muzei-plovdiv.bg", None, "role"),
        ("grammateia@hotel.gr", None, "role"),
        ("kratiseis@hotel.gr", None, "role"),
        ("secretariat@liceul-x.ro", None, "role"),
        ("director@liceul-x.ro", None, "role"),
        ("contabilitate@primaria-x.ro", None, "role"),
        ("relatii.publice@primaria-x.ro", None, "role"),
        ("b.stoychev@muzei-plovdiv.bg", None, "personal_work"),
        ("g.papadopoulou@hotel.gr", None, "personal_work"),
        ("ana-maria.stefanescu@liceul-x.ro", ["Ana-Maria Ștefănescu"], "personal_work"),
    ],
)
def test_classify_bg_gr_ro(email, people, expected):
    assert classify_email(email, None, people).email_class == expected


def test_bg_gr_ro_role_words_do_not_swallow_names():
    for email in (
        "dimitra.k@gmail.com",
        "kostas.dimou@yahoo.gr",
        "maria.casian@yahoo.com",
        "ion.cana@yahoo.ro",
    ):
        assert classify_email(email).email_class == "personal_freemail", email


@pytest.mark.parametrize(
    ("hosts", "expected"),
    [
        (["mta5.am0.yahoodns.net", "mta6.am0.yahoodns.net"], "yahoo"),
        (["edu-mon-bg.mail.protection.outlook.com"], "microsoft"),  # edu.mon.bg is an M365 tenant
        (["mx.abv.bg"], "other"),
    ],
)
def test_mx_provider_bg_gr_ro(hosts, expected):
    assert mx_provider(hosts) == expected
