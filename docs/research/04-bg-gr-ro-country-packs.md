====================================================================================================
## BG — Bulgaria (BG) (confidence: HIGH, verified live 2026-11-25:
- Registry Agency JSON, with representatives and roles for companies, NPOs and chitalishta.
- Chitalishta map API and its fill rates (3,597 rows).
- Museum register XLSX (directors, emails, websites).
- Sports-ministry sports-club register (4,503).
- EuroEval Bulgarian ranks (raw asset).
- bilet.bg, programata.bg and grabo.bg structure.
- Free-mail shares (measured).
- DataReportal figures.
- libphonenumber patterns.
- OSM counts.

MEDIUM:
- data.egov.bg bulk Commercial Register XML: it exists, but whether it is current and its licence are unverified; the portal returned 403 to my host.
- Ministry of Education register (ri.mon.bg) fields: behind Cloudflare; whether directors are listed is unverified.
- info-{code}@edu.mon.bg pattern (many examples, but no official statement seen).
- NSI school and kindergarten totals.
- KZP legal-person e-mail register (CMS guide, not the statute text).
- Eventim.bg, Ticketportal.bg and ePayGO structure (unreachable).

LOW:
- Public-library register URL; ЦПЛР count.
- Whether the BULSTAT public lookup shows representatives.
- National Tourist Register owner/manager fields.
- Commercial-vendor pricing (Papagal, CompanyBook).
- SMTP verifiability of abv.bg addresses.)

### registers
REGISTRY AGENCY (Агенция по вписванията): Commercial Register and Register of Non-Profit Legal Entities (ТРРЮЛНЦ). It holds companies, sole traders (ЕТ), cooperatives, associations and foundations (NPOs moved here from the district courts on 1 Jan 2018), and the chitalishta themselves (legal form "Народно читалище", code НЧ, legalForm=27 in the JSON). The key ID is the ЕИК/UIC: 9 digits, or 13 for branches. Bulstat numbers use the same 9-digit format.

(a) FREE PER-ENTITY JSON, no login. Verified live 2026-11-25: GET https://portal.registryagency.bg/CR/api/Deeds/{EIK}. This is the endpoint the OCA Odoo module l10n_bg_company_registry uses. The response is sections → subDeeds → groups → fields, and each field has a nameCode and htmlData. Fields observed:
- CR_F_2_L: name.
- CR_F_3_L: legal form.
- CR_F_4_L: Latin name.
- CR_F_5_L: seat and address, plus optional Телефон and "Адрес на електронна поща" (the registered e-mail). Present for some companies and chitalishta, absent for others.
- CR_F_6_L: business purpose (companies).
- CR_F_6b_L: Цели (NPO goals, free text) and CR_F_6v_L: means. These are a free pre-filter, like the Croatian CILJEVI field.
- CR_F_7_L: Управители (company managers), e.g. "[name redacted]".
- CR_F_10a_L: representatives WITH ROLE. Examples: "[name redacted] … Длъжност: Председател на Настоятелство; [name redacted] … Длъжност: Секретар" (chitalishte), "… Длъжност: Председател на Управителния съвет" (association).
- CR_F_13g_L: chitalishte board (Настоятелство) with "Дата на изтичане на мандата" (mandate expiry).
- CR_F_15b_L: audit committee.
- CR_F_12d_L: NPO management board.
- CR_F_25v_L: funding sources.
- CR_F_550*: ultimate beneficial owners (UBO), which include ID-card data. Do NOT store.

Search: GET /CR/api/Deeds/Summary?name={q}&page=1&pageSize=N. It returns [{ident, name, companyFullName}] and the total in the 'count' response header. Name-contains counts measured 2026-11-25:
- 'читалище' 2,204
- 'спортен клуб' 3,874
- 'футболен клуб' 1,412
- 'хотел' 465
- 'детски' 449 (includes many 'детски болести' clinics)
- 'детска градина' 249
- 'детски център' 80
- 'танцов' 70

Throttling: after about 5 rapid requests, responses came back empty; service resumed after about 20 s (an x-contextlimiter-token header is set). Run at about 1 request per 3–5 s, only for orgs that have already qualified. Join verified: the chitalishta-map 'bulstat' field equals the register EIK (000253021 'Братство 1869' gives the same chairman). Names are stored as 3 parts, often in UPPERCASE.

(b) BULK. data.egov.bg carries 'Търговски регистър' XML snapshots from the Registry Agency, tagged РМС 103/2015. They include history, and ЕГН/ЛНЧ are replaced by a salted hash. Indexed versions date from 2018 to 2022. Topograph says the portal has 'daily XML exports', but I could not confirm that the feed is current: data.egov.bg returned 403 to my host. Historical notes: the 2016 open-data release was reported by Capital.bg; around 2014 a paid bulk XML/SOAP interface cost about EUR 15k/yr (OKF index, dated).

(c) BULSTAT REGISTER (also run by the Registry Agency). It covers entities outside the Commercial Register: budget-funded bodies (municipal and state schools, kindergartens, museums, libraries, municipalities), foreign entities, and ДЗЗД partnerships. There is free per-entity lookup at bulstat.bg ('Справки с публичен достъп') and a paid 'Абонамент за уеб услуги'. I did not verify whether representatives are shown.

(d) COMMERCIAL / OTHER:
- Topograph (BG): legal representatives, other key persons, shareholders and UBO. Sources: the portal, the open-data XML and BULSTAT. KID-2025 activity codes. Pricing not public.
- Papagal.bg: data from the Commercial and NPO registers. PRO plan EUR 149/yr excl. VAT (financials). Bot-blocked for me.
- CompanyBook.bg: API at api.companybook.bg; terms unclear; Cloudflare-blocked.
- APIS Register API: commercial.
- UBO register: access has been restricted to legitimate interest since ZMIP amendment ДВ 49/2025. Do not use.

FREE DIRECTOR NAMES: YES. This is one of the best per-entity sources in the region: every company, NPO and chitalishte has named representatives with roles, free and with no CAPTCHA. Bulk is uncertain (data.egov.bg).

### sector_lists
1) CHITALISHTA (народни читалища), the flagship BG ICP. Source: the Narodni Chitalishta Foundation map at https://karta.narodnichitalishta.bg. Its public Spring API needs no auth:
- /api/chitalishta/count returns 3597.
- /api/chitalishta/search?page={n}&size=500 lists all records.
- /api/chitalishta/{id} returns one record.

Fields: name, status (3,559 'Действащо'), bulstat (= EIK), registrationNumber (Ministry of Culture register number), chairman, secretary, phone, email, region/municipality/town, address, and links to chitalishta.com and bibliobg.com. lastUpdatedAt is 2026-01 for 99% of rows.

MEASURED 2026-11-25 (n=3,597):
- chairman 100%, secretary 98.4%, phone 97.7%, email 96.9% (3,485).
- abv.bg 89.8%, gmail.com 4.4%, mail.bg 4.1%, so 98.9% free-mail.
- No website field.

Information cards: GET /api/chitalishta/information-cards/{cardId}. Sampled years are 2018–2023; none are newer. Fields: totalMembersCount, workshopsClubsArts (count plus free text, e.g. 'Работилница за мартеници; Коледна работилница', 'Лятно училище за деца', 'Детска музикална школа'), languageCourses, folklore/theatre/dancing/vocal groups, participationInEvents, employeesCount (median 1), and webpage (empty in 60/60 sampled). 43% of sampled cards list at least one club or workshop.

Licence/ToS: not stated, so ask the foundation. Built in Jan 2026 with funding from the Lachezar Tsotsorkov Foundation and IME as partner.

The OFFICIAL Ministry of Culture register (chitalishta.com) has been unreachable since 12.11.2026, per a PITAY access request dated 19.11.2026, and reportedly could not take 2024 cards. Its legal basis requires a public, machine-readable register and annual cards due by 31 March.

2) MUSEUMS. Ministry of Culture 'Регистър на музеите 2025' XLSX (mc.government.bg/wp-content/uploads/2026/01/84233_3255_Register20na20muzeite202025.xlsx). About 480 rows (museums plus branches).
- Columns: name, seat, address, phone, e-mail, website, fax, Директор, territorial and thematic scope, ownership (общински/държавен/частен), opening hours per day, ticket prices (adults/children/pupils/students/pensioners), and free-entry days.
- Measured: director 465 (97%, of which 121 'уредник' and some 'и.д.'), e-mail 431 (90%), web 360 (75%), phone 438.
- E-mail: 85.7% free-mail (abv.bg 62%).
- No licence stated.

3) SPORTS CLUBS. Ministry of Youth and Sports register under ЗФВС Art. 9(1)1 (https://registers.mpes.government.bg/registers/r1_clubs). Data: POST https://registers.mpes.government.bg/xhr_clubs (DataTables server-side, draw/start/length, max 25 per page).
- 4,503 registered clubs.
- Fields: reg no, date, name, EIK, federation, seat, municipality, sport, 'representing' (name, 100% in sample), phone (about 44% in sample), certificate.
- Also: united clubs (r2_osk), tourist societies (r3_society), university clubs (r4_*), sports facilities (mysregisters.egov.bg/MMSExt) and the coaches register (staff.mpes.government.bg).

4) SCHOOLS AND KINDERGARTENS. The Ministry of Education and Science (МОН) register of institutions at ri.mon.bg is public by law, but sits behind a Cloudflare challenge (403 from my host), so its columns are UNVERIFIED (director name not confirmed).
- Universe (NSI, 31.12.2025): 1,829 kindergartens (130 private) and 2,319 schools.
- Every institution has a 6–7-digit NEISPUO code and an official mailbox info-{code}@edu.mon.bg (e.g. info-2208075@edu.mon.bg for 75 ОУ Sofia).
- Regional education offices (ruo.mon.bg/{region}/) publish address books with directors (also Cloudflare-protected).
- ЦПЛР / ОДК (municipal centres for personal development, the 'children's complexes' running dozens of kids' школи) are in the same register; count unknown.
- Sofia's kindergarten system kg.sofia.bg requires login.

5) LIBRARIES. Most public libraries sit inside chitalishta (bibliobg.com, unreachable), plus 27 regional libraries. A Ministry of Culture 'Публичен регистър на обществените библиотеки' exists by ordinance; URL not verified.

6) MUNICIPALITIES. There are 265. NAMRB/НСОРБ (namrb.org) also publishes the 'Национален календар на местните празници 2026'. iisda.government.bg holds administration contacts.

7) HOTELS. National Tourist Register (ntr.tourism.government.bg/CategoryzationAll.nsf/mn.xsp), an IBM Domino XPages app with session IDs, so it needs a headless browser. Filters: category 1–5, type (Хотел, Семеен хотел, Къща за гости, …) and municipality. Owner/manager fields not verified.

8) NGOs. Commercial Register only (goals plus board). The NISM youth-organisations list (nism.bg/bg/youth-organizations) is small.

9) PLAY CENTRES. No register. Sources: register name search ('детски център' 80), grabo.bg kids vertical, OLX 'Детегледачки, детски центрове', and Maps.

### maps_open_data_notes
OSM via Overpass, measured 2026-11-25. Counts include website or contact:website tags.

| POI type | Total | With website | Notes |
|---|---|---|---|
| Kindergartens | 1,400 | 199 (14%) | official universe 1,829, so OSM is about 77% complete |
| Schools | 2,272 | 548 (24%) | official 2,319 |
| Museums | 566 | 184 (33%) | |
| Libraries | 175 | 65 (37%) | most libraries sit inside chitalishta and are not tagged |
| amenity=community_centre | 899 | not measured | |
| Name containing 'Читалище' | 554 | 20 (4%) | only about 15% of the 3,597 chitalishta are identifiable by name; tags vary between community_centre, library and arts_centre |
| Malls (shop=mall) | 121 | 28 (23%) | |
| leisure=indoor_play | 17 | not measured | play centres are almost absent |
| amenity=townhall | 1,119 | not measured | includes village кметства |

Conclusions:
- Use OSM only for geometry and deduplication, not as the universe; the registers are better for every public ICP.
- Public Overpass was 'at capacity' for most of the session, so for production use the Geofabrik bulgaria-latest.osm.pbf extract locally.

Not measured here: Overture and Foursquare fill rates for Bulgaria. Run the existing DuckDB query with addresses[1].country='BG' (Meta-derived socials should give Facebook URLs, which matter in a Facebook-first country).

Google Maps:
- Bulgarian names on Google appear in Cyrillic, with occasional Latin duplicates.
- Expect strong coverage for malls, hotels and play centres, which are absent from registers. Use Google or the Apify scraper as a gap filler for those private-venue ICPs only, since the public ICPs come from free registers with names.
- The National Tourist Register's hotel category 'Семеен хотел' is official, so 'family hotel' in Maps or website text is not a kids signal.

### language_script
SCRIPT: Bulgarian Cyrillic has 30 letters: no Ё/Ы/Э; it has Ъ (a vowel) and Щ (sht); Ь appears only before О; Ѝ/ѝ marks the pronoun 'her'. Grammar is analytic: no noun cases, but there are postposed articles (-ът/-а, -ят/-я, -та, -то, -те) plus plural and gender endings. So use stems with free suffixes (дет-/деца-/детск-, семе(ен|йн|йств)-, работилниц-, занимани-), with a word-start boundary.

Bulgarian vs Macedonian vs Serbian:
- BG has Ъ and Щ and lacks Ѓ/Ќ/Ѕ/Џ/Љ/Њ/Ђ/Ћ. Ъ and Щ are a reliable BG marker.
- Lexicon differs: BG събития / MK настани / SR događaji.
- Do not rely on bg/mk/ru language ID. Choose the lexicon by country plus script.

ROMANISATION STANDARD: the Streamlined System of the Закон за транслитерацията (ДВ 19/2009), also adopted by the UN in 2012:
- Mapping: а a, б b, в v, г g, д d, е e, ж zh, з z, и i, й y, к k, л l, м m, н n, о o, п p, р r, с s, т t, у u, ф f, х h, ц ts, ч ch, ш sh, щ sht, ъ a, ь y, ю yu, я ya.
- Special rule: word-final -ия becomes -ia (София→Sofia, България→Bulgaria, Мария→Maria).

PYTHON: no library implements the 2009 law.
- cyrtranslit 1.2.0 'bg' (checked in its source) maps Ъ→Ă and Ь→J and lacks the -ия rule.
- Unidecode is Russian-centric: Щ→Shch, Х→Kh, Ъ dropped or turned into an apostrophe.
- So ship your own 30-row table plus the -ия rule.
- For matching, also generate legacy and informal VARIANTS (common in e-mails, pre-2010 passports and company Latin names): ж zh|j|z; ц ts|c|tz; щ sht|st|sch; ъ a|u|y|''; х h|kh; й y|i|j; ю yu|iu|ju; я ya|ia|ja|q; дж dzh|dj|j; ьо yo|io.
- Also fold 'шльокавица' chat-Latin (4=ч, 6=ш, 6t=щ, q=я, w=в, x=ж/х). It appears in e-mail local parts and posts, e.g. '4italishte' and the chitalishta address 'nadejda_1962.citalicte'.
- bulstem 0.3.3 (PyPI) exists for stemming, but curated stems are safer.

NAME PITFALLS:
- Registers store 3-part names (First + Patronymic + Surname), often in UPPERCASE. Drop the patronymic and title-case.
- Surnames are gendered: -ов/-ова, -ев/-ева, -ски/-ска, -ин/-ина. Build e-mail guesses from the person's own form.
- Hyphenated female surnames are common: 'Татяна Борисова-Динова', 'Елена Димова-Маврева' (museum register).
- Turkish-minority names have no gender suffix, and the middle name is the father's given name: 'Себахтин Али Мехмед', 'Мийрям Али Мустафа' (chitalishta data, Shumen).
- Mixed-script homoglyphs (Latin О/А/Е/К/С/Р/Т/Х inside Cyrillic) occur. Apply NFKC plus a homoglyph fold when a token is mostly Cyrillic.

ORG NORMALISATION:
- Strip „“ "" quotes, legal forms (ЕООД, ООД, АД, ЕАД, ЕТ, КД, СД, Сдружение, Фондация, НЧ) and founding years ('– 1906', '-1930 г.').
- Expand abbreviations: ДГ (old ЦДГ/ОДЗ), ОУ/СУ/НУ/ОбУ/ПГ/ЕГ/ПМГ (often numbered, e.g. '75 ОУ „Тодор Каблешков“'), ЦПЛР/ОДК, РИМ/ИМ/ХГ, РБ, ДКТ/КТ, СК/ФК/ПФК/БК/ВК.
- Eponyms collide heavily ('Христо Ботев', 'Васил Левски', 'Просвета', 'Светлина', 'Напредък'), so key on EIK plus municipality plus settlement.
- Strip settlement prefixes гр./с./к.к./ж.к.
- The .бг IDN (xn--90ae) is rare. Cyrillic WordPress slugs are common: percent-decode them.

DATES:
- Months: януари, февруари, март, април, май, юни, юли, август, септември, октомври, ноември, декември. There are NO genitive or case forms.
- Abbreviations: ян., фев./февр., мар., апр., авг., сеп./септ., окт., ное./ноем., дек.
- Formats: '25.11.2026 г.', '25 ноември 2026 г.', and Roman-numeral months ('25.XI.2026 г.'). Watch for Cyrillic І/Х used as numerals, e.g. '15.ІХ.1903' in a chitalishte name.
- Times: '18:00 ч.' or '18.00 ч.'.
- Days: понеделник–неделя (пн вт ср чт пт сб нд).

MONEY: euro since 1 Jan 2026. Pages show dual € and лв. prices (e.g. '5,11 EUR / 9,99 BGN'), with a decimal comma.

OTHER LANGUAGES: Black Sea and ski resorts publish ru/en/de/ro, and there is some Turkish regionally. Add en/ru kids terms for hotels.

### llm_evidence
EuroEval Bulgarian leaderboard (generative). Six tasks: cinexio (sentiment), bg_ner_bsnlp (NER), scala_bg, multi_wiki_qa_bg, exams_bg (knowledge), winogrande_bg. 315 entries; asset fetched 2026-11-25. Format: rank (score; NER F1).

Primary candidates:
- GLM-5.3-Flash few-shot: rank 1 (1.21; NER 92.56), tied with the gpt-6.x frontier models. Parse failures: 1–9 per task.
- GLM-5.3-Flash zero-shot: rank 3 (1.43; NER 92.72), but with MANY parse failures (NER 20, scala 48, exams 23, winogrande 26).

Other models:
- Gemini 3.7 Flash: rank 2 (1.31; NER 93.59, the best).
- Gemini 3.6 Flash: rank 2 (1.36; 91.64).
- DeepSeek-flash no-thinking: rank 3 (1.44; NER 92.55; 0 failures). Low-thinking: rank 3 (1.45).
- Qwen3.6-27B: rank 3 (1.43).
- GPT-5.4-mini high: rank 4 (1.48).
- Gemini 3.1 Flash-Lite PREVIEW: rank 4 (1.51; NER 87.68). The GA model you would actually call is not benchmarked.
- GPT-5-mini: rank 5 (1.55; NER 82.40).
- Gemma-4-31B-it: rank 5.
- Gemini 2.5 Flash-Lite thinking: rank 6 (NER 85.97). No-thinking: rank 12 (69.85).
- INSAIT BgGPT-Gemma-3-27B-IT: rank 7 (1.74; NER 81.27). The domestic Bulgarian model does NOT beat GLM.
- GPT-5-nano: rank 8 (1.79; NER 90.26).
- Gemini 3.5 Flash-Lite: rank 8 (1.75).
- Mistral-Small-4: rank 9.
- Claude Haiku 4.5: rank 11 (1.97; NER 76.96).
- Mistral-Small-3.2-24B: rank 15 (2.27; sentiment 30.25, knowledge 20.69). Avoid for BG (and MK).

RECOMMENDATION: GLM-5.3-Flash stays the primary for BG.
- Use it few-shot (2–3 examples) with JSON-schema enforcement, retry, and fallback. Zero-shot parse failures on BG are worse than on Serbian.
- Cheap fallback: DeepSeek V4.1 Flash non-thinking (no parse failures; pin non-China providers).
- Escalation and person/role extraction: Gemini 3.6/3.8 Flash (best BG NER).
- No translation step.
- Add about 150 BG items (chitalishte Facebook posts, school/kindergarten pages, museum programmes, register goal texts) to the private eval set.
- Unbenchmarked candidates to A/B test: qwen3.7-flash, claude-haiku-5.5, GA gemini-3.1-flash-lite.

### lexicon_kids_family_events
RULE: same as the BCMS lexicon. A STRONG hit, OR AUD and ACT within about 25 tokens, is a strong signal. Match on Cyrillic plus the ASCII-folded copy. Use prefix stems with free suffixes (articles -ът/-та/-то/-те, plurals) and a word-start boundary. Exclude детайл* explicitly.

[bg-Cyrl] AUD
- дете, детето, деца, децата, дечица, детенце; детск- (детски/детска/детско/детските/детския(т)).
- малчугани(те), хлапета, 'най-малките', 'малките', 'малки и големи'.
- бебе/бебета, 'мама и бебе', прохождащи.
- предучилищн- ('предучилищна възраст'), ученици/учениците, ученическ-, първокласници, 'от 1 до 4 клас'.
- тийнейджър-, юноши, младеж- (weak).
- родител-/родителите; семейств- (семейство/семейства/семейството); семе(ен|йн)- (семеен/семейна/семейно/семейни).
- 'деца и родители', 'родители и деца', 'с родител'.
- Age expressions: 'от 3 до 12 г.', 'за деца от 5 години', 'възраст 4–7', '3+', '6+'.

[bg-Cyrl] ACT
- Workshops and studios: работилниц-, работилничк- (diminutive, seen in chitalishta cards), ателие ('арт ателие'), творческ-.
- Activities and childcare: занимани- (занимание/занимания), занималн- (занималня/занимални), 'занимания по интереси' (schools).
- Recurring groups: школ- ('школа по народни танци', 'детска музикална школа'), кръжок/кръжоци, клуб/клубове ('клуб по интереси'), курс-, състав/състави (chitalishte ensembles).
- Shows: представлени-, спектакъл, постановка, куклен-/кукления ('куклен театър', 'куклено представление').
- Reading: приказк- ('четене на приказки', 'час на приказката'), четен- ('Маратон на четенето', 'лятно четене'), читалня.
- Play: игр-/игротека, 'игрална зала', 'детски кът', 'детска зона', 'детска площадка' (weak).
- Parties: аниматор-, анимаци-, 'рожден ден'/'рождени дни', парти/партита, празник/празници.
- Camps and holidays: лагер/лагери, ваканци-, летн-/лятн- ('лятно училище', 'лятна академия').
- Outings and games: екскурзи-, излет, поход, маскарад, карнавал, бал, конкурс, състезани-, викторин-, турнир, 'търсене на съкровища', куест.
- Events and programmes: събити-, мероприяти-, проява/прояви, инициатив-, програм- ('образователна програма', 'културен календар'), 'музейна педагогика', 'музей в куфар', демонстраци-, концерт, фестивал, 'ден на отворените врати'.
- Sign-up: записване, 'запишете', регистрация, 'такса за участие'.
- BG anchors: 'Ден на детето', '1 юни', 'Баба Марта', мартеници ('Мартенска работилница'), Коледа ('Дядо Коледа', 'Коледна работилница', 'коледен базар'), Великден ('Великденска работилница', 'боядисване на яйца'), Лазаруване, кукери/'кукерски', сурвакари, Бабинден, Тодоровден, 'Ден на будителите', 'Нощ на музеите', Библионощ, 'Седмица на детската книга', Хелоуин.

[bg-Cyrl] STRONG
'за деца', 'за децата', 'за малки и големи', 'за най-малките', 'детска програма', 'програма за деца', 'работилница за деца', 'работилници за деца', 'творческа работилница', 'занимания за деца', 'детски занимания', 'представление за деца', 'детско представление', 'куклено представление', 'куклен театър', 'детски театър', 'детски рожден ден', 'детски рождени дни', 'детско парти', 'детски празник', 'детски аниматори', 'детски кът', 'детска зона', 'детски клуб', 'мини клуб', 'лятна занималня', 'ваканционна занималня', 'ваканционна програма', 'ваканция в музея', 'музей в куфар', 'лятно училище за деца', 'летен лагер', 'детски лагер', 'семеен ден', 'семейна неделя', 'за цялото семейство', 'семейни събития', 'занимания по интереси', 'детска музикална школа', 'детски танцов състав', 'Ден на детето', 'Библионощ', 'Седмица на детската книга'.

[bg-Cyrl] NEG
- False stem: детайл* (matches the дет- stem).
- Medical: 'детски болести' and детска стоматология/хирургия, 'детски лекар', педиатър, неонатология. These are clinics; many appear in register name search.
- Family doctor: 'семеен лекар', 'семейна медицина', общопрактикуващ.
- Social services: 'детски надбавки', 'семейни помощи', 'социално подпомагане', 'закрила на детето', 'приемна грижа', ЦНСТ, 'дом за деца', 'Детска педагогическа стая' (police juvenile unit).
- Retail and furniture: 'детски дрехи', 'детска мода', 'детски обувки', 'детски колички', 'столчета за кола', играчки, кукли on its own, 'детски мебели', 'детска стая'.
- Restaurants: 'детско меню' (weak: not proof of events).
- 'семеен хотел': an OFFICIAL accommodation category in the National Tourist Register, not a family offer.
- Family businesses and law: 'семейна къща', 'къща за гости', 'семеен бизнес', 'семейна фирма', 'семейна винарна', 'семейно положение', 'семейно право'.
- лагери in the machinery sense ('сачмени лагери' = ball bearings).
- Procurement noise on every public site: 'профил на купувача', 'обществени поръчки'.

[ASCII / transliterated]
Always emit both the ts and the c variants. Terms:
- deca/detsa, deteto, detski/detska/detsko, 'za detsa'/'za deca', 'za malki i golemi'.
- rabotilnitsa/rabotilnica/rabotilnitsi/rabotilnici, rabotilnichka, zanimania/zanimaniya, zanimalnya/zanimalnia.
- shkola/shkoli, kruzhok/kruzhotsi/kruzhoci.
- 'kuklen teatar'/'kuklen teatur', predstavlenie, prikazki, 'rozhden den'/'rojden den'/'rozhdeni dni', 'detsko parti', animatori.
- lager, vakantsia/vakanciq/vakantsionna, 'lyatno uchilishte'/'liatno'.
- semeystvo/semeistvo/semejstvo, semeen/semeyni/semeini.
- sabitiya/subitiya/sybitiya/sabitia, meropriyatiya.
- chitalishte/chitalishe/4italishte/nch.

[en/ru for resort hotels and malls]
- English: 'kids club', 'mini club', 'kids zone', 'kids animation', 'family weekend', workshop.
- Russian: 'детский клуб', 'мини-клуб', 'анимация для детей', 'для детей', 'детская программа'.

### path_hints
Slugs come in two forms: Cyrillic (WordPress Cyrillic permalinks, percent-encoded, so decode first) and transliterations that follow mixed schemes. Match both. Museum homepage menus I sampled on 2026-11-25 confirm many of the items below.

EVENTS / PROGRAMME
- /събития | sabitiya | subitiya | sybitiya | events ('календар на събитията').
- /новини | novini | news; /актуално | aktualno; /програма | programa.
- /календар | kalendar | kulturen-kalendar | calendar.
- Theatres: /афиш | afish, /репертоар | repertoar.
- /деца | za-detsa | za-deca | detski | kids.
- Museums: /образователни-програми | obrazovatelni-programi | edu-center | музейна-педагогика. Museum menu labels seen: 'образователни програми', 'образователни дейности', 'занятия в музея', 'музей в куфар', 'ваканция в музея', 'творческа работилница', 'рожден ден', 'детски музей', 'заявка за посещение', 'планирай събитие'.
- /работилници | rabotilnitsi; /занимания | zanimania.
- Chitalishta: /школи | shkoli, /кръжоци | kruzhotsi, /клубове | klubove, /състави | sastavi | hudozhestveni-sastavi, /дейности | deynosti, /проекти | proekti.
- Schools: /занимания-по-интереси | zanimaniya-po-interesi, /извънкласни-дейности, /училищен-живот | uchilishten-zhivot.
- Kindergartens: /групи | grupi, /допълнителни-дейности, /празници | praznitsi, /за-родители | za-roditeli.
- Malls and hotels: /events, /kids-club, /анимация | animatsia, /promotsii.

ABOUT / CONTACT / TEAM
- /за-нас | za-nas | about | кои-сме-ние; /контакти | kontakti | contact; /екип | ekip.
- /ръководство | rakovodstvo ('ръководство и отдели'), /структура | struktura, /управление | upravlenie, /администрация.
- Chitalishta: /настоятелство | nastoyatelstvo, /проверителна-комисия, /отчети | otcheti ('отчет за дейността'), /годишна-програма | plan. Chitalishta must adopt annual activity programmes and reports, which is strong dated evidence.
- Schools: /педагогически-персонал, /учители, /прием.
- NGOs: /управителен-съвет.

NEGATIVE (skip)
/профил-на-купувача | profil-na-kupuvacha (on every public body), /обществени-поръчки, /достъп-до-информация | zdoi, /нормативна-уредба, /декларации, /кариери, /бюджет, /меню (kindergarten food menus), /tag, /author, /wp-content.

NOTE: Most chitalishta have NO website: the webpage field was empty in 60/60 sampled cards, and only about 1% have an own e-mail domain. Treat the Facebook page as their website.

### persona_titles
T1 (head / statutory)
- директор (school, kindergarten 'директор на ДГ', museum, gallery, library, ЦПЛР/ОДК, theatre, municipal cultural institute). Acting heads: 'и.д. директор' / 'временно изпълняващ длъжността директор'.
- главен уредник / уредник: a museum or gallery run by a curator. 121 of 480 museum-register rows show 'уредник'.
- председател на настоятелството: the chitalishte chair. Register string: 'Председател на Настоятелство'.
- секретар на читалището: the salaried operational head who usually runs the programme. Often registered as co-representative ('Длъжност: Секретар'). Treat as T1/T2 and often the best first contact.
- NGOs and companies: председател на управителния съвет / председател на УС, изпълнителен директор, управител (companies, play centres, private kindergartens, malls), собственик.
- Sports clubs: президент на клуба (frequent in sports), председател.
- Municipalities: кмет, заместник-кмет (по култура / по образование / хуманитарни дейности), кмет на кметство, кметски наместник.
- Hotels and malls: генерален мениджър / управител на хотел, управител на търговски център / мол.

T2 (programme / education / marketing / events)
- Schools: заместник-директор (ЗДУД = по учебната дейност; ЗДАСД = административно-стопанска), педагогически съветник, 'ръководител на дейност по интереси' / ръководител на клуб, кръжок, школа или състав, учител / класен ръководител.
- Kindergartens: главен учител, старши учител.
- Chitalishta and arts: художествен ръководител, хореограф, музикален ръководител.
- Libraries: библиотекар, главен библиотекар, 'завеждащ Детски отдел' / 'отдел Детска литература'.
- Museums: музеен педагог, 'уредник образователни програми', 'връзки с обществеността и музейна педагогика'.
- Events and culture: организатор / културен организатор, координатор, 'мениджър проекти' / 'ръководител проекти' (NGOs).
- Marketing: маркетинг мениджър, 'мениджър маркетинг и реклама', 'мениджър събития' / event мениджър, PR / 'връзки с обществеността', 'мениджър комуникации'.
- Hotels: аниматор / 'шеф анимация'.
- Sports: треньор / старши треньор / главен треньор.
- Municipal staff: директор на дирекция 'Култура' / 'Образование', началник отдел 'Култура', главен / старши експерт 'Култура' / 'Младежки дейности'.

GENDERED FORMS
- Pairs: учител/учителка, директор/директорка (formal texts keep 'директор' for women), председател (also used for women; 'председателка' is colloquial), секретар/секретарка, управител/управителка, библиотекар/библиотекарка, треньор/треньорка, координатор/координаторка, организатор/организаторка, аниматор/аниматорка, уредник/уредничка, хореограф/хореографка.
- Honorifics г-жа / г-н. Academic prefixes проф. / доц. / д-р.
- Normalise register roles: 'Председател на Настоятелство', 'Председател на Управителния съвет', 'Секретар', 'Управител', 'Изпълнителен директор'. Skip 'Прокурист' and UBO entries.

### event_portals
1) BILET.BG (verified 2026-11-25; plain HTTP, Next.js). This is the best reverse-discovery source.
- Categories in page JSON: id 10 'Детски' (https://bilet.bg/bg/search/kid-events-10), id 12 'Работилници' (/bg/search/workshop-12), plus 4 concerts, 6 seminars and 7 festivals.
- Event pages /bg/events/{slug}-{id} embed schema.org Event JSON-LD with organizer {name, url /bg/promoters/{slug}-{id}} and location (venue name and street address). The ORGANISER IS EXPOSED.
- Venue pages /bg/venues/{slug}-{id} include chitalishta (e.g. community-center-nadezhda-1869-1501).
- The kids listing showed 12 events and 24 venues (seasonal).

2) PROGRAMATA.BG (verified). A WordPress city culture guide with an open REST API: /wp-json/wp/v2/posts?categories={id}.
- Kids categories: 145 'За деца' (сцена, 309 posts), 116 'За деца' (кино, 280), 101 'За деца' (музика, 16); also the /kids/ section.
- The venue often appears in the title ('Малкото слонче [КТ Благоевград]'). The organiser is not structured, so extract it with the LLM.

3) GRABO.BG (verified navigation). A deals site with a kids vertical: /{city}/za-decata, with /parti-rojden-den, /aktivni-prejiviavania, /art-zanimania-deca, /uroci-i-zanimalni, plus /events/{city}/za-deca. The merchants are play centres, birthday venues and art studios, which makes it a good seed for the play-centre ICP.

4) EVENTIM.BG (the top events-services site, about 773k visits/month per Semrush, May 2026). Timed out from my host; structure UNVERIFIED.

5) TICKETPORTAL.BG (owned by PLG). TLS SNI error from my host; UNVERIFIED.

6) OTHER TICKETING
- ePayGO (epaygo.bg/front) responds; structure unverified.
- ticketstation.bg (sells family festivals such as festteam) was unreachable from my host.
- ENTASE (entase.com/@{theatre}, e.g. @theatrevazrajdane): SaaS ticketing for Bulgarian theatres, where the organiser equals the account handle.
- IQ Magazine 2025 lists the key BG primary ticketers as bilet.bg, ePayGO, Eventim, grabo.bg and ticketportal.bg (PLG).

7) FACEBOOK EVENTS. The real channel for chitalishta, schools, libraries and municipalities. Bulgaria has the EU's lowest share of online event-ticket buyers (Eurostat via BTA, 2025), so ticket portals under-cover free community events. Run the existing Facebook events actor with BG Cyrillic STRONG terms crossed with cities.

8) CALENDARS. The NAMRB 'Национален календар на местните празници 2026', municipal 'културен календар' PDFs, and chitalishta annual programmes list organisers per event.

9) PARENTING AND CLASSIFIEDS
- bg-mamma.com: the largest parenting forum, behind Cloudflare 403. Threads list kids clubs and birthday venues, but they are dated.
- OLX 'Детегледачки, детски центрове' (olx.bg/uslugi/detegledachki-detski-tsentrove/{city}): a mix of businesses and individuals. Use business ads only.
- kids.bg: negligible.

### channels_email
CHANNELS: DataReportal Digital 2026 Bulgaria (late-2025 data; population 6.70M; internet 5.84M, 87.1%; social media identities 4.50M).

| Platform | Ad reach | % of population | % of adults |
|---|---|---|---|
| Facebook | 3.60M | 53.7% | 65.1% |
| Messenger | 2.80M | not stated | not stated |
| TikTok | 2.63M (adults) | not stated | 47.6% |
| Snapchat | 2.35M | not stated | not stated |
| Instagram | 1.95M | 29.1% | 35.3% |
| LinkedIn | 1.60M members | 23.9% | not stated |
| YouTube | 4.50M | not stated | not stated |
| X | 798k | not stated | not stated |

So Bulgaria is FACEBOOK-FIRST: Facebook reach is about 1.85 times Instagram's.
- Instagram matters for malls, play centres, private kindergartens and hotels in Sofia, Plovdiv and Varna.
- LinkedIn is moderate: useful for malls, hotel groups and corporate venues; useless for chitalishta and schools.

EMAIL, measured 2026-11-25:
- Chitalishta (3,485 e-mails): abv.bg 89.8%, gmail.com 4.4%, mail.bg 4.1%, yahoo/dir.bg/gbg.bg the rest. 98.9% free-mail; about 1% own domain (e.g. bratstvokn.org); a few municipal domains (montana.bg, starazagora.bg, pomorie.bg, harmanli.bg, kavarna.bg). Local parts: about 33% chitalishte-style ('chitalishte_razlog'), 35% contain digits, 30% name-like or other. 124 records hold 2 or more addresses.
- Museums (426 e-mails): 85.7% free-mail (abv.bg 62%, gmail 11%, mail.bg 9%).
- Schools and kindergartens: an official MON mailbox info-{NEISPUO}@edu.mon.bg, though many still publish legacy abv.bg addresses. Staff have personal @edu.mon.bg Microsoft 365 accounts whose format is not official, so never guess them.
- Companies (malls, hotels, play centres): more often have own domains.
- The register e-mail (CR_F_5_L) is optional.

IMPLICATION: in Bulgaria the 'org contact, free-mail' tier dominates public and cultural ICPs. A1 (own-domain, verified personal address) is realistic mainly for malls, hotel chains, large museums and private schools. SMTP verification against abv.bg was not tested, so treat abv.bg addresses as 'published by org' rather than 'verified'.

### legal_two_lines
GDPR plus the national data-protection act (ЗЗЛД), supervised by the data-protection commission (КЗЛД). Legitimate interest works for B2B if documented in an LIA, with an Art. 14 notice and absolute objection handling; EU processors need nothing extra.
E-mail marketing: consumers (natural persons) need prior consent (Electronic Commerce / Electronic Communications Acts). Legal persons are opt-out, but the KZP keeps a register of legal-person e-mail addresses that refuse unsolicited commercial mail, so suppress against it and always identify the sender and the commercial nature. (Based on the CMS guide; get counsel to confirm on the statute text.)

### phone_region
BG, country code +359 (libphonenumber region 'BG'); trunk prefix 0.

Numbering:
- Fixed lines: Sofia is 02 plus 7 digits (+359 2 xxx xxxx). Other area codes are 2–3 digits: Plovdiv 032, Varna 052, Burgas 056, Ruse 082, Stara Zagora 042, Pleven 064, Kyustendil 078 and so on. National length for fixed lines is 6–8 digits.
- Mobile: 087/088/089/098 plus 7 digits (+359 88 123 4567), plus the 043x and 099[69] ranges. libphonenumber's mobile pattern is (?:43[07-9]|99[69]\d)\d{5}|(?:8[7-9]|98)\d{7}.
- Toll-free: 0800. Premium: 090.

Register phone fields often pack several numbers into one string with ';' or ',' separators, mixing landline and mobile ('078/ 526395; 0887651034', '053965215;0899391102; 0899374510'). Some numbers are local and lack an area code ('965 96 10').

Handling:
- Split the string, then parse each number with region BG.
- Infer the area code from the settlement when only 5–6 digits are given.
- Mobiles in the chitalishta and sports registers are often the chair's or secretary's personal phone. Store them as org contacts only.

### free_mail_domains
abv.bg, mail.bg, dir.bg, gbg.bg, gmail.com, gmail.bg (typo seen in register), yahoo.com, yahoo.co.uk, hotmail.com, outlook.com, live.com, mail.com, icloud.com, mail.ru, yandex.ru, mail.orbitel.bg (legacy ISP mailbox), mbox.digsys.bg (legacy ISP mailbox), edu.mon.bg (NOT free-mail: shared state domain for about 4k schools and kindergartens; do not learn patterns from it)

### design_implications
- Add a 'bg_cr' source adapter for GET https://portal.registryagency.bg/CR/api/Deeds/{EIK} (free, no login). Parse sections→groups→fields by nameCode: CR_F_7_L managers, CR_F_10a_L representative + Длъжност, CR_F_13g_L/12d_L boards with mandate expiry, CR_F_6b_L goals, CR_F_5_L seat/phone/email. Throttle to about 1 request per 3–5 s (bursts were throttled after about 5 requests) and call it only for qualified orgs. Never persist CR_F_550* UBO or ID-document text.
- Make chitalishta the first Bulgarian ICP. Seed 3,597 orgs from the karta.narodnichitalishta.bg API, which gives chair, secretary, phone and email for 97–100% of them, so T1 and T2 names come free. Join on bulstat = EIK (verified) and refresh from the register, using mandate expiry to detect changes. Mirror monthly with diffs. Request a licence or permission from the foundation. Do not depend on chitalishta.com, the Ministry of Culture register, which has been down since 12.11.2026.
- Use chitalishte information-card fields (workshopsClubsArts text, folklore/dance/theatre group counts, participationInEvents) as a free pre-qualification signal, like HR CILJEVI; about 43% of sampled cards list clubs or workshops. Cards end at 2023, so require a recent dated signal, such as a Facebook post or event in the last 12 months, before setting qualified=yes.
- Persona logic for chitalishta: store the chair as role 'statutory_head' (T1) and the secretary as 'operational_head' (T1/T2). Default first contact is the secretary, who runs the programme. Many register phones and emails are personal (abv.bg), so keep them as org contacts.
- Plan for missing yield. Over 85% of Bulgarian public and cultural ICPs reach only the org free-mail tier (abv.bg alone covers 90% of chitalishta and 62% of museums). The campaign yield preview must use per-ICP free-mail and website rates, for example chitalishta about 99% free-mail and no websites, museums 86% free-mail and 75% with a website. Don't pattern-guess on abv.bg or edu.mon.bg.
- Treat info-{NEISPUO}@edu.mon.bg as the official org mailbox (tier B, 'official org'). edu.mon.bg is shared by about 4k institutions, so exclude it from domain-pattern learning and from the 'own domain' flag. Use a personal @edu.mon.bg address only if the school itself publishes it.
- Crawl order: Facebook page first for chitalishta, village schools, kindergartens and libraries (FB reach 3.6M vs IG 1.95M; chitalishta have no sites). Website first for museums, malls, hotels and private kindergartens. Instagram is secondary, mainly for Sofia, Plovdiv and Varna venues.
- Build a Bulgaria-specific transliteration module: Streamlined 2009 table plus the -ия→-ia rule. Add a variant generator (zh/j, ts/c, sht/st, ъ→a/u/y, yu/iu, ya/ia/q, h/kh, dzh/dj) and a shliokavitsa fold (4→ch, 6→sh). Keys: name_cyr, name_latn, ascii variants, patronymic-stripped person names. Do NOT use the cyrtranslit or Unidecode defaults.
- Choose the lexicon by country plus script, never by bg/mk/ru language ID; Ъ/Щ presence is a reliable BG marker. Keep separate BG and MK lexicons (събития vs настани). Add en/ru kids terms for Black Sea and ski resort hotels.
- Add Bulgaria-specific NEG rules: 'семеен хотел' is an official accommodation category; 'детски болести' and pediatric clinics; лагери meaning bearings; 'профил на купувача' pages on every public site; детайл* as a false match for the дет- stem.
- Network: data.egov.bg (403), ri.mon.bg and ruo.mon.bg (Cloudflare), Papagal and CompanyBook (bot-blocked), chitalishta.com and bibliobg.com (down), Eventim.bg (timeout) and Ticketportal.bg (TLS) all failed from my host. Run Bulgarian fetchers from BG or EU egress and use a headless browser for Cloudflare-protected Ministry of Education sites. Public Overpass was at capacity most of the session, so use a Geofabrik extract.
- Org key (BG, scheme, value). Schemes: EIK/BULSTAT (9 digits; 13 for branches), NEISPUO code (schools and kindergartens), Ministry of Culture chitalishte register number, sports-ministry registration number (e.g. 102-001). Activity codes: KID-2025 (from Jan 2025) replaces KID-2008, so update the ICP→NACE map.
- Universe sizes for the yield preview:
- Chitalishta: 3,597.
- Museums: about 480 register rows (OSM 566).
- Sports clubs: 4,503 in the sports-ministry register.
- Kindergartens: 1,829 (NSI; OSM 1,400).
- Schools: 2,319 (OSM 2,272).
- Municipalities: 265.
- Malls: 121 in OSM (only 28 with a website).
- Register name hits: 'детски център' 80, 'хотел' 465.
- Reverse event discovery: bilet.bg JSON-LD gives the organiser (promoter) and venue directly. Add the programata.bg WP API, the grabo.bg kids vertical and Facebook events. Classify organiser vs venue, because chitalishta often appear as venues for external promoters.
- Parsers: handle Roman-numeral months (including Cyrillic І/Х lookalikes), the 'г.' and 'ч.' suffixes and the decimal comma. Since the euro switch on 2026-01-01, prices appear as €/лв. pairs; normalise to EUR.
- Policy row for Bulgaria: email_mode = opt_out_legal_person, plus a pre-send check against the consumer-protection commission (KZP) register of legal-person addresses that refuse unsolicited commercial e-mail. Treat named staff addresses as natural persons (GDPR LIA plus Art. 14 notice; consent under the e-commerce rules for natural persons).

### VERIFICATION — corrections
- [corrected] CR_F_5_L holds the seat plus an optional phone and email => CR_F_5_L can also contain 'Интернет страница' (the website), e.g. 'chitalishte@bratstvokn.org, Интернет страница: www.bratstvokn.org'. The research JSON missed this, and it is a free source for website discovery. In 10 samples, email appeared in 6 and website in 2. (https://portal.registryagency.bg/CR/api/Deeds/000184123)
- [corrected] Throttling: empty responses after ~5 rapid requests, recovering after ~20 s; run at 1 request per 3–5 s => The rate limit is HTTP 429 (empty body). It appeared after about 5–8 requests even at 4–8 s spacing, and requests at 20–25 s spacing succeeded. A 200 with an empty body is NOT throttling: it means the EIK is not in the register. This was deterministic on retry, and Summary?name={EIK} returned 'count: 0'. 2 of 12 sampled EIKs from the chitalishta map (101116350, 175643404) are absent, so for about 15–20% of chitalishta the map is the only source of names. Budget about 2–3 requests per minute per IP: a full 3,597-row refresh takes about 20 h. Refresh only qualified orgs and those whose mandates have expired. (https://portal.registryagency.bg/CR/api/Deeds/101116350)
- [corrected] CR_F_550* UBO fields include ID-card data; UBO access restricted since ZMIP amendment ДВ 49/2025 => On 2026-11-25 the public deed API still served CR_F_550_L (name, country, nature of control, e.g. 'ПРЕДСЕДАТЕЛ-ПРЕДСТАВЛЯВА И УПРАВЛЯВА') and CR_F_550a_L, which holds the beneficial owner's own street address. I saw no ID-card numbers. Never persist 550*, and skip CR_F_15b_L too: those are audit-committee members, not contacts. Whether ДВ 49/2025 restricted UBO access could not be checked against the statute text; only the amendment's existence was found. (https://crc.bg/files/2025 ПРАВНА/ЗМИП-2025.pdf)
- [corrected] Chitalishta map API: 3,597 rows; chairman 100%, secretary 98.4%, phone 97.7%, email 96.9%; abv.bg 89.8%; lastUpdatedAt 2026-01 for 99% => The counts and fill rates are confirmed exactly (HIGH). However, lastUpdatedAt is a fixed import value, '2026-01-01T00:00:00', in 3,561 of 3,597 rows. It says nothing about freshness; treat the names as a snapshot from roughly 2025 and re-check them against register mandates. Status values are 'Действащо' 3,559, 'ACTIVE' 37 and 'Закрито' 1. Some apparently own-domain emails are actually the officer's employer (tma-bulgaria.com, pro-technica.com, hemuspartners.com, fivestarmedia.eu), so never treat them as the org's domain or learn email patterns from them. There are typo domains (gmail.comm, abv.bgna) that need an MX check. Also present: yahoo.bg and mbox.contakt.bg. (https://karta.narodnichitalishta.bg/api/chitalishta/search?page=0&size=500)
- [corrected] Information cards via /api/chitalishta/information-cards/{cardId}; years 2018–2023 => There is also a per-org list endpoint, GET /api/chitalishta/{id}/information-cards, which returns every card for one chitalishte. Card IDs are separate from chitalishte IDs: card 3287 belongs to chitalishte 677 ('Надежда-1962'), not to map id 3287 ('Братство 1869'). In 30 sampled orgs the years ran 2017–2023, none newer (confirmed). The card texts name club leaders, e.g. '1.Клуб по шах – ръководител – Иван Пенджаков', which gives free T2 names. Text fields often repeat the form label with 'няма' ('Кръжоци, клубове и школи по изкуства - няма'), and that must count as a NEGATIVE, not a hit. (https://karta.narodnichitalishta.bg/api/chitalishta/91/information-cards)
- [corrected] Museum register 2025: about 480 museums plus branches; director 465 (97%), email 431, web 360; 121 'уредник' => The file has 480 rows, but only 176 numbered museum institutions; the rest are branches, expositions and tourist-information sub-rows (numbered 3.1., 3.2. and so on) that repeat the parent's contacts. There are 232 distinct emails, 156 distinct websites and 369 distinct contact names. Use about 176–230 orgs as the yield-preview universe, not 480. 'Директор' is really a contact-person column with role suffixes: 'уредник' 122, 'главен уредник' 42, 'екскурзовод' (tour guide) 40, 'директор' 28, 'завеждащ отдел' 12, 'вр. и.д.' 9, 'ръководител' 5. Parse it as 'Name - role'. Empty cells are marked with Cyrillic 'х' or Latin 'x' (116 website cells), so treat both as null. There is also a 'Цена на беседа' column. (https://mc.government.bg/wp-content/uploads/2026/01/84233_3255_Register20na20muzeite202025.xlsx)
- [corrected] BULSTAT register has a free per-entity public lookup; representatives unverified => 'Справка за субект на БУЛСТАТ' (reports.bulstat.bg/bulstat-ireports/report.jsf?x_rpt=rpt1) is a PrimeFaces/JSF form that loads a captcha component, so it cannot be automated cheaply. Whether it shows representatives is still unverified. Budget-funded schools, kindergartens and museums are in BULSTAT, not the Commercial Register. Of the register's 249 'детска градина' name hits, most are 'Настоятелство към ДГ …' parent-board associations plus private ООД kindergartens, not municipal kindergartens. (https://reports.bulstat.bg/bulstat-ireports/report.jsf?x_rpt=rpt1)
- [corrected] ZEK/KZP: legal persons are opt-out via a KZP register; natural persons need consent => The current text of ЗЕТ чл. 6 has 4 parts: (1) unsolicited commercial e-mail sent without prior consent must be 'clearly and unambiguously recognisable as unsolicited' when it arrives, which is a LABELLING duty (e.g. a subject-line marker) that the research missed; (2) the KZP keeps the register of legal-person addresses; (3) sending to registered addresses is banned; (4) sending to 'потребители' (consumers) without consent is banned. Whether the KZP register is online or bulk-checkable is unverified; reg.kzp.bg did not resolve. (https://kik-info.com/normativna-baza/zakoni/0X2135530547/)
- [corrected] Streamlined romanisation: -ия → -ia (София→Sofia, България→Bulgaria); cyrtranslit maps Ъ→Ă, Ь→J and lacks the -ия rule => 'България→Bulgaria' is a statutory exception (ъ→u in this one word). The rules alone give 'Balgaria', so hard-code it. cyrtranslit is confirmed (Ъ→Ă, Ь→J, ISO-9-based, no -ия rule). It also emits uppercase digraphs 'TS', 'SHT', 'YU', 'YA', so title-cased names come out as 'TSvetan' or 'SHTerev'. Your table needs case-aware digraphs (Ts/Sht/Yu/Ya/Zh/Ch/Sh). A 2010 identity-documents regulation also lets people keep non-standard Latin spellings of their names, so keep the variant generator. (https://raw.githubusercontent.com/opendatakosovo/cyrillic-transliteration/master/cyrtranslit/mapping/bg.py)
- [corrected] Since the euro switch on 2026-01-01, prices appear as €/лв. pairs => Mandatory dual display ENDED on 8 Aug 2026, and prices are now shown in EUR only (лв. is allowed only as a voluntary reference). An лв.-only price means the page dates from before 2026, which is a useful staleness signal. Convert at the fixed rate of 1.95583. (https://bnrnews.bg/en/post/512683/deadline-for-indicating-prices-in-both-euro-and-lev-expires)
- [corrected] chitalishta.com is unreachable since 12.11.2026 per a PITAY request of 19.11.2026, and reportedly could not take 2024 cards => PITAY request 1795086971-19.11.2026 is a CITIZEN's statement that chitalishta.com has been unreachable since 12.11.2026; it is not an official confirmation. It asks for the 2024 and 2025 cards but does NOT say the ministry could not take them. The site was also unreachable from my host (curl exit 7). The response is due 03.12.2026. (https://pitay.government.bg/application/22861/view)
- [unverifiable] Ministry of Education register ri.mon.bg columns (director names) unverified => ri.mon.bg and mon.bg (including the Наредба № 2/2017 PDF) returned 403 to both curl and WebFetch. Keep this LOW/MEDIUM and test from a BG egress with a headless browser. (https://ri.mon.bg/home)
- [unverifiable] data.egov.bg carries current Commercial Register XML bulk snapshots => data.egov.bg returned 403 to both curl and WebFetch. I found no 2024–2026 evidence that the feed is current; the only reporting is Capital.bg from 2016. Do not plan around bulk data. (https://data.egov.bg/organisation/datasets/resourceView/9d668e11-7233-4fac-9973-c0df4632fbd8)
confirmed: 9/22

### VERIFICATION — missed
- CR_F_5_L includes 'Интернет страница' (website), a free source for website discovery.
- A 200 response with an empty body means 'EIK not in the register', while HTTP 429 means throttling. About 15–20% of chitalishta from the map are not in the Commercial Register, so for them the map is the only source of names.
- Per-chitalishte card list endpoint /api/chitalishta/{id}/information-cards. Card texts name club leaders ('Клуб по … – ръководител – Име Фамилия'), which gives free T2 contacts.
- Placeholders that must be treated as null or negative: 'няма' and '<label> - няма' in cards; Cyrillic 'х' and Latin 'x' in the museum register.
- The museum universe is 176 institutions plus branches, not 480. Dedupe on distinct emails (232) or websites (156) for the yield preview.
- The museum 'Директор' column mixes roles (екскурзовод, уредник, завеждащ отдел, вр. и.д.); parse it as 'Name - role'.
- 'Настоятелство към ДГ/училище' entries are parent-board NPOs. Their chair is a parent volunteer, not the head of the institution, but they can be a secondary channel for kindergarten and school events.
- Exclude audit-committee members (CR_F_15b_L, проверителна комисия), ликвидатор and синдик. Skip entities whose name ends 'в ликвидация'.
- Some chitalishta 'own-domain' emails are the officer's employer domain; exclude them from org-domain and pattern learning. Typo domains need an MX check.
- ЗЕТ чл. 6(1): unsolicited commercial e-mail must be identifiable as such when it arrives. This is a labelling requirement for email drafts.
- Mandatory dual €/лв. pricing ended on 8 Aug 2026. An лв.-only price signals a stale (pre-2026) page.
- bilet.bg organisers can be natural persons, which needs GDPR handling.
- BULSTAT public lookup is behind a captcha.
- Bulgarian plurals drop the ъ: театър→театри, спектакъл→спектакли, център→центрове. Stems must cover both forms (e.g. 'детски центрове').
- Email salutations need the vocative: 'Уважаема г-жо …', 'Уважаеми г-н …', 'Уважаема госпожо Директор', 'Уважаеми господин Кмете'.
- Sports clubs' youth academies are called ДЮШ (детско-юношеска школа), and the ДЮШ head is the kids-programme contact.
- WordPress slugs transliterate ц as 'cz' (seen on programata.bg).
- EuroEval scores are validation-split only, and deepseek-flash is weak on reasoning tasks.
- The 'Братство 1869' map secretary ([name redacted]) is not co-registered in the Commercial Register, so map data and register data must be merged rather than one replacing the other.

### VERIFICATION — lexicon/persona fixes (native review)
GENERAL STEM RULES
- Drop the bare 'дет-' stem. It also catches детайл*, детектив*, детектор*, детонатор*, детокс*, детерген* and детерминир*. Use whole words instead: дете, детето, детенце(то), деца(та), дечица(та), детск* (with a word boundary).
- Handle ъ-elision in plurals:
  - театър/театри/театъра → театр*|театър*
  - спектакъл/спектакли → спектакл*|спектакъл*
  - център/центрове/центъра → центр*|център*, so 'детски центрове' still matches
- 'летн-/лятн-' misses the masculine 'летен' ('летен лагер'). Use лет(ен|н)*|лятн*, and never a bare лет- (it hits летище and летопис).
- 'празн-' would also hit празен/празна ('empty'). Use празни(к|ци|ка|ците)|празнич*|празнув*.
- Whole-word only, not stems:
  - 'парти' (as a stem it hits партия, партида, партизан)
  - 'бал' (hits Балкан, балкон, баланс)
  - 'излет' (hits the verb излетя)
  - 'поход' (hits походка)
- Use 'постановк*', not 'постанов-', which hits постановление (a government decree).
- 'състав' on its own is noise: съдебен състав, състав на комисията, ingredients. Count only художествен*/детски/танцов/фолклорен/вокален/певчески/театрален състав(и).
- 'курс' on its own: 'валутен/фиксиран/обменен курс' is everywhere after the euro switch. Count only 'курс по …' and 'курсове за деца'.
- 'регистрация' and 'демонстраци-' are generic (registration; protest). Use them only inside an ACT window ('регистрация за участие').

AUD — ADD
- мъници ('за мъниците'), подрастващ*, кърмачета, бебешк* (weak), ясла/ясли (weak).
- 'мама и аз', 'татко и аз', 'майки с деца', 'с внуците', 'баби и дядовци'.
- детско-юношеск*, ДЮШ.
- 'подготвителна група' / ПГ (kindergarten context only).
- Age phrases: '4–7 годишни', 'за 5-годишни', 'деца на възраст'.

ACT — ADD
- тържеств* (kindergarten and school celebrations: 'коледно тържество', 'тържество по случай').
- 'сръчни ръце' (a common crafts-club name), рисуване, 'актьорско майсторство', 'народно пеене', 'народни танци', седянка.
- игротека, 'детска игрална стая', 'игрална стая'.
- 'детско кътче' (as common as 'детски кът').
- 'детска стая' in restaurant, mall and hotel context means a supervised play room. This is POSITIVE, so remove it from the blanket NEG.
- Play-centre facilities: батут*, 'надуваем* замък', 'басейн с топки', лабиринт.
- 'детски център', 'детски парти център', 'следучилищна занималня', 'целодневна занималня'.
- Birthdays: рожденик/рожденичка/рожденици, plus the common misspelling 'рожденни дни'.
- Holidays and seasonal events:
  - 'Първи юни', '1-ви юни', 'Международен ден на детската книга' (2 April), 'Седмица на детската книга и изкуствата за деца'.
  - 'Ден на народните будители' is the official name of 'Ден на будителите'.
  - Цветница, Лазаровден/лазарки, коледари/коледуване, Еньовден, 'Нощ на литературата', 'лятна читалня'.
  - Spelling variants Хелоуин/Хелуин/Halloween.
  - 'детски конкурс', 'конкурс за детска рисунка'.

STRONG — ADD
'за деца и родители', 'за деца и възрастни', 'детска работилница', 'детски работилници', 'спектакъл за деца', 'детски спектакъл', 'детски концерт', 'детски фестивал', 'детски карнавал', 'детско тържество', 'парти за деца', 'аниматори за деца', 'детска анимация', 'детски парти център', 'детска занималня', 'лагер за деца', 'школа за деца', 'кръжок за деца', 'семейна програма', 'семеен уикенд', 'семейни занимания', 'мама и аз', 'мини-клуб', 'миниклуб'.

'за деца' guard: 'за деца' and 'за децата' need a NEG window, because they occur inside 'помощи за деца', 'закрила на детето', 'ЦНСТ … за деца', 'социални услуги за деца и семейства', 'дрехи/обувки/храна/лекарства за деца'.

NEG — ADD
- Gambling and film (native catch): 'игрална зала' alone means a GAMBLING/slot hall; also игрални автомати, казино, хазарт; 'игрален филм' means a feature film. Allow only 'детска игрална зала/стая'.
- Money: 'валутен курс', 'фиксиран курс', 'курс на еврото', '1,95583'.
- Job notices: 'конкурс за длъжност', 'конкурс за заемане', 'конкурс за директор', 'конкурсна процедура', 'обявява конкурс'.
- School and kindergarten admission: 'записване' is mostly ENROLMENT on school and kindergarten sites, so add 'прием в ДГ/детски градини', класиране, кандидатстване, 'записване в първи клас', 'документи за записване', НВО, ДЗИ.
- Social services:
  - 'семеен тип' / 'от семеен тип' (ЦНСТ, ЦНСТДБУ), КСУДС, ЦОП, 'кризисен център', ДМСГД.
  - 'Звено „Майка и бебе"' is a social-service unit, and it collides with STRONG 'мама и бебе'.
  - 'помощи за деца', 'еднократна помощ', 'месечни помощи', 'Дирекция „Социално подпомагане"', ОЗД, ДАЗД.
- Medical: 'детска болница', 'детско отделение', 'детска поликлиника', педиатр*, 'детски кардиолог/невролог/хирург/зъболекар', имунизаци*, ваксин*, 'детска консултация'.
  - 'детска млечна кухня' (municipal milk kitchen; very frequent on municipal sites).
  - 'семейно планиране', 'семейно-консултативен'.
- Retail: 'детска козметика', 'детско легло', 'детски матрак', 'детски велосипед', 'детска храна', 'бебешки дрехи', 'бебешка храна', пелени, 'детско шампанско'.
  - 'детска стая' only with мебел*/обзавеждане.
- Clubs and schools: 'клуб на пенсионера', 'пенсионерски клуб', 'клуб на инвалида', 'нощен клуб', автошкола, 'школа за шофьори'.
- Camps and festivals: 'бежански лагер', 'военен лагер', 'винен/бирен фестивал', 'Трифон Зарезан' (weak).
- Parents: 'родителски права', 'родителски отпуск', 'родителска среща' (weak).
- Card-template echoes: '- няма' and a whole value of 'няма'.
- Public-site boilerplate: ЗДОИ, ЗПКОНПИ, 'вътрешни правила'.
- Youth policy: 'младежка безработица', 'програма за младежта' (weak).

ASCII / slugs
- ц → ts|c|tz|cz (cz is WP-plugin style, e.g. 'czentar').
- щ → sht|st|sch|shh.
- Add: zadetsa (no hyphen), detski-tsentar/detski-centar/detski-center, teatar/teatur, tarzhestvo/turjestvo, praznitsi/praznici, sabitia (the Streamlined form, since the -ия rule applies), meropriyatia, zanimania, citaliste.

DATES
- 'май' is also colloquial 'apparently/maybe', so require a day number or year next to it.
- Times: '18 ч.', 'от 18 часа', '18,00 ч.', '10.30 ч.'.
- Roman months mix Latin and Cyrillic ('XI', 'ХІ').
- 'г.' marks a year after a number; 'гр.' means town.

PERSONA TITLES
- Acting heads: add 'ВрИД', 'вр. и.д.', 'в.и.д.', '(до провеждане на конкурс)'.
- Register role strings to normalise case-insensitively: ПРЕДСЕДАТЕЛ | Председател на (Н|н)астоятелството? | (Читалищен )?(С|с)екретар | Управител | Изпълнителен директор.
- 'Председател на настоятелството' is T1 ONLY for НЧ. In 'Настоятелство към ДГ/училище' associations it is a parent volunteer (T3).
- Museum-register roles: екскурзовод (a branch guide, T3), 'завеждащ отдел' (T2), 'уредник отдел „Връзки с обществеността"' (T2 PR).
- Sports: 'ръководител/директор/координатор на ДЮШ', 'спортен директор', 'детски треньор'. Small clubs register 'председател на УС', not 'президент'.
- Kindergartens: 'музикален ръководител' organises the тържества (T2), alongside 'главен учител'. Deputy directors are rare in kindergartens.
- Schools: add 'училищен психолог', 'учител ЦОУД', 'ръководител на клуб по интереси', and the old title 'помощник-директор'. Abbreviations ЗДУД, ЗДАСД, 'зам.-директор'.
- Municipalities: 'зам.-кмет', 'гл. експерт', 'ст. експерт', 'мл. експерт', 'н-к отдел', 'директор на дирекция „Хуманитарни дейности"', 'директор на ОКИ', 'директор на Младежки дом', 'директор на ОП'.
- Hotels: 'директор на хотел' (common in resorts), 'ръководител анимационен екип', 'мениджър анимация', 'мениджър продажби'.
- Malls: 'мениджър на търговски център', 'мениджър маркетинг и PR'.
- Academic titles: 'гл. ас.', 'доц. д-р', 'ст.н.с.' (old). 'д-р' can also mean a physician.

GENDERED FORMS
- 'уредничка' is practically unused: the register lists women as 'уредник' (e.g. 'Петя Маноилова - уредник'). Infer gender from the first name and the -ова/-ева/-ска/-ина surname suffix, not from the title.
- 'секретарка' means an office assistant. Never use it for a читалищен секретар.
- 'директорка' and 'председателка' are colloquial; never use them in salutations.

SALUTATIONS (vocative)
- 'Уважаема г-жо Петрова,' / 'Уважаема госпожо Петрова,'. NOT 'г-жа' in direct address.
- 'Уважаеми г-н Петров,' / 'Уважаеми господин Петров,'.
- With a title: 'Уважаема госпожо Директор,' and 'Уважаеми господин Кмете,'.
- Neutral: 'Здравейте,'. Plural: 'Уважаеми колеги,'.
- Never include the patronymic.

### VERIFICATION — revised summary
Bulgaria (BG), fact-check of 2026-11-25. Most of the core claims are confirmed, but several numbers and mechanics need correcting.

(1) The Registry Agency deed JSON (GET /CR/api/Deeds/{EIK}) is free and needs no login. It gives named representatives with roles for chitalishta, NPOs and companies (HIGH).
- In 10 sampled chitalishta found in the register, the chair matched the map 10/10, and the secretary is co-registered as representative 7/10.
- CR_F_5_L also holds the website.
- HTTP 429 means throttling. It appeared after about 5–8 requests at 4–8 s spacing; requests at 20–25 s spacing worked. Budget about 2–3 requests per minute per IP.
- A 200 with an empty body means the EIK is not registered. About 15–20% of map EIKs are absent, so the map is the only source of names for them.
- UBO fields (550/550a, including a home address) are still served publicly. Never store them. Also skip the audit committee (15b).

(2) The karta.narodnichitalishta.bg API is confirmed exactly: 3,597 rows; chair 100%, secretary 98.4%, email 96.9%; abv.bg 90%.
- lastUpdatedAt is a fixed import value (2026-01-01T00:00:00), so the data is a snapshot to re-check against register mandates.
- The per-org endpoint /api/chitalishta/{id}/information-cards returns cards from 2017–2023, which name club leaders (free T2 contacts).
- Card text fields repeat the form label with 'няма' and must count as negative.
- Some apparently own-domain emails belong to the officer's employer.

(3) Museum register: the file has 480 rows, but only 176 numbered institutions (232 distinct emails, 156 websites). The 'Директор' column mixes уредник, екскурзовод and вр. и.д., and 'х'/'x' mark empty cells.

(4) The sports-ministry register is confirmed: 4,503 clubs, 25 rows per page, a 2-part representative name, no email, and messy phones.

(5) The BULSTAT lookup is behind a captcha. Register hits for 'детска градина' are mostly parent-board associations and private ООДs. ri.mon.bg and data.egov.bg remain unverifiable (403).

(6) EuroEval is confirmed exactly: GLM-5.3-Flash few-shot is rank 1 (1.21), and zero-shot has heavy parse failures. All scores are validation-split only. deepseek-flash is weak on reasoning tasks, so use it as an extraction fallback only.

(7) Portals: the bilet.bg JSON-LD organiser is confirmed but can be a natural person. The programata.bg API is confirmed (309 posts), and its slugs use ц→cz.

(8) Legal: ЗЕТ чл. 6 additionally requires unsolicited commercial e-mail to be identifiable as such when it arrives (a labelling duty). The KZP legal-person register exists by statute; whether it can be checked online is unverified.

(9) Mandatory dual €/лв. pricing ended on 8 Aug 2026, so an лв.-only price signals a stale page. 'България→Bulgaria' is a statutory exception, not a product of the -ия rule.

(10) Lexicon: the main problems are over-broad stems (дет-, празн-, парти, бал, състав, курс, постанов-) and ъ-elision in plurals (театри, центрове). Native-only false positives: 'игрална зала' means a gambling hall, 'записване' on school sites means enrolment, plus 'валутен курс', 'конкурс за длъжност', 'детска млечна кухня', 'Звено „Майка и бебе"' and 'семеен тип'. 'детска стая' is a positive play-room signal in venues. Emails need vocative salutations (г-жо / госпожо Директор / господин Кмете). Sports clubs need ДЮШ personas, and 'Председател на настоятелството' is T1 only for chitalishta.
====================================================================================================
## GR — Greece (GR). Note: the VAT/VIES prefix is EL, not GR. (confidence: Overall: MEDIUM-HIGH.
HIGH, measured on 2026-11-25:
- EuroEval Greek ranks, parsed from the site CSV asset.
- The GEMI API schema, including persons, email and url, read from the live Swagger spec.
- mm.sch.gr: the public API, the counts and the email-domain distribution.
- Diavgeia: the organisations list, the named signers and full-text search.
- OSM counts.
- DataReportal figures.
- Tokenizer cost and the transliteration-library tests.
MEDIUM:
- GEMI production fill rates and the key-approval process. Untested, because the public test key is revoked.
- The new association registers being non-public.
- The GGA sports registry fields and the EETAA structure lists (sites unreachable from my host).
- Portal organiser exposure.
- The hotel total (~10k).
- The legal Art. 11 B2B scope.
LOW:
- The legacy ISP free-mail domains beyond those observed (hol.gr, freemail.gr, mail.gr, in.gr, tellas.gr, cyta.gr).
- The school-approval constraint for outside programmes.
- The PyICU 'Greek-Latin/UNGEGN' transform ID, which I did not test locally.)

### registers
GEMI (Γ.Ε.ΜΗ., General Commercial Registry; run by KEEE/Central Union of Chambers) [high for the spec, medium for production contents]
(a) OPEN DATA API. Base: opendata-api.businessportal.gr/api/opendata/v1. I downloaded the Swagger 2.0 spec from /api-docs. Licence ODC-BY-1.0, per opendata.businessportal.gr/license. Access needs a personal api_key sent in the 'api_key' header. You get it through the register page (an embedded Google Form) after KEEE approves the request. The public test key 'api-docs-key' that the docs mention now returns HTTP 401 (tested 2026-11-25), so nothing can be tested until a key is approved. Plan lead time for that approval.
Endpoints:
- GET /companies: search by arGemi, afm (9 digits, keep leading zeros), name, legalTypes[], gemiOffices[], municipalities[], prefectures[], statuses[], isActive, activities[] (ΚΑΔ codes). Pages via resultsOffset/resultsSize, max 200 per page.
- GET /companies/{arGemi}: full public record.
- GET /companies/{arGemi}/documents: decisions, announcements, FEK/gazette postings.
- /metadata/{activities, prefectures, municipalities, companyStatuses, legalTypes, gemiOffices, assemblySubjects}.
The Company schema includes coNameEl, coNamesEn[] (Latin names), coTitlesEl/En (distinctive titles), afm, address fields, url, email ('Email Επιχείρησης'), objective (purpose; useful for LLM pre-screening), activities[] (ΚΑΔ), status, incorporationDate and autoRegistered (false means incomplete data). It also has persons[] (CompanyPerson: personName or businessName, role, dtFrom, dtTo, isRepresentativeAlone, isRepresentativeInCommon, percentage, category). The API therefore exposes STATUTORY REPRESENTATIVES AND ROLES (Διαχειριστής, Πρόεδρος ΔΣ, Διευθύνων Σύμβουλος and so on) with validity dates. Fill rates for persons, email and url are UNMEASURED because I had no key. Topograph reports about 8 requests per minute, which I could not verify. Plan the bulk crawl as KAD × municipality searches followed by per-company detail calls, throttled.
(b) PUBLICITY PORTAL: publicity.businessportal.gr is a Next.js app protected by Google reCAPTCHA v3. It is free and works one entity at a time, so do not build on it.
(c) Coverage: commercial companies (ΑΕ, ΕΠΕ, ΙΚΕ, ΟΕ, ΕΕ), sole traders, and civil companies with legal personality (Art. 784 ΑΚ, including many ΑΜΚΕ non-profits). Σωματεία/σύλλογοι (associations, Civil Code Arts. 78-106) are NOT in GEMI. GEMI numbers are numeric, usually 9-12 digits (e.g. 122143401000).
AFM (ΑΦΜ, tax ID): 9 digits. Checksum: sum of d[i]*2^(8-i) for i=0..7, then mod 11, then mod 10, must equal d[8]. Use this checksum to detect AFM and to stop AFMs being mistaken for phone numbers. AADE 'Αναζήτηση Βασικών Στοιχείων Μητρώου' (RgWsPublic2 SOAP) is free but needs special credentials issued to a Greek TAXISnet user. It returns name, address and ΚΑΔ, with no persons. VIES (prefix EL) returns name and address for VAT-registered entities.
DIAVGEIA (diavgeia.gov.gr/opendata), the transparency portal; free, no key [high, measured]:
- /organizations.json?status=active returned 5,437 public bodies: 2,661 ΝΠΔΔ, 374 ΝΠΙΔ, 336 MUNICIPALITY and others. 3,309 of them have a website. By name: about 337 municipal records, 161 culture bodies, 247 sport bodies, 697 children/pre-school bodies, 66 libraries, 60 museums and 344 municipal 'κοινωφελείς επιχειρήσεις'. Each record has vatNumber (AFM), website, category, supervisor (e.g. ΔΗΜΟΣ X) and odeManagerEmail.
- /organizations/{id}/signers.json returns NAMED SIGNERS with positions (e.g. 'Πρόεδρος Δ.Σ.', 'Αντιπρόεδρος Δ.Σ.', Δήμαρχος, Αντιδήμαρχος, Γενικός Διευθυντής) and activeFrom/activeUntil dates. This is the FREE BULK DECISION-MAKER SOURCE for municipalities and municipal culture, sport, youth and day-care entities. Names come in mixed case or all caps.
- /search.json (subject or full text) also works as qualification evidence: e.g. 132 'παιδότοπου' decisions since 2024 and 3,281 'ΚΔΑΠ' decisions since 2025, covering spending on children's events, Christmas villages and summer camps.
The Diavgeia reuse licence was not verified; public-sector data falls under L.4727/2020.
NGOs/ASSOCIATIONS (weak compared with Croatia) [medium]:
- No open bulk register with representatives exists.
- Interior Ministry 'Ειδικό Ηλεκτρονικό Μητρώο Σωματείων Εποπτείας Περιφέρειας' (Art. 33 L.5027/2023; ΥΑ 16884/27-10-2025, ΦΕΚ Β' 5712; live since 1 Apr 2026). It holds President, General Secretary, Treasurer and legal representative, but access is TAXISnet-authenticated and NOT public.
- Ο.Κοι.Π. special register and 'public database' (L.4873/2021, ΚΥΑ 6216/2023). No public search or download found.
- Ministry of Culture 'Μητρώο Πολιτιστικών Φορέων' (drasis.culture.gr; about 1,200+ bodies in 2019). Public list not found.
- GGA sports-club registry (somateia.minsports.gov.gr, clubs with 'ειδική αθλητική αναγνώριση'). A gov.gr search exists (by GGA code, name, federation, sport, region, municipality), but it was unreachable from my non-GR host. Fields not verified.
- Associations are registered in First-Instance Court books; there is no API.
COMMERCIAL: Topograph covers GR (GEMI profile, legal representatives, key persons, shareholders; register extract, articles and financials; pricing not public). Moody's Orbis, D&B and Creditsafe charge roughly USD 15-80 per profile (secondary source). ICAP/CRIF and the xo.gr and vrisko.gr directories exist; the directories return 403 to non-GR clients.
FREE DIRECTOR NAMES:
- Companies: YES via the GEMI API persons[], once a key is approved.
- Public bodies: YES via Diavgeia signers.
- Public schools: NO, because the principal is not exposed (see sector_lists).
- Associations: NO bulk source.

### sector_lists
SCHOOLS + PUBLIC KINDERGARTENS: Κεντρικό Μητρώο Μονάδων ΠΣΔ (mm.sch.gr, University of West Attica) [high, measured 2026-11-25].
- PUBLIC JSON API with no key: http://mm.sch.gr/api/units?unit_type=<id>&state=1&legal_character=<1 public|2 private>&pagesize<=500&page=N.
- HTTPS fails with an 'unsafe legacy renegotiation' TLS error, so use http or enable OpenSSL legacy renegotiation.
- Fields: mm_id, registry_no, name, street_address, postal_code, phone_number, fax_number, email, tax_number (AFM), municipality, prefecture, edu_admin, unit_type, legal_character, latitude/longitude, studentsSum, last_sync (records synced from MySchool nightly).
- The /api/workers endpoint (staff, including principals) returns 401 to GUEST users, so principal NAMES ARE NOT PUBLIC.
- Counts (active units): 22,199 units of all kinds; 14,121 school units.
  - ΝΗΠΙΑΓΩΓΕΙΟ (kindergarten, ages 4-6): 5,538, of which 838 private. 5,468 (99%) have an email and 4,410 have an AFM.
  - ΔΗΜΟΤΙΚΟ (primary): 4,465, of which 176 private; 99.7% have an email.
  - ΓΥΜΝΑΣΙΟ: 1,900. ΓΕΝΙΚΟ ΛΥΚΕΙΟ: 1,196.
  - ΔΗΜΟΣΙΕΣ ΒΙΒΛΙΟΘΗΚΕΣ (unit_type 31): 47. ΔΗΜΟΤΙΚΕΣ ΒΙΒΛΙΟΘΗΚΕΣ (43): 10, a partial list.
- Email domains: kindergartens 4,831 *.sch.gr, 248 gmail.com, 50 yahoo.gr, 37 hotmail.com, 18 otenet.gr. Primaries 4,325 *.sch.gr.
- Licence: the MM terms of use (v1.0, Dec 2019) say content may not be used without the holder's permission 'unless otherwise permitted by law'. There is NO explicit open licence. Ask mm@sch.gr for permission or get a legal view on PSI reuse under L.4727/2020.
- geodata.gov.gr has an older 'σχολεία' dataset (CC-BY, 2020), now superseded.
DAYCARE (βρεφονηπιακοί/παιδικοί σταθμοί, ages 0-4) and ΚΔΑΠ (creative-activity centres for children, ages 5-12; a key ICP for 'kids activities'):
- Licensed by Regions and municipalities (ΚΥΑ Γ.Π.Δ11 οικ./31252/2021 for ΚΔΑΠ). There is no national public register.
- Best list: the EETAA 'Εναρμόνιση' voucher programme (about €154M in 2025-26; 162k vouchers). EETAA publishes a yearly searchable indicative list of participating structures (eetaa.gr, paidikoi.eetaa.gr), but eetaa.gr returned 403 to my host, so fields are unverified.
- Municipal daycare and ΚΔΑΠ legal entities also appear in Diavgeia, with about 697 children-related bodies by name.
- Παιδότοποι (play centres) are licensed by municipalities; there is no register. Diavgeia decisions and kidsfun.gr's paidotopoi directory help find them.
MUNICIPALITIES: 332 Δήμοι (Kleisthenis). The Diavgeia MUNICIPALITY category lists 336 with website and signers: Δήμαρχος and Αντιδήμαρχοι for the term 1 Jan 2024-31 Dec 2028. Municipal culture, sport and youth ΝΠΔΔ and κοινωφελείς επιχειρήσεις are in Diavgeia too.
MUSEUMS: no open list found. Ministry of Culture sources: Odysseus; the recognised-museums list under L.4858/2021 Art. 45 (the Museum Council publishes additions); about 60 municipal or ΝΠ museums in Diavgeia. culture.gov.gr, odysseus and hhticket.gr returned 403 or timed out from my host. Use OSM, Google Maps and Diavgeia.
LIBRARIES: 47 public libraries plus a partial municipal list in MM; about 66 in Diavgeia. The 'Καλοκαιρινή Εκστρατεία Ανάγνωσης' (summer reading campaign) is a strong kids signal.
HOTELS: Ξενοδοχειακό Επιμελητήριο (grhotels.gr) keeps the hotel register and a 'οδηγός ξενοδοχείων' (members update their entries). I found no public bulk endpoint; services.grhotels.gr is login-only. gtp.gr lists about 20.6k accommodations of all types. OSM has 9,280 tourism=hotel, 30% with a website. Greece has roughly 10k hotels (ITEP/ΞΕΕ; unverified figure).
MALLS: a small universe. OSM shop=mall 110 (only 10 with a website), including small arcades. There are about 20-30 real shopping centres: Lamda Malls (The Mall Athens, Golden Hall, Mediterranean Cosmos), Smart Park, River West, Athens Metro Mall, Avenue, One Salonica and others.
SPORTS CLUBS: GGA registry (see registers). The football and basketball federations' club lists are worth a scrape.
OSM measured 2026-11-25 (Overpass, maps.mail.ru endpoint): kindergarten 1,233 (9% web, against 5,538 official, so do not rely on OSM for schools); museum 1,056 (27% web); library 277 (23%); community_centre 391; arts_centre 141; theatre 781; sports_centre 1,042; indoor_play 30; school 5,655.

### maps_open_data_notes
OSM, Overpass measured 2026-11-25 on the maps.mail.ru endpoint (overpass-api.de and kumi were at capacity); area id 3600192307. Counts:
- kindergarten 1,233 (116 with website, 9%), against 5,538 official public and private νηπιαγωγεία plus daycare. OSM badly under-covers Greek kindergartens.
- museum 1,056 (282 with website, 27%).
- shop=mall 110 (10 with website, 9%).
- library 277 (64, 23%).
- tourism=hotel 9,280 (2,752 with website, 30%).
- community_centre 391; arts_centre 141; theatre 781; sports_centre 1,042; leisure=indoor_play 30 (play centres are mostly untagged); amenity=school 5,655.
Conclusion: use the official registries (MM SCH, Diavgeia, GEMI) for public and registered orgs, and use OSM, Overture or Google only for private ICPs: play centres, party venues, malls, hotels.
Google Maps is strong in Greece. Names appear in Greek, Greeklish or English, so search with both Greek and Greeklish queries (e.g. 'παιδότοπος' and 'paidotopos'). Many listings use a Facebook page as their website.
data.gov.gr was relaunched with more than 22k datasets; licences vary per dataset. I found no national school, kindergarten or museum CSV there beyond geodata.gov.gr 'σχολεία' (CC-BY, 2020, outdated).
The City of Athens open data portal (opendata.cityofathens.gr) has GIS layers.

### language_script
SCRIPT: modern monotonic Greek (since 1982), with accents (tonos ά έ ή ί ό ύ ώ) and diaeresis (ϊ ϋ ΐ ΰ). Polytonic text appears on church and older sites; NFD decomposes the U+1F00 block, so the same stripping works.
FOLDING for matching keys, in order:
- Unicode NFD, drop Mn (combining marks), NFC.
- casefold(). Python casefold maps final ς to σ, while lower() keeps context-correct final sigma ('ΟΔΟΣ'.lower() is 'οδος'; casefold gives 'οδοσ').
- All-caps Greek conventionally drops accents, but Python upper() keeps them ('εκδηλώσεις'.upper() gives 'ΕΚΔΗΛΏΣΕΙΣ'). Always fold before comparing.
- Map U+037E (Greek question mark) to ';' and U+0387 (ano teleia) to '·' (NFC already does this).
- REPAIR LATIN/GREEK HOMOGLYPHS inside Greek-majority tokens (Α Β Ε Ζ Η Ι Κ Μ Ν Ο Ρ Τ Υ Χ ο ν and others). Mixed-script typing such as Latin-K 'KΔΑΠ' is common.
- Pages in legacy encodings still exist: ticketservices.gr declares ISO-8859-7/windows-1253. Always sniff the charset and decode cp1253 when the declared charset is Greek-legacy.
TRANSLITERATION: canonical ELOT 743 Type 2, the same as ISO 843 transcription and the UN/UNGEGN system; Greek passports use it.
- Single letters: β v, γ g, η i, θ th, υ y, φ f, χ ch, ψ ps, ω o, ξ x.
- Digraphs: αι ai, ει ei, οι oi, ου ou. αυ/ευ/ηυ become av/ev/iv before vowels and voiced consonants, af/ef/if before voiceless consonants and at word end.
- γγ ng; γκ gk word-initially, ng medially; γξ nx; γχ nch; μπ b word-initially, mp medially; ντ nt.
- Transliterate BEFORE stripping the diaeresis, because αϊ and αι differ.
LIBRARIES:
- Write a ~60-line hand table, or use PyICU transform 'Greek-Latin/UNGEGN' (needs libicu; no PyPI wheel installed here).
- PyPI 'Romanize' 1.0.2 (ISO 843, last release 2017) and 'greek-to-greeklish' 0.0.8 (2022) are small and stale; test them before use.
- DO NOT use unidecode or anyascii. Tested here: unidecode gives classical forms (Χρήστος to 'Khrestos', Βασιλική to 'Basilike', Ιωάννης to 'Ioannes'). anyascii breaks ου (Παπαδόπουλος to 'Papadopoylos').
- gr-nlp-toolkit 0.3.0 (AUEB, Apr 2026) provides Greeklish-to-Greek conversion, NER and POS, for Facebook/Instagram text.
- Generate several ASCII keys: ELOT; plus a 'Greeklish-phonetic' key (η/ι/υ/ει/οι to i; ω to o; ου to u; αι to e; χ to h|x|ch; θ to th|8; ξ to x|ks; β to v|b; μπ to b|mp; ντ to d|nt; γκ to g|gk) to match informal Latin posts and email local parts.
NAME PITFALLS:
- SURNAMES ARE GENDERED, and the female form is the genitive of the male form: Παπαδόπουλος to Παπαδοπούλου (Papadopoulos/Papadopoulou, with an accent shift); Γεωργιάδης to Γεωργιάδου; Παπαδάκης to Παπαδάκη; Παππάς to Παππά; Καραμανλής to Καραμανλή.
- Genitive-form surnames do not change with gender: Γεωργίου, Οικονόμου, Κωνσταντίνου.
- Double-barrelled married names exist (Παπαδοπούλου-Νικολάου).
- Official lists (GEMI, Diavgeia, school decisions) are often SURNAME FIRSTNAME in caps without accents, sometimes with a patronymic 'του Ιωάννη' or 'του Ιωάννου'; strip it.
- Formal and everyday first names differ, so keep an alias table: Γεώργιος/Γιώργος (Giorgos/Yiorgos/George); Ιωάννης/Γιάννης (Giannis/Yannis); Κωνσταντίνος/Κώστας/Ντίνος; Δημήτριος/Δημήτρης/Τάκης; Νικόλαος/Νίκος; Παναγιώτης/Πάνος/Τάκης; Αθανάσιος/Θανάσης/Σάκης; Ευάγγελος/Βαγγέλης; Χαράλαμπος/Χάρης/Μπάμπης; Εμμανουήλ/Μανώλης; Μιχαήλ/Μιχάλης; Βασίλειος/Βασίλης; Σπυρίδων/Σπύρος; Ελευθέριος/Λευτέρης; Αναστάσιος/Τάσος; Αικατερίνη/Κατερίνα; Ευαγγελία/Λίτσα; Παναγιώτα/Γιώτα; Βασιλική/Βίκυ/Βάσω; Σταυρούλα/Βούλα; Παρασκευή/Βιβή/Εύη; Γεωργία/Γωγώ; Θεοδώρα/Ντόρα.
- Email drafts need the VOCATIVE: Κύριε Παπαδόπουλε (-ος becomes -ε); Κύριε Γεωργιάδη; Κυρία Παπαδοπούλου; first names Γιώργο, Νίκο. Honorifics: κ. (male), κα or κ. (female), Δρ.
- Email local parts are Greeklish of either the formal or the everyday name, e.g. gpapadopoulos@, giorgos.papadopoulos@, g.papadopoulou@. Learn the pattern per domain, as for the other packs.
DATES (DD/MM/YYYY, also DD.MM.YYYY; 'π.μ.'/'μ.μ.' for am/pm):
- Nominative months: Ιανουάριος, Φεβρουάριος, Μάρτιος, Απρίλιος, Μάιος, Ιούνιος, Ιούλιος, Αύγουστος, Σεπτέμβριος, Οκτώβριος, Νοέμβριος, Δεκέμβριος.
- GENITIVE months, the form used in dates ('13 Δεκεμβρίου 2026'): Ιανουαρίου, Φεβρουαρίου, Μαρτίου, Απριλίου, Μαΐου, Ιουνίου, Ιουλίου, Αυγούστου, Σεπτεμβρίου, Οκτωβρίου, Νοεμβρίου, Δεκεμβρίου.
- Colloquial months: Γενάρης/Γενάρη, Φλεβάρης/Φλεβάρη, Μάρτης/Μάρτη, Απρίλης/Απρίλη, Μάης/Μάη, Ιούνης/Ιούνη, Ιούλης/Ιούλη, Σεπτέμβρης/Σεπτέμβρη, Οκτώβρης/Οκτώβρη, Νοέμβρης/Νοέμβρη, Δεκέμβρης/Δεκέμβρη.
- Abbreviations: Ιαν, Φεβ, Μαρ, Απρ, Μαΐ/Μάι, Ιουν, Ιουλ, Αυγ, Σεπ/Σεπτ, Οκτ, Νοε, Δεκ. Caps keep the diaeresis (ΜΑΪΟΥ).
- Greeklish month forms: Dekemvriou, Maiou and so on.
- Weekdays: Δευτέρα, Τρίτη, Τετάρτη, Πέμπτη, Παρασκευή, Σάββατο (genitive Σαββάτου), Κυριακή; 'Σαββατοκύριακο', 'Σ/Κ', 'κάθε Σάββατο'.
- dateparser supports 'el'. Still add the colloquial and genitive table.
- Moveable Orthodox feasts drive kids' events: compute them with dateutil.easter(method=EASTER_ORTHODOX). Easter falls on 2026-04-12, 2027-05-02 and 2028-04-16. Clean Monday falls on 2027-03-15 and 2028-02-28. Απόκριες and Τσικνοπέμπτη (2027-03-04) come before Clean Monday.
LANGUAGE ID: Greek script detection is trivial. Hotel and tourism sites mix in English, German and Italian; some content in Thrace is Turkish.

### llm_evidence
EuroEval GREEK generative leaderboard (last updated 2026-11-22 16:43 CET). I parsed the site's CSV asset greek_generative-YMyfOcMQ.js.
Datasets: greek_sa (sentiment), elner (NER), scala_el (acceptability), multi_wiki_qa_el (reading comprehension), culturaqa (open QA), greek_wikipedia (summarisation), greek_mmlu (knowledge), winogrande_el, plus a hallucination rate. Unlike Serbian, there is no IFEval, tool-calling or translation set.
Mean rank score, lower is better:
- 1: GLM-5.3-Flash few-shot, 1.22. NER 84.5, MMLU 86.8, hallucination 0.53.
- 2: DeepSeek-flash no-thinking, 1.32. NER 84.8.
- 2: Gemini 3.7 Flash, 1.37. NER 87.5, the best in the Flash class.
- 3: Gemini 3 Flash preview thinking, 1.41.
- 3-4: gpt-6-astra / gpt-6.1-sol, 1.40-1.46.
- 4: Gemini 3.6 Flash, 1.45. NER 84.9.
- 5: GLM-5.3-Flash ZERO-SHOT, 1.51. 81 NER parse failures out of 2,560, against 2 with few-shot.
- 5: Qwen3.6-27B-FP8, 1.51.
- 7: GPT-5-mini, 1.63. NER only 56.5, which is poor for extracting people and roles.
- 7: Gemini 3.1 Flash-Lite-preview, 1.66. NER 78.9.
- 8: GPT-5.4-mini high, 1.70. 8: Gemma-4-31B-it, 1.72.
- 9: Gemini 3.5 Flash-Lite, 1.76.
- 11: Gemini 2.5 Flash-Lite thinking, 1.93. 11: GPT-5-nano, 1.90 (NER 80.7).
- 12: Mistral-Small-3.2-24B, 1.98 (NER 72.6). 12: GPT-5.4-nano medium, 1.98.
- 13: Claude Haiku 4.5, 2.04 (NER 67.2).
- 15: Gemini 2.5 Flash-Lite no-thinking, 2.14 (NER 52.7).
- 16: ilsp/Llama-Krikri-8B-Instruct (the Greek national model), 2.17.
Not on the Greek board: DeepSeek V4.1 Flash under that exact name; the 'deepseek-flash' entries above are its proxy. Haiku 5.5 and Qwen3.7-flash are also not benchmarked.
RECOMMENDATION:
- Keep GLM-5.3-Flash as primary, FEW-SHOT ONLY, with JSON schema and retry on parse failure. It ranks #1 on Greek.
- Fallback / co-primary: Gemini 3.1 Flash-Lite (rank 7; adequate for classification, weaker on NER). DeepSeek-flash no-thinking is a strong cheap alternative (rank 2).
- Escalation and decision-maker extraction: Gemini 3.6/3.7/3.8 Flash, which have the best Greek NER.
- Avoid GPT-5-mini and Gemini 2.5 Flash-Lite no-thinking for person/role extraction.
- No local Greek model is needed; Krikri ranks 16.
- TOKEN COST (measured with tiktoken o200k_base): the same 30-word event sentence is 72 tokens in Greek, 69 tokens in ELOT-Latin and 35 tokens in English. Greek costs about 2x English per org. Transliterating does NOT save tokens and hurts named entities, so send the original Greek and rely on ±400-character snippet selection.
- Build a 150-300 item Greek eval set, including Greeklish Facebook posts, before go-live.

### lexicon_kids_family_events
Match on casefolded, accent-stripped Greek (final σ) AND on ELOT/Greeklish ASCII keys. Use start-of-word stems with free suffixes. Greek inflects heavily: παιδί/παιδιά/παιδιών, εκδήλωση/εκδηλώσεις/εκδηλώσεων.
STEM PITFALLS:
- Use stems 'παιδι' and 'παιδικ', NOT 'παιδ'. Otherwise 'παιδεία' (education; 'Υπουργείο Παιδείας' sits on every school site) and 'παιδαγωγ-' (pedagogy) match.
- 'παιδιατρ-' (paediatrics) starts with 'παιδι', so treat it as NEG.
AUD (folded Greek stems): παιδι (παιδί, παιδιά, παιδιών), παιδικ (παιδικό, -ή, -ές, -ά, -ών), 'για παιδιά', 'μικρούς φίλους', 'μικροί μας φίλοι', 'οι μικροί', 'μικρούς και μεγάλους', 'μικροί και μεγάλοι', οικογεν (οικογένεια, οικογένειες, οικογενειακ-), γονε (γονείς, γονέων), 'γονείς και παιδιά', νηπι (νήπια), βρεφ (βρέφη), μωρ (μωρά, 'μαμά και μωρό'), εφηβ (έφηβοι, εφήβων), μαθητ (μαθητές, μαθητών), 'ηλικίας', 'ηλικίες', 'από 4 ετών', 'ετών', 'έως 12 ετών', 'προσχολική ηλικία'. English forms on Greek sites: kids, family, families, children.
ACT: εργαστηρ (εργαστήρι, εργαστήρια, εργαστηρίων), δραστηριοτ (δραστηριότητα/-ες), εκδηλωσ (εκδήλωση/-εις), δρασ (δράση/δράσεις), παρασταση (παράσταση/-εις), 'θεατρική παράσταση', κουκλοθεατρ, 'θέατρο σκιών', καραγκιοζ, αφηγησ, παραμυθ, 'ώρα του παραμυθιού', ξεναγησ, 'εκπαιδευτικό πρόγραμμα', 'εκπαιδευτικά προγράμματα', μουσειοπαιδαγωγ, μουσειοεκπαιδευτ, κατασκηνωσ ('καλοκαιρινή κατασκήνωση'), 'summer camp', 'camp', 'δημιουργική απασχόληση', παιδοτοπ (παιδότοπος), 'πάρτι γενεθλίων', 'πάρτυ', γενεθλι, εμψυχωτ (εμψυχωτές = animators), animation, 'face painting', 'ζωγραφική προσώπου', 'κυνήγι θησαυρού', αποκρι (Απόκριες, αποκριάτικο), καρναβαλ, 'Χριστουγεννιάτικο χωριό', 'Άγιος Βασίλης', χριστουγενν, πασχαλ, Halloween, φεστιβαλ, γιορτ (γιορτή), διαγωνισμ, 'κύκλος μαθημάτων', 'λέσχη ανάγνωσης', 'Καλοκαιρινή Εκστρατεία Ανάγνωσης', ακαδημι (ακαδημίες ποδοσφαίρου/μπάσκετ/κολύμβησης), 'τμήματα υποδομής', 'παιδικά τμήματα', 'χορευτικά τμήματα', εγγραφ (εγγραφές), 'δηλώσεις συμμετοχής', κρατησ, 'είσοδος ελεύθερη', 'δωρεάν συμμετοχή', 'Κυριακή στο μουσείο', 'Διεθνής Ημέρα Μουσείων'. English forms: workshop, storytelling, kids club, mini club.
STRONG (sufficient on their own): 'δραστηριότητες για παιδιά', 'παιδικές δραστηριότητες', 'εργαστήρια για παιδιά', 'παιδικά εργαστήρια', 'εκπαιδευτικά προγράμματα για παιδιά', 'εκπαιδευτικά προγράμματα για οικογένειες', 'παιδική παράσταση', 'παράσταση για παιδιά', 'παιδικό θέατρο', 'παιδικό πρόγραμμα', 'για όλη την οικογένεια', 'οικογενειακή εκδήλωση', 'οικογενειακές δραστηριότητες', 'οικογενειακή Κυριακή', 'πάρτι γενεθλίων', 'παιδικά πάρτι', 'παιδότοπος', 'παιδική γωνιά', 'παιδική βιβλιοθήκη', 'παιδικό τμήμα' (library), 'ώρα του παραμυθιού', 'ΚΔΑΠ', 'Κέντρο Δημιουργικής Απασχόλησης Παιδιών', 'δημιουργική απασχόληση παιδιών', 'παιδικές κατασκηνώσεις', 'καλοκαιρινό camp', 'kids club', 'mini club', 'kids corner', 'family day', 'Χριστουγεννιάτικο χωριό'.
NEG / ambiguity:
- παιδιατρ (paediatrician/paediatric), παιδοδοντ, παιδοψυχιατρ, παιδοχειρουργ, 'παιδικά ρούχα', 'παιδικά παπούτσια', 'παιδικά είδη', 'βρεφικά είδη', 'καρότσι', 'παιδικό κρεβάτι' (retail).
- 'οικογενειακή επιχείρηση', 'οικογενειακή ταβέρνα', 'οικογενειακό ξενοδοχείο' (family-RUN, not a family audience).
- 'οικογενειακό δίκαιο', 'οικογενειακός γιατρός', 'οικογενειακή ιατρική', 'οικογενειακός προγραμματισμός', 'επίδομα παιδιού', 'οικογενειακό επίδομα'.
- 'Υπουργείο Παιδείας', παιδεια, παιδαγωγ (weak).
- 'κάμπινγκ', 'οργανωμένη τουριστική κατασκήνωση' (campsite, not camp).
- ΚΑΠΗ (elderly centres).
- 'family rooms', 'οικογενειακά δωμάτια', 'παιδική πισίνα' (hotel facilities: a weak signal, not events).
- 'πάρτι' without an AUD term (nightlife).
GREEKLISH/ASCII forms (always add): paidi, paidia, paidiko, paidiki, paidikes, paidika, paidikon/paidikwn, 'gia paidia', pedia, pedika, 'mikrous filous', oikogeneia/oikogeneies/oikogeneiako/oikogeneiaki, ikogenia, goneis, nipia, ergastiri/ergastiria/ergastirio, drastiriotites, ekdilosi/ekdiloseis/ekdhlwseis/ekdilwseis, draseis, parastasi/parastaseis, kouklotheatro, 'theatro skion', karagkiozis/karagiozis, afigisi, paramythi/paramithi, 'ora tou paramythiou', xenagisi/xenagiseis, 'ekpaideftika programmata'/'ekpaideutika programmata', mouseiopaidagogika, kataskinosi/kataskinoseis, 'dimiourgiki apasxolisi'/'apascholisi', kdap, paidotopos/paidotopoi/pedotopos, 'party genethlion', genethlia/gene8lia, 'kynigi thisavrou', apokries, christougenna/xristougenna, 'xristougenniatiko xorio', pasxa/pascha, akadimia/akadimies.
RULE (as for other packs): a STRONG hit, or AUD and ACT within about 25 tokens, is a strong signal; AUD only or ACT only is weak. Diavgeia spending decisions for municipalities, such as 'Δαπάνες διοργάνωσης παιδικών εκδηλώσεων' or 'ανάθεση παιδικής παράστασης', count as STRONG evidence for public bodies.

### path_hints
Greek sites mostly use GREEKLISH slugs. WordPress sites often have percent-encoded Greek slugs (e.g. /%ce%b5%ce%ba%ce%b4...); decode them before matching, and match both the Greek and the Greeklish forms.
EVENTS: /ekdiloseis, /ekdilwseis, /ekdhlwseis, /εκδηλώσεις, /draseis, /δράσεις, /drastiriotites, /programma, /programmata, /ekpaideftika-programmata, /ekpaideutika-programmata, /ekpaideusi, /atzenta, /agenda, /imerologio, /calendar, /whats-on, /events, /happenings, /nea-ekdiloseis, /nea, /anakoinoseis, /enimerosi, /category/ekdiloseis.
KIDS / FAMILY: /paidia, /gia-paidia, /paidiko, /paidika, /paidiki-vivliothiki, /paidiko-tmima, /oikogeneies, /families, /kids, /kids-club, /mini-club, /kdap, /kataskinosi, /camp, /summer-camp, /party, /parti, /genethlia, /paidotopos, /akadimies, /tmimata-ypodomis, /scholeia (school programmes).
ABOUT: /i-etaireia, /etaireia, /poioi-eimaste, /sxetika, /sxetika-me-emas, /taftotita, /about, /about-us, /istoria, /to-mouseio, /o-syllogos, /o-dimos.
TEAM / MANAGEMENT: /dioikisi, /dioikitiko-symvoulio, /ds, /d-s, /organogramma, /omada, /i-omada-mas, /prosopiko, /synergates, /diefthynsi, /o-dimarxos, /dimarxos, /antidimarxoi, /dimotiko-symvoulio, /nomika-prosopa, /team.
CONTACT: /epikoinonia, /epikoinwnia, /επικοινωνία, /contact, /contact-us, /tilefona.
Greek MENU LABELS to match in nav text: 'Εκδηλώσεις', 'Δράσεις', 'Δραστηριότητες', 'Εκπαιδευτικά Προγράμματα', 'Για παιδιά', 'Οικογένειες', 'Σχολεία', 'Νέα & Εκδηλώσεις', 'Ανακοινώσεις', 'Ταυτότητα', 'Ποιοι είμαστε', 'Διοίκηση', 'Διοικητικό Συμβούλιο', 'Οργανόγραμμα', 'Η ομάδα μας', 'Προσωπικό', 'Επικοινωνία'.
Municipal sites (dimos-X.gov.gr): 'Ο Δήμος', 'Δήμαρχος', 'Αντιδήμαρχοι', 'Νομικά Πρόσωπα', 'Πολιτισμός', 'Παιδεία', 'Αθλητισμός', 'Κοινωνική Πολιτική', 'Δομές'.
Malls: 'Kids', 'Υπηρεσίες' (παιδότοπος, kids corner), 'Leasing', 'Marketing'.
Hotels: 'Kids Club', 'Mini Club', 'Family', 'Activities', 'Animation', 'Entertainment'.
Sports clubs: 'Ακαδημίες', 'Τμήματα', 'Τμήματα Υποδομής', 'Προπονητές', 'Δ.Σ.'.
Public schools have sch.gr subdomain sites (e.g. dim-X.att.sch.gr, blogs.sch.gr/...).

### persona_titles
Gendered pairs are shown masculine/feminine; 'common' means the same form for both genders, with only the article changing (ο/η). Text often uses the genitive ('του Διευθυντή', 'της Διευθύντριας') and honorifics (κ., κα).
T1 (head / decision-maker):
- Διευθυντής/Διευθύντρια: director; school principal; museum, library or hotel director.
- Προϊστάμενος/Προϊσταμένη: head of a public kindergarten (Προϊσταμένη νηπιαγωγείου) or of a department or Ephorate ('Προϊστάμενος Εφορείας Αρχαιοτήτων').
- Πρόεδρος (common): president or chair of an association, sports club or cultural club, and 'Πρόεδρος Δ.Σ.' (board chair) of a municipal ΝΠΔΔ or κοινωφελής επιχείρηση. Usually a councillor or deputy mayor.
- Αντιπρόεδρος (common): vice-president.
- Δήμαρχος (common): mayor.
- Αντιδήμαρχος (common), deputy mayor, especially 'Αντιδήμαρχος Πολιτισμού', 'Παιδείας', 'Κοινωνικής Πολιτικής', 'Αθλητισμού' or 'Τουρισμού'.
- Εντεταλμένος/Εντεταλμένη Σύμβουλος: delegated councillor.
- Γενικός/Γενική Διευθυντής/Διευθύντρια: general manager.
- Διευθύνων/Διευθύνουσα Σύμβουλος: CEO of an ΑΕ.
- Διαχειριστής/Διαχειρίστρια: statutory manager of an ΙΚΕ or ΕΠΕ; the GEMI role.
- Νόμιμος/Νόμιμη Εκπρόσωπος: legal representative.
- Ιδιοκτήτης/Ιδιοκτήτρια: owner. Ιδρυτής/Ιδρύτρια: founder.
- Επιστημονικά Υπεύθυνος/Υπεύθυνη: scientific director of a ΚΔΑΠ or daycare.
- Υπεύθυνος/Υπεύθυνη ΚΔΑΠ or Παιδότοπου: person in charge.
- Καλλιτεχνικός/Καλλιτεχνική Διευθυντής/Διευθύντρια: artistic director of a theatre or festival.
- Hotels: General Manager, Hotel/Resort Manager, Διευθυντής Ξενοδοχείου.
- Malls: Center/Mall Manager, Διευθυντής Εμπορικού Κέντρου.
- Associations (association board): Γενικός Γραμματέας (common) and Ταμίας (common).
T2 (marketing / PR / events / programme / education):
- Υπεύθυνος/Υπεύθυνη Marketing; Υπεύθυνος/η Επικοινωνίας; Υπεύθυνος/η Δημοσίων Σχέσεων; Υπεύθυνος/η Εκδηλώσεων; Υπεύθυνος/η Προγραμματισμού.
- Υπεύθυνος/η Εκπαιδευτικών Προγραμμάτων; Υπεύθυνος/η Τμήματος Εκπαίδευσης.
- Μουσειοπαιδαγωγός (common): museum educator.
- Βιβλιοθηκονόμος (common): librarian. Υπεύθυνη Παιδικού Τμήματος: library children's section.
- Συντονιστής/Συντονίστρια: coordinator.
- Υπεύθυνος/η Social Media; Γραφείο Τύπου / Υπεύθυνος/η Τύπου (press office / press officer).
- Προϊστάμενος/η Τμήματος Πολιτισμού: municipal culture department.
- Hotels: Animation/Entertainment Manager, Guest Relations Manager, Kids Club Manager.
- Marketing & Communications Manager, Brand Manager. English titles are common in malls and hotels.
- Sports clubs: Τεχνικός/Τεχνική Διευθυντής/Διευθύντρια (technical director), Υπεύθυνος/η Ακαδημιών (head of academies), Προπονητής/Προπονήτρια (coach), Γενικός Αρχηγός.
GEMI persons[].role values to expect: Διαχειριστής, Πρόεδρος Δ.Σ., Διευθύνων Σύμβουλος, Μέλος Δ.Σ., Αντιπρόεδρος, Εταίρος, Ομόρρυθμος/Ετερόρρυθμος Εταίρος, Νόμιμος Εκπρόσωπος. Filter on dtTo being null or in the future.
Diavgeia positionLabel examples: 'Πρόεδρος Δ.Σ.', 'Αντιπρόεδρος Δ.Σ.', 'Δήμαρχος', 'Αντιδήμαρχος', 'Γενικός Διευθυντής', 'Με εξουσιοδότηση' (an authorised signer: deprioritise).

### event_portals
Several Greek sites block or time out for non-GR clients (allevents 403, ticketmaster.gr 403, kidsweekend.gr no response).
- more.com (viva.gr redirects to more.com) is the main ticketing platform.
  - Kids category: https://www.more.com/gr-el/tickets/theater/children/ (143 links on the theatre hub), with sub-sections such as /theater/children/christmas/.
  - Listing cards carry schema.org Event microdata: data-date-time, venue (Place/PostalAddress) and category classes ('children', 'theaterforkids'). The VENUE is exposed; the organiser/production company usually is not.
  - EVENT DETAIL PAGES redirect to a Queue-it waiting room (more.queue-it.net 'Safenet'). Scrape category/listing pages only, and back off.
- tickets.in.gr uses the same platform (identical /gr-el/tickets/404 routing), e.g. /us-en/tickets/happenings/children/festival/<slug>.
- ticketservices.gr: event URLs are /event/<slug>/. The page is served in windows-1253/ISO-8859-7. Event text names the venue and producer (e.g. 'Εθνικό Θέατρο ... τους μικρούς του φίλους'). Moderately scrapeable, with jQuery-era HTML.
- athinorama.gr, the leading listings guide: /child (kids hub), /child/theatre/performance/<slug>, /child/theatre/halls/ (a directory of children's-theatre venues, good for reverse discovery), /child/cinema/guide/, and articles at /child/<id>/<slug>. Static HTML (225 KB); venue and production are in the text.
- culturenow.gr: /category/paidi and /agenda (WordPress).
- kidsfun.gr: /theatro-cinema-ekdiloseis-gia-paidia, /goneis-gia-to-paidi-mou/nea-ekdhlwseis-gia-paidia, and directories at /party/paidotopoi-gia-paidika-party (play centres), /party/xoroi-gia-paidika-party-diakosmisi-kloun and /ipiresies-organosi-gia-paidika-party-xoroi-klooun. Useful for reverse-discovering play centres and party venues; WordPress, with /wp-json likely open.
- mama365.gr: /list/42-drastiriotites.html.
- infokids.gr: /category/psychagogia, mostly editorial.
- Fever (feverup.com, Athens) and eventora.com: secondary.
- Facebook Events (via Apify) for municipalities, associations and play centres.
- DIAVGEIA full-text search works as an 'event portal' for public bodies: municipal spending on kids' shows, Christmas villages and camps, giving the organiser (the public body) plus the supplier.
- iefimerida, athensvoice, lifo and skai 'Family weekend' round-up articles: low precision, but they name organisers.

### channels_email
SOCIAL (DataReportal Digital 2026 Greece, published Nov 2025, data Oct 2025; ad-reach estimates). Population 9.93M; internet users 8.64M (87.0%); social media identities 7.40M (74.5%; 79.9% of adults).
- YouTube: 7.40M (74.5%).
- FACEBOOK: 5.10M (51.4% of population, 61.2% of adults). It remains the main channel for municipalities, associations, schools, ΚΔΑΠ and play centres.
- INSTAGRAM: 4.60M (46.3%, 54.6% of adults). Strong for private ICPs: play centres, malls, hotels, theatres.
- TikTok: 4.60M aged 18+ (55.3% of adults).
- Messenger: 4.10M (41.3%).
- LINKEDIN: 3.10M members (31.2%, 37.2% of adults). Useful for T2 roles at hotels, malls and corporates; weak for associations and public bodies.
- Pinterest 2.51M; Snapchat 2.13M; X 1.32M.
EMAIL REALITY (measured in the mm.sch.gr registry, 2026-11-25):
- Public kindergartens and primaries almost all use a ministry mailbox: 4,831 of 5,468 kindergarten emails and 4,325 of 4,453 primary emails are *.sch.gr (e.g. mail@nip-mantoul.thess.sch.gr, mail@2gym-perist.att.sch.gr).
- Treat each sch.gr SUBDOMAIN as that school's OWN org domain (tier C, org-generic). A bare @sch.gr address (no subdomain) is a PERSONAL teacher account and therefore person-level.
- Private units with email (1,177): own domain 41% (480); free-mail 36% (gmail.com 270, yahoo.gr 52, hotmail.com 38, otenet.gr 32, yahoo.com 14, hotmail.gr 8, outlook.com 5, windowslive.com 5, outlook.com.gr 4); *.sch.gr 22.5%.
- Private kindergartens alone: gmail.com 240 of 769 (31%).
- Expect Gmail-heavy contacts for small private ICPs (play centres, ΚΔΑΠ, associations, small hotels). Diavgeia public bodies expose website (3,309 of 5,437) and odeManagerEmail, which is often an ISP free-mail address (e.g. dkranid@otenet.gr).
- Free-mail and ISP domains to flag: the observed set above, plus legacy ISP mail (hol.gr, forthnet.gr and city subdomains ath./the./her.forthnet.gr, freemail.gr, mail.gr, in.gr, tellas.gr, cyta.gr). Those legacy domains come from domain knowledge, are only partly observed, and should be verified on your own data.

### legal_two_lines
GDPR applies with Law 4624/2019, supervised by the HDPA (dpa.gr); B2B prospecting rests on legitimate interest with a documented LIA and an Art. 14 notice at first contact. Art. 11 of Law 3471/2006 requires prior consent for e-mail direct marketing to 'subscribers' (soft opt-in only for existing customers); whether it covers corporate/legal-person addresses is unclear in secondary sources (medium confidence), so treat Greek cold email as consent-sensitive and get local counsel.

### phone_region
GR, +30. National numbers are 10 digits with no trunk prefix (the leading 0 was dropped in 2002).
- Landlines start with 2: 21x Athens/Piraeus, 231 Thessaloniki, 261 Patras, 281 Heraklion and so on.
- Mobiles start with 69x.
- 800 is toll-free, 801 shared-cost, 90x premium.
- Written forms: '210 1234567', '210-123 4567', '+30 210 ...', '0030 ...', '(+30) 69x...'.
- Labels: Τηλ./Τηλέφωνο, Κιν./Κινητό (mobile), Φαξ/Fax, plus Viber/WhatsApp notes.
- Use phonenumbers with region 'GR'. Run the AFM checksum detector so 9-digit AFMs and 12-digit GEMI numbers are not taken for phone numbers.
- Postal codes are 5 digits, often written 'Τ.Κ. 106 82'.

### free_mail_domains
gmail.com, googlemail.com, yahoo.gr, yahoo.com, yahoo.co.uk, ymail.com, hotmail.com, hotmail.gr, outlook.com, outlook.com.gr, live.com, windowslive.com, msn.com, icloud.com, otenet.gr, hol.gr, forthnet.gr, ath.forthnet.gr, the.forthnet.gr, her.forthnet.gr, freemail.gr, mail.gr, in.gr, tellas.gr, cyta.gr, protonmail.com, gmx.com, gmx.de

### design_implications
- PUBLIC-SECTOR ICPs ARE CHEAP IN GREECE. Load mm.sch.gr /api/units into the org universe: 5,538 kindergartens, 4,465 primaries, 47+ public libraries, with email, phone, AFM and lat/lon, about 30 paged GETs. Load Diavgeia /organizations into the universe: 5,437 public bodies, including 332 municipalities and their culture, sport and children's legal entities. Do this before any Google Maps spend. Licence caveat: the MM terms have no open licence, so ask mm@sch.gr for permission and log it.
- DIAVGEIA IS THE GREEK DECISION-MAKER AND QUALIFICATION SOURCE for public bodies. /organizations/{id}/signers gives named Δήμαρχος, Αντιδήμαρχος and Πρόεδρος Δ.Σ. with activeFrom/activeUntil dates. /search full text over decisions such as 'παιδικές εκδηλώσεις', 'παιδική παράσταση', 'Χριστουγεννιάτικο χωριό', 'κατασκήνωση' and 'ΚΔΑΠ' gives dated, citable evidence for the condition. Store ADA (decision IDs) as evidence_source_url.
- GEMI OPEN DATA API (ODC-BY) FOR PRIVATE ICPs: malls, hotels, play centres, private schools, ΚΔΑΠ operators, ΑΜΚΕ. Its persons[] field (role and dates) gives statutory representatives, alongside email, url, ΚΑΔ and objective. Apply for the api_key at once, since approval is manual and the test key is dead. Resolve the ΚΑΔ codes for the ICP categories via /metadata/activities (child day-care 88.91.x, pre-primary 85.10, sports and cultural education 85.51/85.52, sports 93.1x, amusement and play centres 93.2x, libraries and museums 91.0x, performing arts 90.0x, hotels 55.10, mall operators 68.20), then crawl KAD × municipality, 200 per page, throttled. Fill rates for persons, email and url are unknown until then.
- ASSOCIATIONS AND NGOs HAVE NO FREE BULK REPRESENTATIVE SOURCE, unlike Croatia. The new Interior Ministry and Ο.Κοι.Π. registers are not public. Expect a lower named-DM yield for σύλλογοι, cultural associations and sports clubs. Rely on websites and Facebook 'Δ.Σ.' posts (boards are elected and announced on Facebook), federation club lists, and Diavgeia grant decisions. Show the realistic tier mix (more C/D) in the campaign forecast.
- GREEK NORMALISATION MODULE, shared across the pack: NFD and strip marks, casefold (final ς), homoglyph repair (Latin/Greek capitals), and a cp1253/ISO-8859-7 charset fallback. Use a hand-written ELOT 743 transliterator, not unidecode or anyascii, both tested as wrong. Build multiple ASCII keys (ELOT plus Greeklish-phonetic) in pg_trgm columns. Decode percent-encoded Greek URL slugs before path-hint matching.
- NAME MODEL: store surname_nom_male, surname_female (genitive), given_formal and given_hypocoristic aliases, and strip the patronymic ('του Χ'). Handle SURNAME FIRSTNAME all-caps order from registers. Generate email guesses from both the formal and the everyday Greeklish forms, but learn each domain's pattern before guessing. Drafts must use the vocative case (Κύριε Παπαδόπουλε / Κυρία Παπαδοπούλου); have a native speaker review templates.
- PREFILTER STEMS must be Greek-specific: 'παιδι' and 'παιδικ' but never bare 'παιδ' (it collides with παιδεία and the Ministry of Education boilerplate on every school site). 'παιδιατρ' goes in NEG, and family-RUN business phrases are NEG. Add a Greeklish ASCII term set for Facebook and Instagram captions. Keep the definition versioned per campaign, as for the other packs.
- DATE ENGINE: support genitive, colloquial (Γενάρη, Μάη…) and abbreviated month names, DD/MM and DD.MM formats, and π.μ./μ.μ. Compute the Orthodox moveable feasts with dateutil EASTER_ORTHODOX (Easter 2027-05-02; Clean Monday 2027-03-15; Απόκριες), because many kids' events anchor on them.
- LLM ROUTING FOR el: keep GLM-5.3-Flash as primary, but FEW-SHOT only: EuroEval Greek rank 1, while zero-shot drops to rank 5 with 81 NER parse failures out of 2,560. Escalate to Gemini 3.6/3.7/3.8 Flash for decision-maker extraction, since they have the best Greek NER (87.5). Do not route Greek person/role extraction to GPT-5-mini (NER 56.5). Budget about 2x tokens per org compared with Latin-script countries (72 vs 35 tokens measured). Do not transliterate to save tokens; it saves almost nothing (69).
- NETWORK: many .gr hosts returned 403 or timed out from a non-GR IP: culture.gov.gr, hhticket.gr, vrisko.gr, xo.gr, eetaa.gr, gov.gr service pages, somateia.minsports.gov.gr. mm.sch.gr fails modern TLS (legacy renegotiation). Use a GR/EU egress (Apify proxy countryCode=GR) for Greek crawls, and allow per-host TLS options.
- EVENT PORTAL SCRAPING: use more.com category pages (schema.org Event microdata: venue and datetime). Event detail pages sit behind a Queue-it waiting room, so do not hammer them. athinorama /child/theatre/halls is a venue directory for reverse discovery. kidsfun.gr's paidotopoi directory seeds the play-centre ICP. Portals expose venues more often than organisers, so resolve venue to org via website or GEMI.
- EMAIL TIERING: a *.sch.gr subdomain counts as the school's own org domain (tier C org-generic). A personal @sch.gr address of a named principal can be tier A or B. A Gmail/yahoo.gr/otenet.gr address on the org's own website is 'org contact on free-mail', which you chose to keep and flag. Private ICPs: about 41% own domain, about 36% free-mail.
- SCHOOLS AS TARGETS: public schools receive outside programmes mostly via Ministry/IEP approval procedures. Flag public schools and kindergartens as 'institutional approval likely needed' in the campaign UI. This comes from domain knowledge and was not verified in this research, so check it with the user before relying on it.
- UNIVERSE FORECAST (show before spend): kindergartens 5,538 (838 private); primaries 4,465; municipalities 332; Diavgeia children/pre-school bodies about 697, culture about 161, sport about 247; hotels about 9.3k in OSM (30% have a website), roughly 10k officially; real malls only about 20-30 (OSM 110 including small arcades); museums about 1,056 in OSM; libraries 277 in OSM.

### VERIFICATION — corrections
- [corrected] Resolve ICP ΚΑΔ codes as 88.91.x, 85.10, 85.51/85.52, 93.1x, 93.2x, 91.0x, 90.0x, 55.10, 68.20 and crawl KAD × municipality. => Greece moved to ΚΑΔ 2025 (NACE Rev. 2.1) under ΑΑΔΕ Α.1003/2026 and Α.1004/2026. ΑΑΔΕ auto-mapped about 1.9M businesses in March 2026, and every new or changed ΚΑΔ now uses the 2025 codes. Codes 88.91, 85.10, 85.5x, 93.2x and 55.10 are essentially unchanged. The 90.0x and 91.0x families were restructured under NACE 2.1 (for example 90.20 performing arts, 90.31 arts facilities, 91.11 libraries, 91.21 museums); exact codes are medium confidence. Take the codes from /metadata/activities and accept BOTH the 2008 and 2025 code sets, because GEMI records may be mixed. (https://www.aade.gr/egkyklioi-kai-apofaseis/1004-12-01-2026)
- [corrected] Diavgeia /organizations.json?status=active: 5,437 bodies (2,661 ΝΠΔΔ, 374 ΝΠΙΔ, 336 MUNICIPALITY), 3,309 with website; 344 κοινωφελείς, 66 libraries, 60 museums, 247 sport, 161 culture, about 697 children/pre-school bodies. => Re-measured: 5,437 bodies, NPDD 2,661, NPID 374, MUNICIPALITY 336, 3,309 with website; κοινωφελ 344, βιβλιοθ 66, μουσει 60, αθλητ 247; 'πολιτισ' gives 256. The '~697 children bodies' figure is WRONG and repeats the stem error the pack itself warns about. Substring 'παιδ' hits 298 labels with 'ΕΚΠΑΙΔΕΥΣΗΣ' and 76 with 'ΠΑΙΔΕΙΑΣ'. Word-anchored (παιδι|παιδικ|βρεφ|νηπι) gives about 305 bodies, and that still includes children's hospitals. Exclude the COURT (525) and OTHERTYPE (525) categories from the universe. (https://diavgeia.gov.gr/opendata/organizations.json?status=active)
- [corrected] Diavgeia /organizations/{id}/signers.json gives NAMED signers with positions and activeFrom/activeUntil: the free bulk decision-maker source; names in mixed case or all caps. => Named signers are confirmed, but the active and activeUntil fields cannot be trusted. activeUntil is a year-3000 sentinel (32503672800xxx). All 91 Athens (6013) signers have active=true, including a council 'Πρόεδρος' dated 2010 and deputy mayors appointed in 2019 under the previous administration. positionLabel is generic ('Αντιδήμαρχος', 'Πρόεδρος'). The portfolio is in the unit label from /organizations/{id}/units.json, e.g. 'ΑΝΤΙΔΗΜΑΡΧΟΣ ΠΑΙΔΕΙΑΣ…' or 'Δ/ΝΣΗ ΠΑΙΔΙΚΗΣ ΗΛΙΚΙΑΣ'. Fields are separate firstName and lastName, with nicknames in parentheses ('ΣΠΥΡΟΣ (ΣΑΚΗΣ)', 'ΜΑΡΙΑ (ΜΑΡΩ)'). Duplicate signers appear with spelling variants ('ΑΝΤΩΝΙΑΔΟΥ'/'Αντωνίδου', 'ΑΝΤΩΝΗΣ'/'ΑΝΤΩΝΙΟΣ'). Observed labels also include 'Αναπληρωτής Δήμαρχος', 'Εντεταλμένος Δημοτικός Σύμβουλος', 'Προεδρεύουσα', 'Α/Α (Αντί Αυτού)…', 'Με εξουσιοδότηση' and 'Εκκαθαριστής'. The research's own example, 50510, is a ΔΕΥΑ water utility in liquidation. Design fix: keep elected roles only if activeFrom ≥ 2024-01-01 (the current municipal term) AND the signer uid appears in decisions' signerIds within about the last 12 months. (https://diavgeia.gov.gr/opendata/organizations/6013/signers.json)
- [corrected] Diavgeia records carry odeManagerEmail, which is an org contact, often an ISP free-mail address. => It is the mailbox of the body's Diavgeia administrator (the ΟΔΕ manager), usually a clerk. It is a person-level internal contact, not a marketing or org address. 4,982 of 5,437 bodies have one. Top domains: otenet.gr 877, gmail.com 752, yahoo.gr 350, hotmail.com 76. 424 sit on shared public-sector *.syzefxis.gov.gr domains, which are neither own-domain nor free-mail. Use it only as a last-resort tier D fallback. The field's meaning is inferred from its name and the Diavgeia role (medium confidence). (https://diavgeia.gov.gr/opendata/organizations.json?status=active)
- [corrected] Diavgeia /search.json (subject or full text): 132 'παιδότοπου' decisions since 2024 and 3,281 'ΚΔΑΠ' since 2025 serve as qualification evidence. => The subject counts are confirmed exactly (132 and 3,281). On search.json the 'q' parameter is silently ignored and returns all 2,856,025 decisions. Full text needs /opendata/search/advanced.json with q=content:"…" or subject:"…" plus an issueDate:[DT(..) TO DT(..)] range (tested, works). Subject search tolerates inflection: 'παιδικές εκδηλώσεις' matched 'παιδικής εκδήλωσης'. Many hits are administrative, not events: the top ΚΔΑΠ hit is a legal-services contract and the top παιδότοπου hit is a building permit. 'παιδικών χαρών' (playground maintenance) gives 1,875 decisions since 2025, so it must be NEG. Decisions also carry signerIds, which serves the recency check above. (https://diavgeia.gov.gr/opendata/search/advanced.json)
- [corrected] mm.sch.gr: public JSON API with no key; counts: 22,199 active units of all kinds, 14,121 school units, 5,538 kindergartens (838 private, 5,468 with email, 4,410 with AFM), 4,465 primaries, 1,900 gymnasia, 47 public plus 10 municipal libraries; /api/workers returns 401. => Re-measured and all confirmed except one figure. 22,199 is ALL units including inactive ones; with state=1 (active) the total is 14,878. The 14,121 active school units are correct. /api/workers returns status 401, user_role GUEST, so principals are not public (confirmed). The plain-http workaround works. (http://mm.sch.gr/api/units?unit_type=1&state=1&pagesize=500&page=1)
- [corrected] Kindergarten emails: 4,831 *.sch.gr. A bare @sch.gr address (no subdomain) is a PERSONAL teacher account and therefore person-level. => 4,831 = 4,785 subdomain addresses + 46 bare @sch.gr. The 46 bare addresses in the registry are SCHOOL mailboxes, e.g. 1nipkarditsomkar@sch.gr, nipkerasia@sch.gr, nippala@sch.gr (nip = νηπιαγωγείο). So 'bare sch.gr = personal' is wrong. Rule: any address listed in MM is an org mailbox. Treat a sch.gr address as personal only if it is absent from MM and its local part does not look like a unit code (nip/dim/gym/lyk/epal + place). The local part on subdomains is 'mail@' in 4,784 of 4,785 cases, so no per-domain pattern learning is needed for schools. (http://mm.sch.gr/api/units?unit_type=1&state=1&pagesize=500&page=1)
- [corrected] EuroEval Greek: GLM-5.3-Flash few-shot is #1 (1.22), so keep it as primary; Gemini 3.6/3.7/3.8 Flash for NER escalation; GLM zero-shot is rank 5 with 81/2,560 NER parse failures. => All the listed numbers are confirmed from greek_generative-YMyfOcMQ.js, but the comparison is apples to oranges. Every row is '(val)' (validation split). GLM's #1 is FEW-SHOT, while Gemini, GPT and Claude were run ZERO-SHOT. Zero-shot against zero-shot, Gemini 3.7 Flash (1.37, NER 87.51) beats GLM (1.51). DeepSeek-flash no-thinking (rank 2, 1.32, NER 84.75, hallucination 0.41 vs GLM's 0.53) has 0 parse failures on all 8 datasets. GLM few-shot still fails on 2 NER, 15 scala, 16 MMLU and 29 winogrande items, so DeepSeek-flash is at least as good a primary candidate and more robust. 'Gemini 3.8 Flash' is NOT on the board. The best NER overall is gpt-6.2-astra at 87.95. The newer Gemini 3.5 Flash-Lite (NER 70.7) is worse on NER than 3.1 Flash-Lite-preview (78.9), so do not auto-upgrade the lite tier. (https://euroeval.com/assets/greek_generative-YMyfOcMQ.js)
- [unverifiable] Token cost: a 30-word Greek sentence is 72 tokens vs 35 in English (tiktoken o200k_base), so Greek costs about 2x. => tiktoken is not installed here, so I could not re-measure. o200k_base is OpenAI's tokenizer; GLM, DeepSeek and Gemini use different vocabularies. Budget from each provider's usage.prompt_tokens on a Greek pilot batch, not from o200k. ()
- [corrected] ELOT 743 Type 2 (= ISO 843 transcription = UN): γκ → gk word-initially, ng medially; μπ → b initially, mp medially. => γκ → 'gk' in ALL positions in ELOT 743 (e.g. Ζαγκόρι → Zagkori); 'g-/ng' is BGN/PCGN. μπ → b initially and mp medially is confirmed. γγ ng, γξ nx and γχ nch are confirmed. The ISO 843 transliteration (Type 1) differs (γγ gg, γξ gx, αυ au); only the Type 2 transcription equals ELOT 743. The UN 1987 system is the 1982 first edition of ELOT 743, which uses diacritics. Passports: ELOT 743 Type 2 is confirmed. (https://en.wikipedia.org/wiki/Romanization_of_Greek)
- [corrected] more.com kids category is /gr-el/tickets/theater/children/; listing cards carry schema.org Event microdata; detail pages redirect to Queue-it. => /gr-el/tickets/theater/children/ now redirects to /gr-el/tickets/404/. It exists only as a prefix of event detail URLs. The kids hub is https://www.more.com/gr-el/tickets/child/, with 321 schema.org Event items carrying data-date-time, Place and PostalAddress. There is no organizer or performer microdata (confirmed). The detail-page 302 to more.queue-it.net (Safenet) is confirmed. (https://www.more.com/gr-el/tickets/child/)
- [corrected] athinorama.gr /child/theatre/halls/ is a directory of children's-theatre venues; kidsfun.gr /wp-json likely open. => The /child/theatre/halls/ index returns 404. Individual hall pages exist at /child/theatre/halls/<slug>-<id>/ (e.g. /child/theatre/halls/abaton-10001498/), and /child links to 71 of them, so harvest the hall links from /child and the performance pages. kidsfun.gr/wp-json/wp/v2/posts returns 200, so the WordPress REST API is open (confirmed). (https://www.athinorama.gr/child)
- [corrected] Legacy ISP free-mail domains (hol.gr, forthnet.gr city subdomains, freemail.gr, mail.gr, in.gr, tellas.gr, cyta.gr) are LOW confidence, domain knowledge only. => Mostly observed in Diavgeia odeManagerEmail: hol.gr 30, freemail.gr 6, in.gr 6, mail.gr 1, tellas.gr 1, msn.com 1, icloud.com 2, ymail.com 1; cyta.gr 0. Forthnet appears under 11 city subdomains (ath, her, cha, mir, dra, tha, hal, aig, kal, pel, lar; 15 addresses), so use the suffix rule '*.forthnet.gr' instead of listing hosts. Raise confidence to medium-high. Add a separate class for 'gov-shared' domains (*.syzefxis.gov.gr, kep.gov.gr) that is NOT free-mail and NOT the org's own domain. (https://diavgeia.gov.gr/opendata/organizations.json?status=active)
- [corrected] T1 for schools: Διευθυντής/Διευθύντρια = school principal; Προϊσταμένη νηπιαγωγείου for kindergartens. => Primary schools have a Διευθυντής only if they employ at least 4 teachers. Μονοθέσια, διθέσια and τριθέσια primaries are run by a Προϊστάμενος/Προϊσταμένη. For kindergartens the head is 'διευθυντής ή προϊστάμενος'. Add Υποδιευθυντής/Υποδιευθύντρια as T2. (https://eurydice.eacea.ec.europa.eu/el/eurypedia/greece/dioikitiko-prosopiko-tis-prosholikis-kai-tis-sholikis-ekpaideysis)
confirmed: 6/20

### VERIFICATION — missed
- KΑΔ 2025 / NACE Rev. 2.1 transition (ΑΑΔΕ Α.1003/2026, Α.1004/2026; auto-mapping in March 2026): GEMI activity filters must handle both code sets.
- Diavgeia /organizations/{id}/units.json carries the deputy-mayor PORTFOLIO and the municipal directorates (e.g. 'ΑΝΤΙΔΗΜΑΡΧΟΣ ΠΑΙΔΕΙΑΣ & ΔΙΑΓΕΝΕΑΚΗΣ ΑΛΛΗΛΕΓΓΥΗΣ', 'Δ/ΝΣΗ ΠΑΙΔΙΚΗΣ ΗΛΙΚΙΑΣ, ΠΑΙΔΕΙΑΣ ΚΑΙ ΔΙΑ ΒΙΟΥ ΜΑΘΗΣΗΣ'). Join units to signers to choose the right Αντιδήμαρχος instead of all of them.
- Signer recency: Diavgeia decisions expose signerIds. Use 'signed a decision in the last N months' as the liveness test, because active=true and the activeUntil sentinel keep previous-term officials alive.
- Diavgeia decision subjects name the private SUPPLIER of kids' shows (e.g. '[name redacted] Υπηρεσίες θεατρικών θεαμάτων … παιδικής παράστασης', Ορεστιάδα 2025). This lets you reverse-discover kids-event producers and animators (GEMI-resolvable via AFM) and gives a municipality ↔ supplier graph.
- Σύλλογοι Γονέων και Κηδεμόνων (parents' associations at almost every school) organise kids' events and have elected boards. They are not in any register and are reachable only via school or Facebook pages. Worth a separate ICP flag.
- Public-sector shared mail domains (*.syzefxis.gov.gr: 424 Diavgeia addresses; kep.gov.gr, moj.gov.gr) need their own email tier class, separate from own-domain and free-mail.
- Exclude Diavgeia categories COURT (525) and most OTHERTYPE (525), and orgs with an 'Εκκαθαριστής' signer (in liquidation even when status=active), from the org universe.
- Gender must be inferred from given name and surname morphology, not the title. Diavgeia labels are generic masculine (e.g. 'Γενικός Διευθυντής' for ΔΑΝΙΗΛ ΜΑΡΙΑ), and official texts use 'η Αντιδήμαρχος', 'η Γενικός Διευθυντής'.
- School curriculum noise: 'Εργαστήρια Δεξιοτήτων' (a compulsory subject in kindergartens and primaries since 2021) and 'Προγράμματα Σχολικών Δραστηριοτήτων' appear on almost every school site and will trigger AUD+ACT. They need NEG terms or ICP-specific handling.
- Mall and retail festive noise: 'ωράριο εορτών', 'εορταστικό ωράριο', 'Χριστουγεννιάτικες προσφορές/εκπτώσεις' will fire χριστουγενν/εορτ ACT terms on every mall site in Nov–Dec.
- Diavgeia advanced search syntax (/opendata/search/advanced.json, q=content:"…" AND issueDate:[DT(...) TO DT(...)]) is the only working full-text route; plain search.json ignores q.
- GEMI CompanyPerson.personName is a single string, so the SURNAME FIRSTNAME / patronymic parser applies to GEMI as well as to Diavgeia free text.
- Diavgeia reuse licence and personal-data reuse of signer names remain unverified (the site is a SPA; its terms page has no server-rendered text). Keep this in the parked legal note.

### VERIFICATION — lexicon/persona fixes (native review)
A. STEM BUGS (folded, accent-stripped, final σ)
1. 'παρασταση' misses the plurals παραστάσεις/παραστάσεων. Use 'παραστασ'.
2. 'εγγραφ' matches έγγραφο/έγγραφα/εγγράφων (documents), which appear on every public site. Use only 'εγγραφες|εγγραφη', and only inside an AUD window. Drop 'εγγραφων': after accent folding it collides with εγγράφων.
3. 'αποκρι' matches απόκριση (response, as in 'χρόνος απόκρισης'). Use 'αποκριε|αποκρια|αποκριατ' (Απόκριες, Αποκριά, αποκριάτικος).
4. 'δρασ' over-matches: σχέδιο/πεδίο/ομάδα δράσης, ESPA 'Δράση 2.1', δραστικός. It also overlaps 'δραστηριοτ'. Use 'δραση|δρασεις|δρασεων' as weak ACT. NEG: 'σχεδιο δρασης', 'πεδιο δρασης', 'εσπα'.
5. 'διαγωνισμ' on public bodies almost always means a procurement tender ('ανοικτός/ηλεκτρονικός διαγωνισμός', 'διακήρυξη'). Remove it from ACT. Allow it only with AUD within 5 tokens ('διαγωνισμός ζωγραφικής για παιδιά').
6. Drop 'κρατησ'. It matches 'κρατήσεις υπέρ τρίτων' (withholdings in payment decisions) and hotel booking widgets.
7. 'μωρ' matches Μωριάς/Μοριάς (Peloponnese; hotel and place names) and μωρία. Use 'μωρο|μωρα|μωρου|μωρων|μωρακ'.
8. 'πασχαλ' matches the names Πασχάλης, Πασχαλίδης, Πασχαλίδου on team pages, and πασχαλιά (lilac). Use 'πασχαλιν' plus the whole word 'πασχα'.
9. 'ακαδημι' matches 'Ακαδημίας 50, Αθήνα' (a central street in thousands of addresses), Ακαδημία Πλάτωνος (a district), Ακαδημία Αθηνών, and Στρατιωτική/Ναυτική Ακαδημία. Require a sport or kids term: 'ακαδημι\w* (ποδοσφαιρ|μπασκετ|κολυμβ|βολει|τενις|χορου)' or AUD.
10. 'ετών' alone matches 'εμπειρία 30 ετών', '50 ετών ιστορία' and 'άνω των 18 ετών' (adults only, an anti-signal). Use an age-range regex: '(απο )?\d{1,2}\s*(-|–|εως|ως|μεχρι)\s*\d{1,2}\s*(ετων|χρονων)' with upper bound ≤16, or 'απο \d{1,2} (ετων|χρονων)'. Add the colloquial 'χρονών/χρόνων'.
11. 'ηλικίας/ηλικίες': NEG 'τρίτη ηλικία' and 'τρίτης ηλικίας' (elderly). Keep 'προσχολικής/σχολικής ηλικίας'.
12. 'εργαστηρ' also means a laboratory. NEG: 'εργαστήριο πληροφορικής', 'εργαστήριο φυσικών επιστημών', 'ΕΚΦΕ', 'μικροβιολογικό/διαγνωστικό/οδοντοτεχνικό εργαστήριο', university 'Εργαστήριο …', and the curriculum subject 'Εργαστήρια Δεξιοτήτων'.
13. 'γιορτ': add the formal 'εορτ', since 'εορταστικές εκδηλώσεις' is the standard municipal phrase. NEG: 'ωράριο (λειτουργίας) εορτών', 'εορταστικό ωράριο', 'αργία', 'καλές γιορτές', 'Χριστουγεννιάτικες προσφορές/εκπτώσεις' (mall and retail).
14. 'παιδικ' NEG: 'παιδική χαρά/παιδικές χαρές/παιδικών χαρών' (playgrounds; 1,875 Diavgeia subjects since 2025), 'παιδική προστασία', 'παιδική κακοποίηση', 'παιδική παχυσαρκία', 'παιδικό μενού', 'παιδικό κάθισμα', 'παιδική/βρεφική κούνια', 'βρεφικό κρεβάτι' (hotel cots). 'Παιδικός σταθμός' is an org type (AUD-org), not ACT.
15. 'παιδι' AUD additions: colloquial 'παιδακ' (παιδάκια), 'πιτσιρικ', 'μπομπιρ', 'λιλιπουτ'; also 'παιδοπολ' (Παιδόπολη camps). NEG: 'Νοσοκομείο Παίδων', 'παιδοψυχ', 'παιδοχειρ', 'παιδοδοντ'.
16. 'οικογεν' NEG additions: 'οικογενειακή κατάσταση' and 'πιστοποιητικό οικογενειακής κατάστασης' (on every municipal and ΚΕΠ site), 'οικογενειακή μερίδα', 'οικογενειακό ιατρείο', 'οικογενειακή διαμεσολάβηση', 'οικογενειακό οινοποιείο/κτήμα'. 'Οικογενειακό ξενοδοχείο' means EITHER family-run OR family-friendly, so make it weak, not NEG.
17. 'μαθητ': NEG 'μαθητεία' (ΔΥΠΑ apprenticeships).
18. Adult and elderly centre NEG: ΚΑΠΗ, ΚΗΦΗ, ΚΔΗΦ, 'Βοήθεια στο Σπίτι'.
19. 'camp' needs word boundaries. NEG: camping, campus, 'κάμπινγκ'.
20. Santa: add 'Αϊ-Βασίλης', 'Αη Βασίλης', 'σπίτι του Αϊ-Βασίλη', 'γράμμα στον Άγιο Βασίλη'. NEG 'Άγιος Βασίλειος' and 'Αγίου Βασιλείου' (churches, villages).
21. Keep both spellings 'πάρτι' and 'πάρτυ'. Both are NEG without AUD.

B. STRUCTURAL
The STRONG list is in the nominative only, but Diavgeia subjects and Greek prose are mostly genitive ('διοργάνωσης παιδικής παράστασης', 'των παιδικών εργαστηρίων'). Compile every STRONG phrase as a stem-phrase with free inflection on each word, e.g.:
- 'παιδικ\w*\s+παραστασ\w*'
- 'εργαστηρ\w*\s+για\s+παιδια'
- 'εκπαιδευτικ\w*\s+προγραμμ\w*\s+(για\s+)?(παιδια|οικογενει\w*|σχολει\w*)'
- 'οικογενειακ\w*\s+(εκδηλωσ|δραστηριοτ|προγραμμ|ξεναγησ|εργαστηρ)\w*'

C. MISSING STRONG
- Events: 'παιδικές εκδηλώσεις', 'εκδηλώσεις για παιδιά', 'παιδική εκδήλωση', 'παιδικό καρναβάλι', 'παιδικό φεστιβάλ', 'για μικρούς και μεγάλους', 'Χριστουγεννιάτικη γιορτή', 'φωταγώγηση του Χριστουγεννιάτικου δέντρου', 'παιδικό πάρτι' (singular), 'παιδικά πάρτυ'.
- Reading, museums and programmes: 'φιλαναγνωσία' (the standard library and school reading-promotion term), 'μουσειοσκευή/μουσειοσκευές', 'οικογενειακό πρόγραμμα/οικογενειακά προγράμματα', 'οικογενειακές ξεναγήσεις', 'οικογενειακό εργαστήρι(ο)'.
- Summer, music and film: 'καλοκαιρινά/θερινά εργαστήρια', 'θερινή δημιουργική απασχόληση', 'μουσικοκινητική (αγωγή)', 'παιδική χορωδία', 'παιδικός κινηματογράφος/παιδικές προβολές'.
- Museum school visits: 'σχολικές επισκέψεις/σχολικές ομάδες'.

DEMOTE to 'facility' (weak for an EVENTS condition): 'παιδική γωνιά', 'kids corner', 'παιδική βιβλιοθήκη', 'παιδικό τμήμα' (library section), 'παιδική πισίνα'.

D. GREEKLISH
- 'pedia' needs word boundaries (wikipedia, encyclopedia).
- Add: paidakia, paidikes ekdiloseis/ekdhlwseis, paidiki parastasi, filanagnosia/filanagnwsia, mousikokinitiki, karnavali, apokria/apokriatiko, ekpedeftika, kataskhnwsh, 'xristougenniatiko xwrio', 'ai vasilis'/'agios vasilis', 3enagisi.
- ELOT key for εκπαιδευτικά is 'ekpaideftika' (ευ before voiceless τ gives ef); 'ekpaideutika' is letter-by-letter Greeklish. Keep both.
- Path hints: add ELOT 'schetika' next to 'sxetika', plus 'o-dimarchos', 'dioikhsh'.

E. TRANSLITERATION
- γκ → 'gk' in all positions (not 'ng' medially).
- Keep the 'ng' variant only in the Greeklish-phonetic key.

F. PERSONA TITLES
- Add 'Αναπληρωτής/Αναπληρώτρια Δήμαρχος' (observed, Athens).
- The observed label is 'Εντεταλμένος Δημοτικός Σύμβουλος'; keep 'Εντεταλμένος Σύμβουλος' as an alias.
- Αντιδήμαρχος portfolios to target: 'Παιδικής Ηλικίας', 'Παιδείας', 'Πολιτισμού', 'Αθλητισμού', 'Κοινωνικής Πολιτικής/Αλληλεγγύης', 'Νέας Γενιάς', 'Τουρισμού'. Read them from units.json.
- Prefix handling:
  - 'Αναπληρωτής/-ώτρια' = deputy.
  - 'Α/Α (Αντί Αυτού)', 'Προεδρεύων/Προεδρεύουσα' = acting.
  - 'Με εντολή Δημάρχου', 'Με εξουσιοδότηση' = delegated clerk; deprioritise.
  - 'Εκκαθαριστής' = org in liquidation; drop the org.
- Deprioritise 'Πρόεδρος Δημοτικής Κοινότητας', 'Πρόεδρος Δημοτικού Συμβουλίου' (non-executive) and 'Πρόεδρος Επιτροπής …'.
- Schools:
  - Διευθυντής/Διευθύντρια only in primaries with ≥4 teachers and in secondary schools.
  - Προϊστάμενος/Προϊσταμένη in 1–3θέσια primaries and many νηπιαγωγεία.
  - Υποδιευθυντής/Υποδιευθύντρια = T2.
- ΚΔΑΠ: accept both 'Επιστημονικά Υπεύθυνος/Υπεύθυνη' and 'Επιστημονικός Υπεύθυνος/Επιστημονική Υπεύθυνη'.
- Add 'Γενικός Γραμματέας Δήμου' (a political appointee) as T1/T2.
- Women often carry the masculine title ('η Αντιδήμαρχος', 'η Γενικός Διευθυντής'), so infer gender from the names.

G. VOCATIVE AND SALUTATION
- Title-based salutations are safest: 'Αξιότιμε κύριε Δήμαρχε' / 'Αξιότιμη κυρία Δήμαρχε', 'κύριε/κυρία Αντιδήμαρχε', 'κύριε/κυρία Πρόεδρε', 'κύριε Διευθυντά' (formal) or 'κύριε Διευθυντή', 'κυρία Διευθύντρια', 'κυρία Προϊσταμένη'.
- Surname vocatives:
  - -ος → -ε for proparoxytones (Παπαδόπουλε, Κωστόπουλε), but -άκος → -άκο (κύριε Μανωλάκο).
  - -ης → -η; -ας → -α.
  - Female surnames do not change.
- First-name vocatives:
  - Paroxytone -ος → -ο (Γιώργο, Νίκο, Χρήστο).
  - Proparoxytone -ος → -ε (Αλέξανδρε).

H. NAME PARSING
- Diavgeia gives firstName and lastName separately.
- A parenthesised part is the everyday name: 'ΣΠΥΡΟΣ (ΣΑΚΗΣ)', 'ΜΑΡΙΑ (ΜΑΡΩ)', 'ΑΣΗΜΩ (ΜΙΝΑ)', 'ΠΑΝΑΓΙΩΤΑ (ΤΕΤΑ)', 'ΠΟΛΥΞΕΝΗ (ΤΖΕΝΗ)', 'ΑΘΑΝΑΣΙΑ (ΘΑΝΙΑ)', 'ΕΥΑΓΓΕΛΙΑ (ΛΙΛΙΑΝ)'.
- Expect hyphenated given names ('ΠΑΝΑΓΙΩΤΗΣ-ΠΑΡΗΣ'), unhyphenated double surnames ('ΜΠΕΗ ΚΑΡΑΜΠΟΤΣΟΥ') and double given names ('ΡΩΞΑΝΗ ΕΥΑΓΓΕΛΙΑ').
- Alias table additions: Αλέξανδρος/Αλέξης, Θεόδωρος/Θοδωρής, Ευστάθιος/Στάθης, Ευστράτιος/Στράτος, Στυλιανός/Στέλιος, Σωτήριος/Σωτήρης, Απόστολος/Τόλης, Γρηγόριος/Γρηγόρης, Αντώνιος/Αντώνης, Ιωάννα/Γιάννα, Ελένη/Λένα, Ειρήνη/Ρένα, Κυριακή/Κική, Αγγελική/Κική, Αναστασία/Τασούλα/Σία, Ευτυχία/Τίτσα, Μαρία/Μαίρη/Μαρώ, Ασημίνα/Μίνα, Πολυξένη/Τζένη, Παναγιώτα/Τέτα, Αθανασία/Θάνια.

I. FREE-MAIL
- Use suffix rules: '*.forthnet.gr' (11 city subdomains observed) and '*.otenet.gr'.
- hol.gr, freemail.gr and in.gr are now observed.
- Separate class 'gov-shared': *.syzefxis.gov.gr, kep.gov.gr.
- Never classify sch.gr or *.sch.gr as free-mail.

### VERIFICATION — revised summary
I re-checked the Greece pack against live sources on 2026-11-25. It is broadly right, but several design-critical details needed fixing.

**Confirmed:**
- **GEMI API:** the Open Data API works as described. The spec has persons[] with role and dates, email, url, objective and ΚΑΔ, under ODC-BY-1.0. The public test key returns 401, so you must apply for a key. personName is a single string, so names need parsing.
- **ΑΜΚΕ coverage:** non-profit civil companies set up after 04.04.2011 are in GEMI (circular 43302/2024); σωματεία are not.
- **Association register:** the Interior Ministry register exists as described (L.5027/2023 Art. 33; ΥΑ 16884/2025 ΦΕΚ Β' 5712; live 1 Apr 2026). It holds President, General Secretary and Treasurer, but needs a TaxisNet login, so it is not a lead source.
- **mm.sch.gr:** the public API and counts are confirmed: 5,538 kindergartens (838 private), 4,465 primaries, 47 public and 10 municipal libraries. Principals are not public (/workers returns 401).
- **Diavgeia:** 5,437 bodies, 336 municipality records, 3,309 with a website. Subject-search counts match (ΚΔΑΠ 3,281; παιδότοπου 132).
- **Other checks:** the EuroEval numbers, the DataReportal figures, the Orthodox feast dates and the AFM checksum are all correct.

**Corrected:**
1. **Diavgeia signers:** named and free, but the active/activeUntil fields cannot be used. Athens shows deputy mayors from the previous term and a council president dated 2010 as still active. The deputy mayor's portfolio is only in units.json. Keep elected roles only if they started on or after 2024-01-01 and signed a decision recently (decisions carry signerIds). Parse nicknames in parentheses as everyday names, and drop liquidators and delegated signers.
2. **Children's bodies in Diavgeia:** about 305, not about 697. The larger count came from 'παιδ' matching 'εκπαίδευσης' and 'παιδείας'.
3. **odeManagerEmail:** this is the mailbox of the body's Diavgeia administrator, not an org contact. 424 of these addresses sit on shared government domains (*.syzefxis.gov.gr), which need their own email tier.
4. **Diavgeia full-text search:** search.json ignores the 'q' parameter. Full text works only through search/advanced.json (content:/subject: syntax).
5. **School email:** bare @sch.gr addresses in the registry are school mailboxes (e.g. nipkerasia@sch.gr), not personal teacher accounts. School mailboxes are almost always mail@. The 22,199 total includes inactive units; the active total is 14,878.
6. **ΚΑΔ codes:** Greece moved to ΚΑΔ 2025 (NACE Rev. 2.1) with automatic remapping in March 2026. The 90.x and 91.x families changed, so GEMI crawls must accept both code sets.
7. **LLM choice:** GLM's #1 rank is few-shot, while the other API models were run zero-shot. Zero-shot against zero-shot, Gemini 3.7 Flash ranks higher. DeepSeek-flash no-thinking is rank 2 with zero parse failures and a lower hallucination rate, so it is at least as strong a primary. 'Gemini 3.8 Flash' is not benchmarked. The 2x token figure is unverified and used OpenAI's tokenizer; measure with each provider.
8. **Transliteration:** ELOT 743 writes γκ as 'gk' in every position, not 'ng' in the middle of a word.
9. **Event portals:** the more.com kids hub is /gr-el/tickets/child/ (321 schema.org events; detail pages sit behind a Queue-it waiting room). The athinorama halls index returns 404, but the individual hall pages exist.
10. **School heads:** a Διευθυντής exists only in primaries with 4 or more teachers; smaller schools and many kindergartens have a Προϊστάμενος.

**Lexicon (fixed as a native speaker would):**
- **Bad stems:** 'παρασταση' misses the plurals; 'εγγραφ' matches έγγραφο (document); 'αποκρι' matches απόκριση (response). 'διαγωνισμ' means a public tender, 'δρασ' catches ESPA 'Δράση', and 'κρατησ' catches tax withholdings. 'μωρ' matches Μωριάς, 'πασχαλ' matches the name Πασχάλης, and 'ακαδημι' matches Ακαδημίας Street. Bare 'ετών' catches 'εμπειρία 30 ετών' and 'άνω των 18'.
- **New NEG terms:** playgrounds (παιδικές χαρές), τρίτη ηλικία, 'Εργαστήρια Δεξιοτήτων', computer and medical labs, 'πιστοποιητικό οικογενειακής κατάστασης', and mall holiday opening hours and sales.
- **STRONG phrases:** compile them with free inflection, because public text is mostly genitive. Add missing ones such as 'παιδικές εκδηλώσεις', 'εκδηλώσεις για παιδιά', 'φιλαναγνωσία', 'μουσειοσκευή', 'οικογενειακά προγράμματα', 'παιδικό καρναβάλι' and 'για μικρούς και μεγάλους'. Treat 'παιδική γωνιά' and 'kids corner' as facilities only.
- **Titles and salutations:** add 'Αναπληρωτής Δήμαρχος' and 'Εντεταλμένος Δημοτικός Σύμβουλος', and target deputy mayors by portfolio. Infer gender from the name, because women often carry masculine titles. Prefer title salutations ('Αξιότιμε κύριε Αντιδήμαρχε') over surname vocatives.
- **Free-mail:** hol.gr, freemail.gr and in.gr are now observed; match *.forthnet.gr by suffix.

**Still unverified:** GEMI fill rates and role values (no key), the mm.sch.gr and Diavgeia reuse licences, the EETAA, GGA and culture registries (unreachable from my host), and the exact NACE 2.1 codes (medium confidence).
====================================================================================================
## RO — Romania (RO) (confidence: HIGH, measured by downloading and parsing the files on 2026-11-25:
- ONRC open-data files: fields, row counts, roles and per-CAEN universes.
- MF taxpayer file: fields, Windows-1250 encoding and counts.
- MF NGO financials by CAENO.
- NGO register: fields, counts and quality issues.
- SIIIR school network: counts and email-domain shares.
- INP museums XML and 2017 CSV fill rates; CASIDRo library fill rates.
- ANAF v9 API (tested live).
- EuroEval Romanian and Hungarian ranks, NER scores and parse failures (from the site's data, updated 2026-11-22).
- DataReportal 2026 figures, OSM counts, and the iabilet/zilesinopti structured-data behaviour.

MEDIUM:
- Kids and family lexicon, and persona titles: expert knowledge; the Hungarian list especially needs native review.
- Exact asset-declaration duties for school directors.
- Current official wording of the school 'consilier educativ' role.
- Exact ANAF rate limits (from community docs).
- Number of administrative units (from memory).
- Mall count (Colliers/Forbes figures differ).
- Organiser exposure on entertix and eventim.

LOW, or not verified:
- Registrul Sportiv open download (none found; site behind a JS challenge).
- Format of the tourism ministry's classified-accommodation list.
- AEP mayors data (blocked).
- Romanian ISP free-mail domains beyond those measured (rdslink.ro, clicknet.ro etc.).
- termene.ro and listafirme.ro pricing.)

### registers
I measured all of this on 2026-11-25 by downloading and parsing the files. Romania has the best free bulk sources in the region.

(1) ONRC open data on data.gov.ro
- Organisation 'onrc', CC BY 4.0, roughly monthly snapshots. 2026 snapshots: 02.03, 03.04, 06.05, 03.06, 08.07, 02.09, 19.10 and 04.11 (dataset 'firme-04-11-2026').
- Files are '^'-delimited, UTF-8 with BOM, joined on COD_INMATRICULARE.
- OD_FIRME.CSV (697 MB, 4.23M rows): DENUMIRE, CUI, COD_INMATRICULARE, DATA_INMATRICULARE, EUID, FORMA_JURIDICA, ADR_* fields, WEB, TARA_FIRMA_MAMA. WEB is filled for only 11.6k rows (0.27%), so it is useless.
- OD_CAEN_AUTORIZAT.CSV (19.8M rows): COD_CAEN_AUTORIZAT and VER_CAEN_AUTORIZAT (0=1998, 1=2003, 2=Rev.2/2008, 3=Rev.3/2025). These are AUTHORISED activities, not the main activity, so they overcount.
- OD_STARE_FIRMA.CSV holds status codes: 1048 = 'funcțiune' (operating, 1.79M firms), 1084 = 'radiată' (struck off). Dissolution, liquidation and insolvency codes are listed in N_STARE_FIRMA.
- OD_REPREZENTANTI_LEGALI.CSV (337 MB, 3.69M rows) is a FREE BULK SOURCE OF DECISION-MAKER NAMES. Columns: COD_INMATRICULARE, PERSOANA_IMPUTERNICITA, CALITATE, DATA_NASTERE, LOCALITATE/JUDET/TARA_NASTERE, LOCALITATE, JUDET, TARA. Roles: administrator 3.09M, 'reprezentant al persoanei juridice' 210k, lichidator judiciar 192k, lichidator 123k, 'administrator si reprezentant' 18k, administrator judiciar 16k, 'membru în consiliul de supraveghere' 485, 'director general unic' 513, 'membru în directorat' 321.
- Birth date is filled in 3.2M rows. Drop the birth and birthplace columns at ingest and keep only name and role.
- OD_REPREZENTANTI_IF covers family enterprises. OD_SUCURSALE_ALTE_STATE_MEMBRE covers branches of companies registered in other member states.
- The nomenclatures (N_CAEN, N_STARE_FIRMA, N_VERSIUNE_CAEN) are published as a separate 'nomenclatoare-DD-MM-YYYY' dataset.
- Coverage is companies only (SRL, SA, PFA, II, IF). It has NO NGOs, schools or public bodies.
- Measured active firms with an authorised CAEN Rev.3 code. For each: active / with a named representative / with web.
  - 8510 pre-school: 644 / 628 / 6
  - 8891 child day-care: 2,403 / 2,194
  - 9121 museums: 307
  - 9321 theme parks: 5,013
  - 9329 other recreation (play centres, events): 45,096 / 40,703
  - 5510 hotels: 11,028 / 10,867
  - 6820 renting own or leased real estate (malls' SPVs, but far too broad): 107,485
  - 9312 sports clubs (companies): 1,136
  - 9311 sports facilities: 5,915
  - 8551 sport/recreation education: 10,581
  - 8552 cultural education: 11,856
  - About 90-97% of active firms have a named representative.

(2) ONRC portal
- The free Recom online component shows name, legal form, seat, registration number, EUID, CUI, status, website and legal representatives (per e-Justice).
- The subscription component (contract) adds capital, main/secondary CAEN, associates and history.
- Certificates follow tariff OMJ 380/C/2024.
- BERC (Buletinul electronic al RC) is free and useful for change detection.

(3) ANAF free REST API v9
- POST https://webservicesp.anaf.ro/api/PlatitorTvaRest/v9/tva with body [{"cui":N,"data":"YYYY-MM-DD"}], no key.
- Batches of up to 100 CUIs, about 1 request per second. These limits come from community docs; the official doc is doc_WS_V9.txt (04.02.2025).
- Returns denumire, adresa, TELEFON, fax, codPostal, nrRegCom, stare_inregistrare, cod_CAEN (companies), forma_juridica, e-Factura status and inactive flags.
- It works for public institutions too: I tested the CUI of a school (4905584) and got its phone.
- It returns no persons and no email.

(4) Ministry of Finance 'Date de identificare plătitori actualizate iunie 2026'
- data.gov.ro, CC BY 4.0, two files of about 435 MB each, '^'-delimited, encoded in WINDOWS-1250 (cedilla ş/ţ).
- Covers ALL taxpayers: companies, NGOs, parishes, schools, municipalities and cultural institutions.
- Fields: COD_FISCAL, DENUMIRE, TIP_UNITATE, TIP_CONTRIB (PJ/PF), address, TELEFON, FAX, STARE, NR_COMERT.
- Part A alone has 1.32M rows, 73% of them with a phone. Names in part A: ASOCIATIA 91.7k, FUNDATIA 14.3k, PAROHIA 13.7k, CLUBUL SPORTIV 3.3k, CASA DE CULTURA 118, CENTRUL CULTURAL 99, CAMIN(UL) CULTURAL 46, PALATUL COPIILOR 47.
- This is the bridge that gives an NGO or institution its CIF.

(5) Ministry of Finance 'Situații financiare 2025'
- Per-CUI financial indicators. WEB_UU_AN2025 covers companies and gives the main CAEN, so it can filter on true main activity plus employees and turnover.
- WEB_ONG_AN2025 has 61,367 NGO statements with CAEN plus CAENO (non-profit activity code), revenue and staff. By CAENO:
  - 9312 sports clubs: 4,854 (629 with staff)
  - 9319 other sports: 3,889
  - 8559 other education: 1,999
  - 9329 recreation: 1,429
  - 8510 pre-school: 858
  - 9001 performing arts: 696
  - 8891 child day-care: 537
  - 8552 cultural education: 304
  - 9499 other membership organisations: 27,946

(6) Registrul Național ONG (Ministry of Justice)
- data.gov.ro 'registrul-national-ong-2026', CC BY 4.0, XLSX; the latest file I saw is dated 06.07.2026.
- Associations: 129,052 rows. Foundations: 21,258. Federations, unions and PJS (foreign legal persons) are separate files.
- Fields: Denumire, Numar inreg Reg National (e.g. 27/B/2020), Starea actuala (radiata / in lichidare / dizolvata / blank), Judet, Localitate, Adresa, 'Scopul initial' plus up to 5 'Modificari ale scopului', and HG utilitate publica.
- The purpose fields are FREE TEXT and work as a free prefilter. Among blank-status entries, 18.3k mention children and 3.6k mention kids or family together with activity terms.
- It has NO CIF, NO persons and NO email or web.
- Quality issues: '_x000D_' artefacts, truncated names, '?' in place of ș (502 rows), and mostly cedilla characters (61.8k rows cedilla against 4.3k comma).

(7) Commercial sources
- termene.ro API (Starter / Growth / Scale plans, includes associates and administrators), listafirme.ro, risco.ro, confidas.ro. Prices are unverified, and they are mostly unnecessary given (1).

KEY IDs
- CUI/CIF: 2-10 digits, the last is a check digit (weights 753217532; the sum ×10 mod 11, and 10 becomes 0). Prefixed 'RO' for VAT payers.
- ONRC number: legacy format Jcc/nnn/yyyy (e.g. J40/1116/1991), plus a new national format (e.g. J2023001161055).
- EUID: ROONRC.<number>.
- NGO register number: e.g. 27/B/2020.
- Cod SIIIR (10 digits) and SIRUES for schools; SIRUTA for localities; ISIL (RO-B-011) for libraries; cIMeC museum code.

### sector_lists
All counts measured 2026-11-25 unless marked.

SCHOOLS AND KINDERGARTENS
- Source: Ministry of Education 'Rețea scolară 2025-2026' on data.gov.ro (CC BY 4.0, XLSX generated 08.10.2025, SIIIR export).
- Size: 18,022 units, of which 7,067 are PJ (legal persons with their own director and CIF) and 10,955 are AR (satellite units attached to a PJ). 16,890 are public and 1,132 private.
- Fields: An, Judet, Localitate, SIRUTA, Mediu (urban/rural), Cod SIIIR PJ/unit, Denumire PJ, Denumire scurta/lunga unit, Tip, Statut PJ/AR, Cod fiscal (PJ only), Mod functionare, Forma finantare, Forma proprietate, Strada, Numar, Cod postal, Telefon (17,888), Fax, Email (17,859; every PJ has one).
- It has NO director name and NO website.
- Breakdown:
  - Școala gimnazială: 3,564 PJ + 1,563 AR. Școala primară: 126 PJ + 1,927 AR. Liceu/colegiu: about 1,450 PJ.
  - Kindergartens (GRĂDINIȚA): 1,117 PJ + 6,644 AR, of which GPP (extended programme) 556 PJ + 1,007 AR and GPN (normal programme) 92 PJ + 4,809 AR. 630 are private PJ kindergartens. Crèches (creșe): 50 PJ + 331 AR.
  - PALATUL COPIILOR: 42 PJ. CLUBUL COPIILOR: 47 PJ + 118 AR. These are state children's activity centres and a top ICP for the kids condition.
  - Clubul Sportiv Școlar: 62 PJ. Liceu cu program sportiv: 33 PJ.
- Email domains of PJ units: yahoo.com 55.9%, gmail.com 14.8%, yahoo.ro 2.0%, other Yahoo about 0.7%, so about 73% free-mail. County inspectorate (ISJ) domains make up about 17% (isj.sv.edu.ro, isjolt.ro, isjbuzau.ro, isjneamt.ro, isjalba.ro, eduhr.ro, scolidb.ro, s3/s4/s5.ismb.ro).
- Director names come from school websites. Law 544/2001 Art. 5(1) requires public institutions to publish the names of their management, and the HG 123/2002 norms require this on the institution's own website. Directors' asset declarations are a possible extra source (medium confidence).
- ISJ results of the 2026 director competition: final results on 9 Dec 2026, appointments effective 1 Jan 2027.
- Earlier coordinates dataset: 'Coordonate geografice unități de învățământ' (2017).

MUSEUMS
- Source: INP/cIMeC 'Muzeele din România' (data.gov.ro, uk-ogl; EDM/RDF XML dated 18.10.2025).
- 1,117 museums with name in Romanian and English, URL (692), subordonare (e.g. County Council or Archdiocese), profile, collections, seat address and description. No director or email.
- The older CSV of 18.05.2017 (1,036 rows) has director (539), e-mail (506; yahoo.com 41%, gmail 10%), telefon (813), URL (638), accreditation order, category (Muzeu județean 248, comunal 172, of religious denominations 102, municipal 44, national 42) and lat/long. It is stale but useful for seeding.
- Live guide: ghidulmuzeelor.cimec.ro.

LIBRARIES
- Source: National Library CASIDRo list (data.gov.ro, CC BY 4.0, XLS snapshot 03.12.2021).
- 4,167 libraries: about 2,571 communal public libraries, about 900 school and college libraries, 51 county, 60 municipal and 58 university.
- Fields: adresa, telefon (3,402), url (1,050), email (2,182; yahoo.com 64%, gmail 11%, yahoo.ro 5%, freemail.hu present), DIRECTOR (1,319), persoana_contact (3,388), program, colecții and ISIL (208).
- Separate list: ISIL codes 2024 (XLS).

CULTURAL CENTRES
- I found NO national open list of cămine culturale, case de cultură or centre culturale. Cămine culturale are usually departments of the town hall (primărie), so their decision-maker is a 'referent cultural' or the mayor.
- Use the MF taxpayer file (entries with their own CIF), OSM amenity=community_centre (808) and primărie websites.
- County-level bodies (Centrul Județean pentru Conservarea și Promovarea Culturii Tradiționale, county libraries and museums) sit under the County Councils.
- The Fondul Cultural Național (AFCN) funding results datasets list cultural NGOs and their projects.

SPORTS CLUBS
- All sports structures must register in the Registrul Sportiv (Ministry of Sport) to obtain a CIS (sports identity certificate). I found no open download, and sport.gov.ro sits behind a JS browser challenge.
- Proxies: MF NGO financials CAENO 9312 (4,854) and 9319 (3,889); MF taxpayer names 'CLUBUL SPORTIV' and 'ASOCIATIA CLUB SPORTIV'; ONRC companies with CAEN 9312 (1,136, the professional SA/SRL clubs); 'Lista Federatii Sportive' (MTS 2017).
- Presidents' names are in no open source, so use the website or Facebook.

MUNICIPALITIES
- ANCPI 'Unități Administrativ Teritoriale' API dataset (updated 2026-11-18).
- About 3,181 administrative units (41 counties plus Bucharest; about 103 municipalities, 216 towns, 2,862 communes; from memory, medium confidence). Mayors serve the 2024-2028 mandate.
- The AEP results site (prezenta.roaep.ro) returned HTTP 418 to non-browser requests.
- Some county councils publish tables of mayors, deputy mayors and general secretaries; for example CJ Cluj on data.gov.ro, 'mandat 2024-2028'.

HOTELS
- The Ministry (MEDAT) list of classified accommodation on turism.gov.ro is updated periodically (e.g. 'actualizată la 1 iulie 2026'). The classification norms changed in July 2026. The site is behind a JS challenge from my host, so the format is unverified.
- ONRC CAEN 5510: about 11k firms with administrators.

MALLS
- About 191 modern retail projects over 5,000 m² (4.93-5.2M m² of stock, Colliers/Forbes 2026). Over 80% are in the 18 cities with more than 100k inhabitants.
- Most are run by group operators (NEPI Rockcastle, Iulius, AFI, Prime Kapital/Promenada, Sonae Sierra), so marketing decisions often sit at group level.

PLAY CENTRES (loc de joacă)
- No list exists. ONRC CAEN 9329 or 9321 plus Maps.

### maps_open_data_notes
OpenStreetMap Romania, measured 2026-11-25 via z.overpass-api.de (count, then the share with website or contact:website):
- shop=mall: 256, of which 64 (25%) have a website and 27 (11%) a phone
- tourism=museum: 1,334, of which 586 (44%) have a website
- amenity=kindergarten: 1,462, of which 88 (6%) have a website, against 7,761 kindergarten units in SIIIR, so about 19% coverage
- amenity=library: 427, of which 50 (12%) have a website, against 4,167 in CASIDRo
- leisure=indoor_play: 39, which is negligible, so use Google Maps for 'loc de joacă'
- amenity=community_centre: 808 (partly cămine culturale)
- amenity=theatre: 320

Conclusions:
- OSM is fine for museums and malls but poor for kindergartens, libraries and play centres.
- Official lists (SIIIR, CASIDRo, INP) should be the seed. Use Maps and OSM for websites, geocodes and private venues.
- Overture and Foursquare Romanian fill rates were not measured. Overture is Meta-sourced, which likely helps resolve Facebook pages for village institutions that have no website.

Google Maps:
- Commercial categories are covered well: loc de joacă, mall, hotel and 'centru de evenimente'.
- Rural public institutions are often listed but have no website, or only a Facebook link.
- The Apify $0.25/1k Maps scraper or the self-run option from the plan fits here.

Host access notes:
- data.gov.ro CKAN API (/api/3/action/package_search and package_show) is open, fast and needs no auth. Files download at full speed, though range requests are ignored.
- gov.ro sites such as sport.gov.ro and turism.gov.ro serve a JS 'Verifying your browser' challenge (HTTP 503).
- prezenta.roaep.ro returns HTTP 418 to non-browser clients.
- Plan a headless browser or a regional IP for these.

### language_script
SCRIPT: Latin with ă â î ș ț. There are FOUR encodings of ș/ț in the wild, all of which I observed:
- (a) The correct comma-below forms U+0218/0219/021A/021B (Ș ș Ț ț).
- (b) The legacy cedilla forms U+015E/015F/0162/0163 (Ş ş Ţ ţ). In the ONRC representatives file, administrator names use cedilla in 314,530 rows and comma in 169,889, and 556 rows mix both. The NGO register uses cedilla in 61.8k rows against comma in 4.3k. Ministry of Finance files are Windows-1250, where ş is byte 0xBA and comma-below cannot be represented.
- (c) Decomposed sequences: s/t followed by combining U+0326 or U+0327, plus a stray U+00B8 (128 rows in ONRC).
- (d) Mojibake:
  - Windows-1250 text read as Windows-1252: º→ș, ª→Ș, þ→ț, Þ→Ț, ã→ă, Ã→Ă.
  - UTF-8 read as Windows-1252: 'È™' (ș), 'Èš' (ț), 'Å£' (ţ), 'Ä' sequences for ă.
  - '?' substitution.

NORMALISATION
- Run ftfy first for UTF-8 mojibake. Apply an explicit map for the Windows-1250-as-1252 case. NFC, then map cedilla to comma for display (ş→ș, Ş→Ș, ţ→ț, Ţ→Ț).
- Build key_ascii with unidecode or a manual map: ă/â→a, î→i, ș→s, ț→t. Hungarian: á→a, é→e, í→i, ó/ö/ő→o, ú/ü/ű→u.
- Optionally add key_ortho for the pre-1993 spelling, folding â and î to i so that 'romîn' matches 'român' and 'cîmp' matches 'câmp'. This mostly matters for older or Moldovan content.
- There is NO transliteration standard to apply because there is no Cyrillic. Recommended Python: ftfy, unidecode, rapidfuzz and libphonenumber.

NAMES
- Registers (ONRC, MF) use UPPERCASE 'SURNAME GIVEN-NAMES', e.g. '[name redacted]'.
- Websites use 'Ion Popescu' or 'prof. POPESCU Ion'. Strip honorifics and titles: prof., prof. dr., prof. univ. dr., conf. univ. dr., lect., dr., ing., ec., jr., av., arh., pr., pr. prof., muzeograf.
- Compound given names (Ana-Maria, Alexandru-Bogdan) and hyphenated double surnames are common.
- Romanian surnames are NOT gendered (Popescu is the same for women and men), unlike BG and GR, so one surname key is enough.
- Given-name variants to alias: Ion/Ioan/Ionuț, Gheorghe/George, Mihai/Mihail, Ștefan/Stefan.
- Hungarian minority names (Á É Ó Ö Ő Ü Ű appear in more than 23k ONRC names) use native surname-first order (Kovács István). Romanian forms of the same names exist (Ștefan for István).

EMAIL LOCAL PARTS
- Use ASCII folds only. Patterns: prenume.nume, nume.prenume, p.nume, prenumenume, prenume. Emit the hyphenated given name both with and without the hyphen.
- Institutional mailboxes such as hcc.abrud@isjalba.ro and sc.abrud@isjalba.ro are role addresses on a shared county domain, so never guess personal addresses there.

INSTITUTION NAMES
- They carry articles and case endings (Muzeul / Muzeului, Biblioteca / Bibliotecii, Școala Gimnazială nr. 1 / Școlii), eponyms in quotes (LICEUL "HOREA, CLOȘCA ȘI CRIȘAN"), and short forms (S08, GPP NR. 1, LIC "HCC").
- Normalise nr./numărul, quotes and abbreviations such as GPP, GPN, CN (Colegiul Național), LT (Liceul Teoretic) and CSS (Clubul Sportiv Școlar).
- Eponyms recur in many towns (Mihai Eminescu, Ion Creangă), so do not match on name similarity alone.

LANGUAGES
- Romanian, plus HUNGARIAN in Harghita, Covasna and parts of Mureș, Bihor, Satu Mare, Sălaj and Cluj. Some sites are bilingual.
- German is a small minority (Sibiu, Banat). English loanwords are common in marketing ('kids zone', 'workshop', 'family day').
- Language ID between Romanian and Hungarian is reliable, unlike BCMS.

DATES
- Months (not inflected): ianuarie, februarie, martie, aprilie, mai, iunie, iulie, august, septembrie, octombrie, noiembrie, decembrie.
- Abbreviations: ian., feb./febr., mar./mart., apr., mai, iun., iul., aug., sep./sept., oct., nov./noi., dec.
- Days: luni, marți, miercuri, joi, vineri, sâmbătă, duminică.
- Formats: '28 noiembrie 2026', '28.11.2026', '28/11/2026', 'sâmbătă, 28 noiembrie, ora 11:00 / ora 11.00 / orele 10-12'.
- Pitfalls: 'mai' also means 'more' and 'noi' means 'we' or 'new', so require an adjacent day number. Capitalised '1 Iunie' is Children's Day.
- Hungarian months (január...december) are written in the form '2026. november 28.'.

### llm_evidence
EuroEval ROMANIAN leaderboard, measured from the site's data chunk.
- Last updated 2026-11-22. 283 models. 7 tasks: ro_sent (sentiment), RONEC (fine-grained NER), scala_ro (linguistic acceptability), multi_wiki_qa_ro, sumo_ro (summarisation), global_mmlu_ro (knowledge), winogrande_ro. All entries cited are validation-split ('val') runs.

Mean rank score (lower is better):
- GLM-5.3-Flash few-shot: RANK 1, score 1.20. It beats gpt-6-astra (1.29) and gpt-6.1-sol (1.29).
- Gemini 3.7 Flash zero-shot: rank 2 (1.33).
- Gemini 3.6 Flash: rank 3 (1.36).
- GLM-5.3-Flash zero-shot: rank 3 (1.38).
- DeepSeek-flash no-thinking: rank 4 (1.46).
- Qwen3.6-27B-FP8: rank 4 (1.45).
- Gemma-4-31B-it: rank 5 (1.53).
- DeepSeek-flash low thinking: rank 5 (1.56).
- GPT-5.4-mini high: rank 5 (1.55).
- GPT-5-mini: rank 7 (1.67).
- Gemini 3.1 Flash-Lite PREVIEW: rank 7 (1.65). The GA model has not been benchmarked.
- Gemini 2.5 Flash-Lite thinking: rank 7 (1.64).
- Mistral-Small-3.2-24B: rank 8 (1.70).
- Gemini 3.5 Flash-Lite: rank 8 (1.73).
- GPT-5.4-nano high: rank 9.
- GPT-5-nano: rank 11 (1.83).
- Claude Haiku 4.5: rank 14 (1.95).
- Gemini 2.5 Flash-Lite no-thinking: rank 19 (2.12).

RONEC NER F1. This dataset is fine-grained, so scores are low for every model:
- GLM-5.3-Flash few-shot 54.2
- Mistral Small 3.2 50.9
- DeepSeek-flash 50.3
- Gemma-4-31B-it 48.7
- Gemini 3.7 Flash 47.6
- Gemini 3.6 Flash 46.2
- GPT-5.4-mini high 45.3
- GLM zero-shot 44.8
- Gemini 3.1 Flash-Lite preview 43.2
- GPT-5-mini 40.3
- Haiku 4.5 38.0
- Gemini 2.5 Flash-Lite no-thinking 36.1

Other task notes:
- Sentiment is near ceiling for all (91-98).
- Mistral Small is strong at reading comprehension (76.9) but weak at knowledge (60.2) and Winogrande (47.8).

Output-parse failures:
- GLM zero-shot: 91 on scala_ro, 49 on global_mmlu_ro, 7 on RONEC.
- GLM few-shot: 16 on RONEC, 6 on global_mmlu_ro, 6 on winogrande_ro.
- DeepSeek, Gemini 3.1 Flash-Lite preview and Mistral: 0. Gemini 3.7 Flash: 13 on ro_sent.

HUNGARIAN (EuroEval, relevant to Transylvanian Hungarian content):
- GLM-5.3-Flash few-shot rank 1 (1.41), tied with Gemini 3.7 Flash (1.36). Szeged NER: GLM 85.1, Gemini 3.7 Flash 77.5.
- DeepSeek-flash rank 4. GLM zero-shot rank 5. Gemini 3.1 Flash-Lite preview rank 6. GPT-5-mini rank 8. Mistral Small rank 9. Haiku 4.5 rank 11.

RECOMMENDATION
- The existing primary, GLM-5.3-Flash, is FINE and is the best cheap model for Romanian. Run it FEW-SHOT with JSON-schema enforcement and retry, because zero-shot has notable parse failures.
- Keep Gemini 3.6/3.8 Flash for escalation and person/role extraction.
- DeepSeek V4.1 Flash is a good A/B or fallback (no parse failures).
- Mistral Small 3.2 is acceptable as an EU fallback for Romanian extraction (strong NER), but not for knowledge-heavy judgement.
- Avoid Haiku 4.5, GPT-5-nano and Gemini 2.5 Flash-Lite without thinking.
- Use one model for both Romanian and Hungarian. No translation step is needed.
- Add Romanian and Hungarian items to the private eval set (about 150 RO plus 50 HU).

### lexicon_kids_family_events
Matching rule: run after ftfy, the mojibake map and folding. Use start-of-word boundaries with free suffixes. Signal is STRONG on a STRONG hit or on AUD plus ACT within about 25 tokens; otherwise WEAK.

[ro] AUD (audience):
- copil, copilul, copilului, copii, copiii, copiilor, copilaș/copilași/copilașilor
- 'cei mici', 'cei mai mici', 'celor mici', micuț/micuți/micuților, 'micii exploratori'
- preșcolar/preșcolari/preșcolarilor, școlari/școlarilor, elevi/elevilor, bebeluș/bebeluși/bebelușilor, 'mămici și bebeluși'
- părinți/părinților, 'părinți și copii', 'copii și părinți'
- familie, familia, familiei, familii, familiilor, familial/familială/familiale, 'pentru familii'
- juniori, adolescenți; tineri (weak)
- 'vârsta de 3-12 ani', 'cu vârste între', 'peste 3 ani', '+3 ani'

[ro] ACT (activities and events):
- atelier, atelierul, ateliere, atelierele, atelierelor; 'atelier creativ', 'ateliere creative', 'atelier de creație', 'atelier de pictură', 'atelier de lectură'; workshop
- activitate/activități/activităților; 'activități recreative', 'activități educative', 'activități extrașcolare'
- spectacol/spectacolul/spectacole/spectacolelor; 'teatru de păpuși', 'teatru pentru copii', marionete, 'teatru interactiv'
- poveste/povești/poveștilor, 'ora poveștilor', lectură, 'club de lectură'
- tabără/tabăra/tabere/taberele, 'tabără de vară', 'tabără de zi', 'școala de vară', 'after school'
- petrecere/petreceri, 'zi de naștere', aniversare, animator/animatori/animație
- 'loc de joacă', 'spațiu de joacă', 'zonă de joacă', 'colțul copiilor', 'mini club', joc/jocuri
- 'vânătoare de comori', concurs, carnaval, 'bal mascat', 'parada costumelor'
- festival, eveniment/evenimente/evenimentele, program/programul/programe, 'program educațional', 'educație muzeală', 'lecții muzeale', 'vizite ghidate', excursie, drumeție
- Calendar anchors: 'Ziua Copilului', '1 Iunie', 'Moș Crăciun', 'Moș Nicolae', Mărțișor, Halloween, Paște, 'Noaptea Muzeelor', 'Ziua porților deschise', 'Zilele orașului'
- Logistics: înscriere/înscrieri, 'taxa de participare', 'locuri limitate', rezervare, bilete, 'intrare liberă'

[ro] STRONG:
- 'activități pentru copii', 'atelier(e) pentru copii', 'atelier de creație pentru copii', 'ateliere educaționale'
- 'spectacol(e) pentru copii', 'teatru pentru copii', 'eveniment(e) pentru copii', 'program(e) pentru copii'
- 'pentru cei mici', 'pentru cei mai mici', 'pentru întreaga familie', 'pentru toată familia'
- 'family day', 'ziua familiei', 'weekend în familie'
- 'tabără/tabere pentru copii', 'petreceri pentru copii', 'loc de joacă pentru copii'
- 'kids club', 'kids zone', 'kids corner'
- 'ora poveștilor', 'educație muzeală', 'Ziua Copilului', 'părinți și copii'

[ro] NEG (false positives):
- COPIES, because 'copii' is also the plural of copie: 'copii xerox', 'copii legalizate', 'copii conforme', 'copie conformă', 'copii după acte', 'copii ale actelor/documentelor', 'copie de pe'. These are very common on school and public-institution enrolment pages.
- Child protection and benefits: 'protecția copilului', DGASPC, 'centru de plasament', 'asistent maternal', 'alocația de stat pentru copii', 'indemnizație/concediu pentru creșterea copilului', 'pensie de întreținere', custodie, adopție, abuz, 'violență domestică'.
- Medical: 'medic de familie', 'medicina de familie', 'planificare familială', pediatrie, 'stomatologie pediatrică', vaccinare.
- Business and hospitality: 'pensiune familială', 'afacere/firmă de familie', 'restaurant familial', 'cameră familială/camere de familie', 'pătuț/pat pentru copii', 'copii gratuit până la' (hotel pricing, weak), 'meniu pentru copii'.
- Retail: 'îmbrăcăminte/încălțăminte/haine copii', 'jucării', 'scaun auto copii', cărucior, 'produse pentru copii'.
- Legal: 'dreptul familiei', 'Codul familiei', avocat.
- Gambling and nightlife: 'jocuri de noroc', păcănele, cazino, 'pariuri sportive', 'club de noapte'.
- Universal school programmes ('Școala altfel', 'Săptămâna verde') get weight 0.5 because every school runs them.

[ro ASCII and legacy forms, always add]:
- copii, copiilor, copilului, 'cei mici', prescolari, scolari, parinti, 'pentru intreaga familie', 'pentru toata familia'
- activitati, 'activitati pentru copii', ateliere, 'teatru de papusi', 'ora povestilor', povesti, tabara, tabere, 'scoala de vara'
- petreceri, 'zi de nastere', animatori, 'loc de joaca', 'spatiu de joaca', 'coltul copiilor', 'vanatoare de comori', 'bal mascat'
- 'educatie muzeala', 'ziua copilului', 'mos craciun', 'mos nicolae', martisor, 'noaptea muzeelor', 'scoala altfel', 'saptamana verde', inscrieri
- Mojibake forms (fixed by the map, but useful for audit): 'activitãþi', 'ºcoala', 'pãrinþi', 'tabãrã'.

[hu, for HU-majority counties]
- AUD: gyerek, gyerekek, gyerekeknek, gyermek, gyermekek, gyermekeknek, kicsik, kicsiknek, óvodás, iskolás, család, családi, családok, családoknak, szülők, 'szülők és gyerekek'.
- ACT: foglalkozás, 'kézműves foglalkozás', játszóház, bábszínház, bábelőadás, mesedélután, meseóra, tábor, 'nyári tábor', 'napközis tábor', születésnap, zsúr, gyereknap, Mikulás, farsang, rendezvény, program, esemény, műhely, előadás, vetélkedő, kincskeresés.
- STRONG: gyerekprogram, gyermekprogram, 'programok gyerekeknek', 'családi nap', 'családi program', gyereknap, játszóház, bábelőadás, 'nyári tábor'.
- ASCII: gyerek, csaladi, jatszohaz, babszinhaz, kezmuves.
- NEG: 'családorvos' (family doctor), gyermekvédelem (child protection).

[en loanwords used in RO marketing] kids, 'kids zone', 'kids club', 'family day', 'family weekend', workshop, 'summer camp', playground, 'kids party', 'after school'.

### path_hints
EVENTS AND KIDS PROGRAMME
- URL paths: /evenimente, /eveniment, /agenda, /agenda-culturala, /calendar, /program, /programul-lunii, /activitati, /activitati-pentru-copii, /ateliere, /atelier, /copii, /pentru-copii, /kids, /junior, /familie, /educatie, /educatie-muzeala, /programe-educationale, /lectii-muzeale, /proiecte, /proiecte-educative, /tabere, /tabara, /scoala-de-vara, /after-school, /petreceri, /zile-de-nastere, /loc-de-joaca, /noutati, /stiri, /anunturi, /blog, /galerie, /foto.
- Hungarian sites: /programok, /esemenyek, /rendezvenyek, /gyerekeknek, /foglalkozasok.
- Menu labels: 'Evenimente', 'Agenda', 'Calendar', 'Program', 'Activități', 'Ateliere', 'Pentru copii', 'Educație (muzeală)', 'Proiecte', 'Noutăți', 'Anunțuri'.

ABOUT, TEAM AND MANAGEMENT
- URL paths: /despre, /despre-noi, /cine-suntem, /istoric, /echipa, /echipa-noastra, /conducere, /conducerea, /management, /organigrama, /structura-organizatorica, /personal, /cadre-didactice, /consiliul-de-administratie (schools), /consiliul-director (NGOs), /parteneri.
- Menu labels: 'Despre noi', 'Echipa', 'Conducere', 'Management', 'Organigramă'.

PUBLIC-INSTITUTION TRANSPARENCY PAGES
- These carry director names under Law 544/2001: /informatii-de-interes-public, /informatii-publice, /legea-544, /transparenta, /transparenta-decizionala, /buletin-informativ, /declaratii-de-avere (asset declarations of the director and deputies, which include names), /achizitii-publice.
- Menu labels: 'Informații de interes public', 'Transparență', 'Declarații de avere'.

CONTACT
- URL paths: /contact, /contacte, /date-de-contact.
- Menu label: 'Contact'.

PLATFORM AND DECODING NOTES
- Many schools, cămine culturale and NGOs run only Facebook pages or free site builders (wixsite, blogspot, Google Sites, wordpress.com).
- Decode %C8%99 (ș) and %C5%9F (ş) in URL paths, and fold before matching.

### persona_titles
T1 (heads). Masculine form / feminine form; official documents often use the masculine form for women, e.g. 'doamna director'.

Schools, kindergartens and children's palaces:
- director / directoare; director adjunct / directoare adjunctă.
- Private schools and kindergartens: director general, fondator / fondatoare, administrator.
- Satellite (AR) kindergartens have no director of their own. The decision-maker is the parent PJ director, and the 'educatoare coordonatoare' or 'profesor coordonator' is a T2 contact.

Public cultural institutions (museums, county and municipal libraries, centres and houses of culture, theatres):
- Under OUG 189/2008 the head is usually called manager / manageră (also 'manager interimar'), or director / directoare, or director general (national museums), plus director adjunct.
- Cămin cultural: director cămin cultural, or 'referent cultural' (a town-hall employee).

Municipality:
- primar (informal primăriță), viceprimar, 'secretar general al UAT', 'administrator public'.
- County council: 'președinte al Consiliului Județean' / președintă.

NGOs:
- președinte / președintă, vicepreședinte, director executiv / directoare executivă, 'membru în Consiliul Director', fondator / fondatoare, coordonator / coordonatoare.

Sports clubs:
- președinte, director sportiv, director executiv, manager. 'antrenor principal' / antrenoare is T2.

Companies (malls, play centres, hotels):
- Statutory roles in ONRC: administrator / administratoare (rare), asociat unic, 'director general unic', 'membru în directorat'.
- Working titles: director general / CEO, general manager, director hotel, proprietar, fondator / co-fondator.
- Malls: 'center manager', 'mall manager', 'property manager', 'director centru comercial'.

T2 (marketing, PR, events, programme, education):
- Marketing: 'manager de marketing' / 'marketing manager', 'director de marketing', 'specialist marketing' / specialistă, 'coordonator marketing' / coordonatoare.
- PR and communication: 'PR manager', 'responsabil PR' / 'specialist PR', 'manager de comunicare', 'purtător de cuvânt', 'social media manager'.
- Events: 'event manager', 'manager evenimente', 'coordonator evenimente' / coordonatoare, 'organizator evenimente' / organizatoare.
- Projects and programmes: 'manager de proiect', 'coordonator programe educaționale'.
- Museums: muzeograf / muzeografă (the curator role), 'educator muzeal' / educatoare muzeală, 'muzeograf responsabil educație'.
- Libraries: bibliotecar / bibliotecară, 'bibliotecar secția pentru copii'.
- Culture generally: 'referent cultural'.
- Schools: 'consilier educativ' / consilieră, officially 'coordonator pentru proiecte și programe educative școlare și extrașcolare' (medium confidence on the current official wording), 'profesor coordonator cerc' at children's palaces.
- Play centres and hotels: 'kids club manager', 'animation manager', 'coordonator animatori', 'guest relations manager'.
- Malls: 'leasing manager', 'marketing & events coordinator'. English titles dominate in malls and hotels.

HUNGARIAN EQUIVALENTS (HU areas)
- igazgató / igazgatónő (director), elnök (president), polgármester (mayor), 'marketing vezető', programszervező, 'közművelődési referens'.

### event_portals
Probed 2026-11-25 from a non-Romanian host.

zilesinopti.ro ('Zile și Nopți', Junior section)
- BEST source for reverse discovery.
- URLs: /evenimente-copii/?zi=YYYY-MM-DD (daily archive), /evenimente-copii-cluj/, /junior-cluj/, /junior-timisoara/, /evenimente-copii-bucuresti/. Event pages: /evenimente/<slug>/. Venue pages: /locuri/<slug>/ (about 1,000 venues in loc-sitemap.xml). eveniment-sitemap.xml is also available.
- Each event page carries JSON-LD Event with name, startDate and a location Place with name, url, street address and geo. Organizer is null, so the VENUE is the lead (examples: MARe museum, Iulius Town mall, theatres).
- robots.txt allows crawling but blocks AI indexers ('AIWebIndex'). Crawl politely.

iabilet.ro
- Categories: /bilete-spectacole-pentru-copii/ (25 events seen) and tag page /bilete-copii/. Event URLs: /bilete-<slug>-<id>/. Venue URLs: /bilete-<venue>-venue-<id>/. Cities: /bilete-in-<city>/.
- JSON-LD Event includes location and offers but NO organiser. The organiser is not shown in the HTML either.
- Sitemaps: sitemap-events.xml. robots.txt disallows /o/, /b/, /l/ and /auth/. Scraping is easy.

bilete.ro
- /categorii/pentru-copii/ ('Teatru pentru copii'). Event slugs embed the venue, e.g. /capra-cu-trei-iezi-hanu-lui-manuc/.
- The producer appears in the description text ('Powered by Caravana cu Spectacole'), so it can be extracted with an LLM or regex. Organiser portal: organizatori.bilete.ro.

entertix.ro
- /tag/76/evenimente-pentru-copii.html; /evenimente/<id>/<slug>.html; group pages such as /g/334/teatrul-pentru-copii-si-tineret-vasilache.html. myticket.ro now redirects to entertix.ro.
- Organiser not clearly exposed.

ticketstore.ro
- /ro/categorie/pentru-copii; venue pages such as /ro/sala/palatul-national-al-copiilor.

eventim.ro
- Unreachable from my host. It has a family/kids category, but organiser exposure is unverified.

Others
- livetickets.ro (reachable, small JS shell), oveit.com (white-label ticketing).

Facebook Events
- The main channel for cămine culturale, schools, libraries and NGOs. Use the Apify FB-events actor only when the website doesn't answer.

Media roundups
- digi24.ro, wall-street.ro, g4media.ro, euronews.ro and edupedu.ro publish seasonal lists ('Ziua Copilului', Christmas) naming venues. They are low-yield and seasonal.

Official programme pages
- Noaptea Muzeelor (May; most museums take part), Ziua Copilului (1 June).
- Municipalities publish 'Program de manifestări culturale, educative, sportive' documents, sometimes as data.gov.ro datasets (e.g. comuna Săliștea 2024).

### channels_email
DataReportal Digital 2026 Romania (data mostly from late 2025)
- Population 18.9M. Internet users 17.7M (94.0%). Social media identities 12.9M (68.3%; 75.0% of adults).
- Ad reach by platform:
  - YouTube 12.9M (68.3%)
  - FACEBOOK 10.3M (54.3% of population, 67.1% of adults)
  - TikTok 8.71M adults (57.0% of adults)
  - Messenger 7.30M
  - INSTAGRAM 6.00M (31.8% of population, 39.6% of adults)
  - LINKEDIN 5.30M members (28.1% of population, 34.7% of adults); higher than RS and BA, so LinkedIn X-ray is worthwhile for malls, hotels and corporate T2
  - Pinterest 3.48M, Snapchat 2.95M, X 1.73M
- Facebook is the main organisational channel. Instagram is secondary and matters for play centres, malls and hotels.

Email measured on official lists
- Schools (7,067 legal-person units): about 73% free-mail. yahoo.com alone is 55.9%, gmail.com 14.8% and yahoo.ro 2.0%. About 17% are role mailboxes on county school-inspectorate (ISJ) domains.
- Libraries (CASIDRo, 2,182 emails): yahoo.com 64%, gmail 11%, yahoo.ro 5%, so about 80% free-mail.
- Museums (2017, 506 emails): yahoo.com 41%, gmail 10%, own domains about 45%.
- YAHOO, not Gmail, dominates public-sector free-mail in Romania, which is the reverse of BCMS. Hungarian institutions use freemail.hu and citromail.hu.

Own-domain email
- Common for companies (malls, hotels, play-centre chains), cultural institutions in larger cities and county councils (e.g. cjmures.ro, cjdolj.ro).
- Rare for rural schools, communal libraries, cămine culturale and small NGOs.
- ONRC's WEB field is almost empty (0.27%) and SIIIR has no website column, so website discovery has to come from Maps, OSM or search.

### legal_two_lines
GDPR plus Law 190/2018 apply, with ANSPDCP as regulator. B2B prospecting can rely on legitimate interest if an assessment (LIA) is documented and the Art. 14 notice and opt-out are honoured. Law 506/2004 Art. 12 requires prior express consent for unsolicited commercial email and extends that rule to subscribers that are legal persons, so cold email to org or role addresses is risky on paper, and ANSPDCP has fined senders. Directors' names being public under Law 544/2001 does not amount to consent.

### phone_region
RO, +40 (libphonenumber region 'RO'). The national significant number has 9 digits and the trunk prefix is 0.
- Mobile: 07xx xxx xxx (07[2-8] typical).
- Bucharest landlines: 021 or 031 plus 7 digits.
- Other geographic numbers: 02xx or 03xx plus 6 digits, where 03x are alternative operators.
- Toll-free 0800; premium 0900/0903/0906 (exclude).

Data quirks seen:
- '021.332.45.47', '0258780623', '+4 0748 110 111' (mis-spaced country code).
- Several numbers in one field separated by ',', ';' or '/'.
- Extensions written as 'int. 1002' or '/int.1002'.
- Fax equal to phone.

Normalise to E.164. Treat a shared ISJ or primărie switchboard as an org-level number.

### free_mail_domains
yahoo.com, yahoo.ro, gmail.com, yahoo.co.uk, yahoo.fr, ymail.com, rocketmail.com, hotmail.com, outlook.com, live.com, msn.com, icloud.com, googlemail.com, aol.com, mail.com, gmx.net, gmx.de, proton.me, protonmail.com, rdslink.ro, rdsmail.ro, clicknet.ro, k.ro, xnet.ro, home.ro, email.ro, freemail.hu, citromail.hu, mail.ru

### design_implications
- Romania is the richest free-data country in the pack. Build the RO pack on four bulk joins, all keyed on CUI/CIF: ONRC (companies plus legal representatives), MF taxpayer identification (every taxpayer, including NGOs and public bodies, with phone), MF financial statements (main CAEN, the non-profit CAENO code, employees, revenue) and SIIIR/INP/CASIDRo (institutions). The free ANAF v9 API refreshes per CUI (phone, status, CAEN).
- ONRC OD_REPREZENTANTI_LEGALI gives FREE named decision-makers for about 95% of active companies (3.09M administrator rows). So play centres, hotels, private kindergartens and SPVs can reach tier A or B on names without paid sources. Ingest monthly and DROP DATA_NASTERE and the birthplace columns at load time; store only name and role.
- Authorised CAEN codes (OD_CAEN_AUTORIZAT) heavily overcount: 9329 alone has 45k active firms. Filter on the main activity from the MF financial statements CAEN column, or on ANAF cod_CAEN, plus employees above zero, before any scraping. Handle the CAEN Rev.2 to Rev.3 dual coding (VER 2/3): museums are 9102 in Rev.2 and 9121 in Rev.3, and libraries 9101 vs 9111.
- For mall SPVs the ONRC 'administrator' is often a foreign legal person or a group executive. Target the center or marketing manager through LinkedIn X-ray (5.3M LinkedIn members, about 28% of the population) and the operator group HQ instead.
- NGOs: the Registrul Național ONG purpose text drives the free prefilter (18.3k mention children; 3.6k have kids or family plus activity terms). It has no CIF and no persons, so join it to the MF taxpayer file by normalised name plus locality to get the CIF and phone. Then use MF CAENO (9312 sports clubs 4,854; 9319 3,889) and staff counts to rank. Find presidents on the website or Facebook.
- Schools: SIIIR gives 7,067 PJ units with email and phone but no director and no website. Satellite (AR) units, 6.6k of them kindergartens, roll up to their PJ director. School director names are about to churn: 60% of mandates expired in January 2026, the competition's final results come on 9 Dec 2026, and new appointments take effect on 1 Jan 2027. Schedule school-director extraction after January 2027, or re-verify, and parse the ISJ results lists as a name source.
- Children's palaces and clubs (Palatul/Clubul Copiilor, 89 PJ plus 118 AR) are a ready-made high-precision ICP for the kids condition. Universal school programmes ('Școala altfel', 'Săptămâna verde') and 'Noaptea Muzeelor' would make almost every school or museum qualify, so weight them down and require family- or public-facing events with recent dates.
- The diacritics pipeline must handle comma-below, cedilla, decomposed combining marks, a stray U+00B8, Windows-1250 files (all MF datasets) and two mojibake families: º/ª/þ/Þ/ã and UTF-8-as-1252 'È™'. The same ONRC file mixes cedilla (314k) and comma (170k) names, and 556 names contain both. Normalise to comma-below for display and fold to ASCII for keys. Never compare raw strings.
- The prefilter must treat 'copii' = copies as a negative ('copii xerox/legalizate/conforme'), since enrolment pages on every school and public site contain it. Also exclude 'medic de familie', 'pensiune familială', child-protection and benefit terms, and gambling 'jocuri de noroc'. Add a Hungarian sub-lexicon for HU-majority counties. Language ID between Romanian and Hungarian is reliable, so you can switch lexicon by detected language.
- Free-mail prevalence among public institutions is extreme, and YAHOO dominates: schools about 73% free-mail (yahoo.com 56%), libraries about 80%, museums about 55%. Most leads at schools, libraries and cămine culturale will be tier C/D org mailboxes on Yahoo. Keep them, flagged. Don't rely on SMTP probing of Yahoo or Gmail; prefer addresses observed on the source page.
- ISJ-hosted county domains (isjalba.ro, isj.sv.edu.ro, isjolt.ro, eduhr.ro, scolidb.ro, sN.ismb.ro) are shared by every school in a county. Classify them as institutional role mailboxes, never learn a personal pattern from them and never generate person@ guesses there. Learn patterns per prefix only, e.g. 'sc.abrud@'.
- Person-name handling: registers use 'SURNAME GIVEN', websites 'Given Surname' or 'prof. SURNAME Given'. Strip academic titles. Romanian surnames are not gendered, so one surname key is enough. Hungarian names put the surname first. Generate email local parts from ASCII folds with and without hyphens.
- Reverse discovery: zilesinopti.ro Junior (JSON-LD Event with venue name, address and geo) and iabilet (JSON-LD venue) expose the VENUE, not the organiser. Map venues to orgs and score them as event hosts. bilete.ro exposes the producer in the description text. myticket.ro has merged into entertix.ro.
- Expected universes: about 7.1k school PJs; about 1.3k kindergarten PJs (648 public plus 630 private) with about 7.8k kindergarten units in total; about 1.1k museums; about 4.2k libraries (2.6k communal); about 150k registered NGOs, of which about 61k file financials; about 8.7k sports-club NGOs filing; about 11k hotel firms; about 190 malls and retail projects; about 3.2k municipalities. Show these in the campaign estimator before spend. Play-centre counts need Maps, because CAEN is too noisy.
- LLM: keep GLM-5.3-Flash as the primary for RO and HU (EuroEval Romanian rank 1 few-shot, Hungarian rank 1). Run it FEW-SHOT with strict JSON-schema output and retry, because zero-shot showed 91 parse failures on one Romanian task. DeepSeek V4.1 Flash is a parse-clean fallback. Use Gemini 3.6/3.8 Flash for escalation and NER.
- Access: data.gov.ro's CKAN API is open and fast; use it for all bulk pulls. Note that range requests return the full file. sport.gov.ro, turism.gov.ro and the AEP results site sit behind browser challenges or HTTP 418, so plan a headless browser or a regional IP for those few sources, or skip them (the Registrul Sportiv has no open download anyway).

### VERIFICATION — corrections
- [corrected] ONRC open data on data.gov.ro: organisation 'onrc', CC BY 4.0, '^'-delimited UTF-8 with BOM; 2026 snapshots are 02.03, 03.04, 06.05, 03.06, 08.07, 02.09, 19.10 and 04.11; range requests are ignored => The format, licence and range behaviour are confirmed. The server advertises Accept-Ranges but returns 200 with the full file. The snapshot list is incomplete: 09.01.2026 and 03.02.2026 also exist, so there are 10 snapshots in 2026 and none in August. The CKAN package_search on organization:onrc is the reliable way to list them. HIGH, checked live 2026-11-25. (https://data.gov.ro/api/3/action/package_search?q=organization:onrc&sort=metadata_created%20desc)
- [corrected] OD_REPREZENTANTI_LEGALI is a free bulk source of decision-maker names, and about 90-97% of active firms have a named representative => The columns and role counts are confirmed: 3,691,589 rows; administrator 3,090,239; 'reprezentant al persoanei juridice' 209,859; DATA_NASTERE filled in 3,216,992. Coverage was measured by joining on COD_INMATRICULARE (the file has no CUI) with OD_STARE_FIRMA code 1048 (1,789,699 active firms). Results: 99.6% of active J-registered legal persons (1.31M) have a representative, and 99.3% have a natural-person administrator. 0% of the 477k active F-registered entities (PFA/II/IF) do. For those, the person's name is inside DENUMIRE, e.g. 'CENUSE RODICA PERSOANĂ FIZICĂ AUTORIZATĂ' or 'LAZA MARIAN PF'. The overall share is 73.1% of active firms. About 0.3% of active administrator rows are legal persons (e.g. 'SC KPMG ROMANIA SRL', BVI offshore companies), and most liquidator rows are IPURL/SPRL firms. Filter these out before calling someone a person lead. HIGH, measured. (https://data.gov.ro/dataset/firme-04-11-2026)
- [corrected] ONRC statutory roles available include 'asociat unic' => No CALITATE value contains 'asociat'. Associates and shareholders appear only in the paid Recom subscription component. The CALITATE values are administrator, 'administrator si reprezentant', 'reprezentant al persoanei juridice', 'reprezentant administrator persoana juridica', 'director general unic', 'membru în consiliul de supraveghere', 'membru în directorat', 'reprezentant legal', and the liquidator and judicial-administrator variants including 'provizoriu' and 'administrator special'. HIGH. (https://e-justice.europa.eu/topics/registers-business-insolvency-land/business-registers-eu-countries/ro_en)
- [corrected] OD_FIRME CUI field holds CUI/CIF values of 2-10 digits => For PF entries the CUI field is often '0' or a 13-digit CNP, the personal numeric code that encodes sex and birth date. One example is 'MADAC LUCICA PF^2710703441552'. At ingest, validate CUIs as 2-10 digits with the check digit and drop or mask 13-digit values, just as you drop DATA_NASTERE. DATA_INMATRICULARE is in dd/mm/yyyy format. HIGH, observed in the first 8 MB. (https://data.gov.ro/dataset/firme-04-11-2026)
- [corrected] VER_CAEN codes are 0=1998, 1=2003, 2=Rev.2/2008, 3=Rev.3/2025; museums are 9102 in Rev.2 and 9121 in Rev.3; libraries are 9101 vs 9111 => The version codes and the museum and library codes are confirmed in N_VERSIUNE_CAEN and N_CAEN. Two additions. First, the same 4-digit code can mean different things in different versions: 9111 is 'Activități ale organizațiilor economice și patronale' in versions 0 and 1, but 'Activități ale bibliotecilor' in version 3. Always key on (code, version). Second, the section letters changed in Rev.3: 8510 moved from P to Q and 91xx/93xx from R to S. HIGH. (https://data.gov.ro/dataset/nomenclatoare-04-11-2026)
- [corrected] MF 'Situații financiare 2025': WEB_ONG_AN2025 has 61,367 NGO statements with CAEN plus CAENO, revenue and staff; WEB_UU_AN2025 gives main CAEN, employees and turnover => The count of 61,367 and all the CAENO counts are confirmed exactly (9312=4,854; 9319=3,889; 9499=27,946; 9311=398). Format corrections: the files are COMMA-delimited and contain no name column, only CUI, so you must join to the MF taxpayer file by CUI. In ONG, staff is i45 (non-profit) plus i46 (economic) and total revenue is i38. The descriptor labels still say '31.12.2024', a template carry-over. WEB_UU columns are CUI, CAEN, i1-i20, with i13 turnover and i20 average employees. Its CAEN drops leading zeros ('111' means 0111), so zero-pad. It has no version flag and mixes Rev.2 and Rev.3 codes (9102: 7 rows, 9121: 8 rows), so map both. WEB_UU covers only one filing format: add WEB_BL_BS_SL_AN2025 for large and medium firms. Measured main-CAEN counts in UU: 9329 = 6,592 (against 45,096 authorised), 5510 = 2,415 (against 11,028), 8510 = 347, 8891 = 818, 9312 = 62. HIGH. (https://data.gov.ro/dataset/situatii_financiare_2025)
- [corrected] MF 'Date de identificare plătitori iunie 2026' is two ~435 MB files encoded in WINDOWS-1250; 73% of part A has a phone => The June files (_a.csv/_b.csv) are Windows-1250, with 0xBA for ş. The dataset also carries newer July files published 23.07.2026 (date_identificare_platitori_2026_a_actualizat_iulie.txt and _b__actualizat_iulie.txt), and these are UTF-8 with BOM, mostly cedilla. Hard-coding cp1250 on them produces 'Ĺź' for ş. Use the July files and detect the encoding per file. TIP_UNITATE holds values like 'Sediu central', not an entity type, so classify NGOs and institutions by the DENUMIRE pattern. Other useful columns are COD_FISCAL_PARINTE, DATA_RADIERE and STARE (INREGISTRAT, SUSPENDARE ACTIVITATE, DIZOLVARE..., TRANSFER(SOSIRE), MODIFICARE PUBLICI). The phone rate is overstated. In a 9,405-row sample, 29% were '0' or '         0' placeholders, 20% were short pre-2002 numbers like '15353', and only 43% had 9 or more digits. Count only libphonenumber-valid numbers. HIGH, measured on a sample. (https://data.gov.ro/dataset/date_de_identificare_platitori_actualizate_iunie_2026)
- [corrected] Registrul Național ONG: 129,052 associations, latest file 06.07.2026, no CIF, persons, email or web; free-text purpose fields; cedilla in 61.8k rows against 4.3k comma; '_x000D_' artefacts => The row count, fields and the absence of CIF and persons are confirmed. Starea actuala: blank 120,310, radiata 5,624, in lichidare 1,955, dizolvata 1,163. Blank does NOT mean active, because many dormant associations were never struck off, so cross-check STARE in the MF file and filings in WEB_ONG. Diacritics measured over all columns: cedilla 64,935 rows, comma 4,535. '_x000D_' appears in 2,641 rows, including leading '_x000D_\n' runs inside Denumire. The purpose text also has typing or OCR errors such as 'Iui' for 'lui', 'comunitălor', 'srijinirea' and dropped ț, so prefilter on ASCII folds with fuzzy matching. Updates were roughly weekly or biweekly until 06.07.2026 and nothing has been published since, so the data is about 4.5 months stale. HIGH. (https://data.gov.ro/dataset/registrul-national-ong-2026)
- [corrected] SIIIR 'Rețea școlară 2025-2026': 18,022 units, 7,067 PJ; email in every PJ; yahoo.com 55.9%, gmail 14.8%; no director, no website => The counts, fields and email shares are confirmed exactly (yahoo.com 3,948 = 55.9%; gmail 1,044 = 14.8%; yahoo.ro 2.0%; the ISJ domains as listed). However, the 7,067 PJ include about 185 non-target bodies, identified by 'Tip unitate': 42 Inspectorat școlar județean, 42 Casa corpului didactic, 42 CJRAE, 42 Centru Județean de Excelență, 16 'Comisie universități' and 1 ministry. About 6.9k PJ are real school targets. Counts by Tip unitate: Club sportiv şcolar 66 PJ (127 units), Clubul copiilor 48 PJ (166 units), Palatul copiilor 42 PJ. There are 1,117 private PJ. The short names never use 'LT'. They use 'LIC TEH'/'LIC. TEHN.' for Tehnologic and 'LIC TEORETIC'/'LIC. TEOR.' for Teoretic, 'S08' for gimnazială, 'S04' for primară, and 'GPN NR.1'/'GRĂD. P.N.'/'GRĂD.PR.NORMAL'. Do not expand 'LT'; it is ambiguous between Teoretic and Tehnologic. Use 'Denumire lunga unitate'. HIGH. (https://data.gov.ro/dataset/retea-scolara-2025-2026)
- [corrected] EuroEval Romanian: 283 models; GLM-5.3-Flash few-shot rank 1 (1.20); Gemini 3.7 Flash 1.33; RONEC NER scores; GLM zero-shot parse failures 91/49/7; Mistral Small strong at reading comprehension (76.9) but weak at knowledge (60.2) and Winogrande (47.8); all entries are val runs => All the cited ranks, scores and failure counts are confirmed from the site's data chunk. Corrections: the Mistral-Small-3.2-24B entry is a full run with no 'val' suffix, not a validation run. GLM-5.3-Flash is listed at about 321B parameters, so it is not small, but OpenRouter z-ai/glm-5.3-flash costs $0.12 per million input tokens and $0.38 per million output ($0.023/$0.068 on batch), so it is still the cheapest top performer. The leaderboard's 'deepseek/deepseek-flash' (release date 2026-09-10) cannot be mapped with certainty to an OpenRouter id (deepseek-v4-flash-0731, deepseek-v4.1-flash-1017, deepseek-v4.1-flash), so verify the alias before treating it as 'V4.1 Flash'. Hungarian: GLM few-shot and Gemini 3.7 Flash share rank 1, but Gemini has the better score (1.36 against 1.41). GLM zero-shot falls to rank 5 (1.66) with Szeged NER 70.1 against 85.1 few-shot, so few-shot is mandatory for Hungarian too. HIGH. (https://euroeval.com/leaderboards/romanian)
- [corrected] zilesinopti.ro event pages carry JSON-LD Event with a location Place (name, url, address, geo) and organizer null; robots.txt blocks AIWebIndex => Confirmed on 4 events, and the AIWebIndex block is dated 2026-11-24 in robots.txt. Three caveats. location.url points to zilesinopti's own /locuri/<slug>/ page, not the venue's website. Names contain HTML entities ('&#8211;'), so unescape them. Geo can be wrong: 'Casa de Cultură a Studentilor Alba' in Alba Iulia is given as 45.445,23.412, about 70 km off, so geocode from the address. iabilet was also confirmed: organizer is null and venue names are space-padded (' Cinema Dacia '). HIGH. (https://zilesinopti.ro/evenimente/academia-de-craciun-family-fest/)
- [corrected] UTF-8-read-as-1252 mojibake: 'È™' is ș and 'Èš' is ț => 'Èš' is capital Ț (U+021A). Lowercase ț is 'È›', and Ș is 'È˜'. The cedilla forms are ş='ÅŸ', ţ='Å£', Ş='Åž'; the others are ă='Äƒ', Ă='Ä‚', â='Ã¢', î='Ã®', Î='ÃŽ'. There is a third family the research missed, UTF-8 read as Windows-1250: ş='Ĺź', ţ='ĹŁ', ș='Č™', ț='Č›', î='Ă®', â='Ă˘'. This is exactly what happens if cp1250 is forced on the July MF files. There is also a collision: 'Ã' means Ă in the cp1250-as-1252 family but begins â/î in the UTF-8-as-1252 family, so run ftfy first and apply the single-character º/ª/þ/Þ/ã/Ã map only to files detected as cp1250. Also map ǎ/Ǎ (U+01CE/U+01CD, a with caron) to ă/Ă; it was seen live on iabilet ('Crǎciunul'). HIGH, computed. (https://www.iabilet.ro/bilete-cum-a-furat-grinch-craciunul-130030/)
- [corrected] Directors' asset declarations are a possible extra name source (medium confidence) => Law 176/2010 covers people in leadership and control posts in state education units, and declarations are published on the ANI public portal (declaratii.integritate.eu), which can be searched by institution. That makes it a usable name source for public schools, museums and libraries. MEDIUM-HIGH. Whether a school must also repost them on its own website is not settled; only a draft procedure says so. (https://www.edu.ro/declaratii-avere-interese)
- [unverifiable] Registrul Sportiv is held by the Ministry of Sport (sport.gov.ro) with no open download => sport.gov.ro, mts.ro and ans.gov.ro all return a 'Verifying your browser' 503 challenge. Federation statutes from 2025-26 refer to the 'Registrul Sportiv al Agenției Naționale pentru Sport' (ANS), so the holder may now be ANS. Use national federation and county-association lists of affiliated clubs (FRF/AJF, handball, basketball) as a proxy. LOW-MEDIUM. (https://frmd.ro/wp-content/uploads/2026/01/Statut-FRMd-2025.pdf)
- [unverifiable] OSM counts (shop=mall 256, amenity=kindergarten 1,462, etc.) => overpass-api.de returned 406 and z.overpass-api.de returned non-JSON from my host. Counts not re-checked. (https://z.overpass-api.de/api/interpreter)
confirmed: 7/22

### VERIFICATION — missed
- PFA/II/IF (F-prefixed, about 477k active) have NO rows in OD_REPREZENTANTI_LEGALI. The owner's name is embedded in DENUMIRE ('SURNAME GIVEN PF/PFA/II/ÎNTREPRINDERE INDIVIDUALĂ'), so parse it from there for small play-centre and animator businesses.
- OD_FIRME.CUI contains 13-digit CNPs for some PF entries. This is sensitive personal data and must be dropped at ingest along with DATA_NASTERE.
- MF taxpayer July 2026 update files (UTF-8) supersede the June Windows-1250 files. Detect the encoding per file.
- CAEN codes collide across versions (9111 means business organisations in v0/v1 and libraries in v3). The MF financials CAEN has no version flag and drops leading zeros.
- WEB_BL_BS_SL_AN2025 (large and medium firms) must be loaded alongside WEB_UU_AN2025, or main-CAEN filtering misses the biggest hotels, malls and chains.
- Both MF financials files are comma-delimited and name-less (CUI only). Names come from the MF taxpayer file or ONRC.
- The SIIIR PJ list includes about 185 non-school bodies (ISJ, CCD, CJRAE, excellence centres, university commissions). Filter on 'Tip unitate'.
- ANI asset-declaration portal as a director-name source for public institutions.
- NGO register 'blank status' is not equal to active. Cross-check with MF STARE or WEB_ONG filings. The register has not been updated since 06.07.2026.
- zilesinopti geo is occasionally wrong, and location.url is a zilesinopti page, not the venue website.
- ǎ (a with caron, U+01CE) used in place of ă in live ticketing text.
- UTF-8-read-as-cp1250 mojibake family ('Ĺź', 'Č™', 'Ă®').
- Lexicon false positives on public sites: 'program' (opening hours, and 'Grădinița cu program prelungit/normal' inside the org name itself), 'concurs' (job competitions, including the 2026 director competition on every school site), 'înscrieri' (school enrolment), 'copiile'/'copiilor' (inflections of copie = copy), 'atelier auto/mecanic/de croitorie', and 'ateliere școlare' (vocational workshops).
- Missing core RO kids terms: 'serbare/serbări' (kindergarten and school shows), the plural forms 'locuri/zone/spații de joacă', 'Școală după școală' (official extended-day programme), 'teatru de animație', 'activități extracurriculare', 'cerc/cercuri' (children's palaces), 'prichindei/pitici', and 'Paști' (the commonly used spelling next to 'Paște').
- Hungarian: 'családi ház' (detached house, a huge real-estate false positive), 'családi pótlék', 'gyermekorvos'; married-name '-né' forms (Kovácsné Szabó Anna, Kovács Istvánné) for name matching; Hungarian weekday names.
- GLM-5.3-Flash is about 321B parameters. It is cheap on OpenRouter ($0.12/$0.38 per million tokens), but self-hosting is not small. The DeepSeek leaderboard-to-OpenRouter model alias is unresolved.
- National sports federations and county football associations publish affiliated-club lists, which are a better proxy than the inaccessible Registrul Sportiv.

### VERIFICATION — lexicon/persona fixes (native review)
MATCHING-RULE FIXES
- Do not use free-suffix stems on 'copi'. It catches copie, copiere and copiator. Use the explicit forms copil*, copii, copiii and copiilor.
- 'copiilor' is ALSO the genitive plural of copie (copy), as in 'legalizarea copiilor'. 'copiile' always means copies (children is 'copiii'). So treat 'copiile' as NEG. Count 'copii'/'copiilor' as AUD only when no copy-context term occurs within 3 tokens.
- Allow inflection on EVERY token of a multi-word phrase, not only the last. Example: loc\w* de joac\w* must match 'locuri de joacă'; also zon\w* de joac\w* and spați\w* de joac\w*.

[ro] AUD
- Add: prichindei, pitici/piticii, 'grupa mică/mijlocie/mare' (kindergarten groups), sugari, școlarii, 'copii și tineri', 'copii cu vârsta (cuprinsă) între', 'categoria de vârstă', '3+'/'6+' age tags.
- Demote to weak: 'elevi/elevilor' (on every school page) and 'juniori' (mostly sports age categories).

[ro] ACT
- Add: serbare/serbarea/serbări/serbărilor ('serbarea de Crăciun', 'serbare de sfârșit de an'); 'Școală după școală' / 'Școala după școală' / SDS (the official extended-day programme); 'teatru de animație' (the official name of puppet theatres); 'activități extracurriculare'/extracurriculare; 'cerc/cercul/cercuri' (Palatul Copiilor clubs, e.g. 'cercul de robotică'); șezătoare; basm/basme; 'lectură cu voce tare'.
- Add: 'atelier de modelaj/ceramică/olărit/robotică/origami/bricolaj/gătit', 'experimente', 'tur ghidat', 'zilele comunei', 'Ziua Internațională a Copilului'.
- Add: Paști (the common spelling alongside Paște), 'Moș Crăciun vine la...', 'Crăciunul copiilor', 'party'/'petreceri tematice', 'zile de naștere' (plural), aniversări.
- Add play centres: 'centru de joacă', 'locuri de joacă', 'piscină cu bile', trambuline, tobogan, labirint.
- Add 'after-school' and afterschool as variants of 'after school'.

[ro] STRONG
- Add: 'serbare(a) copiilor', 'spectacole pentru copii și părinți', 'activități pentru copii și părinți', 'evenimente pentru familii', 'atelier(e) pentru copii și părinți', 'animatori pentru copii', 'petrecere/petreceri pentru copii', 'teatru de păpuși pentru copii', 'Școală după școală'.
- Demote 'ateliere educaționale' and 'educație muzeală' to ACT-strong only in a museum context. They are often aimed at school groups, not families, so they are not a family signal by themselves.

[ro] NEG (high-volume false positives the list missed)
- 'program' as opening hours: 'program de lucru', 'program cu publicul', 'program de funcționare', 'program de audiențe', 'program de vizitare', 'programul instituției'. Also the org name itself: 'Grădinița cu program prelungit/normal/săptămânal', GPP, GPN.
- 'concurs' as recruitment: 'concurs pentru ocuparea', 'concurs de ocupare', 'scoate la concurs', 'concurs de recrutare', 'concurs director/directori' (every school site in Nov-Dec 2026). Also 'concurs de titularizare'.
- Enrolment: 'înscrierea în clasa pregătitoare', 'înscrieri în învățământul primar/preșcolar', 'înscrieri la grădiniță', 'reînscriere', 'cerere de înscriere'.
- Copies: 'copiile', 'copii certificate', 'copii simple', 'copia actului/certificatului/cărții de identitate', 'în copie', 'copii ale', 'copiilor de pe'. Existing: xerox, legalizate, conforme, 'după acte', 'de pe'.
- Atelier non-kids: 'atelier auto', 'atelier mecanic', 'atelier service', 'atelier de reparații', 'atelier de croitorie', 'ateliere școlare' (vocational workshops at licee tehnologice).
- Welfare and benefits: 'tichete sociale', 'tichete de creșă', 'stimulent educațional', 'burse sociale', 'copii aflați în dificultate', 'centru de zi' (DGASPC; weak NEG).
- Legal: divorț, partaj, succesiune.
- Hotel pricing: 'copiii sub X ani', 'copiii până la X ani beneficiază de gratuitate', 'family room'/'cameră family' (hotel).
- Remove nothing from the existing NEG list; all existing entries are valid.
- Universal-programme down-weight: add 'Ziua Educației' (5 Oct), 'Ziua Culturii Naționale' (15 Jan), 'Ziua Școlii', and 'serbarea de sfârșit de an școlar' (school context) to the 0.5-weight list alongside 'Școala altfel' and 'Săptămâna verde'.

ASCII additions
- serbare, serbari, 'scoala dupa scoala', 'teatru de animatie', 'locuri de joaca', 'zone de joaca', extracurriculare, extrascolare, Pasti.

[hu]
- AUD add: kisgyermekes, 'kisgyerekes családok', apróságok, 'gyerekeknek szóló', 'gyermekek számára', babák, 'baba-mama'.
- ACT add: táncház (very common family event in Transylvania), gyerekszínház/gyermekszínház, ünnepség, alkotóház, olvasótábor, játszótér, foglalkozások (plural), 'szülinapi zsúr'.
- NEG add: 'családi ház' (detached house; a huge false positive), 'családi pótlék', 'családi vállalkozás', 'családi panzió', gyermekorvos, gyermekgondozási (benefit).
- Hungarian weekdays for date parsing: hétfő, kedd, szerda, csütörtök, péntek, szombat, vasárnap.

MOJIBAKE AUDIT FORMS
- Correct 'Èš' to ț → 'È›' ('Èš' is Ț).
- Add the UTF-8-as-cp1250 family: 'activitÄ\u0083Č›i'-style, plus 'Ĺź'=ş, 'ĹŁ'=ţ, 'Č™'=ș.
- Add the ǎ→ă map.

PERSONA TITLES (native corrections)
- Women: in practice Romanian uses 'manager' and 'specialist' for women. 'manageră' and 'specialistă' are rare or colloquial, so drop them as search terms. 'directoare', 'președintă', 'coordonatoare', 'muzeografă' and 'bibliotecară' are fine. Also match articulated forms: directorul/directoarea, președintele/președinta, managerul.
- Satellite (AR) kindergartens: replace 'educatoare coordonatoare' with 'coordonator de structură' / 'responsabil de structură' / 'profesor coordonator structură'. Note that 'educatoare' is officially 'profesor pentru învățământul preșcolar' (abbreviated 'prof. înv. preșc.').
- Cămin cultural: add 'șef cămin cultural', 'administrator cămin cultural' (a very frequent actual post) and 'responsabil cămin cultural'. Case de cultură / centre culturale: 'director' or 'manager'.
- Town halls (cities): 'șef serviciu cultură', 'Direcția/Serviciul Cultură, Sport, Turism', 'inspector de specialitate', 'consilier (cultură)'. County: 'președinte/președinta Consiliului Județean', vicepreședinte.
- Schools: keep 'consilier educativ' (the colloquial and long-standing title) plus 'coordonator pentru proiecte și programe educative școlare și extrașcolare', shortened to 'coordonator proiecte educative'. Mark 'consilier școlar' (school psychologist) and 'diriginte' as NOT targets.
- Children's palaces: 'profesor (coordonator) de cerc', 'cercul de … – prof. X'.
- Museums: add 'pedagog muzeal', 'Serviciul/Biroul/Compartimentul Educație (Pedagogie) Muzeală', 'șef secție'. 'muzeograf' is a job grade, not a role, so use it only as T2 when paired with educație. 'conservator' and 'restaurator' are NOT targets.
- Libraries: 'Secția pentru copii' / 'Secția Copii și Tineret' / 'Biblioteca pentru copii', 'șef secție', 'șef serviciu'. For communal libraries the single 'bibliotecar' IS the decision-maker (T1, not T2).
- NGOs: add 'secretar general' (federations). 'cenzor' and 'voluntar' are NOT decision-makers.
- Sports: add 'director tehnic', 'secretar club'. CSS and CSM municipal clubs are public bodies headed by a 'director'.
- Companies: drop 'asociat unic' as an ONRC open-data role. Add 'reprezentant al persoanei juridice' (the natural person behind a corporate administrator, key for mall SPVs). 'cofondator' is the DOOM spelling (also co-fondator). Add 'director de vânzări' and 'director comercial' (hotels), 'șef animație' and 'coordonator animație' (hotel kids clubs), 'shopping center manager'.
- PR: add 'responsabil/consilier relații publice', 'specialist comunicare', 'biroul de presă'.
- Honorifics to strip (add): 'prof. înv. preșc.', 'prof. înv. primar', 'înv.', 'ed.', 'drd.', 'lect. univ. dr.', 'pr. paroh', 'diac.', 'ÎPS', 'PS', 'PC', 'd-na', 'dna', 'dl', 'd-l'.
- Given-name aliases (add): Vasile/Vasilică, Constantin/Costel/Costică/Costin, Nicolae/Niculae/Nicu, Alexandru/Alex, Iosif/József, Ioan/János, Francisc/Ferenc, Gavril/Gábor, Ecaterina/Katalin, Elisabeta/Erzsébet, Elena/Ilona.
- Hungarian titles: write 'marketingvezető' as one word (keep 'marketing vezető' as a variant). Add intézményvezető, óvodavezető, iskolaigazgató, aligazgató, ügyvezető (company MD), alelnök, alpolgármester, művelődésszervező, 'művelődési ház igazgató'.
- Hungarian name handling: married '-né' forms (Kovácsné Szabó Anna; Kovács Istvánné). Strip '-né' for the surname key but keep it for display.

### VERIFICATION — revised summary
Most of the Romanian research held up when I checked it against the primary sources on 2026-11-25. The headline numbers matched, but several counts and file-format details were wrong enough to break the pipeline if built as written.

**What held up (high confidence, measured live):**
- **Registers and datasets:** ONRC open data (format, licence and role counts) and the ANAF v9 API (live test). I counted the SIIIR school network, NGO financials, NGO register and museums files myself and they matched.
- **Supporting facts:** the free Recom tier includes legal representatives, and the DataReportal and EuroEval figures match their sources. The school-director timeline (results 9 Dec 2026, new directors from 1 Jan 2027, over 7,800 posts) checks out. So does Law 506/2004, whose extension to legal persons is Art. 12(4). The ANAF limits of 100 CUIs per request and 1 request per second come from the official v9 doc, not just community docs.

**Corrections that change the design:**
1. **ONRC name coverage:** the claimed 90–97% is wrong. It is 99.6% of active companies (1.31M) but 0% of the 477k sole traders and family businesses. For those, the owner's name sits in the company name field. Overall it is 73% of 1.79M active firms. Join on the ONRC registration number, not the CUI. About 0.3% of administrators are companies, not people, so filter them out.
2. **ONRC company file:** the CUI column sometimes holds 13-digit personal ID numbers (CNP), which encode birth date. Drop them at ingest. Associates are not in the open data.
3. **CAEN codes:** the same code can mean different things across versions (9111 is employers' organisations in older versions and libraries in Rev.3), so always key on code plus version.
4. **MF financials files:** they are comma-delimited and have no names (CUI only). The company file drops leading zeros from CAEN and mixes Rev.2 and Rev.3 codes with no version flag. A second file for large and medium firms is needed. Filtering on main activity cuts play centres (9329) from 45k firms with the code merely authorised to 6.6k, and hotels (5510) from 11k to 2.4k.
5. **MF taxpayer file:** the June files are Windows-1250, but the newer July files are UTF-8, so detect encoding per file. The "73% have a phone" figure is too high. In a 9.4k-row sample only 43% had a usable number; the rest were "0" placeholders or old short numbers.
6. **School list:** about 185 of the 7,067 legal-person units are not schools (inspectorates, teacher centres and similar), leaving about 6.9k targets. Do not expand "LT" (Liceul Teoretic vs Tehnologic); use the long name.
7. **NGO register:** a blank status does not mean the NGO is active. The purpose text is noisy (typos, broken diacritics), and the register has not been updated since 6 July 2026.
8. **Broken diacritics:** "Èš" is capital Ț; lowercase ț is "È›". Two variants were missed: UTF-8 read as Windows-1250 ("Ĺź"), and ǎ used in place of ă on ticketing sites.
9. **Event sites:** zilesinopti's venue links point to its own pages, not the venue's website, and its coordinates can be about 70 km off, so geocode from the address. iabilet also gives no organiser.
10. **LLM choice:** GLM-5.3-Flash is a large model (about 321B parameters) but cheap on OpenRouter ($0.12/$0.38 per million tokens). Few-shot prompting is required for Hungarian as well as Romanian: zero-shot GLM falls from rank 1 to rank 5 there. The DeepSeek model on the leaderboard can't be reliably matched to an OpenRouter model id yet.

**Lexicon and job titles:** the research missed the biggest false positives:
- "program" as opening hours, and inside kindergarten names themselves;
- "concurs" as a job competition, on every school site during the director competition;
- "înscrieri" as school enrolment;
- "copiile"/"copiilor" meaning copies;
- car-repair and school-vocational "atelier".

It also missed core kids terms: "serbare", the plural "locuri de joacă", "Școală după școală" and "teatru de animație". On the Hungarian side, the key missing negative is "családi ház" (detached house). For job titles, women are usually still called "manager" and "specialist", so drop "manageră" and "specialistă" as search terms. The person running a satellite kindergarten is a "coordonator de structură". A communal library's single librarian is the decision-maker. The ANI asset-declaration portal is a usable source of names for public-institution heads.

**Not verified:**
- The OSM counts: the Overpass servers rejected my requests.
- The Registrul Sportiv: still behind a browser check. Sources suggest it may now be held by the national sport agency (ANS); federation lists of affiliated clubs are the practical stand-in.
- The CASIDRo fill rates. The director field exists, but the data dates from Dec 2021.