"""Romanian diacritics: the four ș/ț encodings, mojibake repair and display normalisation.

Seen in the wild (ONRC, MF, NGO register, websites): comma-below ș ț (U+0218-021B), legacy cedilla
ş ţ (U+015E/015F/0162/0163), decomposed s/t + U+0326/U+0327, a stray spacing cedilla U+00B8, and
mojibake: Windows-1250 bytes read as Windows-1252 ('Bucureºti'), UTF-8 read as Windows-1252
('BucureÈ™ti', 'Å£') and UTF-8 read as Windows-1250 ('BucureČ™ti', 'Ĺź'). ASCII keys come from
normalise_for_match, which folds all of them (ă/â->a, î->i, ș/ş->s, ț/ţ->t, Hungarian á é í ó ö ő
ú ü ű -> a e i o o o u u u).
"""

from __future__ import annotations

import unicodedata

import regex

_CEDILLA_TO_COMMA = str.maketrans({"Ş": "Ș", "ş": "ș", "Ţ": "Ț", "ţ": "ț", "Ǎ": "Ă", "ǎ": "ă"})
_STRAY_CEDILLA_RE = regex.compile(r"([SsTt])¸|¸")
_STRAY_TO_COMMA = {"S": "Ș", "s": "ș", "T": "Ț", "t": "ț"}
_STRAY_TO_CEDILLA = {"S": "Ş", "s": "ş", "T": "Ţ", "t": "ţ"}
_COMBINING_BELOW_RE = regex.compile(r"([SsTt])[̧̦]")


def compose_stray_cedilla(text: str, *, comma: bool = False) -> str:
    """'BRAS¸OV' -> 'BRAŞOV' (comma=True: 'BRAȘOV'); a U+00B8 not after s/t is removed."""
    if "¸" not in text:
        return text
    table = _STRAY_TO_COMMA if comma else _STRAY_TO_CEDILLA
    return _STRAY_CEDILLA_RE.sub(lambda m: table[m.group(1)] if m.group(1) else "", text)


def display_ro(text: str) -> str:
    """Display form: NFC with every ș/ț encoding written as comma-below (ş->ș, Ţ->Ț, s+U+0327->ș,
    'S¸'->'Ș') and ǎ (a-caron, seen for ă) -> ă. Mojibake is NOT repaired here: use
    display_ro(fix_ro_mojibake(text))."""
    s = compose_stray_cedilla(unicodedata.normalize("NFC", text), comma=True)
    s = _COMBINING_BELOW_RE.sub(lambda m: _STRAY_TO_COMMA[m.group(1)], unicodedata.normalize("NFD", s))
    return unicodedata.normalize("NFC", s).translate(_CEDILLA_TO_COMMA)


# --- mojibake --------------------------------------------------------------------------------------

# Windows-1250 text decoded as Windows-1252 (all Ministry of Finance files before July 2026).
_CP1250_AS_1252 = str.maketrans({"º": "ș", "ª": "Ș", "þ": "ț", "Þ": "Ț", "ã": "ă", "Ã": "Ă"})
# Evidence for that family: º/ª/þ/Þ inside a word ('Bucureºti'), leading one ('ºi', 'ªcoala') or
# ending a word of 2+ letters ('oraº'); 'nº 5' and ordinals ('1º') are not evidence.
_CP1250_EVIDENCE_RE = regex.compile(r"\p{L}[ºªþÞ]\p{L}|(?<![\p{L}\p{N}])[ºªþÞ]\p{L}|\p{L}{2}[ºªþÞ](?!\p{L})")

# Letters a repaired UTF-8 sequence may produce: Romanian, Hungarian and other Latin letters.
_RO_HU = frozenset("ăâîșțĂÂÎȘȚşţŞŢáéíóöőúüűÁÉÍÓÖŐÚÜŰ")
_LATIN_LETTER_RE = regex.compile(r"[\p{Script=Latin}&&\p{L}]", flags=regex.V1)
_PUNCT = frozenset("„“”‘’‚–—…•€«»")


def _byte_of(ch: str, enc: str) -> int | None:
    o = ord(ch)
    if 0x80 <= o <= 0x9F:  # undefined cp125x bytes surface as C1 controls
        return o
    try:
        b = ch.encode(enc)
    except UnicodeEncodeError:
        return None
    return b[0] if len(b) == 1 and b[0] >= 0x80 else None


def _seq_len(lead: int) -> int:
    if 0xC2 <= lead <= 0xDF:
        return 2
    if 0xE0 <= lead <= 0xEF:
        return 3
    if 0xF0 <= lead <= 0xF4:
        return 4
    return 0


def _plausible(decoded: str, enc: str) -> bool:
    if decoded in _PUNCT or decoded in _RO_HU:
        return True
    # cp1250-read text can only yield Romanian/Hungarian letters: 'ĂŞ' (legit cedilla capitals)
    # would otherwise decode to 'ê'.
    return enc == "cp1252" and bool(_LATIN_LETTER_RE.match(decoded)) and decoded not in "ªº"


def _fix_utf8_runs(text: str) -> str:
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ord(ch) >= 0x80:
            for enc in ("cp1252", "cp1250"):
                lead = _byte_of(ch, enc)
                size = _seq_len(lead) if lead is not None else 0
                if not size or i + size > n:
                    continue
                tail = [_byte_of(c, enc) for c in text[i + 1 : i + size]]
                if any(b is None or not 0x80 <= b <= 0xBF for b in tail):
                    continue
                try:
                    decoded = bytes([lead, *tail]).decode("utf-8")  # type: ignore[list-item]
                except UnicodeDecodeError:
                    continue
                if _plausible(decoded, enc):
                    out.append(decoded)
                    i += size
                    break
            else:
                out.append(ch)
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def fix_ro_mojibake(text: str, *, legacy_1250: bool | None = None) -> str:
    """Repair Romanian/Hungarian mojibake; correct text passes through unchanged (NFC).

    - UTF-8 read as cp1252: 'È™'->ș 'È›'->ț 'È˜'->Ș 'Èš'->Ț 'ÅŸ'->ş 'Å£'->ţ 'Äƒ'->ă 'Ã¢'->â 'Ã®'->î.
    - UTF-8 read as cp1250: 'Č™'->ș 'Č›'->ț 'Ĺź'->ş 'ĹŁ'->ţ 'Ă®'->î 'Ă˘'->â 'Ä\\x83'->ă.
    - cp1250 read as cp1252 (single bytes): º->ș ª->Ș þ->ț Þ->Ț ã->ă Ã->Ă. This map is ambiguous
      (Portuguese 'São', 'nº 5'), so with legacy_1250=None it runs only when º/ª/þ/Þ sit inside
      or at the edge of a word ('Bucureºti', 'þara', 'oraº'); True forces it (file known to be
      cp1250), False disables it.
    - ǎ (a-caron) -> ă, XLSX '_x000D_' artefacts removed.
    Cedilla letters from the UTF-8 families stay cedilla; apply display_ro() for comma-below.
    """
    s = unicodedata.normalize("NFC", text.replace("_x000D_", ""))
    if s.isascii():
        return s
    s = _fix_utf8_runs(s)
    apply_1250 = legacy_1250 if legacy_1250 is not None else bool(_CP1250_EVIDENCE_RE.search(s))
    if apply_1250:
        s = s.translate(_CP1250_AS_1252)
    return unicodedata.normalize("NFC", s.replace("ǎ", "ă").replace("Ǎ", "Ă"))


def ro_ortho_key(text: str) -> str:
    """Matching key that also folds the pre-1993 spelling: â -> î, so 'român'/'romîn' and
    'câmp'/'cîmp' share a key ('romin', 'cimp'). Otherwise identical to normalise_for_match."""
    from .text import normalise_for_match

    return normalise_for_match(display_ro(text).replace("â", "î").replace("Â", "Î"))
