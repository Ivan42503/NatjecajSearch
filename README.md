# FinderNatječaj

Bot koji svaki sat pregledava [EOJN RH](https://eojn.hr/notices-all) i na Telegram šalje samo natječaje za **razvoj softvera** (aplikacije, web, AI, informacijski sustavi, integracije, održavanje softvera). Kupnja računala, opreme i licenci se ne šalje.

Svaka poruka sadrži: što traže, naručitelja, procijenjenu vrijednost s **prijedlogom cijene ponude** (iz stvarnih pobjedničkih cijena sličnih IT ugovora), rok za ponude, težinu i kratki brifing. Šalje i **rane najave** (prethodna savjetovanja i prethodne obavijesti) te **izmjene** natječaja koje pratite.

Sve je besplatno: GitHub Actions + Telegram, bez plaćenih servisa.

## Postavljanje (jednom)

### 1. Telegram bot

1. U Telegramu otvori **@BotFather** i pošalji `/newbot`. Odaberi ime i korisničko ime (mora završavati na `bot`).
2. BotFather vrati **token** (npr. `123456:ABC...`) — to je `TELEGRAM_BOT_TOKEN`.
3. Napravi grupu (npr. „Natječaji“), dodaj sebe, oba programera i bota.
4. U grupi pošalji bilo koju poruku, npr. `bok`.
5. U pregledniku otvori `https://api.telegram.org/bot<TOKEN>/getUpdates` (umjesto `<TOKEN>` upiši token). Pronađi `"chat":{"id":-100...` — taj broj (s minusom) je `TELEGRAM_CHAT_ID`.
   - Ako je odgovor prazan: u BotFatheru `/setprivacy` → odaberi bota → `Disable`, pa ponovno pošalji poruku u grupu.

### 2. GitHub

1. Napravi **privatni** repozitorij na GitHubu i pošalji kod:
   ```
   git remote add origin https://github.com/<korisnik>/finder-natjecaj.git
   git push -u origin main
   ```
2. U repozitoriju: **Settings → Secrets and variables → Actions → New repository secret** — dodaj `TELEGRAM_BOT_TOKEN` i `TELEGRAM_CHAT_ID`.
3. **Actions → finder → Run workflow** za prvo pokretanje. Prvi put šalje sve još otvorene IT natječaje objavljene u zadnjih 120 dana, poslije samo nove.

Bot se zatim sam pokreće svaki sat; statistika cijena osvježava se ponedjeljkom (workflow `prices`). Besplatnih minuta na GitHubu ima dovoljno (oko 1 minuta po pokretanju).

Ako EOJN promijeni stranicu i dohvat prestane raditi, stiže jedna poruka „FinderNatječaj ne radi“.

Zvoni samo za ⭐ AI projekte (asistenti, agenti, chatbotovi, umjetna inteligencija); ostale poruke stižu tiho.

### 3. AI ocjena (neobavezno, plaća se)

Uz ključ bot pročita obavijest o nadmetanju i Claude (model `claude-haiku-5-5`, najjeftiniji) procijeni natječaj: **ocjena 0–10** koliko odgovara timu, **težina**, kratki **brifing** (na dodir se otvori), jasniji naslov i — kod natječaja s grupama — grupa koja vam odgovara. Ne-AI natječaji s ocjenom ispod 6 se ne šalju.

1. Na https://platform.claude.com napravi račun, uplati kredit (npr. 5 $) i u **API Keys** napravi ključ.
2. Na GitHubu dodaj tajnu `ANTHROPIC_API_KEY` (isto mjesto kao Telegram tajne).

Trošak je oko 0,15 centa po natječaju (5 $ ≈ 3.000 natječaja). Bez ključa (ili kad kredit nestane) bot radi samo po pravilima: bez ocjene i brifinga, težina se procjenjuje po vrijednosti.

## Što se šalje

- Samo softver: bez hardvera, opreme, licenci, video nadzora i ERP sustava.
- Do **100.000 €**. Veći samo ako je AI projekt (ili, s ključem, ako je posebno zanimljiv/lagan za tu cijenu).
- **⚡ HITNO** (rok za 7 dana ili manje) i ⭐ AI projekti stižu sa zvukom, ostalo tiho.
- Ispod svake poruke: **🔗 Otvori na EOJN**, **👍 Prati** i **👎 Ne zanima**. Bot se budi svaki sat, pa se potvrda (✅ Pratim) pojavi do sat vremena kasnije. Izmjene natječaja stižu **samo za praćene** (👍). Glasovi pomažu Claudeu naučiti što vam se sviđa.

## Lokalno

```
pip install -r requirements.txt
python -m finder.run --dry-run       # ispiše poruke, ništa ne šalje i ne sprema
python -m finder.build_prices        # osvježi data/price_stats.json (nekoliko minuta)
python -m pytest                     # testovi
```

## Prilagodba filtra

Pravila su u `finder/classify.py` (CPV šifre i ključne riječi). Kad bot pošalje nešto krivo ili propusti nešto dobro, dodaj taj naziv i CPV u `CASES` u `tests/test_classify.py`, pa prilagodi pravila dok testovi ne prođu.

Oznake u porukama:
- **provjeri** — nije sigurno da je razvoj; pogledaj sam.
- **održavanje postojećeg sustava** — vjerojatno ga može dobiti samo dosadašnji dobavljač.

Prijedlog cijene temelji se samo na tržištu (koliko su slični poslovi stvarno dobiveni u odnosu na procjenu) — ne zna vaš trošak rada.
