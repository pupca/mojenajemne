# Stav projektu

**Stav k 5. prosinci 2026** — Etapa 1 je implementovaná a ověřená lokálně, čeká na revizi v PR.

| Etapa | Stav | Nejbližší krok |
|---|---|---|
| Evidence nájmu | Hotovo, v revizi | Přihlášení přes Google/Facebook a pozvánky, korekce u dodatků se zpětnou účinností. |
| Banka | Plánováno | Získat anonymizované vzorky před ověřením parserů. |
| Portál | Plánováno | Navázat na smlouvu, historii, QR platbu a oprávnění z etapy 1. |
| Uzávěrka | Plánováno | Připravit referenční výpočty a podklady. |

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

## Zbývá v etapě 1

- **Přihlášení přes Google/Facebook a pozvánky** (django-allauth, bez veřejné registrace). Teď funguje jen e-mail a heslo pro uživatele založené v adminu.
- **Korekce u dodatku se zpětnou účinností.** Potvrzení dodatku, který mění už vystavené předpisy, je zatím odmítnuto s vysvětlením (HTTP 409). Náhled dotčené předpisy ukazuje.
- **Formuláře ve frontendu pro založení smlouvy a dodatku.** Zatím přes `/admin/` a API.
- **Přepínač organizace** pro správce ve více organizacích (API ho podporuje, UI bere první členství).
- **Storno platby** používá `window.prompt` pro důvod; nahradit dialogem.

## Formát dalšího záznamu

- **Datum a úkol** — Uživatelský výsledek a odkaz na soubor, změnu nebo PR.
- **Ověření** — Skutečný příkaz nebo ověřený tok a výsledek.
- **Zbývá** — Nejbližší krok, otevřený předpoklad nebo přesný blokátor.
