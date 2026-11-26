-- Country packs for all 11 markets (RS, HR, BA, ME, MK, SI, AL, XK, BG, GR, RO): schema vocabulary.
-- Source: lexicons/countries.yaml (bizhack.countries), docs/research/04-bg-gr-ro-country-packs.md.
-- Additive: earlier migrations are applied as-is; this file only widens or documents their checks.
--
-- * script: normalise.detect_script() returns 'Grek' for Greek text (GR pack), so org.script and
--   page.script must accept it next to Cyrl / Latn / mixed.
-- * person.full_name: the digit-run guard keeps personal IDs out of names. It started at 11 digits
--   (HR OIB 11, JMBG 13, RO CNP 13); the Bulgarian EGN has 10 digits, so it now starts at 10.
-- * Country codes (org, source_record, persona_pack, campaign, provider_route) and org_identifier.scheme
--   stay pattern checks ('^[A-Z]{2}$', '^[A-Z][A-Z0-9_]{1,31}$'); they already accept every pack code
--   and scheme. tests/test_integration_contracts.py and tests/test_db_schema.py keep that true.

alter table org
  drop constraint org_script_check,
  add constraint org_script_check check (script in ('Cyrl', 'Latn', 'Grek', 'mixed'));

alter table page
  drop constraint page_script_check,
  add constraint page_script_check check (script in ('Cyrl', 'Latn', 'Grek', 'mixed'));

alter table person
  drop constraint person_full_name_check,
  add constraint person_full_name_check check (btrim(full_name) <> '' and full_name !~ '[0-9]{10}');

comment on column org.script is
  'normalise.detect_script(name_orig): Cyrl | Latn | Grek | mixed (''none'' is stored as null)';
comment on column page.script is
  'normalise.detect_script(text): Cyrl | Latn | Grek | mixed (''none'' is stored as null)';
comment on column person.full_name is
  'Name as published; never contains a 10+ digit run (OIB, JMBG, EGN, CNP are personal IDs)';
comment on column org_identifier.scheme is
  'Golden merge key scheme. National IDs are <ISO2>_<NAME> from lexicons/countries.yaml id_schemes '
  '(HR_OIB, RS_MB, BG_EIK, BG_NEISPUO, GR_AFM, GR_GEMI, GR_MM_SCH_CODE, GR_DIAVGEIA_UID, RO_CUI, '
  'RO_ONRC_REG, RO_SIIIR, SI_MS, XK_NUI, AL_NIPT, MK_EMBS, BA_JIB, ME_PIB, ...); source keys are '
  'GMAPS_CID, PLACE_ID, DFS_ID, OVERTURE_GERS, OSM, WIKIDATA, FB_PAGE_ID, IG_USER, DOMAIN, ...';
comment on column org.country is 'ISO 3166-1 alpha-2 code of a country pack (bizhack.countries)';
comment on column campaign.country is 'ISO 3166-1 alpha-2 code of a country pack (bizhack.countries)';
