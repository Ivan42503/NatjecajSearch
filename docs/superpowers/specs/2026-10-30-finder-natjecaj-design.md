# FinderNatječaj — dizajn

Datum: 2026-10-30

## Zašto

Vlasnik prati javne natječaje na EOJN RH (https://eojn.hr/notices-all) ručno. Tamo se objavljuje sve — građevina, hrana, lijekovi, oprema — a njega zanimaju samo IT projekti koje njegov tim može izraditi. Ručno pregledavanje troši vrijeme i dobri natječaji promaknu. Primjer natječaja kakav traže: AI agent na web stranici Grada Umaga koji čita dokumentaciju i odgovara građanima, procijenjena vrijednost 50.000 €.

Tim: vlasnik + **dva programera**. Traže „dobar projekt i posao u globalu“.

## Što program radi

1. Redovito (svakih 1–2 sata) dohvaća nove objave s EOJN-a — i „Sve objave“ i „Jednostavna nabava“.
2. Izdvaja samo natječaje za **stvarni razvoj**: softver, web i mobilne aplikacije, AI/agenti, informacijski sustavi, integracije, održavanje/nadogradnja softvera.
3. Za svaki takav natječaj šalje **Telegram** poruku (sadržaj ispod).
4. Javlja **rane najave** (vlasnik je potvrdio): prethodna savjetovanja sa zainteresiranim gospodarskim subjektima i prethodne obavijesti (F01) — s oznakom „rana najava“, prilagođenim sadržajem (nema roka za ponude / cijena možda nije poznata; ako savjetovanje ima rok za primjedbe, navesti ga). Kad kasnije izađe pravi natječaj, povezati ga s najavom ako je moguće. Gdje se savjetovanja objavljuju na EOJN-u, graditelj utvrđuje.
5. Javlja i bitne **izmjene** (F14 itd.) za natječaje koje je već poslao — npr. produljenje roka.

## Ciljevi

- Ne propustiti relevantan IT razvojni natječaj.
- Iz jedne poruke odmah vidjeti isplati li se javiti.
- Prijedlog cijene utemeljen na stvarnim podacima, ne na pogađanju.

## Ne-ciljevi

- Ne predaje ponude, ne piše ponudbenu dokumentaciju.
- Nema web sučelja / dashboarda.
- Ne prati druge portale osim EOJN-a (zasad).

## Anti-ciljevi (neuspjeh i ako „radi“)

- **Spam**: kupnja računala, opreme, licenci, tonera, telekom opreme i sl. ne smije stizati. Vlasnik to izričito ne želi.
- Propuštanje pravog razvojnog natječaja zbog preuskog filtra.
- Prijedlog cijene koji zvuči sigurno a nije utemeljen, ili koji tjera u „izuzetno nisku ponudu“ (ZJN dopušta naručitelju da je odbije).
- Opterećivanje EOJN-a (poštovati razumno tempo zahtjeva).

## Sadržaj obavijesti

Dogovoreno s vlasnikom: što je natječaj, naručitelj, cijena, prijedlog cijene ponude. Ostalo je moj prijedlog (vlasnik ga nije osporio):

- **Naziv** natječaja
- **Naručitelj**
- **Procijenjena vrijednost** (bez PDV-a)
- **Rok za dostavu ponuda** + broj preostalih dana *(moj prijedlog)*
- **Vrsta postupka i kriterij odabira** (najniža cijena / ENP) *(moj prijedlog)*
- **Što traže** — skraćeni opis predmeta nabave preuzet iz same objave (bez AI sažetka u v1)
- **Procjena izvedivosti** — vlasnik kaže da tim tehnički može napraviti bilo što, pa se *tehnička težina ne ocjenjuje*. Umjesto toga poruka izdvaja **formalne uvjete** koje vlasnik sam provjerava: minimalni godišnji promet, tražene reference (broj, vrijednost), certifikati, rok izvedbe i obim u odnosu na tim od 2 programera (npr. „traže 6 mjeseci za sustav ovog obima — gusto za 2 ljudi“). Profil firme (promet, reference) nije dan, pa program ne tvrdi ispunjava li ih tim.
- **Prijedlog cijene ponude** — iznos izračunat statistikom (npr. medijan omjera pobjedničke i procijenjene cijene kod sličnih IT dodjela) + kratko obrazloženje temeljeno na sličnim ranijim natječajima i pobjedničkim cijenama; upozorenje ako je preblizu izuzetno niske ponude
- **Uvjeti na koje paziti** — jamstvo za ozbiljnost ponude, tražene reference, certifikati *(moj prijedlog)*
- **Link** na objavu

Preveliki natječaji se **šalju, ali označeni** kao „preveliko“ (moja odluka — da ništa relevantno ne promakne; filtrira se samo vrsta posla, ne veličina).

## Odluke o tehnici (moje, vlasnik ih je prihvatio)

- **Jezik**: Python.
- **Kanal**: Telegram bot (besplatno, jednostavno). WhatsApp je moguć kasnije, ali zahtijeva Meta Business API ili nepouzdane zaobilazne servise.
- **Gdje radi**: GitHub Actions, zakazano (cron) svakih 1–2 sata — ne ovisi o upaljenom računalu.
- **Bez plaćenih servisa** (vlasnik želi da bude besplatno): **v1 nema AI/LLM.** Sve se radi pravilima — CPV, ključne riječi, parsiranje teksta objave, statistika. Kod treba biti složen tako da se AI (npr. Claude API) kasnije može dodati kao opcionalni korak (klasifikacija rubnih slučajeva, sažetak) bez prepravljanja ostatka.

## Kako se dohvaćaju podaci (provjereno 2026-10-30)

EOJN nema dokumentirani javni API, ali stranica koristi internu koju je moguće koristiti anonimno:

1. `GET https://eojn.hr/notices-all` → postavlja kolačiće `.ASPXFORMSAUTH` i `ASP.NET_SessionId`; u HTML-u je skriveno polje `<input id="uiUserToken" value="...">`.
2. `GET https://eojn.hr/api/searchgrid/TenderNotices/get?skip=0&take=50&requireTotalCount=true[&filter=<DevExtreme JSON>]` s kolačićima i zaglavljem `UserToken: <token>` → JSON `{data:[...], totalCount}`. Bez tokena vraća 401. Polja: `Id, TenderId, DmsId, DocumentTypeId, DocumentTypeName, DocumentTypeShortName (F02, F14, …), PublishDate, ContractingBody, CAId, NoticeNumber, TenderName, ModificationDescription`. Sortirano od najnovijeg. Ukupno ~161.580 objava. Filter radi, npr. `["DocumentTypeShortName","contains","F02"]`.
3. `GET https://eojn.hr/GetDocument.ashx?id=<DmsId>&userToken=<token>` → HTML objave sa svim detaljima: `CPV Oznaka: 33100000, …`, `Procijenjena vrijednost bez poreza: 57.000,00 EUR`, rok za dostavu ponuda, vrsta postupka, kriterij, jamstva, trajanje ugovora, NUTS.
4. „Jednostavna nabava“ (`JavPoz`) se pojavljuje i u `TenderNotices`.

**Bolji izvori (provjereno istog dana)** — isti endpoint `api/searchgrid/<Grid>/get`, isti token; podržava `sort=[{"selector":"NoticePublishDate","desc":true}]` i DevExtreme filtre (`["Id","=",110130]`, `["Cpv","startswith","722"]`, kombinacije s `"or"`); `take` najviše 100:

- `TendersAll` (postupci, ~59.400) i `TendersSimple` (jednostavna nabava) — po postupku već imaju `Id, Name, ContractingBody, EstimatedValue, CPVExtended` (npr. `"72262000 - Usluge razvoja programske podrške"`), `SubmissionDeadline, ProcedureType, TypeContract, Nuts, TenderStatus, NoticePublishDate, AboveThreshold`. **Filtriranje se radi ovdje, bez preuzimanja dokumenata.**
- `PriorConsultationsAll` (prethodna savjetovanja, ~19.400) — ista polja + `PriorConsultClosingDate` (rok za primjedbe).
- `VContractRegisterPublic` (registar ugovora; ~11.900 s CPV 722…) — `TenderId, Cpv, TenderName, TotalValue` (pobjednička cijena bez PDV-a), `ContractDate, ContractorName`. `TenderId` se spaja s `TendersAll`/`TendersSimple` `Id` za procijenjenu vrijednost (provjereno: 42/42 spojeno).
- Detalji objave (opis, kriterij, jamstvo, uvjeti): `TenderNotices` s filtrom `["TenderId","=",<Id>]` daje `DmsId` → `GetDocument.ashx`.
- Javni link za korisnika: `https://eojn.hr/tender-eo/<Id>` (postupak), `https://eojn.hr/prior-consultation-eo/<Id>` (savjetovanje) — otvaraju se bez prijave.

## Prepoznavanje IT razvojnih natječaja

- Primarno po **CPV** iz dokumenta objave: 72xxxxxx (IT usluge: razvoj softvera, savjetovanje, podrška) uključiti; 48xxxxxx (programski paketi i informacijski sustavi) uključiti ako naziv/opis upućuje na izradu/prilagodbu; ako je nejasno — poslati s oznakom „provjeri“; očite kupnje licenci isključiti; 30xxxxxx (računala, uredska oprema), 32xxxxxx (telekom oprema) i slično isključiti.
- Unutar 72xxxxxx nije sve razvoj *(moja odluka)*: **šalje se** izrada i nadogradnja softvera, web/mobilnih aplikacija, portala, GIS i AI rješenja, integracije te održavanje softvera; **ne šalje se** samo unos/obrada podataka (7231xxxx), skeniranje/digitalizacija arhiva, helpdesk, samo hosting, čisto savjetovanje i sigurnosni auditi. Održavanje tuđeg postojećeg (vlasničkog) sustava šalje se s oznakom „vjerojatno samo za postojećeg dobavljača“. Primjenjuje se pravilima (CPV + ključne riječi); nejasno → oznaka „provjeri“.
- Za provjeru filtra graditelj iz povijesti EOJN-a slaže ~20 primjera (željenih i neželjenih) i koristi ih kao test; vlasnik ih može ispraviti.
- Sekundarno ključne riječi u nazivu (softver, aplikacija, informacijski sustav, web, portal, AI, chatbot, digitalizacija…) da se uhvate natječaji s „krivim“ CPV-om; rubni slučajevi šalju se s oznakom „provjeri“ (bolje obavijest viška nego propušten natječaj).
- CPV i naziv dolaze iz grida `TendersAll`/`TendersSimple`/`PriorConsultationsAll`; dokument objave preuzima se samo za natječaje koji prođu filtar (za detalje poruke).

## Prijedlog cijene

- Izvor: objave o dodjeli ugovora na EOJN-u (pobjednik i cijena) za IT razvojne CPV-ove, plus po želji skup podataka sklopljenih ugovora 2018–2023 na data.gov.hr.
- Cijena rada tima nije poznata — prijedlog se temelji samo na tržištu (što je pobjeđivalo); u poruci to jednom rečenicom naglasiti.
- Prijedlog = usporedba procijenjene vrijednosti s tim kako su slični natječaji (vrsta posla, red veličine, naručitelj) stvarno završavali. Bez podataka — to jasno reći u poruci, ne izmišljati postotak.

## Ponašanje

- **Prvo pokretanje**: jednokratno poslati sve trenutno otvorene IT razvojne natječaje (rok u budućnosti), zatim samo nove. *(moja odluka)*
- Pamti što je već poslano (stanje u repozitoriju ili sličnom trajnom spremištu — na graditelju) da nema duplikata.
- Ako EOJN promijeni stranicu i dohvat padne, poslati jednu poruku upozorenja na Telegram umjesto da tiho prestane raditi. *(moja odluka)*

## Tajne / postavke od vlasnika

- Telegram bot token i chat ID (pretpostavka: grupa u kojoj su vlasnik i oba programera — vlasnik može dati i osobni chat)
- GitHub repozitorij (privatni)

## Prepušteno graditelju

Struktura koda, format spremišta stanja, točan raspored cron-a, parsiranje HTML-a objave, format poruke unutar gore navedenog sadržaja, koliko unatrag skupljati povijest dodjela za cijene.
