"""Organisation name keys: legal-form stripping and institution abbreviations.

Works on normalise_for_match tokens, so 'd.o.o.', 'D.O.O', 'doo' and Cyrillic 'ДОО' all become the
same token sequence. Legal-form tables are applied for every country because sources mix them
(Serbian-language registers in XK, Croatian forms in BA, ...); `country` picks the script table
(BG Streamlined, GR ELOT 743, RO comma-below) and enables the few forms that are too ambiguous
elsewhere (Romanian II/IF/PF, the 'S.C.' prefix).
"""

from __future__ import annotations

from typing import NamedTuple

from .text import DjMode, Lang, normalise_for_match, to_latin

Phrase = tuple[str, ...]


def _phrases(spec: dict[str, list[str]]) -> list[tuple[Phrase, str]]:
    out = [(tuple(p.split()), canon) for canon, forms in spec.items() for p in forms]
    return sorted(out, key=lambda item: -len(item[0]))


# Company forms: stripped only at the end of the name.
_SUFFIX_FORMS = _phrases(
    {
        "doo": ["d o o", "doo", "drustvo s ogranicenom odgovornoscu", "drustvo sa ogranicenom odgovornoscu"],
        "jdoo": ["j d o o", "jdoo"],
        "dooel": ["d o o e l", "dooel"],
        "dd": ["d d", "dd", "dionicko drustvo"],
        "ad": ["a d", "ad", "akcionarsko drustvo", "aktsionerno druzhestvo", "akcionerno druzestvo"],
        "kd": ["k d", "kd"],
        "jtd": ["j t d", "jtd"],
        "sp": ["s p", "sp"],
        "shpk": ["sh p k", "shpk", "sh pk"],
        "sha": ["sh a", "sha"],
        "llc": ["l l c", "llc"],
        # Bulgaria (Streamlined 2009 tokens; the union-table spelling where it differs)
        "eood": ["e o o d", "eood", "ednolichno druzhestvo s ogranichena otgovornost"],
        "ood": ["o o d", "ood", "druzhestvo s ogranichena otgovornost"],
        "ead": ["e a d", "ead", "ednolichno aktsionerno druzhestvo"],
        "sd": ["s d", "sd", "sabiratelno druzhestvo"],
        "kda": ["k d a", "kda"],
        # Greece (ELOT 743 tokens)
        "ae": ["a e", "ae", "anonymi etaireia"],
        "aebe": ["a e b e", "aebe"],
        "abee": ["a b e e", "abee"],
        "epe": ["e p e", "epe", "etaireia periorismenis efthynis", "mon e p e", "mon epe"],
        "ike": ["i k e", "ike", "idiotiki kefalaiouchiki etaireia", "mon i k e", "mon ike"],
        "monoprosopi": ["monoprosopi"],
        "oe": ["o e", "oe", "omorrythmi etaireia"],
        "ee": ["e e", "ee", "eterorrythmi etaireia"],
        "koinsep": ["koin s ep", "koinsep"],
        # Romania
        "srl": ["s r l", "srl", "societate cu raspundere limitata"],
        "srld": ["s r l d", "srld", "srl d"],
        "sa": ["s a", "sa", "societate pe actiuni"],
        "snc": ["s n c", "snc", "societate in nume colectiv"],
        "scs": ["s c s", "scs", "societate in comandita simpla"],
        "sca": ["s c a", "sca", "societate in comandita pe actiuni"],
        "pfa": ["p f a", "pfa", "persoana fizica autorizata"],
        "ii": ["intreprindere individuala"],
        "if": ["intreprindere familiala"],
    }
)
_NUMBER_SIGNS = frozenset({"no", "nr"})  # '№ 5' (NFKD 'No'), 'nr. 5'

# Romanian forms that are ordinary tokens elsewhere ('Papa Ioan Paul II'): only with country='RO'.
_RO_SUFFIX_FORMS = _phrases({"ii": ["i i", "ii"], "if": ["i f", "if"], "pf": ["p f", "pf"]})
_RO_COMPANY_FORMS = frozenset({"srl", "srld", "sa", "snc", "scs", "sca"})
_RO_SC_PREFIXES: tuple[tuple[str, ...], ...] = (("s", "c"), ("sc",))  # 'S.C. X S.R.L.'


# Institution / association types: stripped at either end of the name.
_EDGE_FORMS = _phrases(
    {
        "ju": ["j u", "ju", "javna ustanova"],
        "jp": ["j p", "jp", "javno preduzece", "javno poduzece", "javno podjetje"],
        "jkp": ["jkp", "javno komunalno preduzece", "javno komunalno poduzece"],
        "jz": ["jz", "javni zavod"],
        "pu": ["pu", "predskolska ustanova"],
        "ug": ["ug", "udruzenje gradjana", "udruzenje gradana"],
        "ojq": ["ojq", "organizate joqeveritare"],
        "ojf": ["ojf", "organizate jofitimprurese"],
        "obrt": ["obrt"],
        # Bulgaria: ЕТ (sole trader) usually leads the name; СНЦ also appears in front
        "et": ["e t", "et", "ednolichen targovets", "ednolicen trgovec"],
        "snts": ["s n ts", "snts", "sdruzhenie s nestopanska tsel", "sdruzenie s nestopanska cel"],
        "sdruzhenie": ["sdruzhenie", "sdruzenie"],
        "fondatsia": ["fondatsia", "fondatsiya", "fondacija"],
        # Greece: public-law / private-law legal persons
        "amke": ["a m k e", "amke", "astiki mi kerdoskopiki etaireia"],
        "npdd": ["n p d d", "npdd", "nomiko prosopo dimosiou dikaiou"],
        "npid": ["n p i d", "npid", "nomiko prosopo idiotikou dikaiou"],
        # Romania
        "ong": ["o n g", "ong", "organizatie neguvernamentala"],
    }
)

_SUFFIX_AND_EDGE = sorted(_SUFFIX_FORMS + _EDGE_FORMS, key=lambda item: -len(item[0]))
_SUFFIX_AND_EDGE_RO = sorted(_SUFFIX_AND_EDGE + _RO_SUFFIX_FORMS, key=lambda item: -len(item[0]))

# Generic type words: removed wherever they occur as whole tokens.
_ANYWHERE_FORMS = {"ustanova": "ustanova", "udruga": "udruga", "udruzenje": "udruzenje"}

# Org-type words kept in the key but written one way and reported in legal_forms (type, case
# ending and abbreviation variants of the same word): (phrase -> kept token, form label).
_KEPT_TYPES: list[tuple[tuple[str, ...], tuple[str, ...], str]] = sorted(
    [
        (tuple(p.split()), tuple(keep.split()), form)
        for keep, form, phrases in [
            ("chitalishte", "nch", ["narodno chitalishte", "chitalishte", "narodno citaliste", "citaliste"]),
            ("asociatia", "asociatie", ["asociatia", "asociatie", "asociatiei", "asoc"]),
            ("fundatia", "fundatie", ["fundatia", "fundatie", "fundatiei"]),
            ("somateio", "somateio", ["somateio", "somateiou", "somateia"]),
            ("syllogos", "syllogos", ["syllogos", "syllogou", "syllogo", "syllogoi"]),
            ("kdap", "kdap", ["k d a p", "kdap", "kentro dimiourgikis apascholisis paidion"]),
        ]
        for p in phrases
    ],
    key=lambda item: -len(item[0]),
)
# Leading abbreviations of a kept type ('НЧ „Просвета“' = 'Народно читалище „Просвета“').
_KEPT_TYPE_PREFIXES: dict[tuple[str, ...], tuple[tuple[str, ...], str]] = {
    ("nch",): (("chitalishte",), "nch"),
    ("n", "ch"): (("chitalishte",), "nch"),
}

# Spelled-out institution types -> the abbreviation used in registers (OŠ, SŠ, DV, ООУ, ОУ, ДГ,
# Șc. Gimn., GPP). Multi-word abbreviations ('sc gimn') become several tokens.
_ABBREVIATIONS = _phrases(
    {
        "os": ["osnovna skola", "osnovna sola"],
        "ss": ["srednja skola", "srednja sola"],
        "dv": ["djecji vrtic", "decji vrtic", "djeciji vrtic", "deciji vrtic"],
        "oou": ["osnovno opstinsko uciliste"],
        "sou": [
            "sredno opstinsko uciliste",
            "sredno obshtoobrazovatelno uchilishte",
            "sredno obstoobrazovatelno uciliste",
        ],
        # Bulgaria (Streamlined and union-table spellings)
        "dg": [
            "detska gradina",
            "tseliodnevna detska gradina",
            "celodnevna detska gradina",
            "tsdg",
            "cdg",
            "odz",
            "obedineno detsko zavedenie",
        ],
        "ou": ["osnovno uchilishte", "osnovno uciliste"],
        "su": ["sredno uchilishte", "sredno uciliste"],
        "nu": ["nachalno uchilishte", "nacalno uciliste"],
        "obu": ["obedineno uchilishte", "obedineno uciliste"],
        "pg": ["profesionalna gimnazia", "profesionalna gimnaziya", "profesionalna gimnazija"],
        "eg": ["ezikova gimnazia", "ezikova gimnaziya", "ezikova gimnazija"],
        "pmg": [
            "prirodomatematicheska gimnazia",
            "prirodomatematicheska gimnaziya",
            "prirodomatematiceska gimnazija",
        ],
        "tsplr": [
            "tsentar za podkrepa za lichnostno razvitie",
            "centar za podkrepa za licnostno razvitie",
            "cplr",
        ],
        # Romania (registers write 'Șc. Gimn.', 'LIC. TEHN.', 'GRĂD. P.N.', 'GPP NR. 1')
        "sc gimn": [
            "scoala gimnaziala",
            "scolii gimnaziale",
            "scoala gimn",
            "sc gimnaziala",
        ],
        "sc prim": ["scoala primara", "scolii primare", "sc primara"],
        "sc prof": ["scoala profesionala", "scolii profesionale"],
        "lic teor": ["liceul teoretic", "liceului teoretic", "lic teoretic", "lic teor"],
        "lic tehn": ["liceul tehnologic", "liceului tehnologic", "lic tehnologic", "lic teh", "lic tehn"],
        "cn": ["colegiul national", "colegiului national"],
        "gpp": [
            "gradinita cu program prelungit",
            "gradinitei cu program prelungit",
            "grad p p",
            "grad pp",
            "grad pr prelungit",
        ],
        "gpn": [
            "gradinita cu program normal",
            "gradinitei cu program normal",
            "grad p n",
            "grad pn",
            "grad pr normal",
        ],
        "css": ["clubul sportiv scolar", "clubului sportiv scolar"],
        "nr": ["numarul", "numar"],
        "muzeul": ["muzeului"],
        "biblioteca": ["bibliotecii"],
        "casa": ["casei"],
    }
)
_DOTTED_ABBREVIATIONS = {("o", "s"): "os", ("s", "s"): "ss"}  # 'O.Š.', 'S.Š.' at the start

_ACRONYM_STOPWORDS = frozenset(
    {
        "i", "a", "u", "na", "za", "od", "do", "o", "s", "sa", "the", "of", "and", "dhe", "te", "per", "in",
        "v", "pri",
        # BG / GR (ELOT) / RO
        "po", "ot", "kai", "tou", "tis", "ton", "ta", "to", "de", "din", "si", "cu", "la", "pentru", "al",
        "ale", "nr",
    }
)  # fmt: skip

_COUNTRY_LANG: dict[str, Lang] = {"ME": "me", "MK": "mk", "BG": "bg", "GR": "el", "RO": "ro"}


class OrgNameKey(NamedTuple):
    key: str
    acronyms: tuple[str, ...]
    legal_forms: tuple[str, ...]

    @property
    def acronym(self) -> str:
        return self.acronyms[0] if self.acronyms else ""


def _strip_edges(tokens: list[str], forms: list[str], *, romania: bool = False) -> list[str]:
    # Longest phrase first across both tables, so 'n p d d' (Ν.Π.Δ.Δ.) beats 'd d' (d.d.).
    suffix_forms = _SUFFIX_AND_EDGE_RO if romania else _SUFFIX_AND_EDGE
    changed = True
    while changed:
        changed = False
        for phrase, canon in suffix_forms:
            n = len(phrase)
            if len(tokens) > n and tuple(tokens[-n:]) == phrase:
                tokens, changed = tokens[:-n], True
                forms.append(canon)
                break
        for phrase, canon in _EDGE_FORMS:
            n = len(phrase)
            if len(tokens) > n and tuple(tokens[:n]) == phrase:
                tokens, changed = tokens[n:], True
                forms.append(canon)
                break
        if _RO_COMPANY_FORMS.intersection(forms):
            for prefix in _RO_SC_PREFIXES:
                n = len(prefix)
                if len(tokens) > n and tuple(tokens[:n]) == prefix:
                    tokens, changed = tokens[n:], True
                    forms.append("sc")
                    break
    return tokens


def _kept_types(tokens: list[str], forms: list[str]) -> list[str]:
    for prefix, (keep, form) in _KEPT_TYPE_PREFIXES.items():
        n = len(prefix)
        if len(tokens) > n and tuple(tokens[:n]) == prefix:
            tokens = [*keep, *tokens[n:]]
            forms.append(form)
            break
    out: list[str] = []
    i = 0
    while i < len(tokens):
        for phrase, keep, form in _KEPT_TYPES:
            if tuple(tokens[i : i + len(phrase)]) == phrase:
                out.extend(keep)
                forms.append(form)
                i += len(phrase)
                break
        else:
            out.append(tokens[i])
            i += 1
    return out


def _abbreviate(tokens: list[str]) -> list[str]:
    if len(tokens) > 2 and (dotted := _DOTTED_ABBREVIATIONS.get(tuple(tokens[:2]))):
        tokens = [dotted, *tokens[2:]]
    out: list[str] = []
    i = 0
    while i < len(tokens):
        for phrase, abbr in _ABBREVIATIONS:
            if tuple(tokens[i : i + len(phrase)]) == phrase:
                out.extend(abbr.split())
                i += len(phrase)
                break
        else:
            nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
            out.append("nr" if tokens[i] in _NUMBER_SIGNS and nxt[:1].isdigit() else tokens[i])
            i += 1
    return out


def _acronyms(tokens: list[str]) -> tuple[str, ...]:
    if len(tokens) < 2:
        return ()
    significant = "".join(t[0] for t in tokens if t not in _ACRONYM_STOPWORDS)
    full = "".join(t[0] for t in tokens)
    return tuple(dict.fromkeys(a for a in (significant, full) if len(a) >= 2))


def org_name_key(name: str, country: str | None = None, *, dj_mode: DjMode = "dj") -> OrgNameKey:
    """Normalised org-name key with legal forms and quotes removed.

    'ОШ „Вук Караџић“' and 'Osnovna škola "Vuk Karadžić"' -> key 'os vuk karadzic';
    'Mercator d.o.o.' -> 'mercator' (legal_forms=('doo',)); 'Dom kulture Čačak' stays
    'dom kulture cacak'. acronyms: initials without and with stopwords ('Centar za kulturu Vršac'
    -> ('ckv', 'czkv')); empty for single-token names (compare their key against acronyms instead).
    A name is never stripped to nothing: if only legal forms remain, the full token list is kept.

    BG: 'Пример ЕООД' -> 'primer' ('eood',), 'ЕТ „Иван Петров“' -> 'ivan petrov' ('et',),
    'НЧ „Просвета 1910“' and 'Народно читалище „Просвета 1910“' -> 'chitalishte prosveta 1910'
    ('nch',), '75 ОУ „Тодор Каблешков“' == '75 Основно училище ...' -> '75 ou todor kableshkov',
    'Детска градина № 5' -> 'dg 5'. GR: 'Παιδότοπος Α.Ε.' -> 'paidotopos' ('ae',), Ε.Π.Ε./Ι.Κ.Ε./
    Ο.Ε./Ε.Ε./ΑΜΚΕ/Ν.Π.Δ.Δ./Ν.Π.Ι.Δ. likewise; Σύλλογος/Σωματείο and ΚΔΑΠ stay in the key. RO:
    'S.C. Exemplu S.R.L.' -> 'exemplu' ('srl', 'sc'), PFA/II/IF/ONG, 'Școala Gimnazială nr. 1' ==
    'Șc. Gimn. Nr. 1' -> 'sc gimn nr 1', 'Asociația ...' keeps 'asociatia'. Kept type words
    (chitalishte, asociatia, fundatia, somateio, syllogos, kdap) are also listed in legal_forms.
    Pass the country for BG names without Ъ/Щ ('НЧ Развитие') so the Bulgarian table is used.
    """
    code = (country or "").upper()
    lang = _COUNTRY_LANG.get(code)
    tokens = normalise_for_match(to_latin(name, lang), dj_mode=dj_mode).split()
    forms: list[str] = []
    stripped = _strip_edges(tokens, forms, romania=code == "RO")
    stripped = _kept_types(stripped, forms)
    kept = [t for t in stripped if t not in _ANYWHERE_FORMS]
    forms.extend(_ANYWHERE_FORMS[t] for t in stripped if t in _ANYWHERE_FORMS)
    tokens = _abbreviate(kept or stripped)
    return OrgNameKey(" ".join(tokens), _acronyms(tokens), tuple(dict.fromkeys(forms)))
