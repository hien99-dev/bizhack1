"""Free-mail domains, role mailbox local parts and org-name tokens used by email classification."""

from __future__ import annotations

import regex

from bizhack.email.address import domain_label, to_ascii_domain

# Exact domains; any subdomain also counts (zg.t-com.hr, cg.t-com.me). Registrable parents are NOT
# implied: open.telekom.rs is consumer mail, telekom.rs is the operator's corporate domain.
FREEMAIL_DOMAINS: frozenset[str] = frozenset(
    {
        # global webmail
        "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.uk", "ymail.com", "rocketmail.com",
        "hotmail.com", "hotmail.co.uk", "outlook.com", "live.com", "live.co.uk", "live.de", "live.fr",
        "live.it", "live.nl", "live.at", "live.be", "msn.com", "icloud.com", "me.com", "mac.com",
        "aol.com", "aim.com", "gmx.net", "gmx.com", "web.de", "t-online.de", "freenet.de", "mail.com",
        "email.com", "proton.me", "protonmail.com", "protonmail.ch", "pm.me", "tutanota.com", "tuta.io",
        "zoho.com", "zohomail.eu", "yandex.com", "ya.ru", "mail.ru", "inbox.ru", "list.ru", "bk.ru",
        "libero.it", "virgilio.it", "laposte.net", "orange.fr", "wp.pl", "o2.pl", "interia.pl",
        "seznam.cz", "centrum.cz", "freemail.hu", "citromail.hu", "abv.bg", "mail.bg", "dir.bg",
        # Croatia (ISP and free mail)
        "t-com.hr", "email.t-com.hr", "net.hr", "inet.hr", "globalnet.hr", "vip.hr", "xnet.hr",
        "htnet.hr", "hinet.hr", "iskon.hr", "optinet.hr", "kabelnet.hr", "amis.hr", "hi.t-com.hr",
        # Serbia
        "eunet.rs", "sbb.rs", "sbb.co.rs", "open.telekom.rs", "mts.rs", "ptt.rs", "beotel.net",
        "beotel.rs", "orion.rs", "verat.net", "yubc.net", "neobee.net", "sezampro.rs", "nadlanu.com",
        "hotmail.rs", "medianis.net", "ikomline.net", "panet.rs", "infosky.net", "drenik.net",
        # Montenegro
        "t-com.me",
        # Bosnia and Herzegovina
        "bih.net.ba", "tel.net.ba", "teol.net", "blic.net", "lol.ba", "logosoft.ba", "telrad.net",
        # Slovenia
        "siol.net", "siol.com", "t-2.net", "amis.net", "volja.net", "email.si", "telemach.net",
        "guest.arnes.si",
        # North Macedonia
        "t-home.mk", "mt.net.mk", "on.net.mk", "unet.com.mk", "mol.com.mk",
        # Albania / Kosovo
        "abissnet.al", "albmail.com",
        # Bulgaria (research 04: chitalishta API and registers; abv.bg ~90% of chitalishta mail).
        # mail.orbitel.bg / mbox.digsys.bg / mbox.contakt.bg are legacy ISP mailbox hosts (the
        # operators' corporate parents are not listed). Not listed: the register typos gmail.bg,
        # gmail.comm, abv.bgna (they need an MX check, not a free-mail flag) and edu.mon.bg (a shared
        # state domain, see email.institutional).
        "gbg.bg", "yahoo.bg", "mail.orbitel.bg", "mbox.digsys.bg", "mbox.contakt.bg",
        # Greece (research 04: mm.sch.gr private units and Diavgeia odeManagerEmail). otenet.gr and
        # forthnet.gr also cover their city subdomains (ath./the./her.forthnet.gr ...). cyta.gr is domain
        # knowledge only (0 observed). Never listed: sch.gr, *.syzefxis.gov.gr, kep.gov.gr (institutional).
        "otenet.gr", "hol.gr", "forthnet.gr", "freemail.gr", "mail.gr", "in.gr", "tellas.gr", "cyta.gr",
        "yahoo.gr", "hotmail.gr", "outlook.com.gr", "windowslive.com",
        # Romania (research 04: SIIIR/CASIDRo lists; yahoo.com dominates public-sector mail, ~56% of schools)
        "yahoo.ro", "rdslink.ro", "rdsmail.ro", "clicknet.ro", "k.ro", "xnet.ro", "home.ro", "email.ro",
    }
)  # fmt: skip

# Webmail brands registered under many country TLDs (gmx.de, yandex.ru, yahoo.fr, hotmail.it, ...).
FREEMAIL_LABELS: frozenset[str] = frozenset({"gmx", "yandex", "yahoo", "hotmail", "outlook", "ymail"})

# Generic/functional mailboxes and title mailboxes (ravnatelj@, direktor@ are 'role': a title, not a person).
# Compared folded to ASCII, digits removed (info1 -> info), separators kept as token boundaries.
ROLE_LOCALPARTS: frozenset[str] = frozenset(
    {
        "info", "informacije", "office", "ured", "kontakt", "kontakti", "contact", "contacts",
        "tajnistvo", "tajnik", "tajnica", "sekretarijat", "sekretar", "sekretarica", "sekretariat",
        "recepcija", "reception", "uprava", "direktor", "direktorica", "direktorka", "direkcija",
        "ravnatelj", "ravnateljica", "ravnateljstvo", "upravitelj", "upravnik", "predsjednik",
        "predsednik", "predsjednica", "predsednica", "dekanat", "pisarnica", "pisarna", "porta",
        "marketing", "pr", "prodaja", "sales", "events", "event", "dogadjaji", "dogadjanja", "desavanja",
        "program", "programi", "programs", "booking", "rezervacije", "rezervacija", "reservations",
        "reservation", "kancelarija", "skola", "vrtic", "biblioteka", "knjiznica", "muzej", "galerija",
        "admin", "administrator", "administracija", "mail", "email", "posta", "hello", "hi", "support",
        "podrska", "help", "pomoc", "webmaster", "web", "noreply", "postmaster", "hostmaster",
        "abuse", "newsletter", "novosti", "vijesti", "press", "media", "mediji", "redakcija",
        "urednistvo", "racunovodstvo", "financije", "finansije", "accounting", "billing", "naplata",
        "nabava", "nabavka", "pravna", "legal", "hr", "kadrovska", "posao", "jobs", "karijera",
        "careers", "upisi", "upis", "referada", "team", "general", "enquiries", "inquiries", "upiti",
        "upit", "narudzbe", "narudzbine", "orders", "shop", "webshop", "prodavnica", "trgovina",
        "blagajna", "ulaznice", "tickets", "karte", "kustos", "pedagog", "pedagoginja",
        "knjiznicar", "bibliotekar", "psiholog", "logoped", "dom", "centar", "klub", "udruga",
        "udruzenje", "drustvo", "savez", "kino", "kazaliste", "pozoriste", "teatar",
    }
) | frozenset(
    {
        # Bulgarian (Streamlined and informal spellings): канцелария, деловодство, приемна, рецепция,
        # резервации, счетоводство, директор(а), секретар
        "kantselaria", "kantselariya", "kancelaria", "kancelariya", "delovodstvo", "priemna",
        "retseptsia", "recepcia", "rezervatsii", "rezervacii", "schetovodstvo", "scetovodstvo",
        "direktora",
        # Greek (ELOT and Greeklish): γραμματεία, διεύθυνση, διοίκηση, γραφείο, κρατήσεις, υποδοχή,
        # πρωτόκολλο, επικοινωνία, πληροφορίες
        "grammateia", "grammatia", "gramateia", "diefthinsi", "dieuthinsi", "dioikisi", "grafeio",
        "kratiseis", "ypodochi", "ypodoxi", "protokollo", "epikoinonia", "plirofories",
        # Romanian: secretariat(ul), director(oare), direcțiune, conducere, administrație, registratură,
        # rezervări, recepție, relații (publice), informații, evenimente, achiziții, birou, primar
        "secretariat", "secretariatul", "secretara", "contabilitate", "director", "directoare",
        "directiune", "directiunea", "conducere", "administratie", "registratura", "rezervari", "receptie",
        "relatii", "informatii", "evenimente", "achizitii", "birou", "primar", "programari",
    }
)  # fmt: skip

# Tokens that mark a free-mail local part as an organisation's mailbox (udruga.sport@gmail.com).
ORG_LOCAL_TOKENS: frozenset[str] = ROLE_LOCALPARTS | frozenset(
    {
        "udruga", "udruzenje", "drustvo", "klub", "kud", "savez", "centar", "dom", "os", "oss", "ss",
        "sos", "skola", "skole", "vrtic", "vrtici", "djecji", "deciji", "decji", "muzej", "galerija",
        "biblioteka", "knjiznica", "kino", "kazaliste", "pozoriste", "teatar", "festival", "fondacija",
        "zaklada", "fond", "sport", "sportski", "nk", "rk", "kk", "fk", "hk", "ok", "dvd", "tz",
        "turizam", "turisticka", "opcina", "opstina", "grad", "mz", "mjesni", "mesna", "zupa",
        "parohija", "kulturni", "kulture", "umjetnicki", "umetnicki", "omladinski", "mladi", "djeca",
        "deca", "igraonica", "rodjendani", "plesni", "ples", "akademija", "ansambl", "zbor", "hor",
        "orkestar", "studio", "agencija", "doo", "obrt", "szr", "udr", "org", "association", "club",
        "school", "museum", "library", "theatre", "theater", "kids", "family",
        # Bulgarian: читалище (incl. the 'citalicte' chat spelling), НЧ, училище, ОУ/СОУ/ПГ/ПМГ, ДГ/ЦДГ/ОДЗ,
        # детска градина, община, кметство, музей, сдружение, фондация, център, ЕООД/ООД/ЕАД, ПФК
        "chitalishte", "chitalishta", "chitaliste", "citaliste", "citalishte", "chitalicte",
        "citalicte", "nch", "uchilishte", "uciliste", "ou", "sou", "pg", "pmg", "dg", "cdg", "odz",
        "detska", "gradina", "obshtina", "obstina", "kmetstvo", "muzei", "muzey", "galeria",
        "sdruzhenie", "sdruzenie", "fondatsiya", "fondacia", "tsentar", "center", "eood", "ood", "ead",
        "pfk", "hotel",
        # Greek: school unit codes (nip/gym/lyk/epal/gel) and full words; 'dim' is left out (Dimitris).
        "nip", "gym", "lyk", "epal", "gel", "kdap", "kdapmea", "nipiagogeio", "nipiagogio",
        "dimotiko", "dimotiki", "gymnasio", "lykeio", "lykio", "scholeio", "sxoleio", "scholi",
        "sxoli", "syllogos", "sillogos", "sullogos", "somateio", "somatio", "mouseio", "mousio",
        "vivliothiki", "bibliothiki", "theatro", "politistikos", "politistiko", "athlitikos",
        "omilos", "paidikos", "paidiko", "stathmos", "xenodocheio", "xenodoxeio", "ksenodoxeio",
        "kentro", "enoria", "akadimia", "frontistirio", "ekpaideftiria", "ekpaideutiria",
        # Romanian: școala (sc.), gimnazială, liceul (lic.), colegiul (CN), grădinița (GPP/GPN), primăria,
        # comuna, biblioteca, muzeul, asociația, fundația, clubul (CSS), palatul copiilor, căminul
        # cultural, casa de cultură, centrul, teatrul, parohia, ISJ/CCD/CJRAE, SRL
        "scoala", "scoli", "sc", "gimnaziala", "liceul", "liceu", "lic", "colegiul", "cn", "gradinita",
        "gpp", "gpn", "primaria", "primarie", "comuna", "biblioteca", "muzeul", "muzeu", "asociatia",
        "asociatie", "fundatia", "clubul", "css", "palatul", "copiilor", "camin", "caminul",
        "cultural", "casa", "centrul", "teatrul", "parohia", "isj", "ccd", "cjrae", "srl",
    }
)  # fmt: skip

# Org words safe to find inside glued local parts (no common BCMS name contains them).
ORG_SUBSTRINGS: frozenset[str] = frozenset(
    {
        "udruga", "udruzenje", "drustvo", "savez", "centar", "skola", "vrtic", "muzej", "galerija",
        "biblioteka", "knjiznica", "kazaliste", "pozoriste", "teatar", "festival", "fondacija",
        "zaklada", "igraonica", "akademija", "kulturni", "sportski", "omladinski", "ansambl",
        "orkestar", "opcina", "opstina", "turisticka", "info", "kontakt", "office", "tajnistvo",
        # Bulgarian (also the chat-Latin '4italishte' -> 'italishte' after digit splitting)
        "chitalisht", "chitalist", "citalisht", "citalist", "chitalict", "citalict", "italisht",
        "uchilisht", "ucilist", "obshtina", "sdruzhenie", "detskagradina",
        # Greek
        "nipiagog", "dimotiko", "gymnasio", "lykeio", "syllogos", "somateio", "kdap", "politistik",
        "mouseio", "vivliothik", "grammateia",
        # Romanian
        "scoala", "gradinita", "liceul", "colegiul", "primaria", "biblioteca", "muzeul",
        "asociatia", "fundatia", "palatulcopiilor", "secretariat",
    }
)  # fmt: skip

# Greek formal given names and their everyday (hypocoristic) forms, research 04 + native review.
# The first entry is the formal (register) name; Latin entries are common non-ELOT spellings. Email
# local parts use either form (giorgos.papadopoulos@ for register 'ΓΕΩΡΓΙΟΣ ΠΑΠΑΔΟΠΟΥΛΟΣ').
GREEK_GIVEN_NAME_ALIASES: tuple[tuple[str, ...], ...] = (
    ("Γεώργιος", "Γιώργος", "Yiorgos", "George"), ("Ιωάννης", "Γιάννης", "Yannis"),
    ("Κωνσταντίνος", "Κώστας", "Ντίνος"), ("Δημήτριος", "Δημήτρης", "Τάκης"), ("Νικόλαος", "Νίκος"),
    ("Παναγιώτης", "Πάνος", "Τάκης"), ("Αθανάσιος", "Θανάσης", "Σάκης"), ("Ευάγγελος", "Βαγγέλης"),
    ("Χαράλαμπος", "Χάρης", "Μπάμπης"), ("Εμμανουήλ", "Μανώλης"), ("Μιχαήλ", "Μιχάλης"),
    ("Βασίλειος", "Βασίλης"), ("Σπυρίδων", "Σπύρος"), ("Ελευθέριος", "Λευτέρης"), ("Αναστάσιος", "Τάσος"),
    ("Αλέξανδρος", "Αλέξης"), ("Θεόδωρος", "Θοδωρής"), ("Ευστάθιος", "Στάθης"), ("Ευστράτιος", "Στράτος"),
    ("Στυλιανός", "Στέλιος"), ("Σωτήριος", "Σωτήρης"), ("Απόστολος", "Τόλης"), ("Γρηγόριος", "Γρηγόρης"),
    ("Αντώνιος", "Αντώνης"),
    ("Αικατερίνη", "Κατερίνα"), ("Ευαγγελία", "Λίτσα"), ("Παναγιώτα", "Γιώτα", "Τέτα"),
    ("Βασιλική", "Βίκυ", "Βάσω"), ("Σταυρούλα", "Βούλα"), ("Παρασκευή", "Βιβή", "Εύη"), ("Γεωργία", "Γωγώ"),
    ("Θεοδώρα", "Ντόρα"), ("Ιωάννα", "Γιάννα"), ("Ελένη", "Λένα"), ("Ειρήνη", "Ρένα"), ("Κυριακή", "Κική"),
    ("Αγγελική", "Κική"), ("Αναστασία", "Τασούλα", "Σία"), ("Ευτυχία", "Τίτσα"), ("Μαρία", "Μαίρη", "Μαρώ"),
    ("Ασημίνα", "Μίνα"), ("Πολυξένη", "Τζένη"), ("Αθανασία", "Θάνια"),
)  # fmt: skip

_SEP_RE = regex.compile(r"[._+\-]+")
_DIGITS_RE = regex.compile(r"\d+")


def local_tokens(local: str) -> list[str]:
    """Lower-case alphabetic tokens of a local part, split on . _ + - and digits."""
    return [t for t in _SEP_RE.split(_DIGITS_RE.sub(".", local.lower())) if t]


def is_freemail_domain(domain: str) -> bool:
    """True for webmail and consumer ISP domains (including their subdomains and gmx.* style brands)."""
    host = to_ascii_domain(domain)
    if host is None:
        return False
    labels = host.split(".")
    if any(".".join(labels[i:]) in FREEMAIL_DOMAINS for i in range(len(labels) - 1)):
        return True
    return domain_label(host) in FREEMAIL_LABELS


def is_role_localpart(local: str) -> bool:
    """True for generic mailboxes: info@, ured@, tajnistvo1@, info.zagreb@, ured-ravnatelja@, ..."""
    tokens = local_tokens(local)
    if not tokens:
        return False
    if "".join(tokens) in ROLE_LOCALPARTS:
        return True
    ends = {tokens[0], tokens[-1]}
    return any(t in ROLE_LOCALPARTS and len(t) >= 3 for t in ends) or any(
        t in ROLE_LOCALPARTS and len(t) >= 5 for t in tokens
    )


def has_org_token(local: str, extra_tokens: frozenset[str] = frozenset()) -> bool:
    """True when the local part carries an organisation word: a token match, or one of the
    unambiguous org words inside a glued token (muzejsplit, udrugasport)."""
    tokens = local_tokens(local)
    if any(t in ORG_LOCAL_TOKENS or t in extra_tokens for t in tokens):
        return True
    joined = "".join(tokens)
    return any(w in joined for w in ORG_SUBSTRINGS | extra_tokens)
