"""Quote verification: transliterate-and-fold both sides, exact => 100, else fuzzy partial ratio."""

from __future__ import annotations

from bizhack.lexicon import verify_quote, verify_quotes

LATIN_SOURCE = (
    "Narodna biblioteka Šabac. Kreativne radionice za decu svake subote od 10 časova u dečjem odeljenju. "
    "Upis je besplatan, a roditelji mogu prijaviti decu putem telefona. Rođendaonica radi vikendom."
)
CYRILLIC_SOURCE = "Културни центар организује луткарску представу за децу у недељу, 12. маја."


def test_cyrillic_quote_against_latin_source() -> None:
    assert verify_quote("Креативне радионице за децу сваке суботе", LATIN_SOURCE) == (True, 100.0)


def test_latin_quote_against_cyrillic_source() -> None:
    assert verify_quote("lutkarsku predstavu za decu", CYRILLIC_SOURCE) == (True, 100.0)


def test_diacritics_and_dj_variants() -> None:
    assert verify_quote("Rodjendaonica radi vikendom", LATIN_SOURCE) == (True, 100.0)
    assert verify_quote("rodendaonica radi vikendom", LATIN_SOURCE) == (True, 100.0)
    assert verify_quote("«Upis je besplatan, a roditelji»", LATIN_SOURCE) == (True, 100.0)


def test_fabricated_quote_fails() -> None:
    ok, score = verify_quote("Organizujemo letnji kamp za decu na Zlatiboru svakog jula", LATIN_SOURCE)
    assert not ok and score < 90


def test_small_typo_passes_fuzzily() -> None:
    ok, score = verify_quote("Kreativne radionice za decu svake subote od 10 casovs", LATIN_SOURCE)
    assert ok and 90 <= score < 100


def test_ellipsis_parts_must_each_verify() -> None:
    assert verify_quote("Kreativne radionice za decu … Rođendaonica radi vikendom", LATIN_SOURCE)[0]
    assert verify_quote("Kreativne radionice za decu [...] Rođendaonica radi vikendom", LATIN_SOURCE)[0]
    ok, _ = verify_quote(
        "Kreativne radionice za decu ... besplatan bazen za odrasle svakog dana", LATIN_SOURCE
    )
    assert not ok


def test_short_quotes_need_exact_match() -> None:
    assert verify_quote("za decu", LATIN_SOURCE) == (True, 100.0)
    ok, _ = verify_quote("za decx", LATIN_SOURCE)
    assert not ok


def test_short_quotes_must_match_whole_tokens() -> None:
    assert verify_quote("Rođendaonica", LATIN_SOURCE) == (True, 100.0)
    assert verify_quote("рођендаоница", LATIN_SOURCE) == (True, 100.0)
    assert not verify_quote("dan", "Rođendanske žurke za decu")[0]  # inside 'rodjendanske'
    assert not verify_quote("za de", LATIN_SOURCE)[0]  # clipped token
    # long quotes may still be clipped mid-word at their edges
    assert verify_quote("reativne radionice za decu svake subo", LATIN_SOURCE) == (True, 100.0)


def test_quote_longer_than_source_is_not_rescued_by_partial_ratio() -> None:
    ok, _ = verify_quote("Radionice za decu svake subote i nedelje uz besplatan ulaz", "Radionice za decu")
    assert not ok


def test_empty_inputs() -> None:
    assert verify_quote("", LATIN_SOURCE) == (False, 0.0)
    assert verify_quote("...", LATIN_SOURCE) == (False, 0.0)
    assert not verify_quote("Kreativne radionice za decu", "")[0]


def test_verify_quotes_batch() -> None:
    res = verify_quotes(["Креативне радионице за децу", "potpuno izmišljen citat o bazenu"], LATIN_SOURCE)
    assert res[0] == (True, 100.0)
    assert res[1][0] is False


def test_threshold_parameter() -> None:
    quote = "Kreativne radionice za decu svake subote od 10 casovs"
    _, score = verify_quote(quote, LATIN_SOURCE)
    assert verify_quote(quote, LATIN_SOURCE, threshold=score + 0.5)[0] is False
