import type { CountryCode, IcpKey, PersonaKey } from "@/lib/types"
import type { TranslitLang } from "@/lib/translit"

/**
 * Fictional local-language content for the mock data source. Org names use generic institution
 * patterns with invented epithets; people and domains are invented. Quotes come with English
 * translations.
 */

export interface Gendered {
  m: string
  f: string
}

export type QuoteTheme =
  | "workshop"
  | "story"
  | "show"
  | "birthday"
  | "family_day"
  | "kids_club"
  | "camp"
  | "mall_event"
  | "hours"
  | "adult"
  | "menu"
  | "old"

export interface Quote {
  theme: QuoteTheme
  orig: string
  en: string
}

export interface City {
  name: string
  lat: number
  lng: number
}

export interface CountryContent {
  /** BCP-47 tag of local content. */
  lang: string
  translit?: TranslitLang
  cities: City[]
  firstNames: { m: string[]; f: string[] }
  lastNames: (string | Gendered)[]
  /** Fictional epithets used in quoted org names. */
  epithets: string[]
  streets: string[]
  /** Name templates per ICP; placeholders {city} and {ep}. */
  orgTemplates: Partial<Record<IcpKey, string[]>>
  /** Latin-script templates for private venues in Cyrillic countries (RS). */
  latinTemplates?: Partial<Record<IcpKey, string[]>>
  legalForms: { public: string; private: string; ngo_club: string }
  titles: Partial<Record<PersonaKey, Gendered>>
  roleMailboxes: string[]
  freemail: string[]
  tld: string
  phone: { prefix: string; areas: string[] }
  paths: { events: string; contact: string; about: string; team: string }
  quotes: Quote[]
}

const COMMON_FREEMAIL = ["gmail.com", "gmail.com", "gmail.com", "yahoo.com", "hotmail.com", "outlook.com"]

export const CONTENT: Record<CountryCode, CountryContent> = {
  RS: {
    lang: "sr-Cyrl",
    translit: "sr",
    cities: [
      { name: "Чачак", lat: 43.891, lng: 20.35 },
      { name: "Краљево", lat: 43.725, lng: 20.689 },
      { name: "Ваљево", lat: 44.275, lng: 19.898 },
      { name: "Шабац", lat: 44.749, lng: 19.69 },
      { name: "Пирот", lat: 43.153, lng: 22.586 },
      { name: "Зајечар", lat: 43.904, lng: 22.264 },
      { name: "Лесковац", lat: 42.998, lng: 21.946 },
      { name: "Ужице", lat: 43.858, lng: 19.848 },
      { name: "Сомбор", lat: 45.774, lng: 19.112 },
      { name: "Крушевац", lat: 43.58, lng: 21.334 },
      { name: "Смедерево", lat: 44.666, lng: 20.928 },
      { name: "Вршац", lat: 45.12, lng: 21.303 },
      { name: "Јагодина", lat: 43.977, lng: 21.261 },
      { name: "Панчево", lat: 44.871, lng: 20.64 },
      { name: "Нови Сад", lat: 45.267, lng: 19.833 },
      { name: "Ниш", lat: 43.32, lng: 21.896 },
      { name: "Крагујевац", lat: 44.012, lng: 20.911 },
      { name: "Суботица", lat: 46.1, lng: 19.665 },
      { name: "Зрењанин", lat: 45.381, lng: 20.391 },
      { name: "Београд", lat: 44.787, lng: 20.457 },
    ],
    firstNames: {
      m: ["Марко", "Никола", "Душан", "Милош", "Ненад", "Зоран", "Драган", "Владимир", "Бојан", "Горан"],
      f: ["Јелена", "Марија", "Ана", "Милица", "Драгана", "Снежана", "Ивана", "Тијана", "Јована", "Светлана"],
    },
    lastNames: ["Петровић", "Јовановић", "Николић", "Марковић", "Ђорђевић", "Стојановић", "Илић", "Павловић", "Станковић", "Тодоровић", "Ракић", "Миленковић"],
    epithets: ["Сунцокрет", "Звончица", "Мали принц", "Ластавица", "Бамби", "Шаренило", "Детелина", "Видик", "Искра", "Коцкица", "Жар", "Светионик"],
    streets: ["Улица кнеза Милоша", "Булевар ослобођења", "Његошева", "Улица војводе Мишића", "Карађорђева", "Трг слободе"],
    orgTemplates: {
      museum: ["Завичајни музеј {city}", "Музеј играчака „{ep}“ {city}", "Галерија „{ep}“ {city}", "Народни музеј {city}", "Музеј детињства „{ep}“"],
      cultural_centre: ["Дом културе {city}", "Културни центар {city}", "Центар за културу „{ep}“ {city}", "Дечји културни центар „{ep}“ {city}", "Установа културе „{ep}“"],
      library: ["Народна библиотека {city}", "Градска библиотека „{ep}“ {city}", "Библиотека „{ep}“ {city}"],
      kindergarten: ["Предшколска установа „{ep}“ {city}"],
      sports_club: ["Спортски клуб „{ep}“ {city}"],
    },
    latinTemplates: {
      play_centre: ["Igraonica {ep}", "Rođendaonica {ep} {city}", "Kids Club {ep}", "Play centar {ep} {city}"],
      shopping_mall: ["TC {ep} {city}"],
    },
    legalForms: { public: "установа", private: "d.o.o.", ngo_club: "удружење" },
    titles: {
      head: { m: "директор", f: "директорка" },
      deputy_head: { m: "заменик директора", f: "заменица директора" },
      marketing_pr: { m: "менаџер маркетинга", f: "менаџерка маркетинга" },
      program_events: { m: "уредник програма", f: "уредница програма" },
      museum_educator: { m: "музејски педагог", f: "музејски педагог" },
      children_librarian: { m: "библиотекар дечјег одељења", f: "библиотекарка дечјег одељења" },
      owner: { m: "vlasnik", f: "vlasnica" },
      playroom_manager: { m: "menadžer igraonice", f: "menadžerka igraonice" },
      mall_manager: { m: "upravnik tržnog centra", f: "upravnica tržnog centra" },
    },
    roleMailboxes: ["info", "kontakt", "office", "sekretarijat"],
    freemail: [...COMMON_FREEMAIL, "eunet.rs"],
    tld: "rs",
    phone: { prefix: "+381", areas: ["32", "36", "14", "15", "10", "19", "16", "31", "25", "37", "11", "21", "18", "34"] },
    paths: { events: "dogadjaji", contact: "kontakt", about: "o-nama", team: "zaposleni" },
    quotes: [
      { theme: "workshop", orig: "Креативне радионице за децу од 5 до 10 година сваке суботе у 11 часова. Улаз је слободан, уз обавезну пријаву.", en: "Creative workshops for children aged 5 to 10 every Saturday at 11 am. Admission is free; registration required." },
      { theme: "story", orig: "Час приче за децу од 3 до 6 година сваког уторка у 17 часова на дечјем одељењу.", en: "Story hour for children aged 3 to 6 every Tuesday at 5 pm in the children's department." },
      { theme: "show", orig: "Луткарска представа за најмлађе у недељу у 11 часова у великој сали.", en: "Puppet show for the youngest audience on Sunday at 11 am in the main hall." },
      { theme: "family_day", orig: "Породична недеља: радионице за децу и родитеље, лов на благо и луткарска представа. Улаз слободан.", en: "Family Sunday: workshops for children and parents, a treasure hunt and a puppet show. Free entry." },
      { theme: "camp", orig: "Летњи дневни камп за ђаке основних школа: две недеље ликовних, научних и спортских активности.", en: "Summer day camp for primary-school pupils: two weeks of art, science and sports activities." },
      { theme: "hours", orig: "Радно време читаонице: радним данима од 8 до 20 часова, суботом од 8 до 14 часова.", en: "Reading room opening hours: weekdays 8 am to 8 pm, Saturdays 8 am to 2 pm." },
      { theme: "adult", orig: "Циклус предавања о завичајној историји за одрасле, четвртком у 19 часова.", en: "Lecture series on local history for adults, Thursdays at 7 pm." },
      { theme: "old", orig: "Фотографије са новогодишње приредбе за децу.", en: "Photos from the children's New Year show." },
      { theme: "birthday", orig: "Organizujemo dečje rođendane uz animatore, igre i salu za proslave za do 25 dece.", en: "We organise children's birthday parties with animators, games and a party room for up to 25 kids." },
    ],
  },

  HR: {
    lang: "hr",
    cities: [
      { name: "Zadar", lat: 44.119, lng: 15.231 },
      { name: "Split", lat: 43.508, lng: 16.44 },
      { name: "Rijeka", lat: 45.327, lng: 14.442 },
      { name: "Osijek", lat: 45.554, lng: 18.695 },
      { name: "Pula", lat: 44.866, lng: 13.849 },
      { name: "Varaždin", lat: 46.304, lng: 16.338 },
      { name: "Šibenik", lat: 43.735, lng: 15.889 },
      { name: "Karlovac", lat: 45.487, lng: 15.548 },
      { name: "Dubrovnik", lat: 42.65, lng: 18.094 },
      { name: "Slavonski Brod", lat: 45.16, lng: 18.016 },
      { name: "Čakovec", lat: 46.384, lng: 16.433 },
      { name: "Vukovar", lat: 45.351, lng: 19.002 },
      { name: "Koprivnica", lat: 46.163, lng: 16.833 },
      { name: "Zagreb", lat: 45.815, lng: 15.982 },
      { name: "Sisak", lat: 45.466, lng: 16.378 },
    ],
    firstNames: {
      m: ["Ivan", "Marko", "Tomislav", "Luka", "Josip", "Ante", "Davor", "Krešimir", "Mario", "Hrvoje"],
      f: ["Ivana", "Ana", "Petra", "Maja", "Martina", "Katarina", "Lucija", "Marija", "Nikolina", "Sanja"],
    },
    lastNames: ["Horvat", "Kovačević", "Babić", "Marić", "Jurić", "Novak", "Kovačić", "Knežević", "Vuković", "Perić", "Matić", "Šarić"],
    epithets: ["Maslačak", "Tratinčica", "Vjeverica", "Zvjezdica", "Iskrica", "Bubamara", "Leptirić", "Pahuljica", "Galeb", "Svjetionik", "Lavanda", "Bura"],
    streets: ["Ulica kralja Tomislava", "Trg bana Jelačića", "Ulica Ivana Gundulića", "Obala kneza Branimira", "Ulica Matije Gupca", "Korzo"],
    orgTemplates: {
      library: ["Gradska knjižnica {city}", "Knjižnica i čitaonica „{ep}“ {city}", "Narodna knjižnica „{ep}“ {city}", "Dječja knjižnica „{ep}“ {city}"],
      museum: ["Gradski muzej {city}", "Muzej djetinjstva „{ep}“ {city}", "Galerija „{ep}“ {city}", "Zavičajni muzej {city}", "Muzej igračaka „{ep}“"],
      cultural_centre: ["Pučko otvoreno učilište {city}", "Centar za kulturu {city}", "Dom kulture „{ep}“ {city}"],
      kindergarten: ["Dječji vrtić „{ep}“ {city}"],
      ngo_association: ["Udruga roditelja „{ep}“ {city}"],
    },
    legalForms: { public: "ustanova", private: "d.o.o.", ngo_club: "udruga" },
    titles: {
      head: { m: "ravnatelj", f: "ravnateljica" },
      deputy_head: { m: "zamjenik ravnatelja", f: "zamjenica ravnatelja" },
      marketing_pr: { m: "voditelj marketinga", f: "voditeljica marketinga" },
      program_events: { m: "voditelj programa", f: "voditeljica programa" },
      museum_educator: { m: "muzejski pedagog", f: "muzejska pedagoginja" },
      children_librarian: { m: "dječji knjižničar", f: "dječja knjižničarka" },
      school_pedagogue: { m: "stručni suradnik pedagog", f: "stručna suradnica pedagoginja" },
      association_head: { m: "predsjednik udruge", f: "predsjednica udruge" },
    },
    roleMailboxes: ["info", "ured", "tajnistvo", "knjiznica"],
    freemail: [...COMMON_FREEMAIL, "net.hr", "t-com.hr"],
    tld: "hr",
    phone: { prefix: "+385", areas: ["23", "21", "51", "31", "52", "42", "22", "47", "20", "35", "40", "32", "48", "1", "44"] },
    paths: { events: "dogadanja", contact: "kontakt", about: "o-nama", team: "djelatnici" },
    quotes: [
      { theme: "workshop", orig: "Kreativne radionice za djecu od 5 do 10 godina svake subote u 11 sati. Ulaz je slobodan, uz obaveznu prijavu.", en: "Creative workshops for children aged 5 to 10 every Saturday at 11 am. Admission is free; registration required." },
      { theme: "story", orig: "Sat priča za djecu od 3 do 6 godina svakog utorka u 17 sati na dječjem odjelu.", en: "Story hour for children aged 3 to 6 every Tuesday at 5 pm in the children's department." },
      { theme: "show", orig: "Lutkarska predstava za najmlađe u nedjelju u 11 sati u velikoj dvorani.", en: "Puppet show for the youngest audience on Sunday at 11 am in the main hall." },
      { theme: "family_day", orig: "Obiteljska nedjelja u muzeju: radionice za djecu i roditelje, potraga za blagom i lutkarska predstava. Ulaz slobodan.", en: "Family Sunday at the museum: workshops for children and parents, a treasure hunt and a puppet show. Free entry." },
      { theme: "camp", orig: "Ljetni dnevni kamp za osnovnoškolce: dva tjedna likovnih, znanstvenih i sportskih aktivnosti.", en: "Summer day camp for primary-school pupils: two weeks of art, science and sports activities." },
      { theme: "hours", orig: "Radno vrijeme čitaonice: radnim danom od 8 do 20 sati, subotom od 8 do 14 sati.", en: "Reading room opening hours: weekdays 8 am to 8 pm, Saturdays 8 am to 2 pm." },
      { theme: "adult", orig: "Ciklus predavanja o zavičajnoj povijesti za odrasle, četvrtkom u 19 sati.", en: "Lecture series on local history for adults, Thursdays at 7 pm." },
      { theme: "old", orig: "Fotografije s božićne priredbe za djecu.", en: "Photos from the children's Christmas show." },
    ],
  },

  BA: {
    lang: "bs",
    cities: [
      { name: "Sarajevo", lat: 43.856, lng: 18.413 },
      { name: "Tuzla", lat: 44.538, lng: 18.676 },
      { name: "Zenica", lat: 44.203, lng: 17.908 },
      { name: "Mostar", lat: 43.343, lng: 17.808 },
      { name: "Bihać", lat: 44.817, lng: 15.871 },
      { name: "Brčko", lat: 44.872, lng: 18.809 },
      { name: "Travnik", lat: 44.226, lng: 17.666 },
      { name: "Bijeljina", lat: 44.757, lng: 19.216 },
    ],
    firstNames: {
      m: ["Emir", "Adnan", "Haris", "Kenan", "Mirza", "Damir", "Amar"],
      f: ["Amra", "Lejla", "Selma", "Aida", "Emina", "Jasmina", "Merima"],
    },
    lastNames: ["Hodžić", "Begić", "Delić", "Mehić", "Hadžić", "Kovačević", "Salihović", "Mujić", "Omerović"],
    epithets: ["Zvjezdica", "Bambi", "Lastavica", "Sunce", "Kockica", "Leptir", "Duga", "Osmijeh"],
    streets: ["Ulica Maršala Tita", "Ferhadija", "Zelenih beretki", "Titova"],
    orgTemplates: {
      play_centre: ["Igraonica „{ep}“ {city}", "Kids centar {ep}", "Rođendaonica {ep} {city}"],
      sports_club: ["Sportski klub „{ep}“ {city}", "Plivački klub {ep} {city}"],
      cultural_centre: ["Dom mladih {city}", "Kulturni centar {city}", "Centar za kulturu „{ep}“"],
      library: ["Gradska biblioteka {city}", "Dječija biblioteka „{ep}“ {city}"],
    },
    legalForms: { public: "ustanova", private: "d.o.o.", ngo_club: "udruženje" },
    titles: {
      head: { m: "direktor", f: "direktorica" },
      owner: { m: "vlasnik", f: "vlasnica" },
      marketing_pr: { m: "menadžer marketinga", f: "menadžerica marketinga" },
      program_events: { m: "koordinator programa", f: "koordinatorica programa" },
      association_head: { m: "predsjednik", f: "predsjednica" },
    },
    roleMailboxes: ["info", "kontakt"],
    freemail: [...COMMON_FREEMAIL, "bih.net.ba"],
    tld: "ba",
    phone: { prefix: "+387", areas: ["33", "35", "32", "36", "37", "49", "30", "55"] },
    paths: { events: "dogadjaji", contact: "kontakt", about: "o-nama", team: "tim" },
    quotes: [
      { theme: "workshop", orig: "Kreativne radionice za djecu od 5 do 10 godina svake subote u 11 sati.", en: "Creative workshops for children aged 5 to 10 every Saturday at 11 am." },
      { theme: "birthday", orig: "Organizujemo dječije rođendane uz animatore i igre za do 25 djece.", en: "We organise children's birthday parties with animators and games for up to 25 kids." },
      { theme: "hours", orig: "Radno vrijeme: radnim danima od 8 do 16 sati.", en: "Opening hours: weekdays 8 am to 4 pm." },
    ],
  },

  ME: {
    lang: "cnr",
    cities: [
      { name: "Budva", lat: 42.289, lng: 18.843 },
      { name: "Kotor", lat: 42.425, lng: 18.771 },
      { name: "Herceg Novi", lat: 42.453, lng: 18.531 },
      { name: "Bar", lat: 42.093, lng: 19.1 },
      { name: "Ulcinj", lat: 41.929, lng: 19.224 },
      { name: "Tivat", lat: 42.435, lng: 18.696 },
      { name: "Petrovac", lat: 42.206, lng: 18.942 },
      { name: "Podgorica", lat: 42.441, lng: 19.263 },
    ],
    firstNames: {
      m: ["Nikola", "Stefan", "Vuk", "Milan", "Luka", "Dejan", "Marko"],
      f: ["Jovana", "Milena", "Ivana", "Tamara", "Marija", "Danijela", "Sara"],
    },
    lastNames: ["Vujović", "Radović", "Popović", "Raičević", "Bulatović", "Vuksanović", "Perović", "Šćekić", "Lakić", "Kaluđerović"],
    epithets: ["Azur", "Mediteran", "Maestral", "Lavanda", "Galeb", "Palma", "Bonaca", "Morska zvijezda", "Mimoza", "Kamelija", "Oliva", "Sidro"],
    streets: ["Jadranski put", "Slovenska obala", "Šetalište Pet Danica", "Njegoševa"],
    orgTemplates: {
      hotel: ["Hotel „{ep}“ {city}", "{ep} Resort & Spa", "Hotel {ep} {city}", "Family Hotel {ep}", "Apart-hotel „{ep}“ {city}"],
      play_centre: ["Igraonica „{ep}“ {city}"],
      cultural_centre: ["Kulturni centar {city}", "JU Centar za kulturu {city}"],
    },
    legalForms: { public: "JU", private: "d.o.o.", ngo_club: "NVO" },
    titles: {
      head: { m: "generalni direktor", f: "generalna direktorica" },
      marketing_pr: { m: "menadžer marketinga", f: "menadžerka marketinga" },
      program_events: { m: "event menadžer", f: "event menadžerka" },
      owner: { m: "vlasnik", f: "vlasnica" },
    },
    roleMailboxes: ["info", "reservations", "recepcija", "sales"],
    freemail: [...COMMON_FREEMAIL, "t-com.me"],
    tld: "me",
    phone: { prefix: "+382", areas: ["33", "32", "31", "30", "20"] },
    paths: { events: "kids-club", contact: "kontakt", about: "o-nama", team: "tim" },
    quotes: [
      { theme: "kids_club", orig: "Naš Mini klub prima djecu od 4 do 12 godina svakog dana od 10 do 12 i od 16 do 18 časova, uz animacioni program.", en: "Our Mini Club welcomes children aged 4 to 12 daily from 10:00 to 12:00 and 16:00 to 18:00, with an animation programme." },
      { theme: "birthday", orig: "Organizujemo dječije rođendane uz animatore, igre i salu za proslave za do 25 djece.", en: "We organise children's birthday parties with animators, games and a party room for up to 25 kids." },
      { theme: "family_day", orig: "Porodični vikend u hotelu: radionice za djecu, mini disko i predstava za cijelu porodicu.", en: "Family weekend at the hotel: workshops for children, a mini disco and a show for the whole family." },
      { theme: "camp", orig: "Ljetnji kamp za djecu na plaži: plivanje, igre i kreativne radionice tokom jula i avgusta.", en: "Summer beach camp for children: swimming, games and creative workshops through July and August." },
      { theme: "menu", orig: "U ponudi je dječiji meni; porodične sobe s pogledom na more.", en: "A kids' menu is available; family rooms with sea view." },
      { theme: "old", orig: "Fotografije sa novogodišnje proslave za djecu.", en: "Photos from the children's New Year party." },
    ],
  },

  MK: {
    lang: "mk",
    translit: "mk",
    cities: [
      { name: "Скопје", lat: 41.998, lng: 21.425 },
      { name: "Битола", lat: 41.031, lng: 21.335 },
      { name: "Охрид", lat: 41.117, lng: 20.801 },
      { name: "Куманово", lat: 42.132, lng: 21.714 },
      { name: "Прилеп", lat: 41.346, lng: 21.554 },
      { name: "Тетово", lat: 42.01, lng: 20.971 },
      { name: "Велес", lat: 41.715, lng: 21.775 },
      { name: "Штип", lat: 41.745, lng: 22.196 },
      { name: "Струмица", lat: 41.438, lng: 22.643 },
    ],
    firstNames: {
      m: ["Александар", "Никола", "Горан", "Дејан", "Стефан", "Бојан", "Зоран"],
      f: ["Ана", "Марија", "Елена", "Ивана", "Билјана", "Катерина", "Сања"],
    },
    lastNames: [
      { m: "Стојановски", f: "Стојановска" },
      { m: "Петровски", f: "Петровска" },
      { m: "Трајковски", f: "Трајковска" },
      { m: "Димитриевски", f: "Димитриевска" },
      { m: "Јованоски", f: "Јованоска" },
      { m: "Ристовски", f: "Ристовска" },
      { m: "Илиевски", f: "Илиевска" },
    ],
    epithets: ["Сонце", "Ѕвездичка", "Пеперутка", "Лале", "Бамби", "Виножито", "Капка", "Балон", "Мозаик", "Плоштад"],
    streets: ["Булевар Партизански одреди", "Улица Македонија", "Булевар Илинден", "Улица Димитрие Чуповски"],
    orgTemplates: {
      shopping_mall: ["Трговски центар „{ep}“ {city}", "ТЦ „{ep}“ {city}", "{ep} Мол {city}"],
      play_centre: ["Игротека „{ep}“ {city}", "Детски центар „{ep}“ {city}", "Роденденска сала „{ep}“", "Kids Zone {ep} {city}"],
    },
    legalForms: { public: "ЈУ", private: "ДООЕЛ", ngo_club: "здружение" },
    titles: {
      head: { m: "управител", f: "управителка" },
      mall_manager: { m: "менаџер на трговски центар", f: "менаџерка на трговски центар" },
      marketing_pr: { m: "менаџер за маркетинг", f: "менаџерка за маркетинг" },
      owner: { m: "сопственик", f: "сопственичка" },
      playroom_manager: { m: "менаџер на игротека", f: "менаџерка на игротека" },
      program_events: { m: "координатор на настани", f: "координаторка на настани" },
    },
    roleMailboxes: ["info", "kontakt", "marketing"],
    freemail: [...COMMON_FREEMAIL, "t-home.mk"],
    tld: "mk",
    phone: { prefix: "+389", areas: ["2", "47", "46", "31", "48", "44", "43", "32", "34"] },
    paths: { events: "nastani", contact: "kontakt", about: "za-nas", team: "tim" },
    quotes: [
      { theme: "birthday", orig: "Организираме детски родендени со аниматори, игри и сала за забави за најмногу 25 деца.", en: "We organise children's birthday parties with animators, games and a party room for up to 25 kids." },
      { theme: "mall_event", orig: "Детски викенд во центарот: цртање на лице, магионичарско шоу и натпревар во цртање на централниот плоштад.", en: "Kids' weekend at the centre: face painting, a magic show and a drawing contest on the central plaza." },
      { theme: "workshop", orig: "Креативни работилници за деца од 5 до 10 години секоја сабота во 11 часот. Влезот е бесплатен, со задолжителна пријава.", en: "Creative workshops for children aged 5 to 10 every Saturday at 11 am. Free entry; registration required." },
      { theme: "show", orig: "Куклена претстава за најмалите во недела во 11 часот.", en: "Puppet show for the youngest on Sunday at 11 am." },
      { theme: "hours", orig: "Работно време на центарот: секој ден од 10 до 22 часот.", en: "Centre opening hours: every day from 10 am to 10 pm." },
      { theme: "old", orig: "Фотографии од новогодишната забава за деца.", en: "Photos from the children's New Year party." },
    ],
  },

  SI: {
    lang: "sl",
    cities: [
      { name: "Ljubljana", lat: 46.056, lng: 14.506 },
      { name: "Maribor", lat: 46.554, lng: 15.646 },
      { name: "Celje", lat: 46.236, lng: 15.268 },
      { name: "Kranj", lat: 46.239, lng: 14.355 },
      { name: "Koper", lat: 45.548, lng: 13.73 },
      { name: "Novo mesto", lat: 45.804, lng: 15.169 },
      { name: "Velenje", lat: 46.359, lng: 15.111 },
      { name: "Ptuj", lat: 46.42, lng: 15.87 },
    ],
    firstNames: {
      m: ["Luka", "Matej", "Primož", "Rok", "Gregor", "Andrej", "Blaž"],
      f: ["Maja", "Nina", "Petra", "Tjaša", "Urška", "Mojca", "Katja"],
    },
    lastNames: ["Novak", "Horvat", "Kranjc", "Zupančič", "Kovačič", "Potočnik", "Mlakar", "Vidmar", "Golob"],
    epithets: ["Sonček", "Mavrica", "Pikapolonica", "Ciciban", "Zvezdica", "Metulj", "Kresnička"],
    streets: ["Slovenska cesta", "Prešernova ulica", "Trg svobode", "Cankarjeva ulica"],
    orgTemplates: {
      kindergarten: ["Vrtec {ep} {city}", "Zasebni vrtec „{ep}“"],
      sports_club: ["Športno društvo {ep} {city}", "Plavalni klub {ep}"],
      library: ["Mestna knjižnica {city}", "Knjižnica {ep}"],
    },
    legalForms: { public: "javni zavod", private: "d.o.o.", ngo_club: "društvo" },
    titles: {
      head: { m: "ravnatelj", f: "ravnateljica" },
      marketing_pr: { m: "vodja marketinga", f: "vodja marketinga" },
      program_events: { m: "vodja programa", f: "vodja programa" },
      association_head: { m: "predsednik društva", f: "predsednica društva" },
    },
    roleMailboxes: ["info", "tajnistvo"],
    freemail: [...COMMON_FREEMAIL, "siol.net"],
    tld: "si",
    phone: { prefix: "+386", areas: ["1", "2", "3", "4", "5", "7"] },
    paths: { events: "dogodki", contact: "kontakt", about: "o-nas", team: "zaposleni" },
    quotes: [
      { theme: "workshop", orig: "Ustvarjalne delavnice za otroke od 5 do 10 let vsako soboto ob 11. uri.", en: "Creative workshops for children aged 5 to 10 every Saturday at 11 am." },
      { theme: "story", orig: "Pravljična ura za otroke od 3. leta naprej vsak torek ob 17. uri.", en: "Story hour for children aged 3 and up every Tuesday at 5 pm." },
      { theme: "hours", orig: "Uradne ure: od ponedeljka do petka od 8. do 15. ure.", en: "Office hours: Monday to Friday, 8 am to 3 pm." },
    ],
  },

  AL: {
    lang: "sq",
    cities: [
      { name: "Tiranë", lat: 41.327, lng: 19.819 },
      { name: "Durrës", lat: 41.323, lng: 19.441 },
      { name: "Shkodër", lat: 42.068, lng: 19.512 },
      { name: "Vlorë", lat: 40.466, lng: 19.485 },
      { name: "Elbasan", lat: 41.112, lng: 20.082 },
      { name: "Korçë", lat: 40.616, lng: 20.777 },
      { name: "Fier", lat: 40.724, lng: 19.556 },
      { name: "Berat", lat: 40.705, lng: 19.952 },
    ],
    firstNames: {
      m: ["Arben", "Ilir", "Gentian", "Erion", "Besnik", "Dritan", "Klodian"],
      f: ["Elira", "Arta", "Jonida", "Ermira", "Blerta", "Klea", "Anisa"],
    },
    lastNames: ["Hoxha", "Shehu", "Gjoka", "Dervishi", "Leka", "Marku", "Kola", "Basha", "Prifti"],
    epithets: ["Lulja", "Ylli", "Flutura", "Dielli", "Ylberi", "Bleta", "Pëllumbi", "Gëzimi"],
    streets: ["Rruga e Kavajës", "Bulevardi Dëshmorët e Kombit", "Rruga Myslym Shyri", "Rruga e Durrësit"],
    orgTemplates: {
      kindergarten: ["Kopshti „{ep}“ {city}", "Kopshti Privat {ep}"],
      play_centre: ["Kënd Lojërash „{ep}“ {city}", "Kids Center {ep} {city}", "Qendra e Lojërave {ep}"],
      cultural_centre: ["Qendra Kulturore për Fëmijë {city}"],
      library: ["Biblioteka e Qytetit {city}"],
    },
    legalForms: { public: "institucion publik", private: "sh.p.k.", ngo_club: "shoqatë" },
    titles: {
      head: { m: "drejtor", f: "drejtoreshë" },
      owner: { m: "pronar", f: "pronare" },
      marketing_pr: { m: "menaxher marketingu", f: "menaxhere marketingu" },
      program_events: { m: "koordinator programesh", f: "koordinatore programesh" },
      playroom_manager: { m: "menaxher i këndit të lojërave", f: "menaxhere e këndit të lojërave" },
    },
    roleMailboxes: ["info", "kontakt"],
    freemail: COMMON_FREEMAIL,
    tld: "al",
    phone: { prefix: "+355", areas: ["4", "52", "22", "33", "54", "82", "34", "32"] },
    paths: { events: "aktivitete", contact: "kontakt", about: "rreth-nesh", team: "stafi" },
    quotes: [
      { theme: "workshop", orig: "Punëtori krijuese për fëmijë 5 deri në 10 vjeç çdo të shtunë në orën 11:00.", en: "Creative workshops for children aged 5 to 10 every Saturday at 11:00." },
      { theme: "birthday", orig: "Organizojmë festa ditëlindjesh për fëmijë me animatorë dhe lojëra.", en: "We organise children's birthday parties with animators and games." },
      { theme: "hours", orig: "Orari: e hënë – e premte, 08:00–16:00.", en: "Opening hours: Monday to Friday, 08:00–16:00." },
    ],
  },

  XK: {
    lang: "sq",
    cities: [
      { name: "Prishtinë", lat: 42.663, lng: 21.165 },
      { name: "Prizren", lat: 42.215, lng: 20.741 },
      { name: "Pejë", lat: 42.659, lng: 20.288 },
      { name: "Gjakovë", lat: 42.381, lng: 20.431 },
      { name: "Ferizaj", lat: 42.37, lng: 21.155 },
      { name: "Gjilan", lat: 42.464, lng: 21.469 },
      { name: "Mitrovicë", lat: 42.891, lng: 20.866 },
    ],
    firstNames: {
      m: ["Arbër", "Driton", "Fatmir", "Visar", "Ardian", "Liridon", "Burim"],
      f: ["Albulena", "Vjosa", "Drita", "Blerina", "Teuta", "Valbona", "Fjolla"],
    },
    lastNames: ["Krasniqi", "Gashi", "Berisha", "Morina", "Hoti", "Kastrati", "Rexhepi", "Bytyqi"],
    epithets: ["Ylberi", "Ylli", "Lulja", "Fluturat", "Gëzimi", "Agimi", "Dardha"],
    streets: ["Rruga Nënë Tereza", "Bulevardi Bill Klinton", "Rruga Agim Ramadani"],
    orgTemplates: {
      cultural_centre: ["Qendra Rinore {city}", "Teatri i Kukullave {city}"],
      library: ["Biblioteka Publike {city}"],
      play_centre: ["Kënd Lojërash „{ep}“ {city}", "Kids Planet {ep}"],
    },
    legalForms: { public: "institucion publik", private: "sh.p.k.", ngo_club: "OJQ" },
    titles: {
      head: { m: "drejtor", f: "drejtoreshë" },
      owner: { m: "pronar", f: "pronare" },
      marketing_pr: { m: "menaxher marketingu", f: "zyrtare për komunikim" },
      program_events: { m: "koordinator programi", f: "koordinatore programi" },
    },
    roleMailboxes: ["info", "kontakt"],
    freemail: COMMON_FREEMAIL,
    tld: "com",
    phone: { prefix: "+383", areas: ["38", "29", "39", "390", "290", "280", "28"] },
    paths: { events: "aktivitete", contact: "kontakt", about: "rreth-nesh", team: "stafi" },
    quotes: [
      { theme: "show", orig: "Shfaqje me kukulla për fëmijë çdo të diel në orën 11:00.", en: "Puppet shows for children every Sunday at 11:00." },
      { theme: "workshop", orig: "Punëtori për fëmijë gjatë pushimeve verore, regjistrimi është i hapur.", en: "Workshops for children during the summer holidays; registration is open." },
      { theme: "hours", orig: "Orari i punës: e hënë – e premte, 08:00–16:00.", en: "Working hours: Monday to Friday, 08:00–16:00." },
    ],
  },

  BG: {
    lang: "bg",
    translit: "bg",
    cities: [
      { name: "София", lat: 42.698, lng: 23.322 },
      { name: "Пловдив", lat: 42.135, lng: 24.745 },
      { name: "Варна", lat: 43.214, lng: 27.915 },
      { name: "Бургас", lat: 42.504, lng: 27.462 },
      { name: "Русе", lat: 43.856, lng: 25.971 },
      { name: "Стара Загора", lat: 42.425, lng: 25.634 },
      { name: "Плевен", lat: 43.417, lng: 24.606 },
      { name: "Габрово", lat: 42.874, lng: 25.334 },
    ],
    firstNames: {
      m: ["Георги", "Иван", "Димитър", "Николай", "Стоян", "Петър", "Христо"],
      f: ["Мария", "Елена", "Иванка", "Десислава", "Надежда", "Гергана", "Радостина"],
    },
    lastNames: [
      { m: "Иванов", f: "Иванова" },
      { m: "Георгиев", f: "Георгиева" },
      { m: "Димитров", f: "Димитрова" },
      { m: "Петков", f: "Петкова" },
      { m: "Николов", f: "Николова" },
      { m: "Стоянов", f: "Стоянова" },
      { m: "Тодоров", f: "Тодорова" },
    ],
    epithets: ["Светлина", "Просвета", "Пробуда", "Изгрев", "Звездица", "Слънце", "Детелина", "Надежда"],
    streets: ["бул. Витоша", "ул. Раковски", "бул. Христо Ботев", "ул. Александровска"],
    orgTemplates: {
      cultural_centre: ["Народно читалище „{ep}“ – {city}", "Читалище „{ep}“ {city}", "Детски център „{ep}“ – {city}"],
      library: ["Регионална библиотека – {city}", "Детска библиотека „{ep}“ – {city}"],
    },
    legalForms: { public: "общинско учреждение", private: "ЕООД", ngo_club: "читалище" },
    titles: {
      head: { m: "директор", f: "директор" },
      secretary: { m: "секретар", f: "секретар" },
      association_head: { m: "председател", f: "председател" },
      children_librarian: { m: "библиотекар детски отдел", f: "библиотекар детски отдел" },
      program_events: { m: "координатор програми", f: "координатор програми" },
    },
    roleMailboxes: ["info", "office", "chitalishte"],
    freemail: [...COMMON_FREEMAIL, "abv.bg", "abv.bg", "mail.bg"],
    tld: "bg",
    phone: { prefix: "+359", areas: ["2", "32", "52", "56", "82", "42", "64", "66"] },
    paths: { events: "sabitiya", contact: "kontakti", about: "za-nas", team: "ekip" },
    quotes: [
      { theme: "story", orig: "Четене на приказки за деца от 4 до 7 години всяка сряда от 17 ч. в детския отдел.", en: "Story reading for children aged 4 to 7 every Wednesday at 5 pm in the children's department." },
      { theme: "workshop", orig: "Творческа работилница за деца от 6 до 12 години всяка събота от 11 ч.", en: "Creative workshop for children aged 6 to 12 every Saturday at 11 am." },
      { theme: "hours", orig: "Работно време: понеделник – петък, 9:00–18:00 ч.", en: "Opening hours: Monday to Friday, 9:00–18:00." },
    ],
  },

  GR: {
    lang: "el",
    translit: "el",
    cities: [
      { name: "Αθήνα", lat: 37.984, lng: 23.728 },
      { name: "Θεσσαλονίκη", lat: 40.64, lng: 22.944 },
      { name: "Πάτρα", lat: 38.246, lng: 21.735 },
      { name: "Ηράκλειο", lat: 35.339, lng: 25.144 },
      { name: "Λάρισα", lat: 39.639, lng: 22.419 },
      { name: "Βόλος", lat: 39.362, lng: 22.942 },
      { name: "Ιωάννινα", lat: 39.665, lng: 20.854 },
      { name: "Καλαμάτα", lat: 37.039, lng: 22.114 },
      { name: "Χανιά", lat: 35.513, lng: 24.018 },
      { name: "Καβάλα", lat: 40.937, lng: 24.412 },
    ],
    firstNames: {
      m: ["Γιώργος", "Νίκος", "Δημήτρης", "Κώστας", "Γιάννης", "Παναγιώτης", "Χρήστος"],
      f: ["Μαρία", "Ελένη", "Κατερίνα", "Γεωργία", "Δέσποινα", "Σοφία", "Αναστασία"],
    },
    lastNames: [
      { m: "Παπαδόπουλος", f: "Παπαδοπούλου" },
      { m: "Παπαδάκης", f: "Παπαδάκη" },
      { m: "Γεωργίου", f: "Γεωργίου" },
      { m: "Νικολάου", f: "Νικολάου" },
      { m: "Οικονόμου", f: "Οικονόμου" },
      { m: "Αντωνίου", f: "Αντωνίου" },
      { m: "Μαυρίδης", f: "Μαυρίδου" },
      { m: "Κωνσταντίνου", f: "Κωνσταντίνου" },
    ],
    epithets: ["Πεταλούδα", "Χελιδόνι", "Αστέρι", "Ήλιος", "Αμάλθεια", "Ίρις", "Δελφίνι", "Κυκλάμινο", "Ανεμώνη", "Λύρα"],
    streets: ["Οδός Ερμού", "Λεωφόρος Βασιλίσσης Σοφίας", "Οδός Τσιμισκή", "Οδός Αγίου Νικολάου"],
    orgTemplates: {
      museum: ["Μουσείο Παιδικής Ηλικίας «{ep}»", "Λαογραφικό Μουσείο – {city}", "Παιδικό Μουσείο «{ep}» – {city}", "Μουσείο Παιχνιδιών «{ep}»", "Δημοτική Πινακοθήκη – {city}"],
      cultural_centre: ["Πολιτιστικό Κέντρο «{ep}»", "Δημοτικό Πολιτιστικό Κέντρο – {city}", "Πνευματικό Κέντρο «{ep}» – {city}"],
      library: ["Δημοτική Βιβλιοθήκη – {city}"],
    },
    legalForms: { public: "Ν.Π.Δ.Δ.", private: "Ι.Κ.Ε.", ngo_club: "Α.Μ.Κ.Ε." },
    titles: {
      head: { m: "Διευθυντής", f: "Διευθύντρια" },
      deputy_head: { m: "Υποδιευθυντής", f: "Υποδιευθύντρια" },
      marketing_pr: { m: "Υπεύθυνος Επικοινωνίας", f: "Υπεύθυνη Επικοινωνίας" },
      program_events: { m: "Υπεύθυνος Εκπαιδευτικών Προγραμμάτων", f: "Υπεύθυνη Εκπαιδευτικών Προγραμμάτων" },
      museum_educator: { m: "Μουσειοπαιδαγωγός", f: "Μουσειοπαιδαγωγός" },
    },
    roleMailboxes: ["info", "grammateia", "contact"],
    freemail: [...COMMON_FREEMAIL, "otenet.gr", "yahoo.gr"],
    tld: "gr",
    phone: { prefix: "+30", areas: ["210", "2310", "2610", "2810", "2410", "24210", "26510", "27210", "28210", "2510"] },
    paths: { events: "ekdiloseis", contact: "epikoinonia", about: "poioi-eimaste", team: "omada" },
    quotes: [
      { theme: "workshop", orig: "Δημιουργικά εργαστήρια για παιδιά 5 έως 10 ετών κάθε Σάββατο στις 11:00. Η είσοδος είναι ελεύθερη, με δήλωση συμμετοχής.", en: "Creative workshops for children aged 5 to 10 every Saturday at 11:00. Free entry, registration required." },
      { theme: "family_day", orig: "Οικογενειακή Κυριακή στο μουσείο: εργαστήρια για παιδιά και γονείς, κυνήγι θησαυρού και κουκλοθέατρο. Ελεύθερη είσοδος.", en: "Family Sunday at the museum: workshops for children and parents, a treasure hunt and a puppet show. Free entry." },
      { theme: "show", orig: "Παράσταση κουκλοθέατρου για τους μικρούς φίλους την Κυριακή στις 11:00.", en: "Puppet show for our young friends on Sunday at 11:00." },
      { theme: "camp", orig: "Θερινή ημερήσια κατασκήνωση για μαθητές δημοτικού: δύο εβδομάδες με εικαστικά, επιστήμη και παιχνίδια στην ύπαιθρο.", en: "Summer day camp for primary-school pupils: two weeks of art, science and outdoor games." },
      { theme: "hours", orig: "Ωράριο λειτουργίας: Τρίτη έως Κυριακή 09:00–16:00. Δευτέρα κλειστά.", en: "Opening hours: Tuesday to Sunday 09:00–16:00. Closed on Mondays." },
      { theme: "adult", orig: "Κύκλος διαλέξεων για την τοπική ιστορία για ενήλικες, κάθε Πέμπτη στις 19:00.", en: "Lecture series on local history for adults, every Thursday at 19:00." },
      { theme: "old", orig: "Φωτογραφίες από τη χριστουγεννιάτικη γιορτή για παιδιά.", en: "Photos from the children's Christmas celebration." },
    ],
  },

  RO: {
    lang: "ro",
    cities: [
      { name: "București", lat: 44.427, lng: 26.103 },
      { name: "Cluj-Napoca", lat: 46.771, lng: 23.624 },
      { name: "Timișoara", lat: 45.749, lng: 21.208 },
      { name: "Iași", lat: 47.159, lng: 27.601 },
      { name: "Constanța", lat: 44.159, lng: 28.635 },
      { name: "Brașov", lat: 45.658, lng: 25.601 },
      { name: "Sibiu", lat: 45.798, lng: 24.125 },
      { name: "Oradea", lat: 47.047, lng: 21.919 },
      { name: "Craiova", lat: 44.319, lng: 23.796 },
      { name: "Galați", lat: 45.435, lng: 28.008 },
    ],
    firstNames: {
      m: ["Andrei", "Alexandru", "Mihai", "Ionuț", "Cristian", "Bogdan", "Radu"],
      f: ["Ioana", "Andreea", "Elena", "Maria", "Alexandra", "Cristina", "Mihaela"],
    },
    lastNames: ["Popescu", "Ionescu", "Popa", "Dumitrescu", "Stan", "Stoica", "Gheorghe", "Rusu", "Munteanu", "Constantinescu"],
    epithets: ["Aurora", "Primăvara", "Luceafărul", "Carpați", "Mărțișor", "Ghiocel", "Arcadia", "Orizont", "Lotus", "Iris", "Vega", "Copou"],
    streets: ["Bulevardul Unirii", "Calea Victoriei", "Strada Republicii", "Bulevardul Eroilor"],
    orgTemplates: {
      shopping_mall: ["{ep} Mall {city}", "Centrul Comercial {ep} {city}", "{ep} Shopping City {city}", "{ep} Park Mall"],
      play_centre: ["Loc de joacă „{ep}” {city}", "Kids Park {ep}"],
    },
    legalForms: { public: "instituție publică", private: "S.R.L.", ngo_club: "asociație" },
    titles: {
      head: { m: "director general", f: "directoare generală" },
      mall_manager: { m: "mall manager", f: "mall manager" },
      marketing_pr: { m: "manager marketing", f: "manager marketing" },
      program_events: { m: "coordonator evenimente", f: "coordonatoare evenimente" },
      owner: { m: "proprietar", f: "proprietară" },
      playroom_manager: { m: "manager loc de joacă", f: "manager loc de joacă" },
    },
    roleMailboxes: ["info", "office", "marketing", "contact"],
    freemail: [...COMMON_FREEMAIL, "yahoo.ro"],
    tld: "ro",
    phone: { prefix: "+40", areas: ["21", "264", "256", "232", "241", "268", "269", "259", "251", "236"] },
    paths: { events: "evenimente", contact: "contact", about: "despre-noi", team: "echipa" },
    quotes: [
      { theme: "mall_event", orig: "Weekend pentru copii la mall: pictură pe față, spectacol de magie și concurs de desen în piața centrală.", en: "Kids' weekend at the mall: face painting, a magic show and a drawing contest on the central plaza." },
      { theme: "birthday", orig: "Organizăm petreceri aniversare pentru copii cu animatori, jocuri și o sală de petreceri pentru până la 25 de copii.", en: "We organise children's birthday parties with animators, games and a party room for up to 25 kids." },
      { theme: "workshop", orig: "Ateliere creative pentru copii între 5 și 10 ani în fiecare sâmbătă la ora 11. Intrarea este liberă, cu înscriere.", en: "Creative workshops for children aged 5 to 10 every Saturday at 11. Free entry, registration required." },
      { theme: "show", orig: "Spectacol de teatru de păpuși pentru cei mici duminică la ora 11.", en: "Puppet theatre show for the little ones on Sunday at 11." },
      { theme: "hours", orig: "Program: zilnic între orele 10:00 și 22:00.", en: "Opening hours: daily from 10:00 to 22:00." },
      { theme: "old", orig: "Fotografii de la petrecerea de Crăciun pentru copii.", en: "Photos from the children's Christmas party." },
    ],
  },
}

/** Which positive quote themes fit an ICP (first available in the country's quotes wins). */
export const ICP_THEMES: Partial<Record<IcpKey, QuoteTheme[]>> = {
  museum: ["family_day", "workshop", "show", "camp"],
  library: ["story", "workshop", "show"],
  cultural_centre: ["show", "workshop", "family_day", "camp"],
  play_centre: ["birthday", "workshop"],
  shopping_mall: ["mall_event", "birthday", "workshop"],
  hotel: ["kids_club", "family_day", "camp", "birthday"],
  kindergarten: ["family_day", "workshop"],
}

export const NEGATIVE_THEMES: QuoteTheme[] = ["hours", "adult", "menu"]

/** Personas likely to be found per ICP, in discovery order. */
export const ICP_PERSONAS: Partial<Record<IcpKey, PersonaKey[]>> = {
  museum: ["head", "museum_educator", "marketing_pr", "program_events"],
  library: ["head", "children_librarian", "program_events"],
  cultural_centre: ["head", "program_events", "marketing_pr", "deputy_head"],
  play_centre: ["owner", "playroom_manager", "marketing_pr"],
  shopping_mall: ["mall_manager", "marketing_pr", "head"],
  hotel: ["head", "marketing_pr", "program_events"],
  kindergarten: ["head", "school_pedagogue"],
  sports_club: ["association_head", "secretary"],
  ngo_association: ["association_head", "secretary"],
}
