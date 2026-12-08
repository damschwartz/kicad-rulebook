# <Project name>

<One paragraph: what the board does, where it goes, who assembles it.>

## Rules

This project follows [kicad-rulebook](https://github.com/damschwartz/kicad-rulebook). Settings in `krb.toml`
(domains, profile, reference range). Before editing anything:

- Clean git commit first; KiCad closed while files are edited; never regenerate over hand edits.
- One block at a time; `krb check` after each block; explain changes before each commit.
- Schematic first, the PCB comes from it (F8).
- Verify pinouts and values against datasheets or the original manual, and cite them.

## Project specifics

- Reference range for new parts: <e.g. 640–699>
- Supplies: <rails, where they enter, grounds>
- Mechanical: <enclosure / subrack / connectors>
- Exceptions to the rulebook and why: <...>

## Files

- `<name>.kicad_sch`, `<name>.kicad_pcb`
- `fab/`: Gerbers and drill zip (`krb fab`); JLC assembly files in `fab/jlc/` (`krb jlc`)
- `Assembly_<name>.pdf` (generated with `krb assembly`)
