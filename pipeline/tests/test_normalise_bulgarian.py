"""Bulgarian: Streamlined System 2009, variants, shliokavitsa and the auto-mode match fold."""

from __future__ import annotations

import pytest

from bizhack.lexicon.align import align_text, match_key
from bizhack.normalise import (
    bg_to_latin,
    bg_variants,
    fold_ascii,
    fold_shliokavitsa,
    is_bulgarian_cyrillic,
    normalise_for_match,
    to_latin,
)


@pytest.mark.parametrize(
    ("cyr", "latin"),
    [
        ("Борислав Стойчев", "Borislav Stoychev"),
        ("Живко Цветков", "Zhivko Tsvetkov"),
        ("ЦВЕТАН ЩЕРЕВ", "TSVETAN SHTEREV"),  # case-aware digraphs, not cyrtranslit's 'TSvetan'
        ("Щерев", "Shterev"),
        ("Чавдар Шишков", "Chavdar Shishkov"),
        ("читалище", "chitalishte"),
        ("Търговище", "Targovishte"),  # ъ -> a (cyrtranslit gives Ă)
        ("Кольо", "Kolyo"),  # ь -> y
        ("Юлия Янева", "Yulia Yaneva"),  # word-final -ия -> -ia, ю yu, я ya
        ("София", "Sofia"),
        ("СОФИЯ", "SOFIA"),
        ("Мария", "Maria"),
        ("история на изкуството", "istoria na izkustvoto"),
        ("Ямбол", "Yambol"),
        ("Йордан", "Yordan"),
        ("Хасково", "Haskovo"),  # х -> h, not Unidecode's Kh
        ("Джамбазов", "Dzhambazov"),
        ("България", "Bulgaria"),  # statutory exception (the rules alone give Balgaria)
        ("БЪЛГАРИЯ", "BULGARIA"),
        ("Народно читалище „Просвета 1910“", "Narodno chitalishte „Prosveta 1910“"),
        ("и ѝ", "i i"),
    ],
)
def test_streamlined_2009(cyr: str, latin: str) -> None:
    assert bg_to_latin(cyr) == latin
    assert to_latin(cyr, "bg") == latin


def test_bg_to_latin_leaves_other_text() -> None:
    assert bg_to_latin("plain Latin č") == "plain Latin č"
    assert to_latin("Ђорђе Стойчев", "bg") == "Đorđe Stoychev"  # non-BG letters fall back to the union


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Народно читалище „Съгласие“", True),
        ("Щастливо детство", True),
        ("ѝ", True),
        ("Мария Иванова", False),  # no Ъ/Щ: undetectable, pass lang='bg'
        ("Вук Караџић", False),
        ("Ѓорѓи", False),
        ("Щука и ёж", False),  # Russian ё rules Bulgarian out
        ("Подъезд и объявление", True),  # Russian ъ without ы/э/ё is indistinguishable (documented)
    ],
)
def test_is_bulgarian_cyrillic(text: str, expected: bool) -> None:
    assert is_bulgarian_cyrillic(text) is expected


def test_to_latin_auto_detects_bulgarian_but_keeps_serbian_and_macedonian() -> None:
    assert to_latin("Събития за деца в читалището", None) == "Sabitia za detsa v chitalishteto"
    assert to_latin("Мария Иванова", None) == "Marija Ivanova"  # union table (undetectable)
    assert to_latin("Ћирић Ђорђевић", None) == "Ćirić Đorđević"
    assert to_latin("Ѓорѓи Ќосе", None) == "Gjorgji Kjose"
    assert to_latin("Цвијета Хаџић", "sr") == "Cvijeta Hadžić"


def test_auto_match_fold_is_per_letter_and_consistent() -> None:
    # Shared letters keep the Serbian-style fold; ъ -> a and щ -> st; no -ия rule in the match key.
    assert normalise_for_match("читалище") == "citaliste"
    assert normalise_for_match("ЧИТАЛИЩЕ") == "citaliste"
    assert normalise_for_match("център за деца") == "centar za deca"
    assert normalise_for_match("събития") == "sabitija"
    assert normalise_for_match("Юлия") == "julija"
    assert fold_ascii("ЩЕРЕВ Щерев") == "STEREV Sterev"
    # Serbian/Macedonian folds are unchanged
    assert (
        normalise_for_match("Џеп Цеца Хрватска Жабаљ Чачак Шабац") == "dzep ceca hrvatska zabalj cacak sabac"
    )
    assert normalise_for_match("Ѓорѓиевски") == "gjorgjievski"


BG_CORPUS = [
    "Народно читалище „Просвета 1910“ — школи за деца",
    "ЦЕНТЪР ЗА ПОДКРЕПА ЗА ЛИЧНОСТНО РАЗВИТИЕ, Щастие",
    "Коледна работилница за мъниците на 20 декември от 18:00 ч.",
    "Кольо и Юлия в България",
]


@pytest.mark.parametrize("text", BG_CORPUS)
def test_lexicon_alignment_stays_consistent(text: str) -> None:
    assert align_text(text).text == match_key(text) == normalise_for_match(text)


def test_bg_variants_streamlined_first() -> None:
    assert bg_variants("Надежда")[:3] == ["nadezhda", "nadejda", "nadezda"]
    chit = bg_variants("читалище", limit=64)
    assert chit[0] == "chitalishte"
    assert {"chitaliste", "citaliste", "chitalische", "citalicte"} <= set(chit)
    sab = bg_variants("събития", limit=64)
    assert sab[0] == "sabitia"
    assert {"subitia", "sybitia", "sbitia", "sabitiya", "sabitija"} <= set(sab)
    tsv = bg_variants("Цветкова")
    assert tsv[:4] == ["tsvetkova", "cvetkova", "tzvetkova", "czvetkova"]


@pytest.mark.parametrize(
    ("text", "variant"),
    [
        ("Христов", "khristov"),
        ("Йорданов", "iordanov"),
        ("Йорданов", "jordanov"),
        ("Юлиан", "iulian"),
        ("Юлиан", "julian"),
        ("Янков", "iankov"),
        ("Янков", "jankov"),
        ("Янков", "qnkov"),
        ("Джамбазов", "djambazov"),
        ("Джамбазов", "jambazov"),
        ("Кольо", "kolio"),
        ("Мария", "mariya"),
        ("България", "bulgaria"),
    ],
)
def test_bg_variants_axes(text: str, variant: str) -> None:
    assert variant in bg_variants(text, limit=64)


def test_bg_variants_limit_and_latin_input() -> None:
    assert len(bg_variants("Жечка Щерева Цонева Хаджийска", limit=7)) == 7
    assert bg_variants("hotel") == ["hotel"]


def test_fold_shliokavitsa() -> None:
    assert fold_shliokavitsa("4italishte") == ["chitalishte"]
    assert fold_shliokavitsa("6kola") == ["shkola"]
    assert fold_shliokavitsa("4ita6te") == ["chitashte"]
    assert fold_shliokavitsa("kakvo pravi6") == ["kakvo pravish"]
    assert fold_shliokavitsa("qbalka") == ["yabalka"]
    assert fold_shliokavitsa("wreme") == ["vreme"]
    assert fold_shliokavitsa("xubavo") == ["zhubavo", "hubavo"]
    assert fold_shliokavitsa("4 deca 2026") == ["4 deca 2026"]  # standalone digits are numbers
    assert fold_shliokavitsa("Detski 4ASOVE") == ["detski chasove"]
