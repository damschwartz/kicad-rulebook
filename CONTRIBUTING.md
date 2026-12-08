# Contributing

This repository is a logbook as much as a tool: a rule that a real board taught you is the most valuable
contribution. Rules, checks, profiles and supplier clients are all welcome.

## Propose a rule

1. Pick the domain folder in `rules/` (`core`, `power`, `analog-audio`, `hv-tubes`, `mcu-digital`, `mixed-signal`,
   `fab-assembly`). A new domain (RF, motors, ...) is a new folder plus an entry in `config.DOMAINS`.
2. Copy this card to `rules/<domain>/<ID>.md`, with the next free number of the prefix:

   ```markdown
   ---
   id: PWR-011
   domain: power
   level: recommended          # required | recommended | preference
   title: "One line, imperative"
   check: sch                  # sch | pcb | bom | sch/pcb | (empty: guidance only)
   since: 2026-12-08
   sources: ["Datasheet or app note", "IPC-xxxx"]
   ---

   ## Rule

   What to do, precisely enough to check.

   ## Why

   The failure or the physics behind it. A real incident is the best reason: describe it without names of people,
   clients or products that are not public.

   ## Alternatives

   (Only if there is a reasonable alternative; required for preferences.)

   ## Check

   Automatic: `krb check` / Guidance only.
   ```

3. Level:
   - **required**: electrical correctness or a known real fault. Few false positives allowed.
   - **recommended**: accepted good practice; reported as a warning.
   - **preference**: style or taste. Off by default; profiles turn it on. Document the alternative.
4. Add a line to `CHANGELOG.md`: date, id, one sentence of why.

## Add a check

A check is a function in `src/kicad_rulebook/checks/<domain>.py`:

```python
from . import Finding, check

@check("PWR-011", "power", "recommended")          # needs=("sch",) by default; ("pcb",) or ("sch", "pcb")
def my_check(p):
    """One line: what it looks for."""
    n = p.netlist                                    # Netlist: components, nets, pins_of(), is_rail(), is_ground()
    for c in n.components.values():
        if ...:
            yield Finding("", f"{c.ref}: what is wrong and what to do", refs=[c.ref])
```

- `p.board` gives the parsed `.kicad_pcb` (footprints with absolute pad positions and nets, tracks, vias, texts).
- Thresholds come from `p.config.param("name", default)` so users can tune them in `krb.toml` `[params]`.
- Messages say what is wrong, where, and what to do. Heuristic checks set `severity="warning"`.
- A check must never crash the run: the runner catches exceptions, but write defensively.

Every check needs tests in `tests/`: one case that fails and one that passes. The tests build small netlists in
code (see `tests/helpers.py`), so they run without KiCad.

## Development

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
krb check path/to/a/project -v
```

Keep it dependency-light: the core runs on the standard library (plus `tomli` on Python < 3.11); PyMuPDF is only
needed for the assembly guide.

## Privacy

No personal names, client names, local paths, credentials, API caches or real order files in commits. Cite
copyrighted books and standards; do not copy them.
