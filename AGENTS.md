# Moje nájemné — instrukce pro vývoj

## Začátek úkolu

1. Zjisti stav repozitáře, rozpracované změny a instrukce pro dotčené adresáře. Navazuj na existující práci a zachovej cizí úpravy.
2. Přečti [PROGRESS.md](PROGRESS.md), relevantní část [ROADMAP.md](ROADMAP.md), [requirements.md](requirements.md) a použitelné záznamy v [LEARNINGS.md](LEARNINGS.md). Požadavky na produkt jsou v requirements.md. Stav implementace udržuj v PROGRESS.md.
3. U vícekrokové změny si stanov krátký plán s ověřitelným výsledkem. Rutinní volby dělej samostatně a zaznamenej ty, které mají dopad na další práci. Když změna vyžaduje jiné chování, než stanoví specifikace, popiš dopad a sladění proveď se zadavatelem.

## Issues a projektový board

Práce se plánuje a sleduje v GitHub issues na boardu [MojeNajemne.cz](https://github.com/users/pupca/projects/3) (`gh project … 3 --owner pupca`, token potřebuje scope `project`). Sloupce: **Backlog** (nové, nerozpracované), **Ready** (zadavatel chce brzy), **In progress** (rozpracované), **In review** (otevřený PR čeká na sloučení), **Done** (sloučeno).

- **Zadání odkazem na issue.** Issue přečti celé, včetně obrázků a komentářů. Rozeber ho proti requirements.md a kódu: co je chyba, co je přání, co chybí nebo si odporuje. Nejasnosti a rozhodnutí s dopadem na chování si nech potvrdit od zadavatele dřív, než začneš.
- **Zrevidované issue.** Po vyjasnění přepiš popis issue podle toho, jak mu rozumíš. Uveď, co je problém, co bylo rozhodnuto (i odpovědi zadavatele) a jaké jsou akceptační kritéria, která půjdou ověřit. Původní text zadavatele ponech na konci pod nadpisem „Původní zadání“. Teprve pak issue přesuň na boardu do In progress a začni pracovat. Když se zadání překrývá s jiným issue, řekni to a dohodněte, zda je spojit.
- **Dokončení.** PR odkazuje issue (`Closes #N`), aby se po sloučení zavřelo. Každý PR přidej na board (`gh project item-add 3 --owner pupca --url <PR>`), i drobnost bez issue. S otevřením PR přesuň PR i issue do In review, po sloučení obojí do Done. Na boardu musí být každý úkol, žádná práce mimo něj.
- **Nová práce vždy jako issue.** Každá nová práce patří na board, ať vzejde z nápadu, z plánování, z nalezené chyby nebo z navazujícího kroku. Velký nápad rozděl na samostatně dodatelné issues, každé s cílem a akceptačními kritérii, a přidej je do Backlogu. PR bez issue nevytvářej, kromě drobností přímo vyžádaných zadavatelem.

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
