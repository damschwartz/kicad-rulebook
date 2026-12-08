"""Material for an LLM design review: the check report, a compact netlist and the rules that apply.

Inside Claude Code the review is done by the `design-review` skill (no API key needed). Elsewhere, give the bundle
to any LLM.
"""
from __future__ import annotations

from . import report, rules
from .checks import Report

PROMPT = """You are reviewing a KiCad design. Use the automatic check report as a starting point, not as the whole review.
For every issue give: what, where (refs/nets), why it matters, the rule id if one applies, and a concrete fix.
Order by risk: things that stop the board working or damage parts first, then reliability, then manufacturability,
then style. Say clearly what you could not verify from a netlist (layout, mechanical fit, part availability).
"""


def compact_netlist(n) -> str:
    out = ["## Components (ref value footprint)"]
    for c in sorted(n.components.values(), key=lambda c: (c.prefix, c.number or 0)):
        out.append(f"{c.ref} {c.value} {c.footprint.split(':')[-1]}")
    out.append("\n## Nets (name: ref.pin ...)")
    for net in sorted(n.nets.values(), key=lambda x: x.name):
        if net.name.startswith("unconnected"):
            continue
        out.append(f"{net.name}: " + " ".join(f"{nd.ref}.{nd.pin}" for nd in net.nodes))
    return "\n".join(out)


def bundle(project, rep: Report) -> str:
    cards = [r for r in rules.load_all().values() if r.domain in project.domains and r.level != "preference"]
    rule_text = "\n".join(f"- {r.id} ({r.level}): {r.title}" for r in sorted(cards, key=lambda r: r.id))
    return "\n\n".join([
        f"# Design review bundle: {project.name}", PROMPT, "# Automatic check report", report.as_markdown(rep),
        "# Rules for the domains of this board", rule_text, "# Netlist", compact_netlist(project.netlist)])
