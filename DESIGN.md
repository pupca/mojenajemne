# MojeNajemne.cz — vizuální styl a UX

## Vizuální směr

Rozhraní má připomínat přehledný bankovní výpis s přívětivostí aplikace pro bydlení. Základ tvoří téměř bílé pozadí, bílá pracovní plocha, tmavě zelená typografie a lahvově zelená pro hlavní akce. Tlumená terakota patří ke značce a jemným zvýrazněním. U finančních údajů dej přednost jasným popiskům, čitelné typografii a prostoru před dekorací.

Na detailu nájmu má největší důraz zbývající částka a splatnost. Na přehledu správce je hlavním obsahem seznam položek vyžadujících pozornost. Graf přidej, až bude odpovídat na praktickou otázku, například jak se mění podíl uhrazených předpisů po měsících.

## Paleta

Používej sdílené CSS proměnné s významovými názvy. Z nich odvoď tokeny shadcn/ui. Hodnoty hex patří do definice tématu.

| Token | Barva | Použití |
|---|---|---|
| background | `#F7F9F6` | Pozadí aplikace |
| surface | `#FFFFFF` | Tabulky, formuláře, dialogy |
| foreground | `#152824` | Hlavní text a částky |
| muted-foreground | `#435A53` | Popisy, datum, doplňující informace |
| primary | `#165449` | Hlavní tlačítka, odkazy, aktivní navigace |
| primary-hover | `#0E4037` | Interakce hlavní akce |
| primary-foreground | `#FFFFFF` | Text na zeleném tlačítku |
| accent / accent-foreground | `#FBEDE5` / `#9A4229` | Terakotová plocha a text pro značku nebo nenaléhavé zvýraznění. V tématu shadcn je pod tokenem `brand`, protože `accent` tam slouží jako plocha pro hover. |
| border / input-border | `#D4DED8` / `#71857B` | Jemné oddělovače / výrazný obrys formulářových polí |
| focus-ring | `#165449` | Viditelný fokus na světlém podkladu, u primárního tlačítka se světlým odsazením |

| Stav | Pozadí / text | Příklady popisků |
|---|---|---|
| Úspěch | `#E4F3EA` / `#206347` | Zaplaceno, přiřazeno |
| Pozornost | `#FFF1D2` / `#785000` | Částečně uhrazeno, ke kontrole |
| Problém | `#FCEBEC` / `#9F3235` | Po splatnosti, import selhal |
| Informace | `#EAF1F9` / `#2E507D` | Čeká na úhradu, naplánováno |

Kontrast spočítaný pro navržené dvojice je 8,76:1 u hlavního tlačítka, 7,02:1 u doplňujícího textu na hlavním pozadí, nejméně 5,76:1 u barevných štítků a 3,71:1 či více u obrysu pole na světlých plochách. Ověř i skutečně vykreslené kombinace. Cíl je WCAG 2.2 AA a každý stav má textový popisek. [Minimální kontrast textu](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) · [Kontrast prvků](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast)

## Typografie a komponenty

- **Inter** pro tabulky, formuláře a běžný text. **Manrope** pro výrazné nadpisy a značku. Ověř české znaky v použitých řezech a zvaž lokální soubory fontů.
- **Značka (#40):** dům s fajfkou v terakotové dlaždici (`brand` / `brand-foreground`) vedle názvu MojeNajemne.cz: „Moje“ slabším řezem v `muted-foreground`, „Najemne“ tučně, „.cz“ v `brand-foreground`. V aplikaci komponenty `BrandMark` a `Logo` (`components/Layout.tsx`), jinde stejná kresba: `public/favicon.svg`, `apple-touch-icon.png` (iOS), `logo-mark.png` (hlavička e-mailů, protože e-mailové klienty nezobrazí SVG).
- Nadpis stránky 28–32 px, důležitá částka 32–40 px a základní text 16 px. V tabulkách používej tabulkové číslice a pravé zarovnání částek. Formátuj hodnoty pro `cs-CZ`. Číslo účtu, VS a částku lze kopírovat samostatně.
- Používej odstupy 4, 8, 12, 16, 24 a 32 px. Zaoblení 8 px u prvků a 12 px u větších panelů. Tabulky čleň linkami a mezery nech mezi většími bloky. Výraznější stín používej u vrstev nad stránkou.
- Z aplikace opakovaně použij komponenty pro částku, stav úhrady, seznam předpisů a přehled splatnosti. U každé obrazovky vystač s jednou zřetelnou hlavní akcí. Ikony bez textu musí mít přístupný název.

## Obrazovky

| Obrazovka | Hlavní obsah a akce |
|---|---|
| Přehled správce | Úvodní obrazovka po přihlášení (`/prehled`). Přepínač měsíce, čtyři čísla: očekáváno (vystavené předpisy plus plán podle smluv), přijato s podílem, po splatnosti k dnešku a obsazenost nemovitostí. Pod nimi **K vyřízení**: dluhy po splatnosti, chybějící předpis za tento měsíc, čekající splatnost, končící a začínající smlouvy, dodatky s blízkou účinností a volné nemovitosti, každá položka s akcí. Dole poslední platby. |
| Nemovitosti | Tabulka nemovitostí (název a adresa s titulní fotkou, typ, stav, nájemník nebo nabízená cena) s akcí **Nová nemovitost** a menu Upravit / Smazat v řádku. Detail nemovitosti ukazuje aktuální smlouvu, historii nájemníků, parametry a nabídku, fotky a u volné nemovitosti akci pro nového nájemníka a zvýrazněnou kartu Inzerát (text ke zkopírování a fotky jako ZIP). |
| Nájemníci | Seznam osob s aktuální nemovitostí a stavem úhrad. Detail nájemníka zobrazuje kontakty, jeho smlouvy a zůstatek. Hlavní akcí je **Nový nájemník**: osoba, potom nemovitost a podmínky smlouvy. |
| Detail nájemní smlouvy | Byt a nájemníci v hlavičce, částka k úhradě a příští splatnost, historie po měsících, rozpad na nájemné a služby. V etapě 1 jsou odsud dostupné předpisy i ruční úhrada. Sekce **Smlouva a dodatky** ukazuje aktuální podmínky, budoucí změny s datem účinnosti a historii. Správce vidí dopad dodatku na jednotlivé položky i celkovou částku před potvrzením. |
| Fronta párování | Výpis transakcí vedle detailu vybrané platby, důvod návrhu, otevřené položky a náhled zůstatku po uložení. Na mobilu se detail otevírá jako samostatná plocha. |
| Portál nájemníka | Tři části: Přehled, Platby, Dokumenty (navigace na telefonu dole u palce, na větší obrazovce nahoře). Přehled začíná tím, co čeká na nájemníka (karty s akcí), jinak klidnou větou „Vše je zaplaceno“. Platební údaje a QR v dialogu „Zaplatit“. Kontakt na pronajímatele vždy na Přehledu. Historie po měsících s rozbalením. Budoucí změnu částky ukaž s datem účinnosti odděleně od aktuální platby. Upřednostni zobrazení na telefonu a snadné stažení smlouvy nebo vyúčtování. |

Na mobilu ponech datum, částku a stav vždy viditelné. Doplňující údaje zobraz v detailu řádku. Ošetři prázdný stav, načítání, selhání a opakování akce. Zobraz místní chyby u konkrétních polí, po úspěchu potvrď akci a ponech viditelný aktualizovaný stav.

## Nástroje pro první verzi

| Kdy | Nástroj | Jak ho použít |
|---|---|---|
| Od prvního dne | React + TypeScript, Tailwind CSS a shadcn/ui | Přizpůsob téma a používej vybrané funkční komponenty jako základy. Vzhled stránky tvoř z vlastního layoutu, typografie a doménových komponent. [shadcn/ui](https://ui.shadcn.com/docs) |
| Od prvního pracovního toku | Playwright + axe | Ověř detail smlouvy a ruční úhradu na desktopu i telefonu. Ulož schválené snímky a porovnávej je ve stejném prostředí CI. Klávesnicí ručně projdi formuláře, menu a dialogy. [Přístupnost](https://playwright.dev/docs/accessibility-testing) · [Vizuální regrese](https://playwright.dev/docs/test-snapshots) |
| Podle potřeby | Figma a Storybook | Ve Figmě kresli delší toky, pokud je potřeba společná revize. Storybook přidej, až bude dost sdílených komponent se stavy, které je výhodné ukazovat a testovat izolovaně. [Integrace Figma a Storybook](https://storybook.js.org/docs/sharing/design-integrations) |

## Ověření před uzavřením změny UI

- První funkční verzi posuď na šířkách **390 a 1440 px**. Zkontroluj také dlouhá česká jména, částku nad milion a krátké i dlouhé adresy.
- Na detailu smlouvy musí být na první pohled jasné, zda je nájem uhrazen, kolik zbývá a jaká je nejbližší splatnost.
- U úhrady a vyúčtování ověř numerické zarovnání, stav srozumitelný i bez barvy a správný výsledek po obnovení stránky. U nové funkce projdi úspěšný stav, prázdná data i chybu.
