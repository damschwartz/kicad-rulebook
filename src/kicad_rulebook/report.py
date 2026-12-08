"""Render a check Report as text, Markdown or JSON."""
from __future__ import annotations

import json

from .checks import Report

ICON = {"error": "✖", "warning": "▲", "info": "·"}


def as_json(rep: Report) -> str:
    return json.dumps({
        "project": rep.project, "domains": rep.domains, "domains_detected": rep.detected,
        "summary": {s: rep.count(s) for s in ("error", "warning", "info")},
        "findings": [f.to_dict() for f in rep.findings],
        "ran": rep.ran, "skipped": [{"check": c, "why": w} for c, w in rep.skipped],
        "check_errors": [{"check": c, "error": e} for c, e in rep.errors],
    }, indent=2, ensure_ascii=False)


def as_text(rep: Report, verbose: bool = False) -> str:
    out = [f"kicad-rulebook · {rep.project}",
           f"domains: {', '.join(rep.domains)}" + ("  (auto-detected; set them in krb.toml)" if rep.detected else ""),
           f"{rep.count('error')} error(s), {rep.count('warning')} warning(s), {rep.count('info')} note(s) "
           f"from {len(rep.ran)} checks", ""]
    for f in rep.findings:
        out.append(f"{ICON.get(f.severity, '?')} {f.rule:<9} {f.message}")
        if f.where and verbose:
            out.append(f"{'':12}at ({f.where[0]:.1f}, {f.where[1]:.1f}) mm")
    if rep.errors:
        out += ["", "checks that crashed (please report):"] + [f"  {c}: {e.splitlines()[0]}" for c, e in rep.errors]
    if verbose and rep.skipped:
        out += ["", "skipped:"] + [f"  {c}: {w}" for c, w in rep.skipped]
    out += ["", "explain a rule: krb rules show <ID>"]
    return "\n".join(out)


def as_markdown(rep: Report) -> str:
    out = [f"# Design check: {rep.project}", "",
           f"Domains: {', '.join(rep.domains)}" + (" (auto-detected)" if rep.detected else ""), "",
           f"**{rep.count('error')} errors · {rep.count('warning')} warnings · {rep.count('info')} notes** "
           f"({len(rep.ran)} checks)", "", "| | Rule | Finding |", "|---|---|---|"]
    for f in rep.findings:
        msg = f.message.replace("|", "\\|")
        out.append(f"| {ICON.get(f.severity, '?')} | {f.rule} | {msg} |")
    if rep.errors:
        out += ["", "## Checks that crashed", ""] + [f"- `{c}`: {e.splitlines()[0]}" for c, e in rep.errors]
    return "\n".join(out) + "\n"
