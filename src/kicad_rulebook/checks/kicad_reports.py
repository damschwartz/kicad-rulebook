"""ERC and DRC from kicad-cli, folded into the same report (grouped by violation type)."""
from __future__ import annotations

from collections import defaultdict

from . import Finding, check

ERC_RULE = {
    "power_pin_not_driven": "SCH-012", "pin_not_driven": "SCH-012",
    "label_dangling": "SCH-009", "isolated_pin_label": "SCH-009", "single_global_label": "SCH-009",
    "similar_labels": "SCH-009", "global_label_dangling": "SCH-009", "label_multiple_wires": "SCH-009",
    "unconnected_wire_endpoint": "SCH-010", "wire_dangling": "SCH-010",
    "different_unit_footprint": "SCH-019", "footprint_link_issues": "FP-008",
    "duplicate_reference": "SCH-016",
    "pin_not_connected": "SCH-028", "no_connect_connected": "SCH-028", "no_connect_dangling": "SCH-028",
    "pin_to_pin": "SCH-029", "endpoint_off_grid": "SCH-030",
    "lib_symbol_issues": "SCH-031", "lib_symbol_mismatch": "SCH-031",
}
DRC_RULE = {
    "silk_overlap": "PCB-002", "courtyards_overlap": "PCB-002", "silk_over_copper": "PCB-002",
    "text_height": "PCB-020", "text_thickness": "PCB-020",
    "missing_footprint": "CORE-005", "extra_footprint": "CORE-005", "net_conflict": "CORE-005",
    "footprint_symbol_mismatch": "SCH-019", "schematic_parity": "CORE-005",
}


def _group(violations, mapping, tool):
    groups = defaultdict(list)
    for v in violations:
        groups[(v.get("type", "?"), v.get("severity", "warning"))].append(v)
    for (typ, sev), vs in sorted(groups.items(), key=lambda kv: (kv[0][1] != "error", kv[0][0])):
        refs, descs = [], []
        for v in vs:
            for it in v.get("items", []):
                d = it.get("description", "")
                descs.append(d)
                for word in d.replace("'", " ").split():
                    if word[:1].isalpha() and word[-1:].isdigit() and len(word) < 8 and word.upper() == word:
                        refs.append(word)
        first = vs[0].get("description", typ)
        ex = "; ".join(sorted(set(descs))[:3])
        yield Finding(mapping.get(typ, "CORE-005"),
                      f"{tool} {typ} ×{len(vs)}: {first}" + (f" — e.g. {ex}" if ex else ""),
                      refs=sorted(set(refs))[:20], severity="error" if sev == "error" else "warning" if sev == "warning" else "info")


@check("CORE-005", "kicad", "required", needs=("sch",))
def erc(p):
    """kicad-cli ERC."""
    data = p.erc
    vs = [v for s in data.get("sheets", []) for v in s.get("violations", []) if not v.get("excluded")]
    yield from _group(vs, ERC_RULE, "ERC")


@check("CORE-005", "kicad", "required", needs=("pcb",))
def drc(p):
    """kicad-cli DRC with schematic parity."""
    data = p.drc
    vs = [v for v in data.get("violations", []) if not v.get("excluded")]
    yield from _group(vs, DRC_RULE, "DRC")
    unc = data.get("unconnected_items", [])
    if unc:
        yield Finding("CORE-005", f"DRC: {len(unc)} unconnected item(s) (unrouted)", severity="error")
    par = data.get("schematic_parity", [])
    if par:
        yield from _group(par, DRC_RULE, "Parity")
