"""Aho-Corasick term index over match keys (word-start boundary, free suffix by default)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import ahocorasick

# Keys shorter than this never get a free suffix ('tim', 'pr', 'opg' must be whole words).
MIN_FREE_SUFFIX_LEN = 4
# Marks an INNER word of a multi-word key as a stem ('loc* de joac' matches 'locuri de joacă').
STEM_MARK = "*"

# (word, free_suffix) for every word after a pattern key's trigger.
_Rest = tuple[tuple[str, bool], ...]


@dataclass(frozen=True, slots=True)
class IndexHit[T]:
    """A match on normalised text: [start, end) is extended to the end of the last word."""

    start: int
    key_end: int
    end: int
    payload: T


def split_pattern(key: str, whole_word: bool) -> tuple[str, _Rest]:
    """Split a stem-pattern key ('activitat* pentru copii') into the Aho-Corasick trigger (every
    word up to and including the first starred stem: 'activitat') and the words to verify after it.
    Inner words without '*' must match exactly; the last word is a stem unless `whole_word`."""
    words = key.split(" ")
    first = next(i for i, w in enumerate(words) if w.endswith(STEM_MARK))
    trigger = " ".join(w.rstrip(STEM_MARK) for w in words[: first + 1])
    tail = words[first + 1 :]
    rest = tuple(
        (w.rstrip(STEM_MARK), w.endswith(STEM_MARK) or (i == len(tail) - 1 and not whole_word))
        for i, w in enumerate(tail)
    )
    return trigger, rest


def _word_end(norm: str, pos: int) -> int:
    sp = norm.find(" ", pos)
    return len(norm) if sp < 0 else sp


def _match_rest(norm: str, word_end: int, key_end: int, rest: _Rest) -> tuple[int, int] | None:
    """(key_end, end) when the words in `rest` follow the trigger word ending at `word_end`."""
    n = len(norm)
    end = word_end
    for word, free in rest:
        if end >= n or norm[end] != " " or not norm.startswith(word, end + 1):
            return None
        key_end = end + 1 + len(word)
        end = _word_end(norm, key_end)
        if not free and end != key_end:
            return None
    return key_end, end


class TermIndex[T]:
    """Find lexicon keys in normalised text (single spaces between words, no punctuation).

    A key matches only at a word start. Unless registered as whole-word (or shorter than
    MIN_FREE_SUFFIX_LEN), any suffix may follow its last word, so the stem 'radionic' matches
    'radionice'/'radionicu'. Inner words of multi-word keys must match exactly, except inner words
    ending in STEM_MARK, which are stems too ('activitat* pentru copii' matches 'activități pentru
    copii' and 'activităților pentru copii'). Keys without STEM_MARK behave exactly as before.
    """

    def __init__(self, entries: Iterable[tuple[str, T, bool]]) -> None:
        grouped: dict[str, list[tuple[T, bool]]] = {}
        patterns: dict[str, list[tuple[_Rest, T]]] = {}
        for key, payload, whole_word in entries:
            if not key:
                raise ValueError("empty match key")
            if STEM_MARK in key:
                trigger, rest = split_pattern(key, whole_word)
                patterns.setdefault(trigger, []).append((rest, payload))
                continue
            whole = whole_word or len(key) < MIN_FREE_SUFFIX_LEN
            grouped.setdefault(key, []).append((payload, whole))
        self._size = len(grouped) + sum(len(v) for v in patterns.values())
        self._automaton = ahocorasick.Automaton()
        for key, values in grouped.items():
            self._automaton.add_word(key, (len(key), tuple(values)))
        if grouped:
            self._automaton.make_automaton()
        self._patterns: ahocorasick.Automaton | None = None
        if patterns:
            self._patterns = ahocorasick.Automaton()
            for trigger, items in patterns.items():
                self._patterns.add_word(trigger, (len(trigger), tuple(items)))
            self._patterns.make_automaton()
        self._has_plain = bool(grouped)

    def __len__(self) -> int:
        return self._size

    def scan(self, norm: str) -> list[IndexHit[T]]:
        if not self._size or not norm:
            return []
        out: list[IndexHit[T]] = []
        n = len(norm)
        if self._has_plain:
            for last, (klen, values) in self._automaton.iter(norm):
                start = last - klen + 1
                if start > 0 and norm[start - 1] != " ":
                    continue
                key_end = last + 1
                at_word_end = key_end == n or norm[key_end] == " "
                end = key_end if at_word_end else _word_end(norm, key_end)
                for payload, whole in values:
                    if whole and not at_word_end:
                        continue
                    out.append(IndexHit(start, key_end, end, payload))
        if self._patterns is not None:
            for last, (klen, items) in self._patterns.iter(norm):
                start = last - klen + 1
                if start > 0 and norm[start - 1] != " ":
                    continue
                trigger_end = last + 1
                word_end = _word_end(norm, trigger_end)
                for rest, payload in items:
                    m = _match_rest(norm, word_end, trigger_end, rest)
                    if m is not None:
                        out.append(IndexHit(start, m[0], m[1], payload))
        return out
