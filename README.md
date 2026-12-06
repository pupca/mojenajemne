# MojeNajemne.cz

**Nájmy, platby a smlouvy na jednom místě.** Cílová doména je **mojenajemne.cz**.

Webová aplikace pro správce českých rezidenčních nájmů a jejich nájemníky. Stack: Python 3.13, Django 5.2 a Django REST Framework, PostgreSQL 16, Celery s Redisem, React 19 a TypeScript (Vite, Tailwind CSS). Stav implementace je v [PROGRESS.md](PROGRESS.md).

## Spuštění

### Docker Compose

```sh
cp .env.example .env
docker compose up --build
docker compose exec backend python manage.py seed_demo
```

- Aplikace: http://localhost:5173 (přihlášení `spravce@pilot.test` / `demo-heslo-2026`, druhá organizace `spravce@druha.test`, portál nájemníka `jana.novakova@example.test`, správa platformy `platforma@example.test`, vše se stejným heslem)
- Administrace platformy: http://localhost:5173/admin (jen superadmin, například `platforma@example.test`; vlastní účet doplníš `add_member tvuj@email --superadmin`)
- Zachycené e-maily (Mailpit): http://localhost:8025
- Celery worker a beat běží jako služby `worker` a `beat`. Předpisy za aktuální měsíc se generují denně, opakovaný běh je bezpečný.

### Bez Dockeru

Potřebuješ PostgreSQL 16 s databází a uživatelem `mojenajemne` (heslo `mojenajemne`), [uv](https://docs.astral.sh/uv/) a Node 22.

Migrace přibývají postupně (`0002_…`, `0003_…`) a nikdy se negenerují znovu od `0001_initial`, protože produkční databáze je už má zapsané. Jedinou výjimkou byl přechod na UUID klíče (prosinec 2026), který se do produkce dostal resetem databáze (#49). Když `migrate` vývojové databáze po aktualizaci selže, založ ji znovu (`dropdb mojenajemne && createdb -O mojenajemne mojenajemne`) a spusť `migrate` a `seed_demo`.

```sh
cd backend
export DJANGO_DEBUG=1
uv sync
uv run python manage.py migrate
uv run python manage.py seed_demo
uv run python manage.py runserver        # http://localhost:8000

cd ../frontend
npm install
npm run dev                              # http://localhost:5173, /api a /accounts jdou na Django
```

Veřejný web na `mojenajemne.cz` (úvodní stránka a ochrana osobních údajů) je statické HTML v `frontend/site/` se stejným tématem jako aplikace. `npm run site` ho spustí na http://localhost:5175. `npm run build` ho sestaví do `frontend/dist-site/` a selže, dokud stránka obsahuje `[DOPLNIT: …]`. Aplikace v provozu běží na `app.mojenajemne.cz`.

Fotky nemovitostí a dokumenty ke smlouvám se ukládají do `MEDIA_ROOT` (`properties/`, `documents/`) (výchozí `backend/media/`, mimo git) a stahují se jen přes API. `flush` je nesmaže; staré demo soubory můžeš smazat ručně (`rm -rf backend/media/properties backend/media/documents`).

E-maily (pozvánka do portálu s odkazem na nastavení hesla `/heslo/…`, upozornění na dokument k podpisu, obnova hesla, podepsané PDF) se bez Dockeru při `DJANGO_DEBUG=1` neodesílají, ale ukládají jako soubory do `backend/.mail/` (mimo git). V Dockeru jdou do Mailpitu. Odkazy v e-mailech začínají `APP_BASE_URL` (výchozí `http://localhost:5173`). V provozu nastav `DJANGO_EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST`, `EMAIL_PORT`, `DEFAULT_FROM_EMAIL` a `APP_BASE_URL`.

Všechny e-maily mají HTML verzi a textovou alternativu ze společné šablony (`backend/mailing/`). Modul, který e-mail posílá, popíše jen obsah (`Email`: odstavce, tlačítko, poznámky). Všechny e-maily s vymyšlenými daty vykreslí bez odeslání do souborů příkaz `DJANGO_DEBUG=1 uv run python manage.py email_preview --out /tmp/emaily` (otevři `index.html`). Odkazy v patičce vedou na `SITE_BASE_URL` (výchozí `https://mojenajemne.cz`).

### Přihlášení přes Google

Přístup je jen na pozvánku: Google přihlásí jen existujícího aktivního uživatele se stejným e-mailem, který Google uvádí jako ověřený. Při prvním přihlášení se Google účet k uživateli připojí. Registrace přes Google není. Bez nastaveného klienta se tlačítko na přihlašovací stránce nezobrazí.

1. V [Google Cloud Console](https://console.cloud.google.com/apis/credentials) založ *OAuth consent screen* (External, v režimu Testing přidej své adresy jako testovací uživatele) a pak *Create credentials → OAuth client ID → Web application*.
2. *Authorized JavaScript origins*: `http://localhost:5173`. *Authorized redirect URIs*: `http://localhost:5173/accounts/google/login/callback/` (v produkci stejná cesta na produkční doméně).
3. Klientské údaje dej do `backend/.env` (je mimo git, launch konfigurace i `set -a; . ./.env` ho načtou):

   ```sh
   GOOGLE_CLIENT_ID=…apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=…
   ```

4. Přidej sebe do organizace a restartuj backend:

   ```sh
   uv run python manage.py add_member tvuj@gmail.com --role owner --name "Jméno Příjmení"
   ```

   Bez `--organization` funguje jen při jediné organizaci; jinak příkaz vypíše jejich ID. Uživatel nemá heslo, přihlašuje se přes Google nebo si heslo nastaví přes „Zapomenuté heslo“.

Ruční vystavení předpisů: `uv run python manage.py generate_charges` vystaví, co má k dnešku existovat (tento i příští měsíc, nájem se platí předem). `--period 2026-12` vystaví jeden měsíc. Lokálně neběží Celery, takže se předpisy samy nevystaví.

### Bankovní avíza

Každá organizace má vlastní náhodnou adresu `<kód>@INBOUND_EMAIL_DOMAIN` (stránka Platby a banka). Na ni se v bance nastaví posílání upozornění o pohybech na účtu. Celery úloha `banking.tasks.fetch_notices` každou minutu zpracuje avíza ze dvou možných zdrojů:

- **Adresář `BANK_INBOX_DIR`** (produkce): Amazon SES přijímá poštu pro celou doménu `avize.mojenajemne.cz` a ukládá ji do S3, časovač na serveru ji přesouvá do `new/` (postup v [infra/README.md](infra/README.md)). Zpracované soubory jdou do `done/` (30 dní), nerozpoznané do `failed/` (90 dní). Lokálně stačí vložit `.eml` do `<adresář>/new/`.
- **Schránka IMAP** (`BANK_IMAP_*`), když doména míří na běžnou catch-all schránku. Zpracovaná avíza přesune do složky `Zpracovano`, nerozpoznaná do `Nerozpoznano`.

```sh
INBOUND_EMAIL_DOMAIN=avize.example.cz   # doména adres pro avíza (výchozí avize.localhost)
BANK_INBOX_DIR=/cesta/k/avizum          # adresář s new/, bez něj se nečte
BANK_IMAP_HOST=imap.example.cz           # bez něj se schránka nečte
BANK_IMAP_USER=…
BANK_IMAP_PASSWORD=…                     # heslo aplikace, jen v prostředí
```

Lokálně schránka není potřeba: avízo uložené jako `.eml` nahraješ na stránce Platby a banka, nebo `uv run python manage.py ingest_bank_notice soubor.eml --organization 1`. Jednorázové načtení adresáře i schránky: `uv run python manage.py fetch_bank_notices`. Zatím umíme Air Bank. Avízo bez platného DKIM podpisu banky, na neznámý účet nebo bez jednoznačné smlouvy čeká na kontrolu; i jasný návrh správce potvrzuje.

### Testy a kontroly

```sh
cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check .
cd frontend && npm run lint && npm run build
```

Backendové testy běží proti PostgreSQL (databázová omezení a souběh). **E2E testy** (Playwright + axe, šířky 390 a 1440 px) si spustí vlastní backend (port 8001, databáze `mojenajemne_e2e`) a frontend (port 5174). Vývojové servery ani vývojová data se jich netýkají. Stačí běžící PostgreSQL a nainstalovaný backend (`backend/.venv`):

```sh
cd frontend && npx playwright install chromium && npm run e2e
npx playwright test e2e/signing.spec.ts --project desktop   # jen jeden spec, při ladění
```

- Každý běh dostane čistou databázi zkopírovanou ze šablony `mojenajemne_e2e_tpl` (`manage.py e2e_db`, asi 2 s). Šablona se přestaví jen po změně migrací.
- Každý worker si založí vlastní sadu demo dat (`seed_demo --namespace desktop-p0`, e-maily `spravce+desktop-p0@pilot.test`), proto testy běží paralelně (`frontend/e2e/fixtures.ts`). Přihlašují se přes API; přihlašovací formulář pokrývá `overview.spec.ts`.
- Test, který mění zaseté záznamy, použije `freshDemo` (vlastní data jen pro sebe).
- Média a e-maily e2e běhu jsou v `backend/.e2e/` (mimo git).

Snímky obrazovky se ukládají do `frontend/test-results/`. Kompletní sadu všech obrazovek pro revizi návrhu (1440 a 390 px) uloží `e2e/screens.spec.ts` do `frontend/test-results/screens/`. Komponenty UI jsou ze shadcn/ui (`frontend/components.json`). Další přidáš příkazem `cd frontend && npx shadcn@latest add <komponenta>`.

#### Pokrytí testy

```sh
cd backend && uv run pytest --cov              # po souborech, seřazeno od nejméně pokrytých
cd frontend && COVERAGE=1 npx playwright test  # pokrytí frontendu z e2e testů
```

- Backend měří coverage.py (`pytest-cov`, nastavení v `backend/pyproject.toml`). Migrace, testy a vývojové příkazy (`seed_demo`, `e2e_db`, `email_preview`, `ingest_bank_notice`) se nepočítají.
- Frontend nemá unit testy. Pokrytí se sbírá z e2e testů: Chromium (V8) zaznamená pokrytí stránky `page` každého testu a přes source mapy Vite ho přiřadí souborům v `src/` (`frontend/e2e/coverage.ts`). Před každým `page.goto` a `page.reload` se pokrytí uloží, protože úplné načtení stránky v V8 smaže počty předchozího dokumentu. Stránky z dalších kontextů (např. portál nájemníka v `browser.newContext()`) se nepočítají. Souhrn se vypíše na konci a HTML report je v `frontend/coverage/e2e/index.html`.
- Workflow `deploy` vypíše oba souhrny v přehledu běhu a HTML report frontendu přiloží jako artefakt `frontend-coverage`. Minimální hranice zatím není.

### Nasazení

Pull requesty se slučují do `main` po místním ověření, CI na nich neběží. Kontroly (backend, frontend, E2E, Docker) spouští až push do větve `deploy`:

```sh
git push origin main:deploy
```

Workflow `.github/workflows/deploy.yml` pustí job `production` jen po úspěchu všech kontrol. Samotný push do produkce do něj doplníme, až bude produkční prostředí.

## Provoz

Produkce je jeden server v AWS s Docker Compose, Terraformem popsaná infrastruktura a nasazení pushem do větve `deploy`. Založení, nasazení, přístup na server, zálohy a obnova jsou v [infra/README.md](infra/README.md).

## Obsah repozitáře

| Soubor | K čemu slouží |
|---|---|
| [requirements.md](requirements.md) | Produktová specifikace, datový model, bankovní pravidla a akceptace. |
| [DESIGN.md](DESIGN.md) | Paleta, typografie, obrazovky a ověření UI. |
| [ROADMAP.md](ROADMAP.md) | Pořadí dodávky a konkrétní kroky etapy 1. |
| [AGENTS.md](AGENTS.md) | Sdílené instrukce pro vývoj a ověřování. |
| [CLAUDE.md](CLAUDE.md) | Načtení společných instrukcí v Claude Code. |
| [PROGRESS.md](PROGRESS.md) | Dokončené kroky, výsledky ověření a nejbližší práce. |
| [LEARNINGS.md](LEARNINGS.md) | Ověřená poučení a odkazy na opatření proti opakování chyb. |
| `backend/` | Django projekt: `organizations` (organizace, členství, přístup), `leasing` (nemovitosti, nájemníci, smlouvy, dodatky, pravidla předpisů), `ledger` (předpisy, platby, jistoty, saldo). |
| `frontend/` | Veřejný web v `site/`. React aplikace pro správce: přihlášení, seznam smluv, založení smlouvy, detail smlouvy s dodatky. |

## První zadání pro Claude Code nebo Codex

Vlož soubory do kořene repozitáře a spusť asistenta v tomto adresáři. Použij následující prompt:

> Projdi AGENTS.md, requirements.md, ROADMAP.md a aktuální PROGRESS.md. Pro frontend použij DESIGN.md. Začni etapou 1. Připrav lokálně spustitelný základ a proveď první funkční tok, v němž správce vytvoří jednotku a smlouvu, vygeneruje měsíční předpis, ručně přiřadí úhradu a ověří saldo. Používej pouze demo data. Doplněné příkazy spusť a zaznamenej do README, výsledek a rozpracované kroky zapiš do PROGRESS.md. Ověřené poučení z chyby převeď do testu nebo kontroly a zapiš do LEARNINGS.md, pokud je použitelné v dalších úkolech.

## Dokumentace agentů

- [OpenAI Codex a AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
- [Claude Code a načítání projektových instrukcí](https://code.claude.com/docs/en/memory)

## Pilot a návrh rozhraní

- [Pilotní scénář](mojenajemne-pilot.md) obsahuje referenční test částečné úhrady, dodatků a přechodu z ruční evidence.
- [UX skica](docs/ux-skica.png) ukazuje stejný nájem v pohledu správce a v mobilním portálu nájemníka.
- [Původní zadání](reference/puvodni-zadani.md) je referenční podklad. Aktuální požadavky jsou v [requirements.md](requirements.md).
