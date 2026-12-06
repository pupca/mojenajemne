# Plán dodávky

Požadavky a akceptace jsou v [requirements.md](requirements.md). Aktuální stav implementace je v [PROGRESS.md](PROGRESS.md).

| Etapa | Použitelný výsledek |
|---|---|
| 1. Evidence nájmu | Správce se přihlásí, založí byt a smlouvu, vytvoří předpisy, ručně zadá platbu a ověří saldo. |
| 2. Banka | Import výpisu s náhledem, fronta návrhů, zkušební IMAP adaptéry pro Air Bank a Raiffeisenbank a zapnutí automatizace po ověření reálných formátů. |
| 3. Portál | Nájemník přijme pozvánku a vidí svoji smlouvu, historii, saldo a zveřejněné dokumenty. Správce schvaluje návrhy upomínek. |
| 4. Uzávěrka | Přehled a export, podklady k vyúčtování, vydané PDF a vypořádání přeplatků či nedoplatků. |
| Později | Samostatné splátkové kalendáře (dohoda o splátkách s osobou bez nemovitosti), další banky a API, složitější rozúčtování a integrace s účetnictvím. |

## Etapa 1 v pořadí implementace

1. **Spustitelný základ.** Založ Django a PostgreSQL, React s TypeScriptem, Docker Compose, migrace, vzorovou konfiguraci bez tajných údajů a automatické kontroly backendu i frontendu. Přidej ověřené příkazy do README.
2. **Přístup a nájem.** Přidej přihlášení správce, členství v organizaci, jednotku a nájemní smlouvu. Připrav demo data pro dvě organizace a integrační ověření přístupu přes přímé ID. Zahrň účinné dodatky a vazbu smlouvy na vedlejší jednotku.
3. **Měsíční předpis.** Ke smlouvě nastav nájemné a jednu zálohu a umožni opakovat generování za stejné období bez duplicit. Po ověření základního toku přidej zvýšení nájmu a časově omezený pronájem stání jako samostatnou položku.
4. **Úhrada a saldo.** Umožni ručně zaevidovat příchozí platbu ke smlouvě, včetně částečné úhrady a storna. Saldo je součet předpisů minus součet plateb. Projdi ve správní části aplikace scénář 28 000 Kč → 20 000 Kč → 8 000 Kč → nulový zůstatek.
5. **Nemovitosti a nájemníci.** Odděl nájemníka jako osobu od smlouvy a postav navigaci kolem nemovitostí a nájemníků, včetně historie nájemníků u nemovitosti. Potom přidej fotky, parametry nemovitosti a přípravu inzerátu. (Hotovo, viz PROGRESS.md.)
6. **Předání.** Ověř čerstvé lokální spuštění, migrace, demo data, izolaci organizací a opakované generování předpisů. Aktualizuj stav projektu.

## Vstupy pro pozdější etapy

- **Banka.** Anonymizovaná avíza a CSV od obou bank se zachovaným formátem. Vzory mohou pokrýt kladný a záporný pohyb, platbu bez VS a více zpráv ke stejnému pohybu. Chybějící vzorky omezují zapnutí daného parseru, vývoj zbytku aplikace může pokračovat.
- **Portál.** Doména, nastavení odesílatele produkčních zpráv a zvolený způsob nasazení jsou potřeba při skutečném spuštění. Vývojový tok ověř proti lokálním službám.
- **Vyúčtování.** Zjednodušeno a hotovo v #130: soubor a výsledek na smlouvě, nedoplatek jako samostatná platba s QR v e-mailu, přeplatek se vrací zvlášť (rozhodnutí zadavatele 6. 12. 2026).
