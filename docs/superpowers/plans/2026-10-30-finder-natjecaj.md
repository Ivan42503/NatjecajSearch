# FinderNatječaj Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A free, scheduled Python bot that finds IT-development tenders on EOJN RH and sends one Telegram message per tender with value, deadline, formal requirements and a market-based bid suggestion.

**Architecture:** A small `finder` package. `eojn.py` talks to EOJN's internal grid API (anonymous session + `UserToken`). Pure modules (`classify`, `notice`, `pricing`, `message`) turn rows into decisions and text. `run.py` orchestrates one polling pass using a JSON state file. GitHub Actions runs it hourly and commits the state back. A weekly job rebuilds price statistics from the contract register.

**Tech Stack:** Python 3.12, `requests`, `pytest`. No paid services, no LLM.

**Spec:** `docs/superpowers/specs/2026-10-30-finder-natjecaj-design.md` — read it first; the "Kako se dohvaćaju podaci" section has every endpoint and field name used below.

## Global Constraints

- Free only: no paid APIs, no LLM in v1. Keep classification/summary behind plain functions so an LLM step can be added later without touching callers.
- All user-facing text (Telegram messages, README) in Croatian.
- Never send: purchases of computers/equipment (CPV 30…), telecom equipment (CPV 32…), plain licence purchases. Spam is a failure even if the program "works".
- Better a message labelled „provjeri“ than a missed real development tender.
- Be polite to EOJN: ≥1 s between requests, `take` ≤ 100.
- Bid suggestion is market-only; every message with a suggestion says so in one sentence; with too little data, say so — never invent a percentage.
- Python 3.12; dependencies limited to `requests` (+ `pytest` for dev).

## Review Focus

1. EOJN session/token expires mid-run (401) → client re-creates the session once and retries; a second failure raises `EojnError`.
2. Tender with `EstimatedValue` null/0 → message says „nije navedena“, no price suggestion, no crash.
3. `SubmissionDeadline` null or already past → message shows „nije naveden“; already-passed tenders are not sent.
4. Tender names containing `&`, `<`, `>` and very long descriptions → HTML-escaped, message ≤ 4096 chars.
5. Same tender in both `TendersAll` and `TendersSimple`, or seen again next run → sent exactly once (dedupe by kind+Id).

---

## File Structure

```
requirements.txt            requests, pytest
pytest.ini
finder/__init__.py
finder/models.py            Tender dataclass + from_grid_row
finder/eojn.py              EojnClient, EojnError
finder/classify.py          Verdict, classify()
finder/notice.py            NoticeDetails, parse_notice_html()
finder/pricing.py           build_stats(), suggest_price(), PriceSuggestion
finder/build_prices.py      CLI: python -m finder.build_prices → data/price_stats.json
finder/message.py           format_tender(), format_change(), format_alert(), html escaping/truncation
finder/telegram.py          send_message()
finder/state.py             State (load/save JSON)
finder/run.py               CLI: python -m finder.run [--dry-run]
data/state.json             committed by the workflow
data/price_stats.json       committed by the weekly workflow
tests/fixtures/…            real EOJN responses captured once
tests/test_*.py
.github/workflows/finder.yml, prices.yml
README.md                   setup in Croatian (Telegram bot, secrets)
```

---

### Task 1: Project scaffold + EOJN client

**Files:**
- Create: `requirements.txt`, `pytest.ini`, `.gitignore`, `finder/__init__.py`, `finder/models.py`, `finder/eojn.py`
- Test: `tests/test_eojn.py`, `tests/test_models.py`, fixtures `tests/fixtures/notices_all.html` (trimmed page containing the `uiUserToken` input), `tests/fixtures/tenders_all.json` (one real page of `TendersAll`)

**Interfaces:**
- Produces:
  - `@dataclass Tender(kind: str, id: int, name: str, contracting_body: str, estimated_value: float | None, cpv: str, cpv_label: str, deadline: datetime | None, procedure: str, published: datetime, plan_item_id: int | None)` — `kind` ∈ `"tender"`, `"consultation"`; `cpv` = first 8 digits of `CPVExtended` (`""` if missing); `deadline` = `SubmissionDeadline` for tenders, `PriorConsultClosingDate` for consultations; `estimated_value` None when null or 0.
  - `Tender.from_grid_row(row: dict, kind: str) -> Tender`; property `Tender.url -> str` (`https://eojn.hr/tender-eo/<id>` or `https://eojn.hr/prior-consultation-eo/<id>`).
  - `class EojnError(Exception)`
  - `EojnClient(session=None, delay: float = 1.0)`; `grid(name: str, *, filter: list | None = None, sort_desc: str | None = None, skip: int = 0, take: int = 100) -> list[dict]`; `iter_recent(name: str, date_field: str, since: datetime) -> Iterator[dict]` (pages newest-first until a row's `date_field` < `since`); `notice_dms_id(tender_id: int) -> str | None` (first `TenderNotices` row for that TenderId whose `DocumentTypeShortName` stripped starts with `F02`, `F05` or `JavPoz`); `document_html(dms_id: str) -> str`.

- [ ] **Step 1:** `git init`, create `requirements.txt` (`requests`, `pytest`), `pytest.ini` (`testpaths = tests`), `.gitignore` (`__pycache__/`, `.venv/`, `.pytest_cache/`), `pip install -r requirements.txt`.
- [ ] **Step 2: Capture fixtures** with curl (same flow as spec §Kako se dohvaćaju podaci): save the `notices-all` page trimmed to the `<input id="uiUserToken" …>` line into `tests/fixtures/notices_all.html`, and one `TendersAll` page (`take=20`) into `tests/fixtures/tenders_all.json`.
- [ ] **Step 3: Write failing tests**

```python
# tests/test_models.py
def test_from_grid_row_parses_fields():
    row = json.load(open(FIX / "tenders_all.json", encoding="utf-8"))["data"][0]
    t = Tender.from_grid_row(row, "tender")
    assert t.id == row["Id"] and t.cpv == row["CPVExtended"][:8]
    assert t.url == f"https://eojn.hr/tender-eo/{row['Id']}"

def test_zero_value_and_missing_deadline_become_none():
    row = {**BASE_ROW, "EstimatedValue": 0.0, "SubmissionDeadline": None}
    t = Tender.from_grid_row(row, "tender")
    assert t.estimated_value is None and t.deadline is None

def test_consultation_uses_closing_date():
    row = {**BASE_ROW, "PriorConsultClosingDate": "2026-11-06T00:00:00", "SubmissionDeadline": None}
    t = Tender.from_grid_row(row, "consultation")
    assert t.deadline == datetime(2026, 11, 6) and "prior-consultation-eo" in t.url

# tests/test_eojn.py — FakeSession records requests and replays scripted responses
def test_grid_sends_token_header_and_params():
    s = FakeSession(page=FIX_HTML, api=[(200, {"data": [{"Id": 1}], "totalCount": 1})])
    rows = EojnClient(session=s, delay=0).grid("TendersAll", filter=["Id", "=", 1], sort_desc="NoticePublishDate", take=5)
    req = s.api_calls[0]
    assert rows == [{"Id": 1}]
    assert req.url.endswith("/api/searchgrid/TendersAll/get")
    assert req.headers["UserToken"] == "1176302d-f9b4-4e2e-9c7f-308bc79cf252"
    assert json.loads(req.params["filter"]) == ["Id", "=", 1]
    assert json.loads(req.params["sort"]) == [{"selector": "NoticePublishDate", "desc": True}]

def test_401_reinitialises_session_once():
    s = FakeSession(page=FIX_HTML, api=[(401, None), (200, {"data": []})])
    assert EojnClient(session=s, delay=0).grid("TendersAll") == []
    assert s.page_loads == 2

def test_second_401_raises():
    s = FakeSession(page=FIX_HTML, api=[(401, None), (401, None)])
    with pytest.raises(EojnError):
        EojnClient(session=s, delay=0).grid("TendersAll")

def test_iter_recent_stops_at_since():
    page1 = [{"Id": i, "NoticePublishDate": f"2026-10-30T1{i}:00:00"} for i in range(9, -1, -1)]
    s = FakeSession(page=FIX_HTML, api=[(200, {"data": page1})])
    ids = [r["Id"] for r in EojnClient(session=s, delay=0).iter_recent("TendersAll", "NoticePublishDate", datetime(2026, 10, 30, 15))]
    assert ids == [9, 8, 7, 6, 5]
```

(The token value is whatever your captured fixture contains — assert against it.)

- [ ] **Step 4:** Run `pytest tests/test_eojn.py tests/test_models.py -v` → FAIL (import errors).
- [ ] **Step 5:** Implement `finder/models.py` and `finder/eojn.py` per Interfaces. Session init = `GET https://eojn.hr/notices-all`, token via regex `id="uiUserToken" value="([^"]+)"`; set `User-Agent: Mozilla/5.0`; pass `filter`/`sort` as JSON strings; `time.sleep(delay)` before every request; non-JSON or non-200 (other than the single 401 retry) → `EojnError`.
- [ ] **Step 6:** Run tests → PASS. Live smoke: `python -c "from finder.eojn import EojnClient; print(len(EojnClient().grid('TendersAll', take=5)))"` → prints `5`.
- [ ] **Step 7:** Commit `feat: EOJN grid client and Tender model`.

---

### Task 2: Classifier (what gets sent)

**Files:**
- Create: `finder/classify.py`
- Test: `tests/test_classify.py`

**Interfaces:**
- Consumes: `Tender` (Task 1).
- Produces: `@dataclass Verdict(send: bool, labels: list[str])`; `classify(name: str, cpv: str) -> Verdict`. Label strings (exact): `LABEL_CHECK = "provjeri"`, `LABEL_INCUMBENT = "održavanje postojećeg sustava — vjerojatno ga može dobiti samo dosadašnji dobavljač"`.

Rules (lower-cased name, Croatian stems so declensions match):
1. CPV prefix `30` or `32` → not sent, ever.
2. CPV in excluded IT groups → not sent: prefixes `7231` (data processing/entry), `72411`, `72412`, `72415`, `72417` (ISP/e-mail/hosting/domains), `72253` (helpdesk), `727` (network), `728` (audit/testing), `729` (backup/conversion).
3. Name contains an exclusion stem → not sent: `unos podataka`, `skenir`, `digitalizacij` + `arhiv`, `helpdesk`, `penetracijsk`, `revizij`, `audit`; and `hosting` or `savjetovanj` only when no dev stem (spec: no pure hosting/consulting).
4. Dev stems: `izrad`, `razvoj`, `nadogradnj`, `unaprjeđ`/`unapređ`, `implementacij`, `uspostav`, `prilagodb`, `migracij`, `aplikacij`, `platform`, `portal`, `mrežn` + `stranic`, `web`, `chatbot`, `umjetn` + `inteligencij`, ` ai `, `programsk`, `softver`, `informacijsk` + `sustav`. Maintenance stems: `održavanj`, `podršk`. Licence stems: `licenc`, `pretplat`, `produljenj`.
5. Strong dev CPV prefixes `7220`, `7221`, `7223`, `7224`, `7225`, `7226`, `72413` → sent.
6. Other `72…` (incl. `72000000`, `7222`, `725`, `726`) → sent if a dev or maintenance stem is present, else sent with `"provjeri"`.
7. `48…` → licence stem and no dev stem → not sent; dev stem → sent; else sent with `"provjeri"`.
8. Any other CPV → sent with `"provjeri"` only if a dev stem is present, else not sent.
9. Any sent verdict whose name has a maintenance stem and no dev stem gets `LABEL_INCUMBENT`.

- [ ] **Step 1: Write failing test** — parametrized over real EOJN names (seen 2026-10-30):

```python
CASES = [
    ("Poljoprivredni traktor s priključcima", "16700000", False, []),
    ("Penetracijsko testiranje IT i OT infrastrukture", "72000000", False, []),
    ("Podrška i održavanje sustava ROMAN ANYWHERE", "72267100", True, [LABEL_INCUMBENT]),
    ("Održavanje i nadogradnja IT aplikacije e Transplant", "72610000", True, []),
    ("Konsolidacija, migracija IT sustava i implementacija rješenja za upravljanje podrškom Grada Rovinja-Rovigno", "48000000", True, []),
    ("Oracle licence i pripadajuće usluge", "48000000", False, []),
    ("Licence za izdavanje digitalnih certifikata", "48980000", False, []),
    ("Produljenje licenciranog softwera za potrebe Jedinstvenog kontaktnog centra (JKC)", "48333000", False, []),
    ("Nadogradnja modula Informacijskog sustava prostornog uređenja eGrađevinski dnevnik i eGrađevinska dozvola", "72222200", True, []),
    ("Usluga razvoja i unapređenja sustava kvalitete plina", "72211000", True, []),
    ("Usluga uspostave informacijsko-edukacijske mrežne platforme o prilagodbi klimatskim promjenama", "72262000", True, []),
    ("Nabava usluge održavanje, upravljanje i objava sadržaja na mrežnim stranicama te društvenim mrežama APN-a", "72260000", True, []),
    ("Održavanje slobodne programske podrške na primjeni otvorenih standarda iz područja IKT IS MF", "72610000", True, []),
    ("Izrada AI agenta na mrežnim stranicama Grada Umaga", "72262000", True, []),
    ("Izrada nove mrežne stranice Općine Malinska", "72413000", True, []),
    ("Hosting mrežnih stranica", "72415000", False, []),
    ("Usluge unosa podataka", "72310000", False, []),
    ("Nabava računala i monitora", "30213000", False, []),
    ("Toneri za pisače", "30125000", False, []),
    ("Usluge informatičkog savjetovanja", "72220000", False, []),
    ("Usluge vezane uz informacijsku tehnologiju", "72500000", True, ["provjeri"]),
    ("Izrada mobilne aplikacije za turiste", "79341000", True, ["provjeri"]),
]

@pytest.mark.parametrize("name,cpv,send,labels", CASES)
def test_classify(name, cpv, send, labels):
    v = classify(name, cpv)
    assert v.send is send
    if send:
        assert v.labels == labels
```

Note „Održavanje slobodne programske podrške…“ contains `programsk` (dev stem), so no incumbent label — intended.

- [ ] **Step 2:** `pytest tests/test_classify.py -v` → FAIL.
- [ ] **Step 3:** Implement `classify(name, cpv) -> Verdict` with the rules above, evaluated in order 1→9.
- [ ] **Step 4:** Run → PASS. Then live sanity: classify the latest 300 `TendersAll` rows and print sent names; eyeball that no equipment/licence purchase appears. Add any wrong case to `CASES` and fix the rules.
- [ ] **Step 5:** Commit `feat: rule-based IT development classifier`.

---

### Task 3: Notice details parser

**Files:**
- Create: `finder/notice.py`
- Test: `tests/test_notice.py`, fixture `tests/fixtures/notice_it.html` (the `GetDocument.ashx` HTML of one current IT tender found in Task 2's live sanity run, saved via `EojnClient.document_html`)

**Interfaces:**
- Produces: `@dataclass NoticeDetails(description: str | None, criterion: str | None, duration: str | None, guarantee: str | None, requirements: list[str])`; `parse_notice_html(html: str) -> NoticeDetails`.
  - Work on tag-stripped, whitespace-collapsed, `html.unescape`d text (drop `<script>/<style>`).
  - `description`: the subject description text of section 4.1 (text after the first `Opis` label inside "4.1. Predmet nabave"), cut to 400 chars at a word boundary + „…“.
  - `criterion`: text after `Kriterij` label up to the next numbered heading — expect „Cijena“ or ENP wording.
  - `duration`: sentence from `4.1.3. Trajanje ugovora` (e.g. „Rok završetka izvršenja je 6 mjeseci.“).
  - `guarantee`: e.g. „Jamstvo za ozbiljnost ponude: 1.500,00 EUR“ from `jamstvo na iznos od X EUR`.
  - `requirements`: up to 5 short sentences (≤ 200 chars each) containing `promet`, `referenc`, `popis glavnih usluga`, `ISO` or `certifikat`.
  - Never raises on unknown layout: missing parts are `None`/`[]`.

- [ ] **Step 1: Write failing tests:** fixture-based test asserting each field you can see in the saved notice, with exact values copied from it (e.g. `assert d.guarantee == "Jamstvo za ozbiljnost ponude: 1.500,00 EUR"`); plus `test_garbage_html_returns_empty()` → `parse_notice_html("<html>nema ništa</html>") == NoticeDetails(None, None, None, None, [])`; plus `test_description_truncated()` asserting `len(d.description) <= 401` on a synthetic 2000-char description.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement with regexes on the cleaned text.
- [ ] **Step 4:** Run → PASS. Live check on 3 other IT notices: print parsed details; fields may be None but no exceptions.
- [ ] **Step 5:** Commit `feat: parse notice details from EOJN document`.

---

### Task 4: Price statistics and suggestion

**Files:**
- Create: `finder/pricing.py`, `finder/build_prices.py`
- Test: `tests/test_pricing.py`

**Interfaces:**
- Consumes: `EojnClient` (Task 1).
- Produces:
  - `build_stats(pairs: list[tuple[str, float, float]]) -> dict` — input `(cpv8, estimated, awarded)`; drop pairs with `estimated <= 0` or ratio `awarded/estimated` outside `[0.2, 1.5]`. Output JSON-able dict keyed by group → `{"n": int, "median": float, "p25": float, "p75": float}`, rounded to 3 decimals. Groups: `"<cpv5>|<band>"`, `"<cpv3>|<band>"`, `"IT|<band>"`, `"IT|all"`. Bands: `"<30k"`, `"30k-150k"`, `">150k"` by estimated value.
  - `@dataclass PriceSuggestion(amount: float, median: float, p25: float, p75: float, n: int, group_desc: str)`
  - `suggest_price(stats: dict, cpv: str, estimated: float | None) -> PriceSuggestion | None` — most specific group with `n >= 10` in order cpv5 → cpv3 → IT|band → IT|all; `amount = round(estimated * median, -2)`; None if `estimated` is None or no group qualifies. `group_desc` in Croatian, e.g. „CPV 72262…, 30–150 tis. €“.
  - `python -m finder.build_prices [--years 3]` → fetches `VContractRegisterPublic` rows with `Cpv` starting `72` or `48` and `ContractDate` within the last N years (filter client-side while paging newest-first by `ContractDate`), looks up `EstimatedValue` for their `TenderId`s in `TendersAll` then `TendersSimple` in batches of 50 using `["Id","=",a],"or",["Id","=",b],…`, builds stats, writes `data/price_stats.json` with `{"built": iso, "groups": {...}}`.

- [ ] **Step 1: Write failing tests**

```python
def test_build_stats_filters_and_groups():
    pairs = [("72262000", 50000, 40000)] * 10 + [("72262000", 50000, 1000), ("72262000", 0, 5)]
    s = build_stats(pairs)
    assert s["72262|30k-150k"] == {"n": 10, "median": 0.8, "p25": 0.8, "p75": 0.8}

def test_suggest_uses_most_specific_group_with_10():
    stats = {"72262|30k-150k": {"n": 9, "median": 0.7, "p25": 0.6, "p75": 0.8},
             "722|30k-150k": {"n": 40, "median": 0.84, "p25": 0.71, "p75": 0.95}}
    p = suggest_price(stats, "72262000", 50000)
    assert p.amount == 42000 and p.n == 40 and p.median == 0.84

def test_suggest_none_without_value_or_data():
    assert suggest_price({}, "72262000", 50000) is None
    assert suggest_price({"IT|all": {"n": 99, "median": .8, "p25": .7, "p75": .9}}, "72262000", None) is None
```

- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement `pricing.py` (median/quantiles via `statistics.quantiles(…, n=4, method="inclusive")`; single-value groups use that value for all three) and `build_prices.py`.
- [ ] **Step 4:** Run → PASS. Live: `python -m finder.build_prices --years 3` → writes `data/price_stats.json`; print `IT|all` and confirm `n` is in the thousands and median between 0.5 and 1.0.
- [ ] **Step 5:** Commit `feat: market price statistics from contract register` (include generated `data/price_stats.json`).

---

### Task 5: Message formatting

**Files:**
- Create: `finder/message.py`
- Test: `tests/test_message.py`

**Interfaces:**
- Consumes: `Tender`, `Verdict`, `NoticeDetails`, `PriceSuggestion`.
- Produces (all return Telegram-HTML strings ≤ 4096 chars, all dynamic text escaped with `html.escape`):
  - `format_tender(t: Tender, v: Verdict, d: NoticeDetails | None, p: PriceSuggestion | None, now: datetime, early_link: Tender | None = None) -> str`
  - `format_change(name: str, url: str, description: str) -> str`
  - `format_alert(error: str) -> str`
  - `LARGE_VALUE = 300_000`

`format_tender` layout (omit a line only where noted):

```
🔔 <b>Novi IT natječaj</b>            (consultation: 📣 <b>Rana najava — prethodno savjetovanje</b>)
<b>{name}</b>
⚠️ {label}                            (one line per label; plus „veliki projekt — provjeri promet i reference“ when value > LARGE_VALUE)
Naručitelj: {contracting_body}
Procijenjena vrijednost: {50.000 €} bez PDV-a | nije navedena
Rok za ponude: {15.11.2026. 12:00} (još {n} dana) | nije naveden     (consultation: „Rok za primjedbe: …“)
Postupak: {procedure}{; kriterij: criterion if d}
Što traže: {d.description}            (omit if none)
Uvjeti: • {guarantee} • {duration} • {each requirement}   (omit if none)
💶 Prijedlog cijene: ~{42.000 €}
Slični poslovi ({group_desc}, n={n}) dobiveni su za {84} % procjene (raspon {71}–{95} %).
Ispod {71} % raste rizik da naručitelj ponudu proglasi izuzetno niskom.
Cijena se temelji samo na tržištu — provjerite pokriva li vaš trošak.
   | „Prijedlog cijene: premalo podataka o sličnim poslovima.“ when p is None and value known
Najavljeno ranije savjetovanjem: {early_link.url}   (only if early_link)
🔗 {t.url}
```

Euro format: Croatian thousands separator `.`, no decimals. If over 4096 chars, shorten `Što traže` then `Uvjeti` until it fits.

- [ ] **Step 1: Write failing tests:**
  - `test_full_message_contains_key_lines()` — Umag example (`estimated_value=50000`, deadline 15.11.2026 12:00, now 30.10.2026) with a `PriceSuggestion(42000, .84, .71, .95, 40, "CPV 722…, 30–150 tis. €")` → asserts substrings `"50.000 €"`, `"još 16 dana"`, `"~42.000 €"`, `"84 %"`, `"Ispod 71 %"`, `"https://eojn.hr/tender-eo/"`.
  - `test_missing_value_and_deadline()` → contains `"nije navedena"` and `"nije naveden"`, no `"Prijedlog cijene: ~"`.
  - `test_escapes_html()` — name `"A & B <test>"` → contains `"A &amp; B &lt;test&gt;"`.
  - `test_truncates_to_4096()` — description of 10 000 chars → `len(msg) <= 4096`.
  - `test_large_value_label()` — 500 000 € → contains `"veliki projekt"`.
  - `test_consultation_header()` → contains `"Rana najava"` and `"Rok za primjedbe"`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: Croatian Telegram message formatting`.

---

### Task 6: Telegram sender + state file

**Files:**
- Create: `finder/telegram.py`, `finder/state.py`
- Test: `tests/test_state.py`, `tests/test_telegram.py`

**Interfaces:**
- Produces:
  - `send_message(token: str, chat_id: str, html: str, session=None) -> None` — `POST https://api.telegram.org/bot{token}/sendMessage` with `chat_id`, `text`, `parse_mode="HTML"`, `disable_web_page_preview=True`; on 429 sleep `retry_after` and retry once; other non-200 → `RuntimeError` with Telegram's `description`. Sleep 3 s after each send (group rate limit).
  - `State` with fields `initialized: bool`, `last_run: datetime | None`, `alert_sent: bool`, `sent: dict[str, dict]` (key `"<kind>:<id>"` → `{"sent_at": iso, "plan_item_id": int | None, "name": str, "url": str}`); `State.load(path) -> State` (missing file → empty state); `save(path)` (UTF-8, `ensure_ascii=False`, indent 1, sorted keys); `was_sent(kind, id) -> bool`; `mark_sent(t: Tender, now)`; `find_by_plan_item(plan_item_id) -> dict | None` (consultations only); `prune(now)` drops entries older than 400 days.

- [ ] **Step 1: Write failing tests:** roundtrip load/save keeps all fields; missing file → `initialized is False`; `mark_sent` then `was_sent` True for same kind+id and False for other kind; prune removes 401-day-old entry, keeps 399-day-old; telegram test with fake session: correct URL/payload, 429 → retries once, 400 → `RuntimeError` containing description. (Patch `time.sleep`.)
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: telegram sender and persistent state`.

---

### Task 7: Run orchestration

**Files:**
- Create: `finder/run.py`
- Test: `tests/test_run.py`

**Interfaces:**
- Consumes everything above.
- Produces: `run_once(client, state: State, stats: dict, send: Callable[[str], None], now: datetime) -> int` (returns number of messages sent); `main(argv=None) -> int` CLI: `python -m finder.run [--dry-run] [--state data/state.json] [--prices data/price_stats.json]`. Reads `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` from env; `--dry-run` prints messages instead of sending and does not save state.

`run_once` algorithm:
1. `since` = `now − 30 days` if not `state.initialized`, else `state.last_run − 6 hours` (overlap guards against EOJN publishing late).
2. Collect rows: `iter_recent("TendersAll", "NoticePublishDate", since)`, same for `"TendersSimple"` → kind `"tender"`; `"PriorConsultationsAll"` → kind `"consultation"`. Build `Tender`s, dedupe by `(kind, id)`.
3. For each, skip if `state.was_sent`; skip if `deadline` is set and `< now`; `classify(name, cpv)`; skip if not `send`.
4. For kind `"tender"`: `dms = client.notice_dms_id(id)`; `details = parse_notice_html(client.document_html(dms))` when dms — any exception here → `details = None` (still send). Early link: `state.find_by_plan_item(plan_item_id)`.
5. `suggest_price(stats, cpv, estimated_value)`; `send(format_tender(...))`; `state.mark_sent(t, now)` right after each successful send (so a crash mid-run doesn't resend).
6. Changes: `iter_recent("TenderNotices", "PublishDate", since)`; rows with `DocumentTypeShortName.strip()` starting `F14` whose `TenderId` is in sent tenders and whose notice `Id` is not yet recorded under key `"change:<Id>"` → `send(format_change(sent.name, sent.url, ModificationDescription[:600]))`, record `"change:<Id>"`.
7. Prior information notices: from the same `TenderNotices` rows, those with `DocumentTypeShortName.strip() == "F01"` → `classify(TenderName, "")` (CPV not in the grid row, so only dev-stem names pass, labelled „provjeri“); if sent and not yet recorded under `"pin:<Id>"`, build a `Tender(kind="consultation", id=TenderId, name=TenderName, contracting_body=ContractingBody, estimated_value=None, cpv="", cpv_label="", deadline=None, procedure="Prethodna informacijska obavijest", published=PublishDate, plan_item_id=None)`, send with `format_tender(..., d=None, p=None)` and record `"pin:<Id>"`. During the live dry run (Step 5) open one such URL; if `prior-consultation-eo/<TenderId>` does not resolve, use `tender-eo/<TenderId>` instead and note it in the commit.
8. `state.initialized = True; state.last_run = now; state.prune(now)`.

`main`: load state & stats (missing stats file → `{}`); call `run_once`; on success set `state.alert_sent = False`, save, return 0. On any exception: if not `state.alert_sent` → send `format_alert(str(e))`, set `alert_sent = True`; save state; return 1.

- [ ] **Step 1: Write failing tests** with a `FakeClient` (scripted rows per grid, `notice_dms_id` / `document_html` returning fixture HTML) and a list-collecting `send`:
  - `test_sends_it_tender_once()` — same IT tender in `TendersAll` and `TendersSimple`; run twice → 1 message total.
  - `test_skips_non_it_and_expired()` — tractor row + IT row with past deadline → 0 messages.
  - `test_first_run_looks_back_30_days()` — assert `FakeClient` was asked with `since == now - 30 days`; second run with `since == last_run - 6h`.
  - `test_document_failure_still_sends()` — `document_html` raises → 1 message, no `Što traže` line.
  - `test_change_notice_for_sent_tender()` — F14 row for a sent tender → message containing its `ModificationDescription`; F14 for unknown tender → nothing.
  - `test_links_consultation_to_tender()` — consultation with `PlanItemId=5` sent, later tender with `PlanItemId=5` → message contains `"Najavljeno ranije savjetovanjem"`.
  - `test_prior_information_notice()` — F01 row named „Izrada informacijskog sustava za upravljanje imovinom“ → 1 message containing `"Rana najava"` and `"provjeri"`; F01 „Nabava goriva“ → nothing.
  - `test_main_alerts_once_on_failure(tmp_path)` — client raising `EojnError` twice across two `main` calls → exactly 1 alert sent, return code 1 both times.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run full suite `pytest -v` → all PASS.
- [ ] **Step 5: Live dry run:** `python -m finder.run --dry-run` → prints messages for real current IT tenders; check by eye that none is an equipment/licence purchase and the Umag-style fields look right. Fix rules (Task 2 cases) if not.
- [ ] **Step 6:** Commit `feat: polling run with dedupe, changes and failure alert`.

---

### Task 8: GitHub Actions + setup guide

**Files:**
- Create: `.github/workflows/finder.yml`, `.github/workflows/prices.yml`, `README.md`

**Interfaces:**
- Consumes: CLIs from Tasks 4 and 7; secrets `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.

- [ ] **Step 1:** `finder.yml`: triggers `schedule: cron "17 * * * *"` + `workflow_dispatch`; `permissions: contents: write`; `concurrency: finder` (no overlapping runs); steps: checkout, setup-python 3.12 with pip cache, `pip install -r requirements.txt`, `python -m finder.run`, then commit `data/state.json` if changed (`git config user.name "finder-bot"`, `git commit -m "chore: state" && git push`). The commit step runs `if: always()` so state is saved even when run returns 1.
- [ ] **Step 2:** `prices.yml`: `cron "0 3 * * 1"` + `workflow_dispatch`; runs `python -m finder.build_prices --years 3`; commits `data/price_stats.json`; same `concurrency: finder`.
- [ ] **Step 3:** `README.md` in Croatian: what the bot does; creating a bot with @BotFather (`/newbot` → token); adding it to a group with both developers and getting the chat ID (send a message, open `https://api.telegram.org/bot<TOKEN>/getUpdates`, read `chat.id`); creating a private GitHub repo, pushing, adding the two secrets; running the workflow once manually; local use (`pip install -r requirements.txt`, `python -m finder.run --dry-run`, `pytest`); how to adjust the filter (`finder/classify.py` + add a case to `tests/test_classify.py`).
- [ ] **Step 4:** Validate YAML: `python -c "import yaml,sys; [yaml.safe_load(open(f)) for f in sys.argv[1:]]" .github/workflows/*.yml` (install `pyyaml` locally only for this check) → no error.
- [ ] **Step 5:** Commit `ci: hourly finder and weekly price stats workflows; setup guide`.
- [ ] **Step 6 (with owner):** once the owner has the bot token, chat ID and repo — push, add secrets, run `finder` workflow manually, confirm messages arrive in Telegram.
