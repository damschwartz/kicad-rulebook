# kicad-rulebook

**KiCad design rules that check themselves.** A rulebook of practical PCB and schematic rules, each with the
real failure that taught it, plus the tools to apply them: automatic checks, BOM and pricing, Gerbers for
any board house and printable assembly guides with real checkboxes.

It runs as a command-line tool (`krb`), as an MCP server and as a Claude Code plugin. It is general to KiCad:
rules are grouped by **domain** (core, power, analog audio, high voltage and tubes, MCU and digital, mixed signal,
fabrication and assembly) and each board turns on only the domains that apply.

[Español](README.es.md)

```
$ krb check controller.kicad_pro
kicad-rulebook · controller
domains: core, power, analog-audio, mcu-digital, mixed-signal, fab-assembly  (auto-detected; set them in krb.toml)
1 error(s), 8 warning(s), 1 note(s) from 33 checks

✖ SCH-019   D1 (BAT54) uses generic symbol Device:D (1=K, 2=A) on SOT-23: SOT-23 diodes usually have 1=A, 3=K. …
▲ PWR-001   U4 pin 1 (+5V): nearest decoupling cap C751 is 11.8 mm away (limit 6 mm)
▲ PCB-020   129 silkscreen text(s) below 0.8 mm height or 0.15 mm stroke: …
▲ MCU-020   U1 pin 5 (/Ref/HALF) goes straight to J1: add a series resistor and/or ESD protection
…
```

The error above is a real fault on a real board: a clamp diode that did nothing, because the generic symbol's pin
order did not match the SOT-23 part. Most required rules come from faults like this one. Another example: a power
track routed at 0.3 mm instead of 2.5 mm, because KiCad renamed an unlabelled net and its net-class rule stopped
matching without any warning (rule CORE-011, also checked).

## What is in it

| | |
|---|---|
| **143 rules** in [`rules/`](rules/) | One Markdown card per rule: the rule, why (with the incident behind it), alternatives, sources, and whether it is checked automatically. |
| **Levels** | `required` (electrical correctness or a known real fault), `recommended` (good practice, a warning), `preference` (style; off unless a profile turns it on). |
| **Profiles** in [`profiles/`](profiles/) | Sets of preferences. Where a preference has a reasonable alternative (XLR on the panel or on the PCB), both are documented and the profile picks. |
| **Checks** | About 40 automatic checks on the netlist and the `.kicad_pcb`, plus kicad-cli ERC and DRC (with schematic parity) in the same report. They also cover the ERC settings: no check turned off, and every exclusion has a comment. |
| **Readable schematics** | The sheets are measured as KiCad draws them: no text over other text, wires or symbols; the drawing centred and clear of the frame and the title block; notes kept clear of the circuit; no wire through a symbol. |
| **BOM and purchasing** | Grouped BOM, Mouser and DigiKey import files, price/stock/lifecycle/MOQ checks through the distributor APIs. |
| **Fabrication** | Gerbers + drill zip for any board house (JLCPCB, PCBWay, OSH Park, Aisler, Eurocircuits…), with every copper layer of the board and an optional pick-and-place file. For JLC assembly, the BOM and CPL in their format with rotation corrections. |
| **Assembly guide** | PDF: parts list in assembly order with resistor colour codes and **clickable checkboxes**, plus a map of the board with references, values and polarity marks. |
| **Design review** | A bundle (netlist + report + rules) for an LLM review; inside Claude Code the `design-review` skill does it. |

## Install

Requires KiCad 8 or newer (tested with 10.0) for `kicad-cli`.

```sh
pipx install "kicad-rulebook[pdf]"        # or: uv tool install "kicad-rulebook[pdf]"
brew install damschwartz/tap/kicad-rulebook   # macOS / Linux with Homebrew
krb doctor                                # finds kicad-cli, PyMuPDF and supplier credentials
```

**Claude Code plugin** (skills, slash commands and the MCP server):

```
/plugin marketplace add damschwartz/kicad-rulebook
/plugin install kicad-rulebook@kicad-rulebook
```

**MCP server only** (Claude Code, Claude Desktop or any MCP client):

```sh
claude mcp add kicad-rulebook -- krb mcp
```

**Skills only** (any agent that reads `SKILL.md` skills: Claude Code, Cursor, Copilot, Codex and others). The seven
skills in [`skills/`](skills/) are plain folders that call the `krb` command, so they need the CLI installed (except `audio-circuit-lab`, which needs ngspice):

| Skill | Does |
|---|---|
| `kicad-design` | Rules and workflow while drawing or editing a schematic or board. |
| `check-project` | Runs the checks, ERC and DRC and explains each finding with a fix. |
| `schematic-readability` | No text overlaps, drawing centred, notes clear, ERC clean; with the checks that prove it. |
| `design-review` | A prioritised review of the design, beyond the automatic checks. |
| `bom-and-sourcing` | BOM, prices, stock, MOQ, substitutes, supplier files, Gerbers and JLC assembly files. |
| `assembly-guide` | The printable assembly guide with checkboxes and board map. |
| `audio-circuit-lab` | From a brief to a simulated circuit: MM phono (RIAA) or transformer mic pre, with an IC or the Red Robin discrete op-amp (2520), measured in ngspice. Needs ngspice, not `krb`. |

Copy the folders you want into your agent's skills folder (for Claude Code, `~/.claude/skills/` or the project's
`.claude/skills/`), or install them with `npx skills add damschwartz/kicad-rulebook`.

For other clients, run `krb mcp` as a stdio server. Tools: `check_project`, `run_erc`, `run_drc`, `list_rules`,
`get_rule`, `make_bom`, `price_bom`, `search_part`, `make_fab_package`, `make_jlc_package`, `make_assembly_guide`, `review_bundle`.
Rules are also exposed as resources (`rule://SCH-019`).

## Use

```sh
krb check [project]               # rules + ERC + DRC; -f md|json, --only PWR,SCH-009, --preferences
krb rules list --domain power     # browse the rulebook
krb rules show SCH-011            # one rule, with its why
krb init                          # write krb.toml with the detected domains
krb bom -f mouser -n 5 -o mouser.csv     # quantity first, as Mouser needs (rule FAB-005)
krb price -n 5                    # stock, price, lifecycle, MOQ (DigiKey / Mouser APIs)
krb fab --pos                     # Gerbers + drill zip for any fab, and a pick-and-place file
krb jlc                           # the same zip + BOM/CPL in JLC PCBA format
krb assembly --lang es            # PDF assembly guide with checkboxes
krb review -o review.md           # material for an LLM design review
```

`project` is a `.kicad_pro`, `.kicad_sch`, `.kicad_pcb` or a folder (default: the current one). The exit code is
1 when there are errors, so `krb check` can gate a CI job.

### Configuration (`krb.toml`, optional)

```toml
domains = ["core", "power", "mcu-digital"]   # omit to auto-detect
profile = "example-studio"                    # preferences; none if omitted

[refs]
range = [640, 699]          # free range for new parts in a clone

[checks]
"AUD-013" = "off"           # turn a rule off, or set "error" / "warning"

[params]
decoupling_max_mm = 6.0

[hv.nets]
"B+*" = 300                 # working voltage of high-voltage nets (IPC-2221B clearances)
```

Without `krb.toml`, `core`, `power` and `fab-assembly` are on and the others are detected (an MCU in the netlist turns
on `mcu-digital`, rails above 60 V or tubes turn on `hv-tubes`, op-amps and audio connectors `analog-audio`).

### Supplier APIs

Credentials are read from environment variables only and never printed or written. See
[docs/purchasing-apis.md](docs/purchasing-apis.md) for how to get keys for DigiKey, Mouser, LCSC/JLC and Nexar.

## Example

[`examples/riaa-preamp`](examples/riaa-preamp/) is a discrete-transistor RIAA phono preamp. One Python file
describes the circuit. The KiCad schematic and the ngspice simulation are both built from it, and the schematic's
netlist is checked against that file. `krb check`, `krb bom` and `krb price` then run on the project. It is the
quickest way to see the whole workflow.

![Example schematic](examples/riaa-preamp/riaa-preamp.png)

## Contributing: add a rule

This repository doubles as a logbook: every rule that a project teaches goes in, with its why. See
[CONTRIBUTING.md](CONTRIBUTING.md): a rule is a Markdown card; a check is a small Python function with a test that
fails and one that passes. The [CHANGELOG](CHANGELOG.md) records which rule came in and why.

## License

MIT. The rules cite their sources (application notes, standards, books); no copyrighted text is reproduced.
