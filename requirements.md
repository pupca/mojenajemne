# Moje nájemné — požadavky

| Údaj | Hodnota |
|---|---|
| Název produktu | **Moje nájemné** |
| Cílová doména | **mojenajemne.cz** (veřejný web), **app.mojenajemne.cz** (aplikace) |
| Podtitul | **Nájmy, platby a smlouvy na jednom místě.** |
| Rozhraní | Čeština, CZK, Europe/Prague |

Doména je určená pro produkční nasazení. Lokální vývoj a testy na ní nezávisí. Veřejný název používej s diakritikou, v názvu repozitáře a technických identifikátorech používej `mojenajemne`.

## Cíl

Postav českou webovou aplikaci pro pronajímatele a správce bytů. Správce eviduje byty, nájemní smlouvy, pravidelné i jednorázové platby a dokumenty. Aplikace načítá příchozí bankovní platby, navrhuje jejich přiřazení a průběžně ukazuje, co je zaplacené, po splatnosti nebo přijaté navíc. Nájemník má vlastní portál se smlouvou, platebními údaji, historií a vyúčtováním.

V aplikaci používej názvy **Nemovitost**, **Nájemník** a **Nájemní smlouva**. Nemovitost je to, co se pronajímá: byt, dům, garáž, parkovací stání nebo komerční prostor na adrese. V rozhraní se používá „nájemník“, ve smlouvách a dokumentech právní termín „nájemce“. První verzi navrhni pro české rezidenční nájmy, CZK a časové pásmo Europe/Prague. Opakované předpisy a alokace plateb navrhni tak, aby později posloužily i pro splátkové kalendáře. Samostatnou správu obecných dluhů přidej až po ověření nájemního workflow.

## Rozhodnutí zadavatele (5. prosince 2026)

Tato rozhodnutí mají přednost před starším zněním ostatních částí.

- **Veřejný web a aplikace** (rozhodnutí zadavatele 5. 12. 2026). Na `mojenajemne.cz` je statická úvodní stránka (pro koho a co aplikace umí, přihlášení, pilotní provoz na pozvánku) a stránka Ochrana osobních údajů, kterou vyžaduje i zveřejnění přihlášení přes Google. Aplikace a portál nájemníka běží na `app.mojenajemne.cz`. Adresy aplikace na hlavní doméně (například odkazy ze starších e-mailů) přesměrují do aplikace. `www.mojenajemne.cz` trvale přesměruje na `mojenajemne.cz`.
- **Přístup jen na pozvánku.** Bez veřejné registrace. Přihlášení přes Google, Facebook a další poskytovatele, volitelně e-mail a heslo. Sociální přihlášení připojí účet poskytovatele jen k existujícímu aktivnímu uživateli se stejným e-mailem, který poskytovatel uvádí jako ověřený. Neznámý nebo neověřený e-mail vrátí uživatele na přihlášení s vysvětlením a účet nevznikne.
- **Saldo jako součet.** Zůstatek smlouvy je součet předpisů minus součet přijatých plateb. Platba se nepřiřazuje ke konkrétní položce. Přeplatek jen snižuje celkový dluh a zobrazuje se jako kredit. Stav jednotlivých měsíců se pro přehled odvozuje tak, že se platby započítají od nejstaršího měsíce.
- **Oprava platby** je storno s důvodem. Stornovaná platba zůstává v historii a nezapočítává se.
- **Bez poplatků z prodlení** a úroků z prodlení v první verzi.
- **Jistota** se eviduje samostatně (výše, přijetí, vrácení) a nezapočítává se do zůstatku.
- **Nájemník a další nájemníci smlouvy** (rozhodnutí zadavatele 6. 12. 2026, #78; nahrazuje kontaktní osobu z #58). Smlouva má právě jednoho nájemníka. Na něj chodí e-maily, on podepisuje dokumenty a přihlašuje se do portálu a musí mít e-mail i telefon (telefon se kontroluje jen na vyplnění). Další lidé, kteří s ním bydlí a jsou ve smlouvě (např. spolunájemce kvůli žádosti o pobyt), jsou **další nájemníci**: jen údaje té smlouvy (jméno, nepovinně e-mail, telefon a údaje do smlouvy), nejsou v seznamu nájemníků, nemají portál ani nedostávají e-maily. Zadávají se v průvodci novou smlouvou a upravují v detailu smlouvy. Další nájemníci podepisují dokumenty pod účtem nájemníka (#80, viz Podpis dokumentu).
- **Podpis dokumentu** (rozhodnutí zadavatele 5. 12. 2026, podpis v portálu upřesněn týž den). Správce u PDF dokumentu ke smlouvě vyžádá podpis. Nájemník smlouvy podepisuje v portálu nájemníka: e-mailem dostane upozornění s odkazem do portálu, a pokud ještě nemá přístup, i pozvánku. Přihlášení do portálu je ověření podepisujícího, jednorázový odkaz ani kód z e-mailu se nepoužívá. Nájemník si dokument v portálu přečte, potvrdí souhlas a podepíše, nebo podpis odmítne s důvodem. Podepisují vždy obě strany: pronajímatel (správce, který žádost vytvořil) v aplikaci. Správce může u žádosti vybrat další nájemníky smlouvy (výchozí všichni). Ti podepisují v portálu pod účtem nájemníka, až po něm, každý zvlášť se svým souhlasem, a mohou podpis odmítnout. Nemají vlastní ověření ani e-maily; záznam o podpisu u nich uvádí „portál nájemníka, společný účet smlouvy“ (rozhodnutí zadavatele 6. 12. 2026, #80; vlastní ověření kódem může přijít později). Při odeslání žádosti může správce dokument rovnou podepsat, takže zbývá jen podpis nájemníka. Od vyžádání je dokument zamčený, nejde smazat a před každým podpisem se ověří, že soubor má stejný otisk SHA-256 jako při vyžádání. U každého podpisu se uloží čas, způsob ověření, IP adresa a prohlížeč. Správce může žádost zrušit nebo nájemníkovi připomenout. Po posledním podpisu vznikne podepsané PDF: původní stránky beze změny, za nimi stránka „Podpisy“ (jméno každé strany nad linkou písmem, které vypadá jako podpis propiskou, pod ní tištěné jméno, role a datum elektronického podpisu s ověřením) a záznam o podpisu (otisk, časy, způsob ověření, IP adresa, prohlížeč). Všem podepisujícím přijde e-mailem. Od té doby správce i nájemník stahují jen podepsané PDF, nepodepsaná verze dokumentu se už nenabízí. Už podepsaný dokument (na papíře nebo jinde) správce při nahrání nebo dodatečně označí jako podepsaný mimo aplikaci, volitelně s datem podpisu a poznámkou; i takový dokument je zamčený a označení jde zrušit. Vše o dokumentu (údaje, stažení, stav podpisu, podepisující, dřívější žádosti) je v jeho dialogu v detailu smlouvy. Podpis jde vyžádat i přímo z řádku tabulky dokumentů nebo rovnou při nahrání. Přehled ukazuje dokumenty čekající na podpis správce, dokumenty čekající na nájemníka a nepodepsané smlouvy a dodatky. Jde o prostý elektronický podpis; před prvním ostrým použitím ho nechte posoudit právníkem.
- **Úprava smlouvy** (rozhodnutí zadavatele 5. 12. 2026). Správce v detailu smlouvy upraví začátek, konec, den splatnosti, variabilní symbol, cílový účet a interní platební referenci. Výši položek mění dodatek. Konec nejde dát před měsíc, za který už je vystavený předpis; měsíční položky se s koncem posunou. Začátek a nemovitost jdou změnit jen u smlouvy bez předpisů, plateb a potvrzeného dodatku. Smazat jde jen smlouva bez předpisů, plateb, jistoty, dokumentů a potvrzeného dodatku; jinak se nájem ukončí nastavením konce. Změna dne splatnosti platí pro předpisy vystavené po změně.
- **Lidé v organizaci** (rozhodnutí zadavatele 5. 12. 2026). Vlastník organizace zve lidi e-mailem jako správce nebo vlastníka, mění jejich roli, posílá pozvánku znovu a odebírá je z organizace. Pozvánka obsahuje odkaz na nastavení hesla (platí 7 dní); se stejným e-mailem lze použít i přihlášení přes Google. Kdo už účet má, dostane odkaz na přihlášení. Správce seznam lidí vidí, ale nemění ho. Nikdo nemění svoji roli ani členství sám, takže organizace má vždy vlastníka. Odebráním se účet nesmaže. Kdo je ve více organizacích, přepíná mezi nimi v menu organizace.
- **Portál nájemníka** (rozhodnutí zadavatele 5. 12. 2026). Přístup má nájemník smlouvy (ne další nájemníci). Správce ho pozve z detailu smlouvy, první žádost o podpis ho pozve automaticky. Pozvánka obsahuje odkaz na nastavení hesla (platí 7 dní); se stejným e-mailem lze použít i přihlášení přes Google. Zapomenuté heslo si nájemník obnoví sám. Portál ukazuje zbývající částku, QR platbu (na dlužnou částku; když nájemník nic nedluží, na měsíční platbu – rozhodnutí zadavatele 6. 12. 2026, #66) a platební údaje, měsíční platbu, předpisy a přijaté platby, zveřejněné dokumenty a dokumenty k podpisu. Předpisy a platby i dokumenty jsou na jedné stránce pod sebou (bez záložek), vždy nejnovějších 10 a stránkování na starší; dokumenty k podpisu jsou nahoře v upozornění (rozhodnutí zadavatele 6. 12. 2026, #69). Nájemník vidí jen smlouvy, u kterých je nájemníkem; když ho správce na smlouvě vymění, přístup ke smlouvě ztratí.
- **Nájemné se platí vždy předem** (rozhodnutí zadavatele 5. 12. 2026, bez volby u smlouvy). Předpis za měsíc splatný v den splatnosti předchozího měsíce, například nájem za leden 15. prosince. První měsíc je splatný v den začátku nájmu. Předpis za příští měsíc vzniká 1. dne předchozího měsíce, aby existoval před splatností. Přehled počítá jako očekávané jen **vystavené** předpisy splatné v měsíci (rozhodnutí zadavatele 6. 12. 2026). V prosinci tedy očekává nájem za leden. Když aktivní smlouvě předpis, který už měl vzniknout, chybí, Přehled na to upozorní a do očekávané částky ho nepočítá.
- **Koncept a spuštění nájmu** (rozhodnutí zadavatele 6. 12. 2026). Nová smlouva vzniká jako koncept. Koncept jde libovolně upravovat, posílat k náhledu a podepsat a nemá předpisy. Typický postup: založit nájemníka a smlouvu, poslat ji k náhledu, upravit podle připomínek, podepsat, a teprve potom nájem spustit. Správce nájem spustí v detailu smlouvy; před potvrzením vidí, které předpisy vzniknou. Spuštěním se vystaví předpisy za všechny měsíce od začátku nájmu do příštího měsíce. Uplynulé měsíce (před aktuálním) může správce vynechat, pokud byly zaplacené mimo aplikaci. Další měsíce vystavuje pravidelná úloha. Stav smlouvy se úpravou nemění; průvodce novým nájemníkem nabízí volbu „Spustit nájem hned“ (výchozí vypnutá) pro nájem, který už běží.
- **Neúplné měsíce** mají vždy plnou měsíční částku. Správce může přidat vlastní jednorázovou položku k úhradě nebo počáteční dluh a zaznamenat libovolnou platbu.
- **QR platba.** Detail smlouvy i portál nájemníka ukazují český QR kód pro platbu (formát SPAYD) se zbývající částkou, účtem a VS.
- **Plánované úlohy** běží v Celery od začátku.
- **Osobní údaje (výchozí nastavení).** Údaje nájemníka a historii smlouvy uchovávej po dobu trvání smlouvy a 10 let po jejím skončení kvůli účetním a daňovým lhůtám, potom je anonymizuj. Nájemník může požádat o export svých údajů; správce ho vytvoří ze smlouvy. Přístup nájemníka k portálu po skončení smlouvy vypni po 12 měsících, pokud ho správce neprodlouží. Před produkčním provozem ověř lhůty s odpovědnou osobou.
- **Etapa 1** zadává data přes správu dat (Django admin) a hlavní tok správce (detail smlouvy, předpis, platba, zůstatek) je v React aplikaci podle DESIGN.md.

## Rozhodnutí zadavatele: struktura aplikace (5. prosince 2026)

- **Nemovitosti a nájemníci jsou oddělené.** Hlavní navigace správce má sekce **Přehled**, **Nemovitosti**, **Nájemníci**, **Platby a banka** a **Vyúčtování**. Samostatná sekce Dokumenty není (rozhodnutí zadavatele 5. 12. 2026): dokument vždy patří ke smlouvě, případně k jejímu dodatku, a spravuje se v detailu smlouvy. Nájemní smlouva v hlavní navigaci není.
- **Nemovitost je jedna pronajímaná věc, bez jednotek** (rozhodnutí zadavatele 5. prosince 2026: obvykle jeden byt na jedné adrese). Nemovitosti jsou v tabulce, kde je lze přidávat, upravovat a mazat. Smazat nelze nemovitost se smlouvou. U nemovitosti je vidět, zda je volná nebo pronajatá, aktuální nájemník a **historie nájemníků** podle smluv.
- **Nájemník je samostatná osoba** s kontaktními údaji. Smlouva vzniká přidělením nemovitosti nájemníkovi. Smlouva má jednoho nájemníka (další nájemníci jsou jen údaje smlouvy) a jeden nájemník může mít více smluv, současných i minulých. Detail nájemníka ukazuje jeho smlouvy, zůstatek a platby. Detail smlouvy je dostupný z nájemníka i z nemovitosti.
- **Inzerát volné nemovitosti.** Nemovitost má fotky, parametry (plocha, dispozice, podlaží) a nabízenou cenu. Z volné nemovitosti lze připravit text inzerátu a sadu fotek ke zkopírování, například pro Facebook. Aplikace sama na sociální sítě nepublikuje. Fotky jsou soukromé, před uložením se z nich odstraní poloha a údaje o fotoaparátu a stahují se jen po kontrole oprávnění.
- **Splátky bez nemovitosti (později).** Model osoby a smlouvy navrhni tak, aby šlo později evidovat dohodu o splátkách bez nemovitosti, například půjčku 10 000 Kč splácenou po 1 000 Kč měsíčně. Využije stejné předpisy, platby, saldo a párování. Obrazovky pro splátky nejsou součástí etapy 1.

## Role a přístup

| Role | Co může dělat |
|---|---|
| Vlastník organizace | Spravuje uživatele a jejich role, bankovní účty a nastavení organizace. Má oprávnění správce. |
| Správce | Spravuje nemovitosti, smlouvy, doklady, předpisy, přiřazení plateb a vyúčtování. |
| Nájemník | Má přístup ke smlouvám, ke kterým byl pozván. Vidí svoje předpisy, úhrady, zůstatek, platební údaje a zveřejněné dokumenty. |

Správce může být členem více organizací. Oprávnění na serveru vždy ověřuj vůči aktivní organizaci a konkrétnímu objektu. Nájemník dostane přístup ke konkrétní smlouvě přes časově omezenou pozvánku. Smlouva může mít více oprávněných osob, jejich přístup jde odebrat samostatně. Po skončení smlouvy může správce ponechat přístup k její historii a vyúčtování.

## Datový model

| Entita | Obsah a pravidla |
|---|---|
| Organizace a členství | Identita organizace, role uživatele, kontaktní údaje, výchozí nastavení splatnosti a notifikací. |
| Nemovitost | Název, adresa, typ (byt, dům, garáž, stání, nebytový prostor), stav, parametry pro inzerát a fotky. Smlouvy se vážou na nemovitost a zachovávají její historii. |
| Nájemník | Osoba v organizaci: jméno a příjmení, e-mail, telefon a interní poznámka. E-mail a telefon jsou povinné, když má nájemník smlouvu. Pro nájemní smlouvu navíc nepovinně datum narození, doklad totožnosti (rodné číslo ve tvaru 123456/7890, u cizinců číslo pasu; z rodného čísla se dopočítá datum narození, pokud není zadané jinak, #62), trvalé bydliště, adresa pro doručování (prázdná = trvalé bydliště) a plátce DPH (rozhodnutí zadavatele 6. 12. 2026, #59). Doklad a datum narození vidí jen správci v detailu nájemníka, ne v seznamech ani v portálu. Ukládej jen údaje potřebné ke správě nájmu. Váže se na smlouvy, ne přímo na nemovitost. |
| Smlouva | Hlavní nemovitost, jeden nájemník a seznam dalších nájemníků (jen údaje do smlouvy), začátek a konec, stav, platební instrukce, cílový bankovní účet a interní platební reference. Ke smlouvě lze na zvolené období připojit další evidované nemovitosti, například garážové stání. |
| Dodatek | Vazba na smlouvu, označení, datum podpisu, datum účinnosti, případný konec, stav a přiložený dokument. Obsahuje jednu nebo více strukturovaných změn, například úpravu sazby, připojení nebo odebrání stání nebo prodloužení smlouvy. |
| Pravidlo předpisu | Pravidelná položka, typ, částka, splatnost a platnost od–do. Položka může náležet další nemovitosti (např. garáži ke smlouvě na byt). Zálohy veď po jednotlivých službách. Změnu sazby eviduj jako novou verzi stejné položky s vazbou na dodatek. |
| Předpis | Konkrétní částka k úhradě za položku a období, například lednové nájemné nebo záloha na vodu. Eviduj také jistotu, jednorázový předpis, nedoplatek z vyúčtování a počáteční dluh. |
| Přijímací účet a účet plátce | Organizace může mít více přijímacích účtů. Ke smlouvě může být potvrzeno více účtů plátců. Účet plátce může být sdílený mezi smlouvami. |
| Bankovní transakce | Zdroj, přijímací účet, protiúčet, typ, datum, částka, měna, bankovní identifikátor, variabilní symbol a stav ověření. Ulož původ importu a stav zpracování. |
| Platba ke smlouvě | Přijatá platba se po identifikaci váže ke smlouvě, ne ke konkrétnímu předpisu. Nepřiřazená platba čeká ve frontě. Viz rozhodnutí o saldu výše. |
| Dokument, vyúčtování a audit | Dokumenty ke smlouvě (typ, volitelná vazba na dodatek, příznak zveřejnění nájemníkovi) s verzemi, podklady a vydané vyúčtování, audit změn předpisů, alokací, dokumentů a doručování. |

Počítej částky v haléřích nebo pomocí databázového desetinného typu. VS uchovávej jako text. VS je v organizaci jedinečný (porovnává se bez úvodních nul, stejně jako při párování plateb); smlouvu s VS jiné smlouvy organizace nejde uložit, prázdný VS je povolený. U pole VS je tlačítko „Vygenerovat“, které vyplní náhodné šestimístné číslo volné v organizaci (rozhodnutí zadavatele 6. 12. 2026, #63). Normalizuj české účty včetně předčíslí a kódu banky, s podporou českého IBAN. U smluv bez VS může správce přidat unikátní platební referenci pro budoucí platby a zveřejnit ji v portálu. Stávající platby bez VS musí systém umět zpracovat podle účtu plátce nebo ručně.

## Dodatky a změny smlouvy

- Správce v detailu smlouvy vytvoří koncept dodatku, zvolí datum účinnosti, vyplní jednotlivé změny a může přiložit podepsaný dokument. Po potvrzení aplikace uchová původní smlouvu, historii dodatků i strukturované změny. Datum podpisu a účinnosti mohou být různá. Budoucí změnu ukaž jako naplánovanou.
- **Zvýšení nájmu.** Dodatek uzavře platnost dosavadní sazby ke dni předcházejícímu účinnosti a zavede novou sazbu. Pro stejnou položku mohou existovat navazující změny, jejich platnosti se nesmí překrývat. Pokud účinnost připadá doprostřed měsíce, správce před potvrzením ověří částku za přechodný měsíc.
- **Garážové stání.** Dodatek připojí stání k existující smlouvě s vlastní platností a samostatným předpisem vedle nájemného a služeb. Ukončení pronájmu stání končí jeho předpisy, smlouva o bytu pokračuje. Úhrada může pokrýt byt i stání jedním převodem. Případné stání v samostatné smlouvě se eviduje jako samostatný nájem.
- Před potvrzením ukaž dotčené položky, změnu měsíční částky a datum, odkdy se projeví. Dosud nevystavené předpisy použij podle účinných pravidel. U již vystavených předpisů zobraz návrh korekce s důvodem a vazbou na dodatek. Potvrzením dodatku se už přiřazená úhrada nepřepisuje a opakovaným zpracováním nesmí vzniknout nový předpis ani druhá korekce.

## Předpisy a saldo

- Ze smlouvy generuj měsíční položky podle jejich platnosti. Výpočet spusť při aktivaci i plánovanou úlohou. Denní úloha vystaví aktuální i příští měsíc. Opakovaný běh za stejný měsíc nesmí vytvořit duplicity. Změny cen použij od data účinnosti. Historii opravuj evidovanou korekcí s důvodem. Neúplný měsíc má plnou částku, rozdíl řeší správce vlastní položkou.
- Při zavedení existující smlouvy umožni zadat počáteční dluh či kredit s datem a podkladem. Pohlídej, aby se stejná historie současně nezanesla počátečním stavem i importem.
- Správce i nájemník vidí rozpad na položky, uhrazenou částku a zůstatek. Stav vypočítej jako součet předpisů minus součet plateb. Samostatně zobraz splatný dluh, budoucí splatnost a kredit. Historii lze zobrazit k vybranému datu. Jistotu eviduj samostatně.

## Bankovní import a párování

1. **Ruční vstup a výpis.** Začni ručním zaznamenáním platby a nahráním výpisu. U CSV nabídni náhled před importem a zobraz chyby jednotlivých řádků. Pro Air Bank a Raiffeisenbank ověř skutečný formát exportu na anonymizovaných vzorcích.
2. **E-mailová avíza.** Každá organizace má vlastní adresu pro avíza s náhodným kódem (rozhodnutí zadavatele 5. 12. 2026; kód místo ID organizace, aby adresa nešla uhodnout, vlastník ji může vyměnit). Adresy jedné domény končí ve společné schránce, organizace se určí podle adresy příjemce a avízo se počítá jen pro platby na účty jejích smluv. Přidej příjem ze schránky přes IMAP. Pro Air Bank a Raiffeisenbank vytvoř samostatné adaptéry vracející jednotný formát. Ověř originální avíza z obou bank včetně příchozí a odchozí platby a avíza bez VS. Dokud formát nemáš ověřený, drž adaptér ve zkušebním režimu. Při neznámé šabloně nebo neověřeném původu pošli položku do fronty ke kontrole. Identitu banky neopírej pouze o hlavičku From.
3. **Deduplikace.** Opakované načtení téhož e-mailu nebo výpisu musí být bezpečné. Použij stabilní identifikátor zdroje, u avíz například Message-ID s hashem pro případ, že chybí, a bankovní identifikátor, pokud je dostupný. Vyřeš i překryv avíz a výpisů. Při spolehlivém společném ID propoj oba zdroje. Při pouhé podobnosti označ možnou duplicitu ke kontrole. Dvě stejné platby mohou být skutečně dvě různé transakce.
4. **Identifikace smlouvy.** Hledej jen v organizaci a pro platby na daný přijímací účet. Pokud platný VS ukazuje na jednu smlouvu, použij ho jako první pravidlo. Bez VS hledej podle potvrzeného účtu plátce. Pokud účet vede k více smlouvám, VS je neznámý, VS a známý protiúčet si odporují nebo vychází jiná měna, nabídni kontrolu správci. Samotná částka ani jméno plátce nestačí k automatickému potvrzení.
5. **Přiřazení ke smlouvě.** Automaticky přiřaď jen jednoznačnou příchozí platbu se spolehlivým původem. Ostatní nech potvrdit správcem. Správce může přiřazení ke smlouvě zrušit a provést nové. Vratky a odchozí transakce řeš ručně s vazbou na původní záznam. Změny prováděj atomicky.
6. **Pracovní fronta.** U každé položky zobraz důvod návrhu, zdroj, VS, protiúčet, částku a pravděpodobné smlouvy. Správce může potvrdit návrh, označit platbu jako nesouvisející nebo po ověření přidat účet plátce ke smlouvě. Před nasazením automatiky nech pravidla jeden cyklus pouze navrhovat přiřazení. Referenční implementace parserů najdeš v historii projektu MyInvoice, změny #257 pro Air Bank a #255 pro Raiffeisenbank. [Historie na GitHubu](https://github.com/radekhulan/myinvoice/actions)

## Obrazovky, dokumenty a e-mail

- **Správce** má přehled očekávaných a přijatých plateb, dluhů po splatnosti a nepřiřazených transakcí. Hlavní obrazovky jsou nemovitosti s historií nájemníků, nájemníci, detail smlouvy, bankovní import a fronta plateb, dokumenty a vyúčtování. U přehledů přidej filtr období a export CSV.
- **Nájemník** po přihlášení vidí aktuální dluh, příští splatnost, platební instrukce včetně účtu a VS, historii po měsících a dokumenty ke stažení. Smlouva, dodatky, předávací protokol a vydaná vyúčtování mají výslovný příznak zveřejnění. Nahraný dokument je zveřejněný, pokud správce v dialogu nahrání zveřejnění nevypne. Vyžádání podpisu dokument zveřejní a do vyřízení žádosti ho nejde skrýt. Podepsaný nebo odmítnutý dokument může správce skrýt a nájemník ho pak v portálu nevidí (rozhodnutí zadavatele 6. 12. 2026, #72). Interní poznámky a bankovní avíza zůstávají přístupné správci. Soubory ukládej soukromě a oprávnění ověřuj u každého stažení.
- **Upomínky** posílej podle nastavení organizace a po uplynutí zvolené lhůty. Ukládej historii pokusů a výsledek doručení, opakování úlohy musí použít stejný identifikátor upomínky. Při nejasném výsledku odeslání nech stav ověřit správcem před dalším pokusem. Těsně před odesláním znovu zkontroluj saldo. Když je u smlouvy věrohodný návrh nepřiřazené platby, upomínku odlož do kontroly správce. V první verzi upomínky nejprve zobraz jako návrhy ke schválení.

## Roční přehled a vyúčtování služeb

- **Přehled plateb za období** ukazuje počáteční stav, předepsané částky, přijaté a alokované úhrady, korekce a konečný stav. Umožni pohled podle období předpisu i podle data přijetí platby. Pozdní lednová platba za prosinec musí zůstat dohledatelná v obou pohledech.
- **Vyúčtování služeb** pracuje s nastavitelným zúčtovacím obdobím. Po jednotlivých službách porovná skutečné náklady přidělené nemovitosti či nájemníkovi s uhrazenými zálohami. Pro první verzi správce zadá nebo naimportuje částky již rozúčtované na jednotky či smlouvy a přiloží podklady. Při změně nájemníka během období vede podíly zvlášť. Způsob rozúčtování zdokumentuj a ponech v podkladech.
- Workflow vyúčtování je koncept, kontrola, vydání a zveřejnění. Vydání uloží neměnnou verzi rozpisu a PDF a umožní zaevidovat doručení. Výsledný nedoplatek založí jednorázový předpis. Přeplatek založí samostatný závazek k vypořádání s evidencí vrácení či potvrzeného zápočtu. Opakované vydání téhož vyúčtování nesmí vytvořit druhou položku. Opravy vydávej jako novou verzi s historií změn a odpovídající korekcí salda. Před produkčním vydáváním ověř s odpovědnou osobou náležitosti a lhůty pro konkrétní typ nájmu. [Metodika MMR k platbám spojeným s nájmem bytu](https://www.mmr.gov.cz/cs/ministerstvo/bytova-politika/najemni-vztahy/platby-spojene-s-najmem-bytu)

## Technické požadavky

Použij modulární monolit v **Pythonu, Django a Django REST Framework**, frontend **React + TypeScript**, databázi **PostgreSQL** a soukromé souborové úložiště. Frontend a API provozuj pod stejnou doménou se session přihlášením a CSRF ochranou. Běhy předpisů, importů a upomínek implementuj jako opakovatelně spustitelné úlohy. Pro lokální vývoj dodávej Docker Compose, migrace, demo data pro dvě organizace, zkušební schránku nebo zachytávání e-mailů a README s postupem spuštění.

Identifikátory záznamů v URL a API jsou UUID (verze 7), aby nešly uhodnout ani neprozradily počet záznamů (rozhodnutí zadavatele 6. prosince 2026). Oprávnění se přesto ověřuje u každého objektu.

Plán etap a hranice prvního úkolu jsou v [ROADMAP.md](ROADMAP.md). Vizuální styl a ověření uživatelského rozhraní jsou v [DESIGN.md](DESIGN.md).

## Akceptační scénáře

- Uživatel v jedné organizaci nedostane data ani dokument jiné organizace ani přes přímý odkaz nebo API. Nájemník vidí jen povolené smlouvy.
- Pokud nájem činí 25 000 Kč a zálohy 3 000 Kč, předpis na měsíc je 28 000 Kč, rozpad položek zůstane vidět. Platba 20 000 Kč sníží zůstatek na 8 000 Kč. Druhá platba 8 000 Kč ho uzavře. Opakovaný běh generátoru předpisů jej nevytvoří znovu.
- Platba bez VS ze známého účtu má návrh přiřazení. Sdílený účet se dvěma možnými smlouvami, konflikt VS s protiúčtem a neověřené avízo čekají na správce.
- Dvojí import nebo souběžné potvrzení nevytvoří dvojí úhradu. Částečná platba doplněná další úhradou naváže na tentýž předpis. Storno přiřazení obnoví správné saldo.
- Nájemné 25 000 Kč se dodatkem od 1. února zvýší na 26 000 Kč. Lednové nájemné zůstane 25 000 Kč. Garážové stání za 1 500 Kč od 1. března do 30. dubna je samostatná položka ve dvou měsících. Od května pokračuje nájem bytu bez předpisu za stání. Zálohy 3 000 Kč zůstávají v tomto scénáři stejné.
- Dodatek se zpětnou účinností vůči již uhrazenému předpisu vytvoří po potvrzení dohledatelnou korekci. Opakování akce korekci nezdvojí. Nájemník vidí pouze zveřejněné dokumenty.
- Pozdě uhrazený prosinec se správně zobrazí i v lednových příjmech.
- U skutečných nákladů na služby 33 000 Kč a přijatých záloh 36 000 Kč vznikne přeplatek 3 000 Kč. Vydané vyúčtování se při změně vstupů nepřepíše. Nájemník stáhne zveřejněné PDF.

## Terminologie a závazná pravidla

- **Předpis** je částka, kterou má nájemník zaplatit. **Transakce** představuje přijatý pohyb. Platba se započítává do celkového zůstatku smlouvy. U každé platby musí být dohledatelný zdroj a smlouva, ke které patří.
- Efektivní datum pohybu a čas jeho zaznamenání uchovávej samostatně. Všechny pohledy na saldo používej ze stejné doménové logiky. Korekce a storna musí být dohledatelné spolu s autorem a důvodem.
- Historie správcovských změn patří do aplikace. Soukromé bankovní údaje, nájemní dokumenty a produkční e-maily se do repozitáře ani projektových poznámek nezapisují.
