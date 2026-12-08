---
name: bom-and-sourcing
description: Build a BOM from a KiCad project, check part numbers, prices, stock, lifecycle and MOQ at DigiKey/Mouser, find substitutes, write supplier import files (Mouser, DigiKey), and export Gerbers for any board house or JLC PCBA files. Use when the user wants to order parts or boards, price a board, export Gerbers, or prepare a fab or JLC order.
---

# BOM and sourcing

1. `krb bom <project>`: review the grouped lines. Lines without MPN or supplier number cannot be priced: list them
   and propose part numbers (from the value, footprint and the rules: C0G/film for signal caps AUD-007, voltage
   rating above the raw rail PWR-006, pinout of the exact part SCH-020). Ask before writing fields into the schematic.
2. `krb doctor` shows which supplier credentials exist. Credentials only come from environment variables: never
   ask the user to paste them into the chat and never print them (FAB-006). Setup: `docs/purchasing-apis.md`.
3. `krb price <project> -n <boards>`: for each flagged line explain the flag: obsolete/NRND, stock below quantity,
   MOQ above quantity (look for a cut-tape variation), pitch different from the footprint (FAB-004). For substitutes
   use `krb search <part>` and check value, package, pitch and rating before proposing one.
4. Write the order files: `krb bom -f mouser -n N -o mouser.csv` (quantity first, FAB-005) or `-f digikey`.
5. Boards: `krb fab <project>` writes the Gerbers + drill zip for any board house (`--pos` adds a pick-and-place
   file). Tell the user to open it in a Gerber viewer and check that every copper layer and the outline are there.
6. JLC assembly: `krb jlc <project>`; then remind the user to check every rotation in JLC's preview (FAB-003) and list the
   hand-soldered parts and the lines without an LCSC number.
