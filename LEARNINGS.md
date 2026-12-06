# Ověřená poučení z vývoje

Záznam přidej, pokud pomůže zabránit opakování chyby nebo zkrátí další diagnostiku. Závěr opři o opakovatelný scénář, test, konkrétní výstup nebo ověřenou dokumentaci. Záznamy aktualizuj, když získáš přesnější vysvětlení.

## Stav

### 6. prosince 2026 — E2E s pokrytím je zhruba dvakrát pomalejší

- **Příznak** — Nasazení 3555667 (běh 47695441111) spadlo na e2e: `screens.spec.ts` překročil 30 s na desktopu i mobilu, celá sada trvala 7,2 min (dříve 4,0 min). Lokálně se 4 workery to nebylo vidět.
- **Příčina** — Přesné V8 pokrytí (`page.coverage`) zpomaluje běh JS. `screens.spec.ts` lokálně trval 8,6 s bez pokrytí a 16 s s ním. Na CI se 2 vCPU to přesáhlo timeout. Filtrování ukládaných dat na `/src/` čas nezměnilo.
- **Prevence** — S `COVERAGE` má test timeout 60 s (`playwright.config.ts`). Úpravy, které běží jen na CI, ověř lokálně se `--workers 2`.
- **Ověření** — #132: `COVERAGE=1 npx playwright test --workers 2` lokálně, viz PROGRESS.

### 6. prosince 2026 — Pokrytí z Playwright ztratí kód před `page.goto`

- **Příznak** — V pokrytí frontendu z e2e testů měl `AdminLeaseLedger.tsx` jen 16 % řádků, ačkoli `admin-ledger.spec.ts` jeho komponenty vykreslí. Ani spuštění jen tohoto specu nepomohlo (15 z 92 řádků).
- **Příčina** — `page.coverage.stopJSCoverage()` vrátí počty jen pro dokument, který je otevřený. Test na konci přejde přes `page.goto('/admin/audit')`, takže počty z předchozího načtení stránky se ztratí i při `resetOnNavigation: false`. Zůstane jen kód, který proběhl při importu modulu.
- **Prevence** — Fixture `jsCoverage` (`frontend/e2e/fixtures.ts`) před každým `page.goto` a `page.reload` pokrytí uloží a začne měřit znovu.
- **Ověření** — #128: stejný spec s touto úpravou má 85 z 92 řádků.

### 6. prosince 2026 — Dvě session na jednom stroji si navzájem shodí testy

- **Příznak** — `pytest` skončil chybami `database "test_mojenajemne" already exists` a `is being accessed by other users` u všech testů, i když kód byl v pořádku.
- **Příčina** — Session v jiném worktree (fork) pouštěla současně svou sadu. Obě používají stejnou lokální PostgreSQL a stejný název testovací databáze, e2e i stejné porty (8001, 5174).
- **Prevence** — Před během testů zkontroluj, že jiná session netestuje (`pgrep -fl "pytest|chrome-headless-shell|runserver 127.0.0.1:8001"`), a počkej na ni. Paralelním sessions dej vědět, aby testy pouštěly po jedné.
- **Ověření** — #101: po doběhnutí e2e ve forku stejný `pytest tests/test_landlord_contact.py` prošel (6 passed) bez změny kódu.

### 6. prosince 2026 — Soubor zkopírovaný do kontejneru backend nepřečte

- **Příznak** — `docker compose cp /root/x.tsv backend:/tmp/` prošlo, ale `manage.py shell` v kontejneru skončil `PermissionError` a `rm` souboru `Operation not permitted`.
- **Příčina** — `docker compose cp` zachová vlastníka a práva (root, 600). Backend běží jako uživatel 10001.
- **Prevence** — Data předávej přes stdin (`docker compose exec -T backend python manage.py shell -c "$CODE" < soubor`). Když už soubor v kontejneru je, smaž ho přes `exec -u root`.
- **Ověření** — Reset produkce 6. 12. 2026 (PROGRESS): druhý běh přes stdin vrátil adresy avíz obou organizací.

### 6. prosince 2026 — Datová migrace a změna tabulek v jedné transakci na PostgreSQL

- **Příznak** — Migrace s `RunPython` (přesun a mazání řádků) a po ní `RemoveField` / `AlterField` spadla s `cannot ALTER TABLE "leasing_tenant" because it has pending trigger events`. SQLite ani testy bez migrace to neukážou.
- **Příčina** — Django vytváří cizí klíče jako `DEFERRABLE INITIALLY DEFERRED`. Mazání v `RunPython` nechá v transakci čekající kontroly a PostgreSQL pak odmítne `ALTER TABLE` na dotčené tabulce.
- **Prevence** — Na konci `RunPython` spusť `SET CONSTRAINTS ALL IMMEDIATE`, nebo datovou část dej do samostatné migrace. Datovou migraci testuj přes `MigrationExecutor` nad PostgreSQL (`django_db(transaction=True)`), migrace z běžné testovací databáze ji neprověří.
- **Ověření** — Test migrace z #78 selhal s chybou výše a po `SET CONSTRAINTS ALL IMMEDIATE` prošel. Migrace se pak resetovaly na čisté `0001_initial`, takže test už v repozitáři není (PROGRESS, #78).

### 6. prosince 2026 — Skript přes SSM skončil po prvním `docker compose exec`

- **Příznak** — Kontrolní skript poslaný přes SSM (`echo $B64 | base64 -d | bash`) vypsal jen výstup prvního příkazu, další příkazy neproběhly a chyba nebyla žádná.
- **Příčina** — skript čte bash ze stdin a `docker compose exec -T` si zbytek stdin vezme pro sebe.
- **Prevence** — v takto posílaném skriptu dávej `docker compose exec -T … </dev/null` (nebo skript ulož do souboru a spusť `bash soubor`).
- **Důkaz** — kontrola po nasazení `d5f90f2`: s `</dev/null` proběhly všechny příkazy.

### 6. prosince 2026 — Prettier bez konfigurace přeformátoval celé soubory

- **Příznak** — PR #73 a #74 změnily stovky řádků v `LeaseDocuments.tsx`, `PortalLease.tsx` a `types.ts`: dvojité uvozovky a středníky místo stylu projektu.
- **Příčina** — frontend neměl konfiguraci Prettieru a `npx prettier --write` použil výchozí styl.
- **Prevence** — `frontend/.prettierrc.json` (`singleQuote`, bez `semi`, `printWidth` 120). Tyto volby reprodukují původní soubory beze změny. Prettier spouštěj jen na soubory, které měníš, a zkontroluj `git diff --stat`.
- **Důkaz** — `npx prettier --single-quote --no-semi --print-width 120` nad verzí `67bcca7` souborů `LeaseDocuments.tsx` a `types.ts` → 0 změněných řádků. Formát vrácen v PR k #63.

### 6. prosince 2026 — QR platba s hlavičkou SPA banka odmítla

- **Příznak** — Bankovní aplikace hlásí u QR z portálu „Načítaný QR kód je nevalidní nebo neobsahuje informace pro domácí nebo SEPA platbu“.
- **Příčina** — `core/bank.py` skládal `SPA*1.0*…` místo `SPD*1.0*…` (SPAYD, qr-platba.cz). Test měl stejnou chybu přímo v očekávaném řetězci, takže ji potvrzoval.
- **Prevence** — Formáty pro cizí aplikace testuj proti specifikaci (hlavička, povolené klíče, tvar hodnot), ne jen proti výstupu vlastního kódu. Zprávu do QR posílej bez diakritiky.
- **Důkaz** — `backend/tests/test_spayd.py`; ověření v bance po nasazení (#68).
### 6. prosince 2026 — Caddy přepisoval X-Frame-Options z backendu

- **Příznak** — Náhled PDF v dialogu podpisu v portálu se v produkci nezobrazí (ikona chyby v `<iframe>`), lokálně funguje.
- **Příčina** — `header { X-Frame-Options "DENY" }` v Caddy nastaví hlavičku všem odpovědím a přepíše `SAMEORIGIN` z Djanga (`@xframe_options_sameorigin`). Lokálně Caddy neběží, takže to vývoj nezachytí.
- **Prevence** — Bezpečnostní hlavičky, které může backend u konkrétní odpovědi změnit, nastavuj v Caddy jako výchozí: `?X-Frame-Options "DENY"`. Při ručním testu posílej `GET` (`curl -D - -o /dev/null`); testovací backend z `http.server` na `HEAD` odpoví 501 a hlavičku nepošle.
- **Důkaz** — `frontend/check-caddy-headers.sh` (CI job `docker`): se starou konfigurací `FAIL /api/frame: 'DENY'`, s novou `SAMEORIGIN`, ostatní odpovědi `DENY`.

### 5. prosince 2026 — Odkazy nad sebou v buňce tabulky porušují velikost cíle

- **Příznak** — Axe hlásí `target-size` u odkazu na nemovitost a jména nájemníka v pracovním seznamu Přehledu.
- **Příčina** — Dva textové odkazy na sousedních řádcích mají výšku řádku pod 24 px a jejich cílové oblasti se překrývají (WCAG 2.2, 2.5.8).
- **Prevence** — Odkazy nad sebou dávej s výškou aspoň 24 px (`inline-flex min-h-6 items-center`, řádek s `leading-6`) a tlačítka v úzkém zobrazení přesuň pod text místo samostatného sloupce.
- **Důkaz** — `frontend/src/pages/Overview.tsx`, `e2e/screens.spec.ts` a `e2e/overview.spec.ts`.

### 5. prosince 2026 — Pole modelu `property` zastíní dekorátor `@property`

- **Příznak** — `makemigrations` spadne s `TypeError: 'ForeignKey' object is not callable` na řádku `@property` v modelu `Lease`.
- **Příčina** — V těle třídy je `property = models.ForeignKey(...)` definované dřív než metoda s dekorátorem, takže `@property` odkazuje na pole, ne na vestavěnou funkci.
- **Prevence** — V modelech s polem `property` použij `@builtins.property` (viz `leasing/models.py`, `Lease.tenant_names`).
- **Důkaz** — `uv run python manage.py check` a `uv run pytest` → 45 passed.

### 5. prosince 2026 — Svislý Separator ze shadcn ignoruje třídy ze starších ukázek

- **Příznak** — Čára vedle tlačítka navigace v hlavičce vede přes celou výšku hlavičky až k hornímu okraji a vypadá jako cizí prvek.
- **Příčina** — Aktuální `components/ui/separator.tsx` nastavuje atribut `data-vertical` a třídu `data-vertical:self-stretch`. Třída `data-[orientation=vertical]:h-4` ze starších ukázek shadcn se proto neuplatní.
- **Prevence** — U Separatoru ze shadcn používej varianty `data-vertical:` a `data-horizontal:`, pro krátký oddělovač `data-vertical:h-4 data-vertical:self-center`. Po přidání komponenty zkontroluj vygenerované selektory.
- **Důkaz** — `frontend/src/components/Layout.tsx`, snímky `screens.spec.ts` (hlavička na 1440 a 390 px).

### 5. prosince 2026 — Text inzerátu obsahuje nezlomitelné mezery

- **Příznak** — E2E kontrola `toHaveValue(/12 900 Kč/)` selže, i když text v poli vypadá stejně.
- **Příčina** — `leasing/listing.py` dává mezi číslice a jednotky nezlomitelnou mezeru (U+00A0), aby se „12 900 Kč“ v příspěvku nezalomilo. `toContainText` mezery normalizuje, `toHaveValue` ne.
- **Prevence** — V regulárních výrazech nad hodnotou pole použij `\s`, který U+00A0 zahrnuje.
- **Důkaz** — `frontend/e2e/unit-listing.spec.ts`.

### 5. prosince 2026 — Vodorovně posuvný pruh bez klávesnice

- **Příznak** — Axe na 390 px hlásí `scrollable-region-focusable` u náhledů fotek v dialogu inzerátu.
- **Příčina** — `overflow-x-auto` na seznamu bez fokusovatelného obsahu vytvoří oblast, kterou nejde posunout klávesnicí.
- **Prevence** — Krátké řady náhledů zalamuj (`flex-wrap`). Posuvnou oblast použij jen s fokusovatelným obsahem nebo `tabIndex={0}` a popiskem.
- **Důkaz** — `frontend/e2e/screens.spec.ts` (snímek `1e-inzerat`).

### 5. prosince 2026 — E2E testy zapisují do sdílené databáze

- **Příznak** — Druhé spuštění `npm run e2e` selže na mobilním projektu, zůstatek už není 8 000 Kč.
- **Příčina** — Desktopový test zaznamená platbu 20 000 Kč do vývojové databáze. Opakovaný běh přidá další platbu.
- **Prevence** — Před E2E spusť `manage.py flush --no-input && manage.py seed_demo` (README, sekce Testy). CI začíná s prázdnou databází. Platbu zapisuje jen desktopový projekt, mobilní jen čte.
- **Důkaz** — `frontend/e2e/lease.spec.ts`; po resetu databáze 4 passed.

### 5. prosince 2026 — Výchozí volba ve výběru položek podle pořadí z API

- **Příznak** — V novém dodatku se zvýšení nájmu uložilo jako změna záloh. Náhled ukázal 38 700 Kč místo 22 700 Kč.
- **Příčina** — Výběr „Položka“ předvolil první pravidlo v pořadí z API. API řadí podle `item_key` a `advance-services` je abecedně před `rent`.
- **Prevence** — Ve výběrech, kde správce mění peníze, řaď volby podle významu, tedy nejprve nájemné, a v E2E ověř předvolenou hodnotu. Náhled dodatku před potvrzením chybu odhalil, nespoléhej ale jen na něj.
- **Důkaz** — `frontend/e2e/lease-forms.spec.ts` (`toHaveValue('rent')`, součet 22 700 Kč), řazení v `frontend/src/components/LeaseTerms.tsx`.

### 5. prosince 2026 — `getByLabel` v Playwrightu hledá podřetězec

- **Příznak** — `getByLabel('Nemovitost')` zachytí i pole „Název nemovitosti“ a test selže na nejednoznačném lokátoru.
- **Příčina** — Playwright ve výchozím stavu porovnává popisek jako podřetězec bez ohledu na velikost písmen.
- **Prevence** — U krátkých popisků, které jsou součástí jiných, použij `{ exact: true }`. Totéž platí pro `getByRole(…, { name })`. Do přístupného názvu se počítá i `aria-label` tlačítek, například „Odebrat spolunájemníka“ obsahuje „Spolunájemník“ a „Smlouva Kristýna…“ obsahuje jméno nájemníka.
- **Důkaz** — `frontend/e2e/lease-forms.spec.ts`.

### 5. prosince 2026 — shadcn: tmavé varianty podle systému a test přístupnosti během animace

- **Příznak** — Po `shadcn init` měla pole v prohlížeči s tmavým režimem systému šedé pozadí. Axe hlásil nízký kontrast textu v mobilním Sheet, i když barvy vyhovovaly.
- **Příčina** — Komponenty shadcn obsahují třídy `dark:`. Bez `@custom-variant dark` je Tailwind v4 aplikuje podle `prefers-color-scheme`. Axe navíc měřil Sheet ještě během animace průhlednosti. Neaktivní záložky shadcn (`text-foreground/60`) kontrastem nevyhověly ani po dokončení animace. Taby bez panelů hlásí neplatné `aria-controls`.
- **Prevence** — V `index.css` drž `@custom-variant dark (&:is(.dark *));`. Před kontrolou axe počkej na dokončení animací (`document.getAnimations()`, viz `e2e/screens.spec.ts`). Neaktivní záložky drž v `text-muted-foreground`. Filtr bez panelů stav jako přepínací tlačítka s `aria-pressed`, ne jako Tabs. Vygenerované importy po `shadcn add` zkontroluj, protože CLI zapsal `import { cn } from "cn"` místo `@/lib/utils`.
- **Důkaz** — `frontend/src/index.css`, `frontend/src/components/ui/tabs.tsx`, `PeriodFilter` v `frontend/src/pages/drafts/OverviewDraft.tsx`; `npm run e2e` → 8 passed.

### 5. prosince 2026 — allauth v SPA: chybějící klient a GET na přihlašovací URL

- **Příznak** — Bez `GOOGLE_CLIENT_ID` vrátil `POST /accounts/google/login/` i callback chybu 500 (`SocialApp.DoesNotExist`). `GET /accounts/google/login/` vykreslil vlastní potvrzovací stránku allauth mimo SPA. Plné `include("allauth.urls")` by navíc zpřístupnilo registraci a přihlášení heslem přes šablony allauth.
- **Příčina** — allauth hledá klienta až při požadavku a výjimku nepřekládá. S `SOCIALACCOUNT_LOGIN_ON_GET = False` obsluhuje GET potvrzovací šablonou.
- **Prevence** — Pod `/accounts/` registruj jen Google přihlášení a callback (`google_urlpatterns` v `organizations/auth_adapters.py`). Obal je přesměruje na `/?chyba=google-vypnuto` a GET na `/`. Pozvánkový režim drž v adaptéru: `is_open_for_signup` je `False` a `pre_social_login` připojí jen jednoho aktivního uživatele s ověřeným e-mailem. allauth volá `lookup()` před adaptérem, takže `sociallogin.is_existing` už znamená propojený účet. Celý tok testuj přes skutečné view a nahraď jen výměnu kódu za token a dekódování `id_token`.
- **Důkaz** — `backend/tests/test_google_login.py` (8 testů).

### 5. prosince 2026 — Skrytý vstup pro soubory a axe `label`

- **Příznak** — Po přidání nahrávání dokumentů selhal axe ve všech e2e testech, které kontrolují detail smlouvy: „label: Form elements must have labels @ #document-upload“.
- **Příčina** — Vstup `type="file"` je skrytý třídou `sr-only` a soubory vybírá tlačítko. Čtečka i axe ale vstup pořád vidí a ten neměl přístupný název.
- **Prevence** — Skrytý vstup pro soubory dostane `aria-label` a `tabIndex={-1}`, aby se na něj nedalo přejít Tabem a ovládal se jen tlačítkem.
- **Důkaz** — `frontend/src/components/LeaseDocuments.tsx`, `npm run e2e` → 14 passed.

### 5. prosince 2026 — Lepivá hlavička a axe `target-size` u drobečkové navigace

- **Příznak** — Mobilní e2e `lease-forms` selhal na „target-size“ u `a[href$="najemnici"]` poté, co detail smlouvy dostal výběr kontaktní osoby.
- **Příčina** — Odkaz v drobečkové navigaci měl kolem 20 px na výšku. Při posunu stránky překryla lepivá hlavička nový formulářový prvek, takže axe vyhodnotil dva cíle příliš blízko u sebe.
- **Prevence** — Odkazy v hlavičce mají `inline-flex min-h-6`. Pomocná funkce axe v `e2e/lease-forms.spec.ts` vypisuje i selektor porušení, takže je hned vidět, který prvek to je.
- **Důkaz** — `frontend/src/components/Layout.tsx`, `npm run e2e` → 14 passed.

### 5. prosince 2026 — `useParams` mimo `<Routes>` vrací prázdný objekt

- **Příznak** — Veřejná stránka podpisu ukázala „HTTP 404“, i když stejný token přes `curl` vracel 200.
- **Příčina** — `App` vykreslí `SignDocument` po `useMatch('/podpis/:token')` ještě před kontrolou přihlášení, tedy mimo `<Routes>`. `useParams()` tam vrací `{}`, a tak stránka volala `/api/sign//`.
- **Prevence** — Komponenty vykreslené mimo `<Routes>` dostávají parametry z `useMatch(...).params` jako props.
- **Důkaz** — `frontend/src/App.tsx`, `e2e/signing.spec.ts` → passed.

### 5. prosince 2026 — axe v druhé stránce Playwrightu

- **Příznak** — `AxeBuilder.analyze()` hlásí „Please use browser.newContext()“.
- **Příčina** — Stránka z `browser.newPage()` nemá kontext, který axe potřebuje.
- **Prevence** — Druhého uživatele (například nájemníka bez přihlášení) otevírej přes `browser.newContext()` a `context.newPage()`. Kontext nemá `baseURL`, takže adresu skládej z `page.url()`.
- **Důkaz** — `frontend/e2e/signing.spec.ts`.

### 5. prosince 2026 — Testovací PDF musí být skutečné PDF

- **Příznak** — Po přidání podepsaného PDF by syntetické bajty `%PDF-1.7 … %%EOF` z testů neprošly: pypdf je neumí otevřít.
- **Příčina** — Kontrola nahrání se dívá jen na hlavičku, ale připojení auditní stránky soubor skutečně čte.
- **Prevence** — Backendové testy generují PDF přes fpdf2 (`synthetic_pdf()` v `tests/test_signing.py`), e2e skládá malé platné PDF s tabulkou xref (`syntheticPdf()` v `e2e/signing.spec.ts`). Žádost o podpis nečitelné PDF odmítne s 400.
- **Důkaz** — `test_unreadable_pdf_cannot_be_requested`, `npm run e2e` → 18 passed.

### 5. prosince 2026 — Úprava počáteční migrace, když na ni navazují jiné aplikace

- **Příznak** — Po smazání `leasing/0001_initial.py` kvůli přegenerování hlásí `makemigrations` `NodeNotFoundError`, protože na ni odkazují migrace `ledger` a `signing`.
- **Příčina** — Závislosti ostatních aplikací se načtou dřív, než vznikne nová migrace.
- **Prevence** — Do produkce skládáme změny do 0001: obnovit 0001 z gitu, vygenerovat 0002, její operace přesunout na konec 0001 a 0002 smazat. Pak `dropdb/createdb`, `migrate`, `seed_demo` a `makemigrations --check`.
- **Důkaz** — `makemigrations --check` → No changes po přidání `Tenant.user` (PR #18).

### 5. prosince 2026 — Prettier na existujícím souboru přeformátuje celý soubor

- **Příznak** — Po `prettier --write` na `LeaseTerms.tsx` byl diff přes celý soubor místo pár řádků.
- **Příčina** — Starší soubory nejsou psané ve stylu prettieru a projekt ho nespouští v CI.
- **Prevence** — Prettier spouštět jen na nových souborech; u existujících upravovat ručně a kontrolovat `npm run lint`.
- **Důkaz** — `git diff --stat` u `LeaseTerms.tsx` v PR #18 obsahuje jen změny portálu.

### 5. prosince 2026 — PDF v iframe je prázdné kvůli `X-Frame-Options`

- **Příznak** — Dialog podpisu v portálu ukazoval místo náhledu PDF šedou plochu s ikonou chyby; e2e testy prošly.
- **Příčina** — `XFrameOptionsMiddleware` posílá `X-Frame-Options: DENY` i pro soubory ze stejného webu. Headless Chromium v Playwrightu PDF nevykresluje, takže to test nezachytí.
- **Prevence** — Pohled, který se zobrazuje v iframe, má `@xframe_options_sameorigin`; backendový test kontroluje hlavičku. Náhled PDF ověřit v prohlížeči s PDF prohlížečem (panel aplikace), ne headless screenshotem.
- **Důkaz** — `test_full_flow_in_portal` (bez opravy `assert 'DENY' == 'SAMEORIGIN'`).

### 5. prosince 2026 — Paralelní e2e testy vyčerpaly spojení do PostgreSQL

- **Příznak** — Při 6–8 workerech padaly testy s `remaining connection slots are reserved for non-replication superuser connections`.
- **Příčina** — `conn_max_age=60` drží spojení po dobu 60 s, ale `runserver` obsluhuje každý požadavek v novém vlákně. Každé vlákno si otevře vlastní spojení, které po dobu `conn_max_age` zůstane otevřené.
- **Prevence** — `DJANGO_CONN_MAX_AGE` v `config/settings.py` (výchozí 60); e2e backend ho nastavuje na 0 (`frontend/e2e/env.ts`). Trvalá spojení mají smysl jen u serveru s trvalými vlákny (gunicorn).
- **Důkaz** — `npx playwright test --workers 8` → 22 passed po změně, předtím 4 failed s chybou spojení.

### 5. prosince 2026 — E2E testy závislé na pořadí a sdílených datech

- **Příznak** — Test portálu prošel jen v celé sadě (předpisy pro Byt 2B vytvořil dřívější `lease.spec.ts`), sada běžela s `workers: 1` a vyžadovala ruční `flush && seed_demo` nad vývojovou databází.
- **Příčina** — Všechny testy četly i měnily tytéž zaseté záznamy jedné databáze.
- **Prevence** — Worker Playwrightu běží vždy jen pro jeden projekt, takže jmenný prostor `projekt-pN` (`seed_demo --namespace`) odděluje desktop i mobil i workery. Názvy vytvořených záznamů mají příponu `unique(testInfo)`, test měnící zaseté záznamy používá `freshDemo`. Ověřit `--repeat-each 2`.
- **Důkaz** — `npx playwright test --repeat-each 2 --workers 6` → 44 passed.

### 5. 12. 2026 — Psací písmo bez českých znaků

- **Příznak** — Písma Mrs Saint Delafield a Herr Von Muellerhoff vynechala ve jméně „Řehoř Šťastný-Ďurďová“ písmena Ř, ř, ť, Ď, ď; fpdf2 to hlásí jen varováním a jméno se vykreslí neúplné.
- **Příčina** — Písma pokrývají jen část Latin Extended-A.
- **Prevence** — Nové písmo pro PDF zkontroluj na celou českou abecedu. Test `test_signature_font_has_all_czech_letters` hlídá písmo podpisů.
- **Důkaz** — `backend/tests/test_signing.py`, náhled stránky Podpisy se jmény s háčky.

### 5. 12. 2026 — Přihlášení selže po přepnutí na větev s migrací

- **Příznak** — Přihlášení přes Google i heslem končí chybou, v logu backendu `column organizations_membership.invited_at does not exist`.
- **Příčina** — Vývojový server běží z pracovní kopie, takže po přepnutí na větev s novou migrací používá nový model nad neaktualizovanou vývojovou databází.
- **Prevence** — Konfigurace `backend` v `.claude/launch.json` spouští před `runserver` i `migrate --noinput`. Když server už běží, po přepnutí větve spusť `manage.py migrate`. Při návratu na větev bez migrace přidané nepovinné sloupce nevadí.
- **Důkaz** — `showmigrations organizations` ukázalo neaplikovanou `0002_membership_invitation`; po `migrate` vrací `/api/auth/me` organizace a `/accounts/google/login/` přesměrovává (302).

### 5. 12. 2026 — Avízo banky: ověření podpisu a diakritika

- **Příznak** — Avízo uložené z Gmailu má navíc hlavičky ARC a `Authentication-Results`; parser hledající text bez diakritiky musí najít jméno plátce i s diakritikou.
- **Příčina** — Gmail přidává vlastní hlavičky, ale podpis banky (`DKIM-Signature`, d=airbank.cz) zůstává platný. Hlavička From se dá podvrhnout. Odstranění diakritiky přes NFD zachová délku textu jen u předem složených znaků (NFC).
- **Prevence** — Banku poznáváme podle platného DKIM podpisu její domény (`banking/mail.verified_domains` zkouší všechny podpisy), From jen vybírá parser pro neověřené avízo ke kontrole. Text se před odstraněním diakritiky normalizuje na NFC a jméno se bere ze stejné pozice v původním textu. Testy podepisují syntetická avíza vlastním klíčem a podvržené i upravené avízo musí skončit ke kontrole.
- **Důkaz** — `backend/tests/test_banking.py` (`test_doubtful_notices_wait_for_the_manager`), lokální ověření skutečného avíza Air Bank 5. 12. 2026.

### 5. 12. 2026 — Caddy: `respond` se neuplatní před `handle`

- **Příznak** — Ve `frontend/Caddyfile` mělo `respond @admin 404` skrýt `/admin/`, ale adresa vracela 200 (index.html aplikace).
- **Příčina** — Caddy řadí direktivy podle pevného pořadí, ne podle zápisu: `handle` je před `respond`, takže `/admin/` zachytil obecný `handle` se SPA.
- **Prevence** — Výjimky z cest piš jako samostatný `handle @matcher { respond … }`, který Caddy vyhodnotí jako první shodu. Po změně Caddyfile ověř lokálně stavem `/admin/` a `/static/…` na veřejném portu (má být 404).
- **Důkaz** — Lokální běh `infra/server/compose.yaml`: před opravou `/admin/` 200 s HTML aplikace, po opravě 404; admin přes `127.0.0.1:8080` 200.

### 5. 12. 2026 — Celery v kontejneru hlásí běh pod rootem

- **Příznak** — Worker spuštěný jako uživatel 10001 vypisuje `SecurityWarning: You're running the worker with superuser privileges`.
- **Příčina** — `useradd --system` nezaložil skupinu 10001. Celery nenajde skupinu v `/etc/group` a předpokládá root.
- **Prevence** — `backend/Dockerfile` zakládá skupinu `app` (`groupadd --gid 10001`) a uživatele v ní.
- **Důkaz** — `docker compose exec worker id` ukazoval `gid=10001` bez jména; po opravě log workeru varování neobsahuje.

### 5. 12. 2026 — AWS odmítá apostrof v popisu pravidla security group

- **Příznak** — `terraform apply` selhal u `aws_vpc_security_group_ingress_rule` s `InvalidParameterValue: Invalid rule description`; `terraform validate` i `plan` prošly.
- **Příčina** — Popis pravidla security group smí obsahovat jen písmena, číslice, mezery a znaky `._-:/()#,@[]+=&;{}!$*`. Apostrof ani diakritika nejsou povolené a kontroluje to až API.
- **Prevence** — Popisy v `infra/terraform/network.tf` piš bez apostrofů a diakritiky.
- **Důkaz** — Druhý `terraform apply` po úpravě popisů: 2 added; následný plan bez změn.

### 6. prosince 2026 — Náhrada `timezone.localdate` v testu rozbila volání s argumentem

- **Příznak** — Po `monkeypatch.setattr(timezone, "localdate", lambda: TODAY)` padaly testy upomínek s `TypeError: <lambda>() takes 0 positional arguments but 1 was given`.
- **Příčina** — `timezone` je sdílený modul Djanga; náhrada platí pro celý proces, i pro kód, který volá `localdate(value)` (převod času odeslání na datum).
- **Prevence** — Pevné „dnes“ nahrazuj funkcí se stejnou signaturou: `lambda value=None, *a, **k: real(value) if value else TODAY`. Test, který posílá e-mail, potřebuje fixture `db`, protože `mailing.send` zapisuje `SentEmail`.
- **Ověření** — `backend/tests/test_notifications.py` (fixture `fixed_today`), `tests/test_mailing.py` s `db`.

## Šablona záznamu

### Datum — stručný popis problému

- **Příznak** — Co a za jakých podmínek selhalo.
- **Příčina** — Co se podařilo ověřit.
- **Prevence** — Jaký test, databázové omezení, postup nebo pravidlo zabrání opakování.
- **Důkaz** — Odkaz na test, změnu nebo reprodukci se syntetickými daty.

## Ověření DNS záznamu dotazuj na více autoritativních serverů
- **Příznak**: `dig @ns.forpsi.net` hodinu nevracel MX `avize`, přestože byl u Forpsi uložený a pošta už chodila.
- **Příčina**: `ns.forpsi.net` z vývojové sítě neodpovídá (timeout vypadá jako prázdná odpověď u `dig +short`).
- **Prevence**: ptej se všech NS z `dig +short NS <doména>` a porovnej SOA serial; prázdný `+short` bez `status:` neber jako „záznam chybí“.
- **Ověření**: 5. 12. 2026 `ns.forpsi.cz` a `ns.forpsi.it` vracely MX se serialem 2026120503, `ns.forpsi.net` nic (PROGRESS, přeposílání pošty).

## GitHub OIDC: repozitář posílá neměnný subject
- **Příznak**: první běh jobu `production` skončil `Could not assume role with OIDC: Not authorized to perform sts:AssumeRoleWithWebIdentity`.
- **Příčina**: repozitář má zapnutý neměnný subject (`gh api repos/pupca/mojenajemne/actions/oidc/customization/sub` → `use_immutable_subject: true`), takže token nese `repo:pupca@88190/mojenajemne@1484711900:environment:production`, kdežto trust policy role čekala `repo:pupca/mojenajemne:…`.
- **Prevence**: podmínku `sub` skládej z `github_repository_immutable` (`infra/terraform/github.tf`); při novém repozitáři nebo přejmenování ji zjisti tímto příkazem.
- **Ověření**: 5. 12. 2026 po změně podmínky proběhl job `production` (PROGRESS, nasazení webu a app.mojenajemne.cz).

### 5. prosince 2026 — IP adresa návštěvníka za reverzní proxy

- **Příznak** — Záznam o podpisu v provozu ukazoval IP `172.18.0.6`, adresu kontejneru Caddy v síti Dockeru.
- **Příčina** — Za Caddy je `REMOTE_ADDR` vždy proxy. Skutečná adresa je v `X-Forwarded-For`; Caddy bez `trusted_proxies` hlavičku od klienta zahodí a zapíše adresu spojení (ověřeno kontejnerem `caddy:2-alpine`).
- **Prevence** — IP návštěvníka ber jen přes `signing.api.client_ip` (poslední položka `X-Forwarded-For` při `BEHIND_PROXY`), allauth má `ALLAUTH_TRUSTED_PROXY_COUNT`. Kdyby před Caddy přibyla další proxy (CDN, load balancer), zvyš počet důvěryhodných proxy na obou místech.
- **Ověření** — `backend/tests/test_client_ip.py`.

### 6. prosince 2026 — UUID klíče a pořadí podle `id`

- **Příznak** — Řada řazení používá `id`/`pk` jako pořadí vzniku (podepisující nájemník před pronajímatelem, předpisy se stejnou splatností, pořadí organizací). Náhodné UUIDv4 by je zamíchaly.
- **Příčina** — S celočíselným klíčem bylo `id` zároveň časová osa; kód s tím počítal, aniž to někde stálo.
- **Prevence** — Klíče jsou UUIDv7 z `config.ids.uuid7` (čas + čítač v rámci milisekundy), takže pořadí vzniku platí dál. Kde na pořadí záleží napříč procesy, řaď podle explicitního pole (datum, `position`). ID od klienta mimo URL parsuj přes `config.ids.parse_id`, filtr UUID sloupce neplatnou hodnotou spadne.
- **Ověření** — `backend/tests/test_ids.py`, `tests/test_signing.py` (pořadí podepisujících).

### 6. prosince 2026 — Hláška o výsledku dřív, než stránka dokončí akci

- **Příznak** — `bank.spec.ts` občas (asi 1× z 10) selhal na axe `color-contrast` u tlačítek „Nahrát avízo“ a „Nesouvisí s nájmem“ s kontrastem kolem poloviny běžného; po kontrole už žádná animace neběžela.
- **Příčina** — `run()` v `Bank.tsx` nastavil hlášku hned po odpovědi API, ale `busy` (zakázaná tlačítka s `opacity-50`) zrušil až po novém načtení seznamů. Test čekal na hlášku, spustil axe a tlačítka se povolila uprostřed kontroly; `waitForFunction` na animace proběhl ještě před začátkem přechodu.
- **Prevence** — Hlášku o dokončené akci zobrazuj až ve chvíli, kdy stránka dokončí i navazující načtení, tedy spolu s ukončením `busy`. Pro test je hláška jediný signál, že je stránka hotová. Při podezření na nestabilní axe vypiš `n.any[].data` (barvy, poměr) a opakuj spec s `--repeat-each`.
- **Ověření** — `npx playwright test e2e/bank.spec.ts --project desktop --repeat-each 40` → 40 passed (před opravou 1 selhání z 10–15).

### 6. prosince 2026 — Celery beat s intervalem po restartu nikdy neproběhne

- **Příznak** — V provozu neexistoval žádný předpis, přestože aktivní smlouva měla pravidla. Log beat ukazoval jen `fetch-bank-notices` (každou minutu), `generate-monthly-charges` ani jednou.
- **Příčina** — Úloha měla plán `60 * 60 * 24` (interval). Beat si čas posledního běhu drží v `/tmp/celerybeat-schedule` uvnitř kontejneru; po restartu (každé nasazení) začne interval počítat od startu, takže denní úloha při častějším nasazování neproběhne nikdy.
- **Prevence** — Plánované úlohy dávej na `crontab(...)` podle hodin, ne na interval delší než typická doba mezi nasazeními. Idempotentní úlohy pouštěj spíš častěji (vystavování předpisů každou hodinu). Ověř v logu beat řádek `Sending due task <název>`.
- **Ověření** — `backend/tests/test_lease_start.py::test_charges_job_runs_by_the_clock`; log beat přes SSM (PROGRESS, #43).


### 6. prosince 2026 — Starší odpověď přepíše novější data

- **Příznak** — `platform-admin.spec.ts` občas čekal 2 řádky ve vyhledaných uživatelích a dostal 51; jindy náhodně různé testy po akci, která znovu načítá data.
- **Příčina** — `useApi` ukládal každou odpověď, která přišla. Při hledání za psaní nebo opakovaném `reload()` může starší (pomalejší) požadavek doběhnout až po novějším a přepsat jeho výsledek.
- **Prevence** — Načítání dat dělej přes `useApi`, který bere jen odpověď na poslední požadavek. Kde načítáš ručně v `useEffect`, zahoď výsledek po změně vstupu (příznak `cancelled` v úklidu efektu). V testu takové místo prověř zdržením starší odpovědi přes `page.route`.
- **Ověření** — e2e „hledání: pomalejší starší odpověď nepřepíše výsledek (#116)“ v `frontend/e2e/platform-admin.spec.ts` (bez opravy selže).

### 6. prosince 2026 — Zahlcený prohlížeč v e2e po `page.reload()`

- **Příznak** — `expect(...).toBeChecked()` hned po `page.reload()` skončil „element(s) not found“ po 5 s, ačkoli trace ukazuje všechny odpovědi API včas a konečný DOM správný.
- **Příčina** — Při 4 workerech nahrává Vite dev server ~100 nebalených modulů na každou navigaci; stránka pak několik sekund nekreslí ani nespouští skripty (záznam obrazovky bez snímků, React nezpracoval odpověď, která už přišla). Výchozí timeout `expect` 5 s nestačil.
- **Prevence** — `expect.timeout` v `playwright.config.ts` je 10 s. Než sáhneš po zvýšení timeoutu, ověř v trace (`1-trace.network`, `screencast-frame`, poslední `frame-snapshot`), že data dorazila a chyba není v aplikaci.
- **Ověření** — trace běhu 4 (#116), celá sada 5× za sebou po změně.
