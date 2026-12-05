# Ověřená poučení z vývoje

Záznam přidej, pokud pomůže zabránit opakování chyby nebo zkrátí další diagnostiku. Závěr opři o opakovatelný scénář, test, konkrétní výstup nebo ověřenou dokumentaci. Záznamy aktualizuj, když získáš přesnější vysvětlení.

## Stav

### 5. prosince 2026 — E2E testy zapisují do sdílené databáze

- **Příznak** — Druhé spuštění `npm run e2e` selže na mobilním projektu, zůstatek už není 8 000 Kč.
- **Příčina** — Desktopový test zaznamená platbu 20 000 Kč do vývojové databáze. Opakovaný běh přidá další platbu.
- **Prevence** — Před E2E spusť `manage.py flush --no-input && manage.py seed_demo` (README, sekce Testy). CI začíná s prázdnou databází. Platbu zapisuje jen desktopový projekt, mobilní jen čte.
- **Důkaz** — `frontend/e2e/lease.spec.ts`; po resetu databáze 4 passed.

## Šablona záznamu

### Datum — stručný popis problému

- **Příznak** — Co a za jakých podmínek selhalo.
- **Příčina** — Co se podařilo ověřit.
- **Prevence** — Jaký test, databázové omezení, postup nebo pravidlo zabrání opakování.
- **Důkaz** — Odkaz na test, změnu nebo reprodukci se syntetickými daty.
