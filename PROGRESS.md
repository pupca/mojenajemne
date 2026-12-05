# Stav projektu

**Stav k 5. prosinci 2026** — Do `main` jsou sloučené PR #1–#25: evidence nájmu, nemovitosti a nájemníci, fotky a inzerát, Přehled, přihlášení přes Google, dokumenty ke smlouvě, portál nájemníka s podpisem dokumentů, stránka Podpisy, úprava a mazání smlouvy, lidé v organizaci a bankovní avíza Air Bank s frontou párování. Produkční server v AWS (Stockholm) běží s nasazenou aplikací a čeká, až se zveřejní DNS domény.

| Etapa | Stav | Nejbližší krok |
|---|---|---|
| Evidence nájmu | Sloučeno | Korekce u dodatků se zpětnou účinností, nájemníci smlouvy v dialogu úpravy. |
| Banka | Avíza Air Bank a fronta párování sloučené (PR #25) | Produkční catch-all schránka, parser Raiffeisenbank, import CSV výpisu. |
| Portál | První verze v PR #18: přehled plateb, dokumenty a podpis | Vyúčtování, ukončení přístupu 12 měsíců po konci smlouvy, export údajů. |
| Uzávěrka | Plánováno | Připravit referenční výpočty a podklady. |
| Provoz | https://mojenajemne.cz běží ve Stockholmu, HTTPS a DKIM ověřené, soubory v S3, avíza přes SES | Produkční přístup SES, první nasazení z GitHubu, první správce v produkci. Google klient má produkční adresu a callback (5. 12.), aplikace je ale v režimu „Testing“ — ostatní uživatelé se přihlásí až po zveřejnění nebo přidání mezi testovací uživatele. |

## Dokončené kroky

- **5. prosince 2026 — Příprava projektu.** Doplněna značka Moje nájemné a doména mojenajemne.cz. Připraveny požadavky, etapy, pracovní instrukce a vizuální specifikace s ověřeným kontrastem navržených dvojic barev. Specifikace zahrnuje dodatky se sazbami podle data účinnosti a doplňkový pronájem jednotky, například garážového stání.
- **5. prosince 2026 — Rozhodnutí zadavatele.** Zapsána do [requirements.md](requirements.md#rozhodnutí-zadavatele-5-prosince-2026): saldo jako součet předpisů minus plateb bez alokací na položky, jistota mimo saldo, plné měsíce, bez poplatků z prodlení, QR platba, Celery, přístup jen na pozvánku se sociálním přihlášením, výchozí pravidla pro osobní údaje.
- **5. prosince 2026 — Etapa 1: evidence nájmu.**
  - *Backend* (`backend/`): Django 5.2, DRF, PostgreSQL, Celery. Aplikace `organizations` (organizace, členství, přihlášení session + CSRF, rozsah dat podle organizace v URL `/api/orgs/<id>/…`), `leasing` (nemovitost, jednotka, smlouva, pravidla předpisu s verzemi, dodatky se strukturovanými změnami, náhled dopadu a idempotentní potvrzení), `ledger` (předpisy, platby se stornem, jistoty, saldo, měsíční historie, příjmy po měsících, QR platba). Částky jsou v haléřích (`BigIntegerField`). Překryv verzí téže položky brání databázové omezení (`ExclusionConstraint` nad `daterange`), duplicitní předpis za měsíc brání unikátní omezení `(rule, period)`.
  - *Úlohy*: `manage.py generate_charges [--period RRRR-MM] [--org ID]` a Celery beat úloha `ledger.tasks.generate_current_month` (denně, idempotentní).
  - *Demo data*: `manage.py seed_demo` založí organizace Pilot a Druhá správa, byt 2B, stání G12 a smlouvu 25 000 + 3 000 Kč.
  - *Frontend* (`frontend/`): React 19 + TypeScript + Vite + Tailwind s tokeny z DESIGN.md. Přihlášení, seznam smluv, detail smlouvy (zbývá uhradit, stav, nejbližší splatnost, QR platba a kopírovatelné údaje, historie po měsících s rozpadem, vystavení předpisu, vlastní položka nebo počáteční dluh, záznam platby, storno platby, jistota).
  - *Správa dat*: Django admin na `/admin/` pro nemovitosti, jednotky, smlouvy, pravidla a dodatky.
- **Ověření**
  - `cd backend && uv run pytest` → 14 passed. Pokrývá celý pilotní scénář kroky 1–5 přes API, opakované generování, souběžné generování z 5 vláken (1 sada předpisů), překryv verzí sazby odmítnutý databází, blokaci dodatku nad vystavenými předpisy, storno platby, přeplatek jako kredit, počáteční dluh, jistotu mimo saldo, QR řetězec a izolaci organizací přes přímá ID (404).
  - `uv run ruff check . && uv run ruff format --check .` → čisté.
  - `cd frontend && npm run build` → OK, `npm run lint` → 0 chyb, 2 varování.
  - `npm run e2e` (Playwright + axe, 1440 px a iPhone 13 / 390 px) → 4 passed: předpis, opakované vystavení bez duplicity, částečná platba 20 000 Kč → zbývá 8 000 Kč, QR kód, žádné porušení WCAG 2.2 AA podle axe, druhá organizace nevidí smlouvu ani přes přímý odkaz.
  - `docker compose config` je platný. Sestavení obrazu backendu nešlo ověřit v cloudovém prostředí agenta (proxy s vlastním certifikátem blokuje pip uvnitř Dockeru); ověřuje ho job `docker` v CI.

- **5. prosince 2026 — Formuláře pro založení smlouvy a dodatku** (větev `claude/lease-forms` z `main` po sloučení PR #1).
  - *Nová smlouva* (`frontend/src/pages/LeaseNew.tsx`, `/smlouvy/nova`, tlačítko na seznamu smluv): evidovaná nebo nová jednotka, včetně nové nemovitosti, dále nájemníci, doba nájmu, splatnost, aktivace, účet, VS a měsíční položky s průběžným součtem. Vše se uloží jedním požadavkem v transakci (`POST /leases/` s `new_unit` a `initial_rules`, `backend/leasing/api.py`). Server ověřuje VS (jen číslice), den splatnosti 1–31, konec po začátku a jednotku nebo nemovitost jen z aktivní organizace. Při chybě nevznikne nic. Aktivní smlouva označí jednotku jako pronajatou.
  - *Smlouva a dodatky* (`frontend/src/components/LeaseTerms.tsx`, v detailu smlouvy): aktuální položky (u budoucí smlouvy od jejího začátku), naplánované změny, ukončené položky a seznam dodatků se stavem Koncept, Potvrzený nebo Naplánovaný. Nový dodatek obsahuje změny sazby nebo nové položky, například stání s jednotkou a platností do. Po uložení se zobrazí náhled dopadu: dosud a nově, měsíční součet s rozdílem, varování a dotčené vystavené předpisy, které potvrzení blokují. Pak lze dodatek potvrdit, nebo koncept smazat (`DELETE` jen u konceptu, potvrzený vrací 409). Chybí-li `item_key` nové položky, odvodí se z popisu.
  - Chyby z API se zobrazují u konkrétních polí, i u vnořených (`fieldErrors` převádí vnořené chyby na klíče `changes.0.amount`). Zpráva o úspěchu po přesměrování se po obnovení stránky už nezobrazí.
- **Ověření (lokálně, macOS, PostgreSQL 14)**
  - `cd backend && uv run pytest` → 28 passed (14 nových v `tests/test_lease_forms.py`: založení s novou a existující jednotkou, 7 validačních případů bez částečného uložení, unikátní klíče položek, cizí nemovitost odmítnuta, validace dodatku, nová položka bez klíče a mazání jen konceptu, včetně 404 pro jinou organizaci). Ruff a `makemigrations --check` jsou čisté.
  - `cd frontend && npm run lint` → 0 chyb, 2 původní varování. `npm run build` → OK.
  - `npm run e2e` po `flush && seed_demo` → 6 passed (nový `e2e/lease-forms.spec.ts` na 1440 i 390 px: založení smlouvy, chyba VS u pole, dodatek 21 000 → 22 700 Kč (+1 700), potvrzení, smazání konceptu, obnovení stránky a axe bez porušení WCAG 2.2 AA na formuláři, dodatku i náhledu).
  - Neověřeno: `docker compose`, protože na tomto počítači neběží Docker.

- **5. prosince 2026 — Rozhraní na shadcn/ui a návrhy obrazovek** (větev `claude/shadcn-ui` z `main` po sloučení PR #2).
  - *Základ*: shadcn/ui (Radix, styl `radix-nova`, ikony lucide) v `frontend/src/components/ui/`, alias `@/` v `tsconfig` a `vite.config.ts`, `frontend/components.json`. Téma v `frontend/src/index.css` převádí paletu z DESIGN.md na tokeny shadcn. Terakota je v tokenu `brand`, protože `accent` je v shadcn plocha pro hover. Tmavé varianty `dark:` platí jen pod třídou `.dark`, ne podle nastavení systému.
  - *Aplikační komponenty* (`frontend/src/components/app-ui.tsx`, dřív `ui.tsx`): Button, Field, SelectField (nativní `<select>` ve stylu shadcn), Panel, Notice (Alert), StatusBadge a ToneBadge (Badge), PageHeader. Stránky zůstaly u stejných popisků, takže původní E2E testy prošly bez úprav.
  - *Rozvržení* (`frontend/src/components/Layout.tsx`): shadcn Sidebar se sbalením na ikony a se Sheet na mobilu. Obsahuje přepínač organizace (zatím jen zobrazuje členství), navigaci, budoucí sekce označené „brzy“, uživatelské menu s odhlášením a hlavičku s drobečkovou navigací (`useBreadcrumbs`).
  - *Stránky*: seznam smluv jako Table se stavem, detail s historií v Table a rozbalením měsíce (Collapsible). Storno platby používá dialog s povinným důvodem místo `window.prompt`. Nová smlouva používá RadioGroup a Checkbox.
  - *Návrhy s ukázkovými daty* (`frontend/src/pages/drafts/`, data v `demo.ts`, označené pruhem „Návrh obrazovky“): přehled správce `/navrhy/prehled`, fronta párování `/navrhy/parovani` (na mobilu detail v Sheet) a portál nájemníka `/navrhy/portal` (mobil první, mimo rozvržení správce). Na API nejsou napojené.
  - *Snímky pro revizi*: `e2e/screens.spec.ts` uloží 1440 a 390 px snímky do `frontend/test-results/screens/`. Ty jsou vložené do `design/mojenajemne.fig` (OpenPencil), stránka „Build shadcn 2026-12-05“. Starší stránka s ručně kreslenými návrhy je nahrazená.
- **Ověření (lokálně, macOS, PostgreSQL 14)**
  - `cd frontend && npx tsc -b` → OK. `npm run build` → OK, s varováním o velikosti chunku. `npm run lint` → 0 chyb, jen varování `only-export-components` z vygenerovaných komponent shadcn.
  - `cd backend && uv run pytest` → 28 passed (backend beze změny).
  - `npm run e2e` po `flush && seed_demo` → 8 passed. Nově `screens.spec.ts`: všechny obrazovky včetně návrhů bez porušení WCAG 2.2 AA podle axe na 1440 i 390 px. `lease-forms.spec.ts` ověřuje dialog storna, tedy chybu bez důvodu a stornovanou platbu s důvodem.

- **5. prosince 2026 — Nemovitosti a nájemníci** (větev `claude/nemovitosti-najemnici` z `main` po sloučení PR #3). Struktura podle rozhodnutí zadavatele v [requirements.md](requirements.md#rozhodnutí-zadavatele-struktura-aplikace-5-prosince-2026).
  - *Model*: nový `leasing.Tenant` s polem pro jméno, e-mailem, telefonem a interní poznámkou. Smlouva má `tenants`, tedy vazbu M:N, a nahrazuje tím textové pole `tenant_names`. To zůstává jako odvozená vlastnost. Migrace všech aplikací jsou znovu vygenerované jako `0001_initial`. Vývojovou databázi je proto potřeba založit znovu: `dropdb mojenajemne && createdb -O mojenajemne mojenajemne && manage.py migrate && manage.py seed_demo`.
  - *API*: `/tenants/` (CRUD, smazání nájemníka se smlouvou vrací 409). Seznam obsahuje smlouvy s příznakem `current` a součet `outstanding` a `overdue`, počítaný třemi skupinovými dotazy (`ledger.services.balances_by_lease`). `/units/` má `occupancy` (obsazená, volná, mimo provoz, odvozeno ze smluv) a `current_lease`, detail jednotky přidává `leases` jako historii nájemníků. Filtr `?property=`. `/properties/` vrací počty jednotek, obsazených a volných. `POST /leases/` přijímá `tenants` (id) a `new_tenants` (osoby založené v téže transakci) a vyžaduje aspoň jednoho nájemníka. Čte `tenant_list`.
  - *Rozhraní*: menu obsahuje Přehled, Nemovitosti, Nájemníci, Platby a banka, Dokumenty a Vyúčtování.
    - Stránky `/nemovitosti`, `/nemovitosti/:id` a `/jednotky/:id`. Detail jednotky ukazuje aktuální nájem, historii nájemníků, akci Nový nájemník u volné jednotky a místo pro fotky a inzerát.
    - Stránky `/najemnici` (stav plateb), `/najemnici/:id` (kontakty, úprava, nájmy, zůstatek) a `/najemnici/novy`. Ten má kroky nájemník nebo spolunájemníci, jednotka, doba, platba a předpis a předvyplní `?jednotka=` nebo `?najemnik=`.
    - Detail smlouvy zůstává na `/smlouvy/:id` s odkazy na nájemníky a jednotku. `/smlouvy` přesměruje na `/najemnici`. Výchozí stránka je `/nemovitosti`.
  - Demo data obsahují bývalého nájemníka bytu 2B (Tomáš Beneš, 2024–2025) pro historii.
- **Ověření (lokálně, macOS, PostgreSQL 14)**
  - `cd backend && uv run pytest` → 35 passed (7 nových v `tests/test_tenants.py`: povinný nájemník, existující a nový spolunájemník, seznam s dluhem po splatnosti, historie a obsazenost jednotky, budoucí a ukončená smlouva, CRUD a ochrana před smazáním, izolace organizací včetně přiřazení cizího nájemníka). Ruff a `makemigrations --check` jsou čisté.
  - `cd frontend && npx tsc -b && npm run lint && npm run build` → OK.
  - `npm run e2e` po `flush && seed_demo` → 8 passed. `lease-forms.spec.ts` prochází postup Nový nájemník se spolunájemníkem, detail nájemníka a historii jednotky. `screens.spec.ts` kontroluje axe na všech nových obrazovkách na 1440 i 390 px. Snímky jsou v `design/mojenajemne.fig` na stránce „Nemovitosti a nájemníci 2026-12-05“.

- **5. prosince 2026 — Fotky, parametry jednotky a inzerát** (větev `claude/fotky-inzerat` z `main` po sloučení PR #4).
  - *Model* (`backend/leasing/models.py`, migrace `0002_unit_listing`): jednotka má plochu, dispozici, podlaží, nabízené nájemné a zálohy (haléře), volné od a popis. Nový `UnitPhoto` s pořadím. První fotka je titulní.
  - *Fotky* (`backend/leasing/photos.py`): upload je nedůvěryhodný vstup. Pillow ověří obrázek (JPEG, PNG, WebP, HEIF; nejvýše 15 MB a 60 Mpx), otočí podle EXIF, zmenší na 2560 px a uloží znovu jako JPEG. Tím odstraní GPS a údaje o fotoaparátu. Soubor má náhodné jméno pod `MEDIA_ROOT/units/<org>/<unit>/`. Nejvýše 30 fotek na jednotku (kontrola pod zámkem jednotky). `MEDIA_URL` není: soubory vrací jen API s kontrolou organizace (`…/photos/<id>/file/`, `Cache-Control: private`).
  - *API*: `/units/<id>/photos/` (seznam, nahrání multipart `image`, smazání, `reorder/`), `/units/<id>/listing/` (titulek a text inzerátu generovaný na serveru, `backend/leasing/listing.py`) a `/units/<id>/photos-zip/` (fotky v pořadí jako ZIP).
  - *Rozhraní* (`frontend/src/components/UnitListing.tsx` na `/jednotky/:id`): karta Inzerát (u volné jednotky zvýrazněná) s dialogem, kde jde text upravit, zkopírovat a stáhnout fotky jako ZIP. Dále panel Parametry a nabídka s dialogem úprav a panel Fotky s nahráním více souborů najednou (chyba u konkrétního souboru), posunem pořadí a smazáním po potvrzení.
  - *Demo data*: volný Byt 3A s parametry a dvěma syntetickými fotkami nakreslenými v Pillow.
- **Ověření (lokálně, macOS, PostgreSQL 14)**
  - `cd backend && uv run pytest` → 44 passed (9 nových v `tests/test_photos.py`: odstranění EXIF a GPS, otočení a zmenšení, soukromé servírování, odmítnutí neobrázku a GIF, limit počtu, pořadí a titulní fotka, smazání souboru, izolace organizací a anonymní přístup, text inzerátu, ZIP, validace parametrů). Ruff je čistý.
  - `cd frontend && npx tsc -b && npm run build` → OK, `npm run lint` → 0 chyb.
  - `npm run e2e` po `flush && seed_demo` → 10 passed. Nový `e2e/unit-listing.spec.ts` na 1440 i 390 px: nová jednotka, parametry s chybou částky, nahrání dvou fotek a odmítnutí neobrázku, změna titulní fotky, text inzerátu, kopírování do schránky, stažení ZIP, smazání fotky, axe bez porušení. `screens.spec.ts` přidává snímky volné jednotky a dialogu inzerátu.
  - Neověřeno: nahrání HEIC z iPhonu na skutečném zařízení (Pillow ho čte jen s pluginem, bez něj upload vrátí srozumitelnou chybu).

- **5. prosince 2026 — Nemovitost bez jednotek** (větev `claude/nemovitost-bez-jednotek`). Rozhodnutí zadavatele: obvykle se pronajímá jeden byt na jedné adrese, jednotky jsou zbytečná úroveň.
  - *Model*: `Unit` a `UnitPhoto` jsou zrušené. `Property` má typ, stav, parametry pro inzerát a fotky (`PropertyPhoto`). Smlouva, pravidla předpisu a změny dodatku odkazují na `property`. Typ položky `unit_rent` je přejmenovaný na `extra_rent` (nájemné za další nemovitost, např. garáž ke smlouvě na byt). Migrace všech aplikací jsou znovu `0001_initial`, vývojovou databázi je potřeba založit znovu (README).
  - *API*: `/properties/` (CRUD; smazání nemovitosti se smlouvou vrací 409), detail s historií smluv a fotkami, `/properties/<id>/photos/`, `listing/`, `photos-zip/`. `/units/` zaniklo. `POST /leases/` přijímá `property` nebo `new_property` (název, adresa, typ).
  - *Rozhraní*: `/nemovitosti` je tabulka s titulní fotkou, typem, stavem a nájemníkem, s akcí Nová nemovitost a menu Upravit / Smazat. `/nemovitosti/:id` je bývalý detail jednotky s úpravou a smazáním v hlavičce. Nový nájemník volí evidovanou nebo novou nemovitost (`?nemovitost=`).
- **Ověření (lokálně, macOS, PostgreSQL 14)**
  - `dropdb && createdb && migrate && seed_demo` → OK. `cd backend && uv run pytest` → 45 passed (nový test CRUD a ochrany nemovitosti), ruff čistý, `makemigrations --check` beze změn.
  - `cd frontend && npx tsc -b` → OK.
  - `npm run e2e` po `flush && seed_demo` → 10 passed. `property-listing.spec.ts` zakládá nemovitost z tabulky, upravuje ji, nahrává fotky, připraví inzerát, smaže ji a ověří, že nemovitost se smlouvou smazat nejde. Axe bez porušení na 1440 i 390 px.

- **5. prosince 2026 — Přehled jako úvodní obrazovka** (větev `claude/prehled`).
  - *Backend* (`backend/ledger/overview.py`, `GET /api/orgs/<id>/overview/?month=RRRR-MM`): čísla za měsíc a pracovní seznam k dnešku, vše spočítané na serveru. Očekáváno = vystavené předpisy za měsíc + plán podle pravidel u aktivních smluv, kde předpis za měsíc ještě není (`planned`). Přijato = platby přijaté v měsíci. Po splatnosti = součet dluhů po splatnosti k dnešku. Pracovní seznam v pořadí: dluh po splatnosti (od nejvyššího, s datem a počtem dní), chybějící předpis za tento měsíc, čekající splatnost, smlouva končí do 60 dnů, nájem začíná do 30 dnů, dodatek s účinností do 60 dnů, volná nemovitost (bez té, která už má podepsanou budoucí smlouvu). Koncepty smluv a nemovitosti mimo provoz se nezapočítávají. Dále 5 posledních plateb.
  - *Rozhraní* (`frontend/src/pages/Overview.tsx`, `/prehled`): výchozí stránka po přihlášení, položka Přehled v menu už není návrh. Přepínač měsíce, čtyři karty, tabulka K vyřízení s akcí u každé položky (na mobilu pod textem) a poslední platby. Návrh `/navrhy/prehled` je zrušený a přesměruje sem.
  - *Demo data*: Byt 1C (Tereza Malá, listopad uhrazen 12 000 z 19 000 Kč) a Garáž G4 (Martin Kolář, smlouva do 31. 1. 2027). Byt 2B má dál prázdnou evidenci kvůli pilotnímu E2E testu.
- **Ověření (lokálně, macOS, PostgreSQL 14)**
  - `cd backend && uv run pytest` → 48 passed (3 nové v `tests/test_overview.py`: čísla a pořadí položek s pevným datem, plán bez vystaveného předpisu, budoucí události a ignorované koncepty, API, chybný měsíc 400 a izolace organizací). Ruff čistý.
  - `cd frontend && npx tsc -b && npm run lint` → OK, 0 chyb.
  - `npm run e2e` po `flush && seed_demo` → 12 passed. Nový `e2e/overview.spec.ts`: po přihlášení Přehled, dluh Byt 1C 7 000 Kč nahoře, končící smlouva garáže, volný byt s akcí inzerátu, přepnutí měsíce, akce vede na smlouvu, axe bez porušení na 1440 i 390 px.
  - Akce „Vystavit předpis“ zatím otevře smlouvu, kde se předpis vystaví. Přímé vystavení z přehledu je možné doplnit.

- **5. prosince 2026 — Přihlášení přes Google** (větev `claude/google-login`).
  - *Backend*: django-allauth 65 jen pro Google. V `config/urls.py` jsou pod `/accounts/` jen přihlášení a callback, bez registrace a stránek allauth. Adaptéry v `backend/organizations/auth_adapters.py` drží pozvánkový režim: registrace je zavřená a Google přihlásí jen jednoho aktivního uživatele s ověřeným e-mailem a při prvním přihlášení jeho účet připojí. Chyby vrací na `/?chyba=bez-pozvanky|neovereny-email|neaktivni|google-vypnuto|google`. Klient se nastavuje z `GOOGLE_CLIENT_ID` a `GOOGLE_CLIENT_SECRET`. `/api/auth/csrf/` vrací `google: true|false`. Nový příkaz `manage.py add_member <email> [--organization ID] [--role owner|manager] [--name]` přidá člena bez hesla.
  - *Frontend*: `Login.tsx` zobrazí tlačítko „Přihlásit se přes Google“ jen při nastaveném klientovi. Jde o klasický POST formulář s CSRF tokenem. Chybový kód ukáže jako hlášení a odstraní ho z adresy. Vite proxy obsluhuje i `/accounts`. `.claude/launch.json` načítá `backend/.env`.
  - *Autentizace API se nemění*: session cookie (HttpOnly, SameSite=Lax, Secure mimo DEBUG) a CSRF hlavička. Po přihlášení přes Google vzniká stejná Django session.
- **Ověření (lokálně)**
  - `cd backend && uv run pytest` → 56 passed (8 nových v `tests/test_google_login.py`). Celý redirect a callback tok běží přes skutečná view, nahrazená je jen výměna kódu a dekódování `id_token`. Testy pokrývají pozvaného uživatele s připojením účtu, opakované přihlášení podle propojeného účtu, cizí a neověřený e-mail bez vzniku uživatele, zablokovaného uživatele, GET a chybějící CSRF, chybějícího klienta a příkaz `add_member`. Ruff je čistý a `makemigrations --check` hlásí No changes.
  - Prohlížeč s fiktivním klientem: tlačítko se zobrazí a chyba z `?chyba=` se vypíše. `curl` přes Vite proxy na POST → 302 na accounts.google.com s `redirect_uri=http://localhost:5173/accounts/google/login/callback/`.
  - `npx tsc -b && npm run lint` → 0 chyb; `npm run e2e` → 12 passed (lokátory „Přihlásit se“ jsou nově `exact`).
  - Skutečné přihlášení proti Google ověřil zadavatel 5. 12. 2026 (`pupca@pupca.cz`, přidaný přes `add_member`).
- **5. prosince 2026 — Správa dat jen pro staff** (větev `claude/admin-link`). Odkaz „Správa dat“ (Django admin) se v postranním panelu zobrazí jen uživateli s `is_staff` (`/api/auth/me/` vrací `is_staff`). Běžný správce po přihlášení přes Google končil na přihlašovacím formuláři adminu se zelenou hláškou „Successfully signed in“ od allauth. `AccountAdapter.add_message` je proto prázdný. Ověřeno: test `test_invited_user_logs_in_and_gets_linked` bez opravy selže, s ní projde, backend → 56 passed; v prohlížeči správce `spravce@pilot.test` odkaz nevidí.

- **5. prosince 2026 — Nájemné placené předem** (větev `claude/advance-payment`, podle platebních podmínek ve smlouvách zadavatele).
  - `Lease.charge_due_date(period)` (`backend/leasing/models.py`). Při platbě předem je měsíc M splatný v den splatnosti měsíce M−1 a první měsíc v den začátku nájmu, nikdy dřív. `Lease.periods_to_issue(today)` vrací tento a u plateb předem i příští měsíc.
  - `ledger.services.generate_due` volá denní úloha `generate_current_month` i `manage.py generate_charges` bez `--period`. Saldo k datu nově zahrnuje i předpisy splatné do toho data, tedy předem placený měsíc.
  - Přehled (`ledger/overview.py`): „Očekáváno“ počítá vše splatné v měsíci (vystavené i plánované). Položka „Chybí předpis“ hlídá i příští měsíc u plateb předem.
  - Frontend: v detailu smlouvy je text „platí se předem, do 15. dne předchozího měsíce“.
- **Ověření (lokálně)**
  - `cd backend && uv run pytest` → 61 passed (5 nových v `tests/test_advance_payment.py`: splatnosti včetně prvního měsíce a začátku po dni splatnosti, vystavení 1. 12. za prosinec i leden a idempotence, dluh 16. 12. za leden a saldo k datu, Přehled za listopad a prosinec a položka Chybí předpis, API). Ruff je čistý.
  - `npx tsc -b && npm run lint` → 0 chyb. `npm run e2e` → 12 passed.
  - V prohlížeči: Byt 1C ukazuje „platí se předem, do 15. dne předchozího měsíce“. Přehled ukazuje dluh od splatnosti 15. 10. (předpis za listopad).
  - Zbývá: inflační navýšení k 1. lednu a smluvní pokuta z prodlení (ve smlouvách zadavatele, aplikace je zatím neřeší).
- **5. prosince 2026 — Platba předem jako jediný režim** (větev `claude/advance-only`, rozhodnutí zadavatele). Odstraněno pole `Lease.pays_in_advance` i volba ve formuláři. Každá smlouva je placená předem, včetně pilotního scénáře: prosinec je splatný 15. 11. (`mojenajemne-pilot.md`, `tests/test_pilot.py`). Testy Přehledu a e2e `overview.spec.ts` počítají se splatností v předchozím měsíci. Pořadí dluhů v e2e už nepředpokládá, že první je Byt 1C, protože pilotní spec může nechat po splatnosti i Byt 2B. Ověřeno: pytest → 60 passed, ruff čistý, tsc bez chyb, e2e → 12 passed.

- **5. prosince 2026 — Dokumenty ke smlouvě** (větev `claude/lease-documents`).
  - Samostatná sekce Dokumenty z navigace zmizela, protože dokument vždy patří ke smlouvě (rozhodnutí zadavatele, viz requirements.md).
  - Model `LeaseDocument` (`backend/leasing/models.py`): smlouva, volitelný dodatek téže smlouvy, typ (nájemní smlouva, dodatek, předávací protokol, vyúčtování, jiný), název, původní název souboru, velikost, `published` a kdo nahrál. Model je v `leasing/0001_initial`.
  - API `/api/orgs/<org>/leases/<lease>/documents/` umí seznam, nahrání (multipart `file`, `kind`, `amendment`), úpravu, smazání a `…/<id>/file/`.
  - Kontrola nahrání (`backend/leasing/documents.py`): povolené jsou PDF, DOCX, JPG a PNG do 20 MB. Obsah musí odpovídat příponě podle prvních bajtů. Soubor dostane náhodný název v `MEDIA_ROOT/documents/<org>/<lease>/`. Stahuje se jen přes API jako příloha s původním názvem, `Cache-Control: private, no-store` a `CSP: sandbox`. Po smazání záznamu se smaže i soubor.
  - Frontend: panel Dokumenty v detailu smlouvy (`frontend/src/components/LeaseDocuments.tsx`). Nabízí výběr typu a dodatku, nahrání více souborů najednou, chyby po souborech, stažení, úpravu, zveřejnění nájemníkovi a smazání s potvrzením.
- **Ověření (lokálně)**
  - `cd backend && uv run pytest` → 67 passed (9 nových v `tests/test_documents.py`). Pokrývají nahrání, náhodnou cestu, stažení s hlavičkami, úpravu, smazání souboru, odmítnutí `.exe`, HTML vydávaného za PDF a prázdného souboru, limit velikosti, dodatek jen z téže smlouvy a izolaci organizací (404 i přes vlastní smlouvu s cizím ID). Ruff je čistý a `makemigrations --check` hlásí No changes.
  - `npx tsc -b && npm run lint` → 0 chyb; `npm run e2e` → 14 passed. Nový `e2e/documents.spec.ts`: nahrání platného a podvrženého PDF, stažení stejných bajtů, zveřejnění, axe, smazání a 404 po smazání. Ručně ověřeno v prohlížeči.
  - Zbývá: verze dokumentu, náhled PDF v aplikaci, elektronický podpis (stav „čeká na podpis / podepsáno“), dokumenty k nemovitosti (PENB, karta bytu) a produkční úložiště (S3 kompatibilní, soukromý bucket).

- **5. prosince 2026 — Kontaktní osoba smlouvy** (větev `claude/lease-contact`). Jde o přípravu na podpisy.
  - `Lease.contact`: FK na nájemníka, je v `leasing/0001_initial`.
  - `Lease.ensure_contact()` a signál `m2m_changed` drží kontakt vždy mezi nájemníky smlouvy. Výchozí je první nájemník. Když kontakt ze smlouvy odejde, přejde role na dalšího. Bez nájemníků je kontakt prázdný.
  - API: `contact` se dá zapsat a musí být nájemník téže smlouvy, jinak vrátí 400. Pole `contact_detail` vrací id, jméno a e-mail.
  - Frontend: v panelu Smlouva a dodatky je výběr „Kontaktní osoba“ (při více nájemnících) nebo jen jméno. Pod tím je, kam chodí e-maily, případně upozornění, že kontakt nemá e-mail.
  - Odkazy drobečkové navigace mají 24 px na výšku (axe target-size).
- **Ověření (lokálně)**
  - `cd backend && uv run pytest` → 70 passed (3 nové v `tests/test_lease_contact.py`). Ruff je čistý a `makemigrations --check` hlásí No changes.
  - `npx tsc -b && npm run lint` → 0 chyb; `npm run e2e` → 14 passed. V jednom běhu předtím jednou selhal mobilní `lease-forms` na `toBeVisible`. Samostatně i v dalším plném běhu prošel, příčinu jsem nezjistil, takže je potřeba ho sledovat.
  - V prohlížeči: Byt 1C s druhým nájemníkem, změna kontaktu a upozornění na chybějící e-mail.
  - Další krok: žádost o podpis dokumentu (osobní odkaz pro kontaktní osobu, kód z e-mailu, zamčení dokumentu, podepsané PDF s auditní stránkou).

- **5. prosince 2026 — Podpis dokumentu** (větev `claude/signatures`).
  - Nová aplikace `backend/signing` obsahuje modely `SignatureRequest` a `Signer`, služby v `services.py`, veřejné API v `api.py` a správu dat jen pro čtení. Migrace je `signing/0001_initial`.
  - Správce volá `POST documents/{id}/signature/` s `{landlord_signs}` a dál `signature/cancel/`, `signature/resend/` a `signature/sign/` (podpis pronajímatele). Podepsat lze jen PDF. Kontaktní osoba musí mít e-mail. Na dokument smí čekat jen jedna žádost (databázové omezení). Zamčený dokument vrací při `DELETE` 409.
  - Veřejné `/api/sign/<token>/` (detail, `file/`, `code/`, `sign/`, `decline/`) běží bez session. Token i kód jsou uložené jen jako hash. Kód platí 10 minut, nový jde poslat po 60 s, nejvýš 10 kódů a 5 pokusů. Špatný pokus se započítá mimo vrácenou transakci. Před podpisem se znovu spočítá SHA-256 souboru.
  - Vývojové e-maily jdou do `backend/.mail/` (filebased backend), v Dockeru do Mailpitu. Odkazy staví `APP_BASE_URL`.
  - Frontend: v panelu Dokumenty je stav podpisu a podepisující. Menu nabízí Vyžádat podpis (dialog s kontaktní osobou a volbou „Podepíšu i já“), Podepsat jako pronajímatel, Poslat odkaz znovu a Zrušit žádost. U zamčeného dokumentu chybí Smazat. Veřejná stránka `/podpis/:token` (`frontend/src/pages/SignDocument.tsx`) nabízí náhled PDF, stažení, souhlas, kód z e-mailu a odmítnutí s důvodem.
- **Ověření (lokálně)**
  - `cd backend && uv run pytest` → 77 passed (7 nových v `tests/test_signing.py`: celý tok, limity špatného kódu, vypršelý kód, podvržený soubor, odmítnutí, zrušení, nový odkaz, jen PDF a e-mail kontaktu, cizí organizace a neplatný nebo prošlý odkaz). Ruff je čistý a `makemigrations --check` hlásí No changes.
  - `npx tsc -b && npm run lint` → 0 chyb; `npm run e2e` → 16 passed. Nový `e2e/signing.spec.ts` čte odkaz a kód ze souborů v `backend/.mail/`, nájemník podepíše v novém kontextu bez přihlášení, pak podepíše pronajímatel. Spouští i axe na dialogu a veřejné stránce. Veřejnou stránku jsem prohlédl v prohlížeči.
  - Podepsané PDF (`signing/pdf.py`, fpdf2 + pypdf, písmo DejaVu Sans v `signing/fonts/` kvůli diakritice): po posledním podpisu se k původním stránkám připojí záznam o podpisu. Uloží se do `SignatureRequest.signed_file` s otiskem `signed_sha256` a odejde všem podepisujícím e-mailem jako příloha. Stahuje se přes `documents/{id}/signed-file/` a veřejně přes `/api/sign/<token>/file/?signed=1`. Podpis lze vyžádat jen u čitelného PDF bez hesla (jinak 400).
  - Už podepsané dokumenty: `SignatureRequest.method = external`. Správce je označí při nahrání (`signed=1`, volitelně `signed_on`) nebo dodatečně přes `signature/external/` (datum, poznámka). Dokument je zamčený, `signature/cancel/` označení zruší. Databázové omezení povoluje jen jeden dokončený podpis na dokument.
  - Dialog dokumentu (`frontend/src/components/DocumentDialog.tsx`) se otevře kliknutím na název. Ukazuje údaje o souboru, stažení originálu i podepsaného PDF a celý podpis: vyžádání, označení „Už je podepsaný“, podepisující s časem, ověřením a IP, otisky, akce a dřívější žádosti. Při nahrávání je volba „Nahrávám už podepsané dokumenty“ s datem.
  - Na přání zadavatele je vše v jednom PR (#17).
- **Ověření podepsaného PDF a dialogu (lokálně)**
  - `uv run pytest` → 79 passed (test celého toku kontroluje 2 stránky PDF, text auditní stránky, otisk, e-mail s přílohou a veřejné stažení; nové testy nečitelného PDF a označení mimo aplikaci). Ruff je čistý a `makemigrations --check` hlásí No changes.
  - `npm run e2e` → 18 passed. `signing.spec.ts` prochází podpis přes dialog, stáhne podepsané PDF a ve druhém testu nahraje podepsaný dokument, zruší označení a označí ho znovu, obojí s axe. Auditní stránku a dialog jsem prohlédl.
  - Další krok: portál nájemníka (podpis bez odkazu z e-mailu), případně kvalifikované časové razítko k podepsanému PDF.

- **5. prosince 2026 — Tabulka dokumentů a dialog nahrávání** (větev `claude/documents-table`).
  - Panel Dokumenty v detailu smlouvy (`frontend/src/components/LeaseDocuments.tsx`) ukazuje dokumenty v tabulce se sloupci Dokument, Typ, Podpis, Nahráno a Nájemník. Na užších obrazovkách se Typ, Nahráno a Nájemník schovají a typ se přesune pod název. Každý řádek má menu akcí.
  - Nahrávání je v dialogu „Nahrát dokumenty“: česká zóna pro výběr nebo přetažení souborů, typ, dodatek a volba „Dokumenty jsou už podepsané“ s datem. Soubory, které se nenahrají, zůstanou v dialogu i s chybou.
- **Ověření (lokálně)**
  - `npx tsc -b && npm run lint` → 0 chyb; `npm run e2e` → 18 passed (`documents.spec.ts` a `signing.spec.ts` nahrávají přes dialog, axe na dialogu). V prohlížeči jsem prohlédl tabulku a dialog v úzkém okně.

- **5. prosince 2026 — Portál nájemníka a podpis v portálu** (stejná větev `claude/documents-table`, PR #18, na přání zadavatele v jednom PR).
  - *Přístup*: `Tenant.user` a `portal_invited_at` (`backend/leasing/models.py`). Nová aplikace `backend/portal`: `invites.py` (pozvánka, odkaz na nastavení hesla přes `default_token_generator`, stav none/invited/active, znovupoužití účtu se stejným e-mailem) a API `/api/portal/leases/…` (detail se saldem, QR, měsíční platbou, historií a platbami; dokumenty zveřejněné nebo k podpisu; soubor, `sign/`, `decline/`). Rozsah je vždy `Lease.objects.filter(contact__user=user)`, jinak 404. Správce zve přes `POST tenants/{id}/portal-invite/`.
  - *Heslo*: `/api/auth/password/check|set|reset/` (`backend/organizations/api.py`), platnost odkazu 7 dní (`PASSWORD_RESET_TIMEOUT`). Frontend `/heslo/:uid/:token` a `/zapomenute-heslo` (`frontend/src/pages/SetPassword.tsx`), odkaz „Zapomněli jste heslo?“ na přihlášení.
  - *Podpis*: jednorázový odkaz a kód z e-mailu jsou zrušené (pole tokenu a kódu, veřejné `/api/sign/*` i stránka `SignDocument.tsx`). Nájemník podepisuje přihlášený v portálu, ověření je „přihlášení do portálu nájemníka (e-mail)“. `signature/resend/` nahradilo `signature/remind/`. Po dokončení vrací `documents/{id}/file/` i portálový soubor jen podepsané PDF, akce `signed-file` zmizela.
  - *Podepsané PDF* (`backend/signing/pdf.py`): za originálem je stránka „Podpisy“ (role, jméno písmem podpisu DejaVu Serif Italic, čára, datum a razítko „Podepsáno elektronicky“) a pak záznam o podpisu.
  - *Frontend*: `frontend/src/pages/portal/` (PortalApp, PortalLease: zbývá uhradit, QR, měsíční platba, záložky Dokumenty a Předpisy a platby, dialog podpisu s náhledem PDF). Uživatel bez organizace a s portálem dostane jen portál. V detailu smlouvy je u kontaktní osoby stav portálu a tlačítko „Pozvat do portálu“. Návrh portálu a skupina „Pohled nájemníka“ v menu zmizely.
  - *Skeletony místo „Načítám“*: `frontend/src/components/skeletons.tsx` pro přihlášení, Přehled, detail smlouvy, nového nájemníka, portál a náhled dodatku.
  - *Demo*: Jana Nováková (Byt 2B) má přístup `jana.novakova@example.test` / `demo-heslo-2026`.
- **Ověření (lokálně)**
  - `uv run pytest` → 83 passed (`tests/test_signing.py` 7 testů: celý tok v portálu se 3stránkovým PDF a stažením jen podepsané verze, podepisuje jen kontaktní osoba, změněný soubor, odmítnutí, připomenutí, zrušení; `tests/test_portal.py` 6 testů: pozvánka a heslo, pravidla pozvánky, znovupoužití účtu, jen vlastní smlouva a ztráta přístupu, zveřejněné dokumenty, obnova hesla). Ruff čistý, `makemigrations --check` → No changes.
  - `npx tsc -b && npm run lint` → 0 chyb. Po `flush && seed_demo` `npx playwright test` → 20 passed: nájemnice nastaví heslo z pozvánky v e-mailu, podepíše v portálu, správce podepíše v aplikaci, oba stáhnou stejné podepsané PDF; Jana vidí platby a předpisy a `/prehled` ji vrátí do portálu; axe bez porušení.
  - Stránku Podpisy a záznam o podpisu jsem prohlédl ve vygenerovaném PDF, portál na 1280 px i na iPhone 13.
  - Zbývá: přístup nájemníka po skončení smlouvy (12 měsíců), vyúčtování v portálu, kvalifikované časové razítko.

- **5. prosince 2026 — Vyžádání podpisu z tabulky a při nahrání** (PR #18).
  - V tabulce dokumentů má nepodepsané PDF v řádku tlačítko „Vyžádat podpis“ (na úzké obrazovce pod názvem) a stejnou položku v menu. Dialog dokumentu se otevře rovnou na žádosti (`startWithRequest` v `DocumentDialog.tsx`).
  - Dialog nahrávání má volbu Podpis: Bez podpisu, Vyžádat podpis od nájemníka (s „Podepíšu i já jako pronajímatel“), Dokumenty jsou už podepsané. Backend přijímá `request_signature` a `landlord_signs` při `POST documents/`; žádost běží ve stejné transakci, takže když selže (ne-PDF, kontakt bez e-mailu, nečitelné PDF), dokument se neuloží a soubor zůstane v dialogu s chybou.
- **Ověření (lokálně)**
  - `pytest` → 84 passed (nový `test_upload_and_request_signature_at_once`). Ruff čistý.
  - `tsc -b`, lint 0 chyb; po `flush && seed_demo` Playwright → 22 passed (podpis z tlačítka v řádku, nový test nahrání s žádostí, axe). Řádek a dialogy jsem prohlédl na 1440 a 390 px.

- **5. prosince 2026 — Dokumenty na Přehledu a oprava dialogu podpisu v portálu** (PR #18).
  - *Přehled* (`backend/ledger/overview.py`, `_document_items`): v „K vyřízení“ jsou nové položky „Čeká na váš podpis“ (pronajímatel = přihlášený uživatel, hned po dluzích), „Nepodepsaný“ nebo „Podpis odmítnut“ (smlouva a dodatek bez podpisu) a „Čeká na nájemníka“ s počtem dní. Odkaz vede na `/smlouvy/{id}?dokument={id}` (u nepodepsaného PDF s `&podpis=1`) a detail smlouvy otevře dialog dokumentu (`LeaseDocuments.tsx`).
  - *Portál*: náhled PDF v dialogu podpisu byl prázdný, protože Django posílá `X-Frame-Options: DENY`. Portálový soubor má teď `xframe_options_sameorigin`. Dialog se vejde do okna (náhled se zmenší, patička s „Podepsat dokument“ je přilepená dole).
- **Ověření (lokálně)**
  - `pytest` → 85 passed (`test_documents_to_sign` v `tests/test_overview.py`; `test_full_flow_in_portal` ověřuje `X-Frame-Options: SAMEORIGIN`, bez opravy padá s `DENY`). Ruff čistý.
  - `tsc -b`, lint 0 chyb; po `flush && seed_demo` Playwright → 22 passed (správce podepisuje z odkazu na Přehledu, dokument čekající na nájemníka je na Přehledu, axe). Náhled PDF v dialogu jsem ověřil v prohlížeči v okně 800 × 600, Přehled na 1440 a 390 px.

- **5. prosince 2026 — Podepisují vždy obě strany** (PR #18, rozhodnutí zadavatele). Volba „Podepíšu i já jako pronajímatel“ zmizela; pronajímatel je podepisující vždy. Místo ní je „Podepsat hned za pronajímatele“ v dialogu dokumentu i v nahrávání: správce podepíše při odeslání žádosti (`request_signature(..., sign_now, ip, user_agent)`, API `sign_now`), zbývá podpis nájemníka. V portálu se prázdný seznam předpisů nevykresluje (jen „Zatím žádné předpisy“); e2e test portálu už nezávisí na pořadí testů.
- **Ověření** — `pytest` → 85 passed (nahrání s `sign_now` ověřuje podpis pronajímatele s ověřením a prohlížečem). Po `flush && seed_demo` samotný `signing.spec.ts` → 8 passed, celý Playwright → 22 passed.

- **5. prosince 2026 — Rychlejší a nezávislé e2e testy** (větev `claude/faster-e2e`).
  - Playwright spouští vlastní stack (`frontend/playwright.config.ts`, `webServer`): backend na 8001 s databází `mojenajemne_e2e` a Vite na 5174. Vývojová databáze a servery zůstávají netknuté, odpadá ruční `flush && seed_demo` i obnova účtu po testech.
  - `manage.py e2e_db` vytvoří čistou databázi kopií šablony `mojenajemne_e2e_tpl` (asi 2 s). Šablonu přestaví jen po změně migrací a odmítne databázi, jejíž název nekončí na `_e2e`.
  - `seed_demo --namespace NS` založí samostatnou sadu demo dat (organizace „Pilot NS“, e-maily `spravce+NS@pilot.test`) a vypíše JSON s ID. Fixture `demo` v `frontend/e2e/fixtures.ts` ji zakládá pro každého workera, `freshDemo` pro test, který mění zaseté záznamy. `signIn()` přihlašuje přes API.
  - `fullyParallel`, 4 workery lokálně, 2 v CI. `DJANGO_CONN_MAX_AGE=0` pro e2e backend. CI job e2e už servery nespouští sám.
- **Ověření (lokálně)**
  - Dřív: `workers: 1`, 22 testů za 1,6 min plus ruční reset DB. Teď `npx playwright test` → 22 passed za 44–46 s (celkový čas testů 116 s, režie startu asi 12 s; jeden test i se startem 14 s).
  - `--repeat-each 2 --workers 6` → 44 passed; `--workers 8` → 22 passed.
  - Neověřeno: CI job e2e (běží jen na větvi `deploy`).

- **5. prosince 2026 — Stránka Podpisy jako podpis rukou** (větev `claude/signature-script`).
  - `backend/signing/pdf.py`: jméno písmem Ms Madi (OFL, `signing/fonts/MsMadi-Regular.ttf` s licencí), které vypadá jako rychlý podpis propiskou: modrý inkoust, sklon, mírně do kopce, slova nestejně velká a posazená, křestní jméno menší, bez tahu pod jménem (zadavatel 5. 12. 2026). Odchylky se odvozují ze jména, takže stejné jméno se vykreslí vždy stejně. Pod přerušovanou linkou je tištěné jméno, role a „podepsáno elektronicky …, ověřeno …“. Bez zelených razítek. Pro písmena, která písmo nemá, je záložní DejaVu.
  - Písmo vybrané podle vykreslení české diakritiky. Alex Brush (předchozí volba) vypadalo jako kaligrafie, Allura má špatně umístěný háček u Ť, Mrs Saint Delafield a Herr Von Muellerhoff nemají Ř, ř, ť, Ď, ď. Ověřeno: `pytest tests/test_signing.py` (9 passed) a náhled stránky Podpisy se jmény Martin Popelak, Jana Nováková, Řehoř Šťastný-Ďurďová.
  - Jméno pronajímatele se bere z účtu v okamžiku podpisu (dřív při vyžádání), takže změna jména v účtu se projeví i u rozeslaných žádostí.
- **Ověření** — `pytest` → 86 passed (nový `test_landlord_signs_with_the_current_name`), `npx playwright test e2e/signing.spec.ts` → 8 passed (26 s). Stránku jsem prohlédl na náhledu se syntetickými jmény včetně „Řehoř Šťastný-Ďurďová“.

- **5. prosince 2026 — Úprava a mazání smlouvy** (větev `uprava-smlouvy`).
  - `PATCH` smlouvy kontroluje dobu nájmu ve `leasing/services.py` (`change_term`, `lease_locks`). Konec nesmí uříznout vystavené předpisy (chyba uvede nejdřívější možné datum) ani položky dodatku, které začínají později. Měsíční položky, které běžely do konce smlouvy, se s koncem posunou (prodloužení i zkrácení), žádná ho nepřesáhne. Začátek a nemovitost jdou změnit jen bez předpisů, plateb a potvrzeného dodatku; položky od začátku se posunou s ním.
  - `DELETE` smlouvy: 409 se srozumitelným důvodem, pokud má předpisy, platby, jistotu, dokumenty nebo potvrzený dodatek. Jinak smaže i počáteční položky a koncepty dodatků (dřív 500 kvůli `PROTECT`).
  - API vrací v detailu `locks` (důvod zámku začátku a mazání, v seznamu `null`).
  - Frontend: tlačítko „Upravit smlouvu“ v panelu Smlouva a dodatky otevře dialog `components/LeaseEditDialog.tsx` (začátek, konec, den splatnosti, VS, účet, interní reference) s krokem „Smazat smlouvu?“. Po smazání vede na Nemovitosti se zprávou. Den splatnosti platí pro předpisy vystavené od změny.
- **Ověření** — `pytest` → 93 passed (nový `tests/test_lease_edit.py`), `npx playwright test` → 26 passed (nový `e2e/lease-edit.spec.ts` včetně kontroly přístupnosti dialogu), `npm run lint` bez chyb, `npm run build` OK. Dialog prohlédnut na desktopu i mobilu.

- **5. prosince 2026 — Lidé v organizaci a přepínání organizací** (větev `pozvanky-do-organizace`).
  - `organizations/members.py` a `members_api.py`, `/api/orgs/<id>/members/`: seznam vidí každý člen, zvát, měnit roli, posílat pozvánku znovu a odebírat smí jen vlastník (403 s vysvětlením). Svoji roli ani členství nikdo nemění sám, takže organizace má vždy vlastníka. Člen jiné organizace dostane 404.
  - Pozvánka založí účet bez hesla, nebo použije existující (účtu bez e-mailu ho doplní) a pošle e-mail: odkaz na nastavení hesla (stejný jako u portálu, platí 7 dní), u účtu s heslem odkaz na přihlášení. E-mail odchází až po zápisu členství. `Membership.invited_at` a `invited_by` (migrace `0002`).
  - Frontend: stránka `/organizace/lide` (`pages/OrganizationMembers.tsx`) z menu organizace v postranním panelu; dialog Pozvat člověka s popisem rolí, akce v řádku, potvrzení odebrání. Menu organizace přepíná aktivní organizaci (pamatuje si ji prohlížeč) a vede na Přehled; na telefonu se po výběru zavře. `/api/auth/me/` vrací organizace v pořadí členství.
  - `manage.py add_member` zůstává pro prvního vlastníka nové organizace.
- **Ověření** — `pytest` → 98 passed (nový `tests/test_members.py`: pozvání, existující účet, role, odebrání, správce bez práv, jiná organizace), `npx playwright test` → 30 passed (nový `e2e/members.spec.ts`: pozvání, role, opětovné odeslání, odebrání, přepnutí organizace na desktopu i mobilu, přístupnost dialogu a stránky). Stránka a dialog prohlédnuty na desktopu i mobilu.

- **5. prosince 2026 — Bankovní avíza Air Bank a fronta párování** (PR #25, sloučeno).
  - Aplikace `backend/banking`: `BankTransaction` (zdroj, směr, částka v haléřích, účty, VS, kód transakce, ověření, stav, návrh smlouvy, důvod, vazba na `Payment`). Deduplikace omezením na Message-ID (nebo hash) a na kód transakce banky v organizaci.
  - Každá organizace má náhodnou adresu `Organization.inbound_token` @ `INBOUND_EMAIL_DOMAIN` (ne ID, aby nešla uhodnout); vlastník ji může vyměnit. Avízo se přiřadí organizaci podle adresy příjemce.
  - `banking/mail.py`: banka se pozná podle platného DKIM podpisu její domény (`dkimpy`, kontroluje všechny podpisy), ne podle hlavičky From. `banking/airbank.py`: parser šablony „Zvýšení/Snížení zůstatku“ (ověřeno na skutečném avízu 5. 12. 2026, v testech jen syntetická data), částky v haléřích bez floatů.
  - `banking/services.py`: neověřené avízo, odchozí platba, cizí měna, účet mimo smlouvy, neznámý nebo nejednoznačný VS a VS v rozporu s dřívějším účtem plátce čekají na kontrolu; jednoznačný VS nebo známý účet plátce bez VS dají návrh. Zatím se nic nezapisuje automaticky, správce každou platbu potvrdí (první cyklus jen návrhy). Potvrzení vytvoří `Payment` se zdrojem „Z banky“ v transakci.
  - Příjem: nahrání `.eml` v aplikaci, `manage.py ingest_bank_notice`, IMAP schránka (`banking/imap.py`, Celery beat každých 5 min, `manage.py fetch_bank_notices`).
  - Frontend: stránka `/platby` (`pages/Bank.tsx`) místo návrhu `/navrhy/parovani` (přesměrováno, návrh smazán): adresa pro avíza s návodem pro Air Bank, fronta Ke kontrole (zapsat k navržené nebo vybrané smlouvě, nesouvisí s nájmem), Vyřízené s odkazem na smlouvu a vrácením ke kontrole.
- **Ověření** — `pytest` → 116 passed (nový `tests/test_banking.py` s avízy podepsanými testovacím klíčem: parser, normalizace účtů, směrování, duplicity, podvržené a upravené avízo, rozhodování, API, izolace organizací, IMAP přes falešného klienta). Skutečné avízo Air Bank z `~/Downloads` prošlo parserem i DKIM ověřením lokálně, do repozitáře nešlo. `npx playwright test` → 32 passed (nový `e2e/bank.spec.ts`: nahrání avíza, duplicita, nesouvisí a zpět, zápis ke smlouvě; `screens.spec.ts` místo návrhu kontroluje skutečnou stránku), lint a build OK.
- **Zbývá** — Produkční catch-all schránka a doména (rozhodne zadavatel), parser Raiffeisenbank (potřeba vzorků), import CSV výpisu, položka Přehledu „platby ke kontrole“, automatické zapisování jednoznačných plateb po ověřovacím cyklu, lokální IMAP server pro vývoj (GreenMail neumí catch-all).

- **5. prosince 2026 — Produkční provoz** (větev `produkce`). Jeden server v AWS (`eu-central-1`, účet `993298895423`, profil `veracity-serverless`), popis v [infra/README.md](infra/README.md).
  - *Terraform* (`infra/terraform/`): vlastní VPC, EC2 `t4g.small` (AL2023 arm64, IMDSv2, šifrované disky), samostatný datový disk s `prevent_destroy` a denními snapshoty (DLM, 7 dní), Elastic IP. Security group otevírá jen 80 a 443, SSH není. Dále ECR (neměnné tagy, 15 obrazů), soukromý S3 bucket na releasy a zálohy (verzování, jen TLS, expirace), SES identita s DKIM a MAIL FROM, SMTP uživatel omezený na odesílatele z domény, Parameter Store `/mojenajemne/prod/*` s náhodným `DJANGO_SECRET_KEY` a heslem databáze, GitHub OIDC role jen pro prostředí `production`. Stav Terraformu je v S3 bucketu z `infra/bootstrap-state.sh`.
  - *Server* (`infra/terraform/cloud-init.sh`, `infra/server/`): Docker a Compose (ověřený sha256), swap 2 GB, datový disk `/srv/data`, noční záloha (`pg_dump` a soubory do S3) a týdenní bezpečnostní aktualizace. `deploy.sh` složí `.env` z Parameter Store, stáhne obrazy, spustí `migrate` a `collectstatic`, zapne stack a ověří odpověď backendu.
  - *Obrazy*: `backend/Dockerfile` (gunicorn, bez dev závislostí přes `UV_SYNC_ARGS=--no-dev`, uživatel `app` 10001) a `frontend/Dockerfile` (build SPA a Caddy). `frontend/Caddyfile`: HTTPS, bezpečnostní hlavičky, `/api` a `/accounts` na backend, `/admin` a `/static` zvenku 404, admin jen na `127.0.0.1:8080`.
  - *Django*: `DJANGO_BEHIND_PROXY` (`SECURE_PROXY_SSL_HEADER`), SMTP přihlášení a TLS pro SES (`EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`), `STATIC_ROOT` z prostředí. Závislost `gunicorn`.
  - *Deploy workflow*: job `production` na `ubuntu-24.04-arm` sestaví a nahraje obrazy, nahraje `infra/server/` do S3 a přes Session Manager spustí `deploy.sh`.
- **Ověření** — `terraform validate` OK; `terraform plan` proti účtu (bez S3 backendu, v dočasné kopii): 57 to add, 0 to change, 0 to destroy. Lokální běh produkčního `infra/server/compose.yaml` s obrazy z obou Dockerfile (APP_DOMAIN=localhost, interní certifikát Caddy): migrace a collectstatic prošly, všech šest služeb běží, `/` a `/prehled` 200, `/admin/` a `/static/…` zvenku 404, admin a statika přes lokální port 200, HTTP → 308, hlavičky HSTS, nosniff a DENY, `/assets/*` s immutable cache. Přihlášení `spravce@pilot.test` přes HTTPS 200 se Secure cookie, `/api/auth/me/` vrací organizaci Pilot, přihlášení s cizím Refererem 403. Worker zapisuje do `/data/media`, `pg_dump` vytvoří dump s 32 tabulkami. `uv run pytest` 116 passed, ruff čistý.
- **Založení 5. 12. 2026** — `infra/bootstrap-state.sh` a `terraform apply`: 57 zdrojů. První běh selhal na popisu pravidla security group s apostrofem (AWS ho odmítá, opraveno), druhý doplnil zbylá 2. Následný `terraform plan -detailed-exitcode` vrací 0 (bez změn). Server `i-01901a652c15f1e67`, IP `3.65.242.82`, bucket `mojenajemne-prod-993298895423`.
  - cloud-init doběhl za 145 s: Docker Compose v5.8.1, datový disk 20 GB na `/srv/data`, swap 2 GB, časovače záloh a aktualizací. Session Manager hlásí Online.
  - První nasazení ručně z tohoto počítače (stejné kroky jako job `production`: obrazy arm64 do ECR, `infra/server/` do S3, `deploy.sh` přes SSM) s tagem `e71665b`: migrace prošly, běží všech šest služeb, kontrola backendu prošla.
  - Zvenku: `http://3.65.242.82/` vrací 308 na HTTPS. Porty 22, 5432, 6379, 8000 a 8080 jsou zavřené.
  - Záloha: ruční spuštění `mojenajemne-backup.service` nahrálo dump do S3; obnova do zkušební databáze `restore_check` prošla (41 záznamů v `django_migrations`), databáze pak smazána.
- **Neověřeno** — Certifikát Let's Encrypt a přístup přes doménu (DNS `mojenajemne.cz` zatím nemá A ani NS záznamy), odeslání e-mailu přes SES, job `production` v GitHub Actions (chybí proměnné repozitáře).
- **Zbývá** — DNS záznamy z `terraform output dns_records` u správce domény, žádost o produkční přístup SES, proměnné repozitáře `AWS_DEPLOY_ROLE_ARN`, `AWS_INSTANCE_ID` a `OPS_BUCKET`, Google klient s produkčním URI přesměrování, schránka avíz (`BANK_IMAP_*`), první správce v produkci (`createsuperuser` nebo `add_member`).

- **5. prosince 2026 — Přesun produkce do Stockholmu** (větev `produkce-stockholm`). Zadavatel chce produkci v regionu, kde účet nemá jiné služby. Sken EU regionů: Frankfurt měl 3 instance a vlastní VPC jiného projektu, `eu-north-1`, `eu-west-1`, `eu-west-2` a `eu-west-3` byly prázdné (EC2, VPC, Lambda, CloudFormation, DynamoDB, RDS, ECR, SQS, API Gateway, S3, SES identity). Zvolen `eu-north-1`: prázdný, nejlevnější v EU, SES odesílání i příjem (`inbound-smtp.eu-north-1.amazonaws.com`).
  - Frankfurt zrušen (`terraform destroy`, bez skutečných dat), nový stav Terraformu v `mojenajemne-tfstate-eu-north-1-993298895423`, názvy bucketů obsahují region. `terraform apply` ve Stockholmu: 67 zdrojů, server `i-0c22b1a09c665726d`, IP `56.228.135.92`. Proměnné repozitáře `AWS_INSTANCE_ID` a `OPS_BUCKET` přepsané.
  - DNS: zvažovaná zóna v Route 53 zrušena, protože doména je od registrace 5. 12. 2026 u Forpsi se zapnutým DNSSEC a přesun jmenných serverů by vyžadoval DNSSEC vypnout. U Forpsi upraven A záznam na `56.228.135.92` (TTL 300) a přidány 3 DKIM CNAME, MX a SPF pro `bounce.`, SPF `-all`, DMARC `p=quarantine` a CAA `0 issue letsencrypt.org`. Zástupný `*.mojenajemne.cz CNAME` od Forpsi zůstal.
- **Ověření** — cloud-init doběhl (Compose v5.8.1, disk `/srv/data`, oba časovače). Ruční nasazení tagu `0aaa4f4` přes SSM: všech šest služeb běží, kontrola backendu prošla, `mojenajemne-backup.service` doběhla. Zvenku `http://56.228.135.92/` vrací 308, porty 22, 5432, 8000 a 8080 zavřené. Administrace Forpsi ukazuje všech 10 záznamů.
- **Neověřeno** — Jmenné servery Forpsi záznamy zatím nevydávají a registr `.cz` zatím nemá delegaci domény (registrace z 5. 12. 2026). HTTPS certifikát, ověření DKIM v SES a přístup přes `https://mojenajemne.cz` čekají na zveřejnění. Job `production` v GitHub Actions zatím neběžel.
- **Zbývá** — Po zveřejnění DNS ověřit `dig A mojenajemne.cz`, HTTPS a stav DKIM v SES (`aws sesv2 get-email-identity --email-identity mojenajemne.cz --region eu-north-1`). Žádost o produkční přístup SES v `eu-north-1`. První nasazení pushem do `deploy`. Příjem avíz přes SES do S3 místo IMAP (samostatný PR). Prázdný bucket stavu ve Frankfurtu `mojenajemne-tfstate-993298895423` lze smazat.

- **5. prosince 2026 — DNS a HTTPS v provozu.** Záznamy u Forpsi se zveřejnily ve 21:23 UTC, `https://mojenajemne.cz` odpovídá od 21:27 s certifikátem Let's Encrypt (vydavatel YE2, platnost do 5. 3. 2027), `/admin/` vrací 404. SES hlásí pro `mojenajemne.cz` DKIM `SUCCESS` a MAIL FROM `SUCCESS`.
- **5. prosince 2026 — Avíza přes Amazon SES** (PR #28, větev `avize-ses`). Místo cizí IMAP schránky přijímá avíza SES: pravidlo `bank-notices` pro `avize.mojenajemne.cz` (vyžaduje TLS, kontrola spamu a virů) ukládá zprávy do `s3://mojenajemne-prod-…/inbound/`. Časovač `mojenajemne-inbound` (`infra/server/inbound-sync.sh`) je každou minutu přesune do `/srv/data/inbound/new`; `banking/inbox.py` je zpracuje (atomické přejmenování `new → processing → done|failed`, návrat zaseknutých po hodině, úklid `done/` po 30 a `failed/` po 90 dnech). Úloha `fetch_notices` čte každou minutu adresář i IMAP (IMAP zůstává jako alternativa). Kontejnery nepotřebují přístup k AWS. MX `avize` → `inbound-smtp.eu-north-1.amazonaws.com` zadaný u Forpsi.
  - **Ověření** — `uv run pytest` 120 passed (4 nové testy adresáře; s testy úložiště 122). `terraform apply` 3 added, 3 changed. Na serveru: testovací objekt SES `AMAZON_SES_SETUP_NOTIFICATION` prošel S3 → `/srv/data/inbound/new` → worker → `failed/` („nebylo posláno na adresu žádné organizace“), časovač běží.
  - **Neověřeno** — Doručení skutečné zprávy přes MX: čeká na zveřejnění MX u Forpsi; testovací zpráva odeslaná přes SES na `probe@avize.mojenajemne.cz` čeká ve frontě SES na opakování.
  - **Pozor** — Zástupný `*.mojenajemne.cz CNAME` od Forpsi odpovídá i na `avize` a `bounce`, dokud jejich vlastní záznamy nejsou zveřejněné. Smazání přes prohlížeč bylo zablokované, rozhodne zadavatel.
- **5. prosince 2026 — Nahrané soubory v S3** (větev `soubory-s3`, navazuje na PR #28). Fotky, dokumenty a podepsaná PDF ukládá produkce do soukromého bucketu `mojenajemne-files-eu-north-1-993298895423` (`infra/terraform/files.tf`: verzování, šifrování AES256, jen TLS, bez veřejného přístupu, staré verze 90 dní). `config/settings.py` přepne `STORAGES["default"]` na django-storages S3, když je nastavené `FILES_S3_BUCKET` (bez přepisování stejných jmen, bez ACL, podepsané odkazy 60 s). Aplikace má vlastního IAM uživatele jen pro tento bucket, klíč je v Parameter Store; instanční role zůstává kontejnerům nedostupná (hop limit 1). Stahování dál jde přes API s kontrolou oprávnění. Vývoj a testy ukládají na disk (`test_settings.STORAGES`). Místní média a jejich noční záloha ze serveru zmizely.
  - **Ověření** — `tests/test_storage_settings.py` (S3 s `file_overwrite=False`, bez bucketu disk), testy dokumentů, fotek a podpisů prošly, ruff čistý. `terraform apply` 14 added. Na produkci přes `manage.py shell` v kontejneru backendu: `S3Storage`, druhé uložení stejného jména dostalo nové jméno, čtení obou souborů, `exists` u chybějícího klíče `False`, smazání funguje; objekt má `AES256`, přímý veřejný GET vrací 403. Noční záloha po změně doběhla. Testovací objekty a jejich verze smazány.
  - **Neověřeno** — Nahrání přes skutečné API v produkci (zatím tam není organizace ani uživatel).

## Zbývá v etapě 1

- **Splátky bez jednotky** jsou odložené do pozdější etapy. Model to umožní, `Lease.unit` je ale zatím povinná.

- **Další poskytovatelé přihlášení** (Facebook) přes stejný adaptér jako Google.
- **Korekce u dodatku se zpětnou účinností** (nejbližší krok). Potvrzení dodatku, který mění už vystavené předpisy, je zatím odmítnuto s vysvětlením (HTTP 409). Náhled dotčené předpisy ukazuje.
- **Nájemníci smlouvy** v dialogu úpravy (přidání a odebrání spolubydlícího) zatím jen přes API (`PATCH tenants`).

## Formát dalšího záznamu

- **Datum a úkol** — Uživatelský výsledek a odkaz na soubor, změnu nebo PR.
- **Ověření** — Skutečný příkaz nebo ověřený tok a výsledek.
- **Zbývá** — Nejbližší krok, otevřený předpoklad nebo přesný blokátor.
