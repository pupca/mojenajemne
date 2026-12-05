# Ověřená poučení z vývoje

Záznam přidej, pokud pomůže zabránit opakování chyby nebo zkrátí další diagnostiku. Závěr opři o opakovatelný scénář, test, konkrétní výstup nebo ověřenou dokumentaci. Záznamy aktualizuj, když získáš přesnější vysvětlení.

## Stav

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
- **Prevence** — U krátkých popisků, které jsou součástí jiných, použij `{ exact: true }`.
- **Důkaz** — `frontend/e2e/lease-forms.spec.ts`.

## Šablona záznamu

### Datum — stručný popis problému

- **Příznak** — Co a za jakých podmínek selhalo.
- **Příčina** — Co se podařilo ověřit.
- **Prevence** — Jaký test, databázové omezení, postup nebo pravidlo zabrání opakování.
- **Důkaz** — Odkaz na test, změnu nebo reprodukci se syntetickými daty.
