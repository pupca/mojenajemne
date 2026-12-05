# Zadání pro Codex – webová aplikace pro správu nájmu

## Cíl

Postav českou webovou aplikaci pro pronajímatele a správce bytů. Správce eviduje byty, nájemní smlouvy, pravidelné i jednorázové platby a dokumenty. Aplikace načítá příchozí bankovní platby, navrhuje jejich přiřazení a průběžně ukazuje, co je zaplacené, po splatnosti nebo přijaté navíc. Nájemník má vlastní portál se smlouvou, platebními údaji, historií a vyúčtováním.

V aplikaci používej názvy **Nemovitost**, **Jednotka** a **Nájemní smlouva**. Jednotka je například byt, garáž nebo komerční prostor. První verzi navrhni pro české rezidenční nájmy, CZK a časové pásmo Europe/Prague. Opakované předpisy a alokace plateb navrhni tak, aby později posloužily i pro splátkové kalendáře. Samostatnou správu obecných dluhů přidej až po ověření nájemního workflow.

## Role a přístup

| Role | Co může dělat |
|---|---|
| Vlastník organizace | Spravuje uživatele a jejich role, bankovní účty a nastavení organizace. Má oprávnění správce. |
| Správce | Spravuje jednotky, smlouvy, doklady, předpisy, přiřazení plateb a vyúčtování. |
| Nájemník | Má přístup ke smlouvám, ke kterým byl pozván. Vidí svoje předpisy, úhrady, zůstatek, platební údaje a zveřejněné dokumenty. |

Správce může být členem více organizací. Oprávnění na serveru vždy ověřuj vůči aktivní organizaci a konkrétnímu objektu. Nájemník dostane přístup ke konkrétní smlouvě přes časově omezenou pozvánku. Smlouva může mít více oprávněných osob, jejich přístup jde odebrat samostatně. Po skončení smlouvy může správce ponechat přístup k její historii a vyúčtování.

## Datový model

| Entita | Obsah a pravidla |
|---|---|
| Organizace a členství | Identita organizace, role uživatele, kontaktní údaje, výchozí nastavení splatnosti a notifikací. |
| Nemovitost a jednotka | Adresa, označení jednotky, typ a stav. Smlouvy se vážou na jednotku a zachovávají její historii. |
| Smlouva | Nájemníci, začátek a konec, stav, platební instrukce, cílový bankovní účet a interní platební reference. Datum účinnosti změn nájemného a záloh je historizované. |
| Pravidlo předpisu | Pravidelná položka, typ, částka, splatnost a platnost od–do. Zálohy veď po jednotlivých službách. |
| Předpis | Konkrétní částka k úhradě za položku a období, například lednové nájemné nebo záloha na vodu. Eviduj také jistotu, jednorázový předpis, nedoplatek z vyúčtování a počáteční dluh. |
| Přijímací účet a účet plátce | Organizace může mít více přijímacích účtů. Ke smlouvě může být potvrzeno více účtů plátců. Účet plátce může být sdílený mezi smlouvami. |
| Bankovní transakce | Zdroj, přijímací účet, protiúčet, typ, datum, částka, měna, bankovní identifikátor, variabilní symbol a stav ověření. Ulož původ importu a stav zpracování. |
| Alokace úhrady | Vazba mezi transakcí a předpisem s částkou. Podporuje částečné platby, jednu platbu přes několik položek a několik plateb k jednomu předpisu. Zbývající část eviduj jako nepřiřazenou nebo jako kredit konkrétní smlouvy po potvrzení. |
| Dokument, vyúčtování a audit | Dokumenty s omezením viditelnosti a verzemi, podklady a vydané vyúčtování, audit změn předpisů, alokací, dokumentů a doručování. |

Počítej částky v haléřích nebo pomocí databázového desetinného typu. VS uchovávej jako text. Normalizuj české účty včetně předčíslí a kódu banky, s podporou českého IBAN. U smluv bez VS může správce přidat unikátní platební referenci pro budoucí platby a zveřejnit ji v portálu. Stávající platby bez VS musí systém umět zpracovat podle účtu plátce nebo ručně.

## Předpisy a saldo

- Ze smlouvy generuj měsíční položky podle jejich platnosti. Výpočet spusť při aktivaci i plánovanou úlohou. Opakovaný běh za stejný měsíc nesmí vytvořit duplicity. Změny cen použij od data účinnosti. Historii opravuj evidovanou korekcí s důvodem. Pro první a poslední neúplný měsíc povol ruční částku.
- Při zavedení existující smlouvy umožni zadat počáteční dluh či kredit s datem a podkladem. Pohlídej, aby se stejná historie současně nezanesla počátečním stavem i importem.
- Správce i nájemník vidí rozpad na položky, uhrazenou částku a zůstatek. Stav vypočítej z předpisů a alokací. Samostatně zobraz splatný dluh, budoucí splatnost a kredit. Historii lze zobrazit k vybranému datu. Jistotu eviduj samostatně.

## Bankovní import a párování

1. **Ruční vstup a výpis.** Začni ručním zaznamenáním platby a nahráním výpisu. U CSV nabídni náhled před importem a zobraz chyby jednotlivých řádků. Pro Air Bank a Raiffeisenbank ověř skutečný formát exportu na anonymizovaných vzorcích.
2. **E-mailová avíza.** Přidej příjem ze schránky přes IMAP. Pro Air Bank a Raiffeisenbank vytvoř samostatné adaptéry vracející jednotný formát. Ověř originální avíza z obou bank včetně příchozí a odchozí platby a avíza bez VS. Dokud formát nemáš ověřený, drž adaptér ve zkušebním režimu. Při neznámé šabloně nebo neověřeném původu pošli položku do fronty ke kontrole. Identitu banky neopírej pouze o hlavičku From.
3. **Deduplikace.** Opakované načtení téhož e-mailu nebo výpisu musí být bezpečné. Použij stabilní identifikátor zdroje, u avíz například Message-ID s hashem pro případ, že chybí, a bankovní identifikátor, pokud je dostupný. Vyřeš i překryv avíz a výpisů. Při spolehlivém společném ID propoj oba zdroje. Při pouhé podobnosti označ možnou duplicitu ke kontrole. Dvě stejné platby mohou být skutečně dvě různé transakce.
4. **Identifikace smlouvy.** Hledej jen v organizaci a pro platby na daný přijímací účet. Pokud platný VS ukazuje na jednu smlouvu, použij ho jako první pravidlo. Bez VS hledej podle potvrzeného účtu plátce. Pokud účet vede k více smlouvám, VS je neznámý, VS a známý protiúčet si odporují nebo vychází jiná měna, nabídni kontrolu správci. Samotná částka ani jméno plátce nestačí k automatickému potvrzení.
5. **Rozdělení částky.** Automaticky zaúčtuj jen jednoznačnou příchozí platbu se spolehlivým původem, když lze přesně uhradit jednu sadu otevřených položek stejného období. U částečné platby, přeplatku a více možných období navrhni rozdělení a nech ho potvrdit. Správce může částku rozdělit, přiřazení stornovat a provést nové. Vratky a odchozí transakce řeš ručně s vazbou na původní záznam. Změny prováděj atomicky. Součet alokací nesmí překročit dostupnou částku ani otevřený zůstatek položky.
6. **Pracovní fronta.** U každé položky zobraz důvod návrhu, zdroj, VS, protiúčet, částku a pravděpodobné smlouvy. Správce může potvrdit návrh, označit platbu jako nesouvisející nebo po ověření přidat účet plátce ke smlouvě. Před nasazením automatiky nech pravidla jeden cyklus pouze navrhovat přiřazení. Referenční implementace parserů najdeš v historii projektu MyInvoice, změny #257 pro Air Bank a #255 pro Raiffeisenbank. [Historie na GitHubu](https://github.com/radekhulan/myinvoice/actions)

## Obrazovky, dokumenty a e-mail

- **Správce** má přehled očekávaných a přijatých plateb, dluhů po splatnosti a nepřiřazených transakcí. Hlavní obrazovky jsou seznam jednotek, detail smlouvy, bankovní import a fronta plateb, dokumenty a vyúčtování. U přehledů přidej filtr období a export CSV.
- **Nájemník** po přihlášení vidí aktuální dluh, příští splatnost, platební instrukce včetně účtu a VS, historii po měsících a dokumenty ke stažení. Smlouva, dodatky, předávací protokol a vydaná vyúčtování mají výslovný příznak zveřejnění. Interní poznámky a bankovní avíza zůstávají přístupné správci. Soubory ukládej soukromě a oprávnění ověřuj u každého stažení.
- **Upomínky** posílej podle nastavení organizace a po uplynutí zvolené lhůty. Ukládej historii pokusů a výsledek doručení, opakování úlohy musí použít stejný identifikátor upomínky. Při nejasném výsledku odeslání nech stav ověřit správcem před dalším pokusem. Těsně před odesláním znovu zkontroluj saldo. Když je u smlouvy věrohodný návrh nepřiřazené platby, upomínku odlož do kontroly správce. V první verzi upomínky nejprve zobraz jako návrhy ke schválení.

## Roční přehled a vyúčtování služeb

- **Přehled plateb za období** ukazuje počáteční stav, předepsané částky, přijaté a alokované úhrady, korekce a konečný stav. Umožni pohled podle období předpisu i podle data přijetí platby. Pozdní lednová platba za prosinec musí zůstat dohledatelná v obou pohledech.
- **Vyúčtování služeb** pracuje s nastavitelným zúčtovacím obdobím. Po jednotlivých službách porovná skutečné náklady přidělené jednotce či nájemníkovi s uhrazenými zálohami. Pro první verzi správce zadá nebo naimportuje částky již rozúčtované na jednotky či smlouvy a přiloží podklady. Při změně nájemníka během období vede podíly zvlášť. Způsob rozúčtování zdokumentuj a ponech v podkladech.
- Workflow vyúčtování je koncept, kontrola, vydání a zveřejnění. Vydání uloží neměnnou verzi rozpisu a PDF a umožní zaevidovat doručení. Výsledný nedoplatek založí jednorázový předpis. Přeplatek založí samostatný závazek k vypořádání s evidencí vrácení či potvrzeného zápočtu. Opakované vydání téhož vyúčtování nesmí vytvořit druhou položku. Opravy vydávej jako novou verzi s historií změn a odpovídající korekcí salda. Před produkčním vydáváním ověř s odpovědnou osobou náležitosti a lhůty pro konkrétní typ nájmu. [Metodika MMR k platbám spojeným s nájmem bytu](https://www.mmr.gov.cz/cs/ministerstvo/bytova-politika/najemni-vztahy/platby-spojene-s-najmem-bytu)

## Technická strategie a pořadí dodávky

Použij modulární monolit v **Pythonu, Django a Django REST Framework**, frontend **React + TypeScript**, databázi **PostgreSQL** a soukromé souborové úložiště. Frontend a API provozuj pod stejnou doménou se session přihlášením a CSRF ochranou. Běhy předpisů, importů a upomínek implementuj jako opakovatelně spustitelné úlohy. Pro lokální vývoj dodávej Docker Compose, migrace, demo data pro dvě organizace, zkušební schránku nebo zachytávání e-mailů a README s postupem spuštění.

| Etapa | Co má být použitelné na konci |
|---|---|
| 1. Evidence nájmu | Správce založí organizaci, jednotku a smlouvu, vytvoří předpisy, ručně zadá a přiřadí platbu a ověří saldo. |
| 2. Banka | Import výpisu, fronta návrhů, IMAP adaptéry ověřené na avízech Air Bank a Raiffeisenbank a zapnutí automatického párování po validaci. |
| 3. Portál | Nájemník přijme pozvánku, vidí smlouvu, historii, saldo a dokumenty. Správce může schvalovat upomínky. |
| 4. Uzávěrka | Export přehledu plateb, podklady k vyúčtování, PDF, nedoplatky a vypořádání přeplatků. |
| Později | Samostatné splátkové kalendáře, další banky a API, automatické rozúčtování komplexních služeb a napojení na účetní systém. |

## Akceptace a pokyn k prvnímu kroku

Před první implementací zkontroluj repozitář a jeho instrukce. Rozepiš etapu 1 do malých vertikálních kroků a postav ji end-to-end. Používej demo data a žádné produkční bankovní přístupy ani skutečné adresy nájemníků. U každé další etapy doplň integrační testy pro daný tok.

- Uživatel v jedné organizaci nedostane data ani dokument jiné organizace ani přes přímý odkaz nebo API. Nájemník vidí jen povolené smlouvy.
- Pokud nájem činí 25 000 Kč a zálohy 3 000 Kč, předpis na měsíc je 28 000 Kč, rozpad položek zůstane vidět. Platba 20 000 Kč sníží zůstatek na 8 000 Kč. Druhá platba 8 000 Kč ho uzavře. Opakovaný běh generátoru předpisů jej nevytvoří znovu.
- Platba bez VS ze známého účtu má návrh přiřazení. Sdílený účet se dvěma možnými smlouvami, konflikt VS s protiúčtem a neověřené avízo čekají na správce.
- Dvojí import nebo souběžné potvrzení nevytvoří dvojí úhradu. Částečná platba doplněná další úhradou naváže na tentýž předpis. Storno přiřazení obnoví správné saldo.
- Historie obsahuje změnu platební částky až od její účinnosti. Pozdě uhrazený prosinec se správně zobrazí i v lednových příjmech.
- U skutečných nákladů na služby 33 000 Kč a přijatých záloh 36 000 Kč vznikne přeplatek 3 000 Kč. Vydané vyúčtování se při změně vstupů nepřepíše. Nájemník stáhne zveřejněné PDF.
