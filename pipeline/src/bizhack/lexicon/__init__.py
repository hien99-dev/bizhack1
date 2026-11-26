"""Lexicons: condition prefilter, page selection, evidence snippets and quote verification."""

from __future__ import annotations

from .align import AlignedText, align_text, match_key
from .matcher import Band, ConditionMatcher, Hit, MatchResult
from .model import (
    KINDS,
    CompiledCondition,
    CompiledTerm,
    Condition,
    IcpEntry,
    IcpMap,
    Kind,
    NationalCodes,
    PageKind,
    PathLexicon,
    PersonaMatch,
    PersonaPack,
    Tier,
    compile_condition,
    default_lexicon_dir,
    load_condition,
    load_icp_map,
    load_paths,
    load_personas,
)
from .pages import ScoredPage, UrlScore, parse_lastmod, score_url, select_pages
from .quotes import verify_quote, verify_quotes
from .snippets import EvidenceBundle, Snippet, build_evidence_bundle

__all__ = [
    "KINDS",
    "AlignedText",
    "Band",
    "CompiledCondition",
    "CompiledTerm",
    "Condition",
    "ConditionMatcher",
    "EvidenceBundle",
    "Hit",
    "IcpEntry",
    "IcpMap",
    "Kind",
    "MatchResult",
    "NationalCodes",
    "PageKind",
    "PathLexicon",
    "PersonaMatch",
    "PersonaPack",
    "ScoredPage",
    "Snippet",
    "Tier",
    "UrlScore",
    "align_text",
    "build_evidence_bundle",
    "compile_condition",
    "default_lexicon_dir",
    "load_condition",
    "load_icp_map",
    "load_paths",
    "load_personas",
    "match_key",
    "parse_lastmod",
    "score_url",
    "select_pages",
    "verify_quote",
    "verify_quotes",
]
