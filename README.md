# Moje nájemné

**Nájmy, platby a smlouvy na jednom místě.** Cílová doména je **mojenajemne.cz**.

Webová aplikace pro správce českých rezidenčních nájmů a jejich nájemníky. Navržený stack je Python, Django REST Framework, PostgreSQL, React a TypeScript. Tato sada zakládá dokumentaci projektu. Příkazy pro spuštění přibudou s první etapou.

## Obsah repozitáře

| Soubor | K čemu slouží |
|---|---|
| [requirements.md](requirements.md) | Produktová specifikace, datový model, bankovní pravidla a akceptace. |
| [DESIGN.md](DESIGN.md) | Paleta, typografie, obrazovky a ověření UI. |
| [ROADMAP.md](ROADMAP.md) | Pořadí dodávky a konkrétní kroky etapy 1. |
| [AGENTS.md](AGENTS.md) | Sdílené instrukce pro vývoj a ověřování. |
| [CLAUDE.md](CLAUDE.md) | Načtení společných instrukcí v Claude Code. |
| [PROGRESS.md](PROGRESS.md) | Dokončené kroky, výsledky ověření a nejbližší práce. |
| [LEARNINGS.md](LEARNINGS.md) | Ověřená poučení a odkazy na opatření proti opakování chyb. |

## První zadání pro Claude Code nebo Codex

Vlož soubory do kořene repozitáře a spusť asistenta v tomto adresáři. Použij následující prompt:

> Projdi AGENTS.md, requirements.md, ROADMAP.md a aktuální PROGRESS.md. Pro frontend použij DESIGN.md. Začni etapou 1. Připrav lokálně spustitelný základ a proveď první funkční tok, v němž správce vytvoří jednotku a smlouvu, vygeneruje měsíční předpis, ručně přiřadí úhradu a ověří saldo. Používej pouze demo data. Doplněné příkazy spusť a zaznamenej do README, výsledek a rozpracované kroky zapiš do PROGRESS.md. Ověřené poučení z chyby převeď do testu nebo kontroly a zapiš do LEARNINGS.md, pokud je použitelné v dalších úkolech.

## Dokumentace agentů

- [OpenAI Codex a AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
- [Claude Code a načítání projektových instrukcí](https://code.claude.com/docs/en/memory)

## Pilot a návrh rozhraní

- [Pilotní scénář](mojenajemne-pilot.md) obsahuje referenční test částečné úhrady, dodatků a přechodu z ruční evidence.
- [UX skica](docs/ux-skica.png) ukazuje stejný nájem v pohledu správce a v mobilním portálu nájemníka.
- [Původní zadání](reference/puvodni-zadani.md) je referenční podklad. Aktuální požadavky jsou v [requirements.md](requirements.md).
