# FinderNatječaj

Bot koji svaki sat pregledava [EOJN RH](https://eojn.hr/notices-all) i na Telegram šalje samo natječaje za **razvoj softvera** (aplikacije, web, AI, informacijski sustavi, integracije, održavanje softvera). Kupnja računala, opreme i licenci se ne šalje.

Svaka poruka sadrži: naziv, naručitelja, procijenjenu vrijednost, rok, postupak i kriterij odabira, opis, formalne uvjete (jamstvo, reference, norme) i **prijedlog cijene ponude** izračunat iz stvarnih pobjedničkih cijena sličnih IT ugovora. Šalje i **rane najave** (prethodna savjetovanja i prethodne obavijesti) te **izmjene** natječaja koje je već poslao.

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

### 3. AI sažetak (neobavezno, plaća se)

Uz ključ bot pročita obavijest o nadmetanju i u poruku doda dvije rečenice (u kurzivu) o tome što naručitelj traži.

1. Na https://platform.claude.com napravi račun, uplati kredit (npr. 5 $) i u **API Keys** napravi ključ.
2. Na GitHubu dodaj tajnu `ANTHROPIC_API_KEY` (isto mjesto kao Telegram tajne).

Bez ključa sve radi kao i prije, samo bez sažetka. Trošak je oko 3–4 centa po natječaju (model `claude-opus-5-5`, u `finder/summary.py`).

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
- **veliki projekt** — iznad 300.000 €; provjeri traženi promet i reference.

Prijedlog cijene temelji se samo na tržištu (koliko su slični poslovi stvarno dobiveni u odnosu na procjenu) — ne zna vaš trošak rada.
