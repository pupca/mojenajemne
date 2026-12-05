# Moje nájemné — pilot na jednom bytě

Tento scénář slouží jako referenční test pro správce, Codex i Claude. Vychází z částek 25 000 Kč za nájem a 3 000 Kč za zálohy. Byt, smlouva, účet, osoby, dodatek a platby jsou testovací data.

## První ověření se správcem

Založ organizaci **Pilot**, byt **2B**, vedlejší jednotku **Stání G12** a nájemní smlouvu s pravidelnou splatností 15. dne v měsíci. Nájem se platí předem, takže předpis za prosinec je splatný 15. listopadu. Smlouva je aktivní před prosincem. K 1. prosinci je počáteční saldo nulové. Pro demo zvol libovolný testovací VS.

| Krok | Vstup a akce správce | Očekávaný výsledek |
|---|---|---|
| 1. Předpis | Vygeneruj prosinec 2026. Úlohu spusť znovu. | Jednou 25 000 Kč nájem a 3 000 Kč zálohy. Celkem k úhradě 28 000 Kč. |
| 2. Částečná úhrada | Dne 10. prosince přijde 20 000 Kč. Zaznamenej platbu ke smlouvě. | K úhradě zbývá celkem 8 000 Kč. Prosinec je částečně uhrazený. |
| 3. Doplatek v dalším roce | Dne 3. ledna přijde 8 000 Kč. Zaznamenej platbu ke smlouvě. | Prosinec je uhrazený. Přehled příjmů ukazuje 20 000 Kč v prosinci a 8 000 Kč v lednu. Stav k 31. prosinci ukazuje zbývajících 8 000 Kč. |
| 4. Přidání stání | Potvrď dodatek na stání za 1 500 Kč od 1. února do 31. března 2027. Vygeneruj leden až duben. | Leden a duben mají předpis 28 000 Kč. Únor a březen mají předpis 29 500 Kč s viditelnou samostatnou položkou za stání. |
| 5. Zvýšení nájmu | Potvrď další dodatek před vygenerováním května. Nájemné od 1. května činí 26 000 Kč. | Květen má předpis 29 000 Kč včetně záloh. Předchozí předpisy a úhrady se nezmění. |
| 6. Ochrana dat | Založ druhou organizaci a přihlas se jako její správce. Otevři uložený odkaz na pilotní smlouvu. | Uživatel nezíská žádné údaje ze smlouvy. V etapě s dokumenty ověř i přímý odkaz ke stažení. |

## Zkouška přechodu z ruční evidence

Proveď jako samostatný test. Při zahájení evidence od 1. ledna přenes prosincový zůstatek 8 000 Kč jako počáteční dluh s datem, obdobím a podkladem. Lednovou platbu 8 000 Kč zaznamenej ke smlouvě. Prosincová historická data mohou zůstat v původní evidenci. Kdyby správce dodatečně importoval stejné období jako transakce i předpisy, aplikace musí umožnit odhalit překryv při kontrole převodu. Po započtení lednové platby je počáteční dluh nulový a lednový předpis se vyhodnocuje samostatně.

## Podklady pro zkoušku banky

Až bude základní evidence fungovat, vyber účet příjemce pro první pilot, Air Bank nebo Raiffeisenbank. Stačí otestovat jednu banku, druhou ověř stejným postupem.

- Připrav výřez výpisu v CSV a odpovídající avíza jako EML, pokud je banka v daném nastavení posílá. Vytvoř důsledně anonymizované kopie, ale ponech strukturu, kódování a formát částek a dat.
- Ideální sada pokryje platbu s VS, platbu bez VS, překryv stejné platby mezi avízem a výpisem a dvě skutečné platby se stejnou částkou. Označ očekávanou smlouvu a částku. U nejistého případu uveď, že ho má potvrdit správce.
- Při pilotu banka nejprve vytváří návrhy. Za první kompletní cyklus porovnej výsledky se skutečným výpisem. Sleduj chybné návrhy, opomenuté platby a duplicity. Automatické potvrzování zapni až pro jednoznačné ověřené případy.

Pilot je úspěšný, když správce bez pomoci založí smlouvu, ověří saldo a najde původ každé změny. V části s bankou musí celková přijatá částka souhlasit s výpisem a každá nepřiřazená transakce musí být dohledatelná. Po každé zkoušce zapiš konkrétní odchylku a očekávané chování do projektového zadání nebo regresního testu.
