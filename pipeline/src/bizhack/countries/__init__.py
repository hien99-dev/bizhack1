"""Country packs for all 11 Balkan markets (RS, HR, BA, ME, MK, SI, AL, XK, BG, GR, RO).

Data: lexicons/countries.yaml. Usage::

    from bizhack.countries import get_pack
    bg = get_pack("BG")
    bg.lexicon_groups                         # ['bg', 'bg_latn', 'ru', 'intl']
    bg.maps_terms("museum")                   # ['музей', 'художествена галерия', 'museum']
    bg.channel_mode("cultural_centre", "public")   # 'fb_first' (chitalishta have no websites)
    bg.person_sources()                       # Registry Agency deeds, chitalishta map, ...
    get_pack("RS").area("Нови Сад").en       # 'Novi Sad' (discovery areas, largest first)
"""

from __future__ import annotations

from .model import (
    ICP_CLASSES,
    SOURCE_KINDS,
    Area,
    Channel,
    ChannelMode,
    ChannelPriority,
    CountryPack,
    CountryPackFile,
    DomainClass,
    EgressHint,
    EventPortal,
    Exposes,
    IdScheme,
    LinkedInStrength,
    LocalName,
    RegistrySource,
    SourceKind,
    check_country_packs,
    country_codes,
    default_countries_path,
    get_pack,
    load_country_file,
    load_country_packs,
)

__all__ = [
    "ICP_CLASSES",
    "SOURCE_KINDS",
    "Area",
    "Channel",
    "ChannelMode",
    "ChannelPriority",
    "CountryPack",
    "CountryPackFile",
    "DomainClass",
    "EgressHint",
    "EventPortal",
    "Exposes",
    "IdScheme",
    "LinkedInStrength",
    "LocalName",
    "RegistrySource",
    "SourceKind",
    "check_country_packs",
    "country_codes",
    "default_countries_path",
    "get_pack",
    "load_country_file",
    "load_country_packs",
]
