# Moje nájemné — instrukce pro vývoj

## Začátek úkolu

1. Zjisti stav repozitáře, rozpracované změny a instrukce pro dotčené adresáře. Navazuj na existující práci a zachovej cizí úpravy.
2. Přečti [PROGRESS.md](PROGRESS.md), relevantní část [ROADMAP.md](ROADMAP.md), [requirements.md](requirements.md) a použitelné záznamy v [LEARNINGS.md](LEARNINGS.md). Požadavky na produkt jsou v requirements.md. Stav implementace udržuj v PROGRESS.md.
3. U vícekrokové změny si stanov krátký plán s ověřitelným výsledkem. Rutinní volby dělej samostatně a zaznamenej ty, které mají dopad na další práci. Když změna vyžaduje jiné chování, než stanoví specifikace, popiš dopad a sladění proveď se zadavatelem.

## Implementace a ověření

- Dělej malé celky, které lze ověřit přes běžný vstup aplikace. Používej stávající abstrakce a drž zdroj výpočtů na serveru. Frontend zobrazuje stav vrácený API.
- Oprávnění vyhodnocuj na serveru pro konkrétní organizaci a objekt. Změny alokací dělej v databázové transakci. V peněžních výpočtech používej haléře nebo desetinný typ. Importy a plánované úlohy navrhuj pro bezpečné opakování i souběh.
- Ověř konkrétní změnu cíleným testem. U opravené chyby přidej regresní test, pokud ji stávající sada nezachytí. U změn salda a izolace organizací zahrň integrační ověření nad PostgreSQL. U změn rozhraní vycházej z [DESIGN.md](DESIGN.md) a ověř odpovídající tok ve frontendu.
- Chybu nejdřív zopakuj nebo dolož konkrétním výstupem. Ověř kořenovou příčinu, oprav ji a spusť původní scénář znovu. Když ověření nejde provést, uveď přesný důvod a rozsah, který čeká na ověření.
- Pro vývoj a testy používej syntetická nebo důsledně anonymizovaná data. Bankovní avízo je nedůvěryhodný vstup. Tajné údaje patří do konfigurace prostředí. Vývojové upomínky směruj do lokálního zachytávače.

## Předání a učení z chyb

- Po dokončení pracovního celku aktualizuj [PROGRESS.md](PROGRESS.md). Uveď, co funguje, kde je změna, jak jsi ji ověřil a jaký je nejbližší nedokončený krok. Odliš hotový, rozpracovaný a blokovaný stav. Používej skutečné příkazy a výsledky.
- Do [LEARNINGS.md](LEARNINGS.md) zapisuj opakovatelná, ověřená poučení. U každého uveď příznak, příčinu, prevenci a odkaz na ověření. Hypotézy ponech u otevřeného problému v PROGRESS.md. Opakované záznamy slučuj a opravuj zastaralé.
- Pokud lze chybu zachytit automaticky, převeď poznatek do testu, kontroly CI, validace nebo databázového omezení. Ověřené a trvalé pokyny pro práci přidej sem, postupy ke spuštění patří do README. Změna produktového chování patří do requirements.md.
- V závěrečném předání shrň uživatelský výsledek, ověření a případná omezení. Úspěch deklaruj až po ověření.
