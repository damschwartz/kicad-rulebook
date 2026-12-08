"""krb: command-line interface of kicad-rulebook."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__


def _project(path):
    from .project import Project
    return Project(path)


def cmd_check(a):
    from . import checks, report
    p = _project(a.project)
    if a.domains:
        p.domains = a.domains.split(",")  # override cached property
    if a.preferences:
        p.config.all_preferences = True
    rep = checks.run(p, only=a.only.split(",") if a.only else None, with_kicad=not a.no_kicad)
    out = {"text": lambda: report.as_text(rep, a.verbose), "md": lambda: report.as_markdown(rep),
           "json": lambda: report.as_json(rep)}[a.format]()
    if a.output:
        Path(a.output).write_text(out, encoding="utf-8")
        print(f"report written to {a.output}")
    else:
        print(out)
    return 0 if rep.ok or a.no_fail else 1


def cmd_rules(a):
    from . import rules
    allr = rules.load_all()
    if a.action == "show":
        r = rules.find(a.id)
        if not r:
            print(f"no rule {a.id}", file=sys.stderr)
            return 2
        print(f"{r.id} · {r.domain} · {r.level}\n{r.title}\n\n{r.body}")
        return 0
    auto = rules.automated()
    for r in sorted(allr.values(), key=lambda r: (r.domain, r.id)):
        if a.domain and r.domain != a.domain or a.level and r.level != a.level:
            continue
        print(f"{r.id:<9} {r.domain:<13} {r.level:<12} {'✓' if r.id in auto else ' '} {r.title}")
    print("\n✓ = checked automatically by `krb check`")
    return 0


def cmd_bom(a):
    from . import bom
    p = _project(a.project)
    lines = bom.build(p.netlist, include_dnp=a.dnp)
    fmt = {"csv": bom.to_csv, "mouser": bom.to_mouser, "digikey": bom.to_digikey}[a.format]
    text = fmt(lines, a.boards)
    if a.output:
        Path(a.output).write_text(text, encoding="utf-8")
        print(f"{len(lines)} lines, {sum(l.qty for l in lines) * a.boards} parts → {a.output}")
    else:
        sys.stdout.write(text)
    miss = bom.missing_part_numbers(lines)
    if miss and a.format != "csv":
        print(f"warning: {len(miss)} line(s) without MPN or supplier part number were left out: "
              + ", ".join(l.refs_text for l in miss[:8]), file=sys.stderr)
    return 0


def cmd_price(a):
    from . import bom, pricing
    p = _project(a.project)
    lines = bom.build(p.netlist)
    rows = pricing.price(lines, a.boards, a.supplier.split(",") if a.supplier else None)
    if a.format == "json":
        print(json.dumps([{"refs": r.line.refs_text, "qty": r.qty, "mpn": r.line.mpn, "unit": r.unit, "total": r.total,
                           "flags": r.flags, "info": r.info.to_dict() if r.info else None} for r in rows], indent=2))
    else:
        print(pricing.as_text(rows))
    return 1 if any(r.flags for r in rows) and a.strict else 0


def cmd_search(a):
    from . import suppliers
    cl = suppliers.enabled(a.supplier.split(",") if a.supplier else None)
    if not cl:
        print("no supplier credentials found (see docs/purchasing-apis.md)", file=sys.stderr)
        return 2
    for c in cl:
        info = c.lookup(a.part)
        print(json.dumps(info.to_dict() if info else {"supplier": c.name, "found": False}, indent=2, ensure_ascii=False))
    return 0


def cmd_fab(a):
    from .fab import gerbers
    p = _project(a.project)
    out = Path(a.output or (p.dir / "fab"))
    res = gerbers.package(p, out, pos=a.pos)
    for k, v in res.items():
        print(f"{k}: {v}")
    print("Open the zip in a Gerber viewer (KiCad's GerbView or the fab's own) before ordering (rule FAB-001).")
    return 0


def cmd_jlc(a):
    from .fab import jlc
    p = _project(a.project)
    out = Path(a.output or (p.dir / "fab" / "jlc"))
    res = jlc.package(p, out, with_pcba=not a.no_pcba, hand=a.hand.split(",") if a.hand else [], all_parts=a.all)
    for k, v in res.items():
        print(f"{k}: {v}")
    print("Check rotations in JLC's preview before paying (rule FAB-003).")
    return 0


def cmd_assembly(a):
    from .assembly import guide
    p = _project(a.project)
    out = Path(a.output or (p.dir / f"Assembly_{p.name}.pdf"))
    res = guide.make(p, out, lang=a.lang, boards=a.boards, title=a.title)
    print(f"{res['pdf']}: {res['lines']} lines, {res['parts']} parts, {res['checkboxes']} checkboxes, "
          f"{res['list_pages']} list page(s) + {res['map_pages']} map page(s)")
    if res["missing_from_bom"]:
        print(f"warning (FAB-008): on the board but not in the list: {', '.join(res['missing_from_bom'])}", file=sys.stderr)
        return 1
    return 0


def cmd_erc(a):
    p = _project(a.project)
    data = p.erc
    vs = [v for s in data.get("sheets", []) for v in s.get("violations", [])]
    print(json.dumps(vs, indent=2, ensure_ascii=False) if a.json else f"ERC: {len(vs)} violation(s)")
    return 0 if not any(v.get("severity") == "error" for v in vs) else 1


def cmd_drc(a):
    p = _project(a.project)
    data = p.drc
    vs = data.get("violations", [])
    print(json.dumps(data, indent=2, ensure_ascii=False) if a.json else
          f"DRC: {len(vs)} violation(s), {len(data.get('unconnected_items', []))} unconnected, "
          f"{len(data.get('schematic_parity', []))} parity issue(s)")
    return 0 if not any(v.get("severity") == "error" for v in vs) else 1


def cmd_init(a):
    from .config import TEMPLATE
    p = _project(a.project)
    dest = p.dir / "krb.toml"
    if dest.exists() and not a.force:
        print(f"{dest} already exists (use --force to overwrite)", file=sys.stderr)
        return 1
    doms = p.detect_domains()
    dest.write_text(TEMPLATE.format(domains=json.dumps(doms)), encoding="utf-8")
    print(f"wrote {dest} (detected domains: {', '.join(doms)})")
    return 0


def cmd_review(a):
    from . import checks, report, review
    p = _project(a.project)
    rep = checks.run(p)
    text = review.bundle(p, rep)
    if a.output:
        Path(a.output).write_text(text, encoding="utf-8")
        print(f"review bundle written to {a.output}: give it to an LLM, or use /krb-review in Claude Code")
    else:
        print(text)
    return 0


def cmd_mcp(a):
    from . import mcp_server
    mcp_server.serve()
    return 0


def cmd_doctor(a):
    from . import kicad, suppliers, config
    try:
        print("kicad-cli:", kicad.find_cli(), "·", kicad.version())
    except Exception as e:
        print("kicad-cli: NOT FOUND –", e)
    try:
        import fitz
        print("PyMuPDF:", fitz.VersionBind)
    except ImportError:
        print("PyMuPDF: not installed (needed for `krb assembly`: pip install 'kicad-rulebook[pdf]')")
    print("rules:", config.data_dir("rules"))
    for k, v in suppliers.status().items():
        print(f"supplier {k}: {'credentials found' if v else 'no credentials (disabled)'}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="krb", description="KiCad design rules, checks, BOM, purchasing and assembly guides.")
    ap.add_argument("--version", action="version", version=f"kicad-rulebook {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def proj(sp):
        sp.add_argument("project", nargs="?", default=".", help=".kicad_pro, .kicad_sch, .kicad_pcb or folder (default: .)")

    s = sub.add_parser("check", help="run the rule checks (+ ERC and DRC) and print a report")
    proj(s)
    s.add_argument("-f", "--format", choices=["text", "md", "json"], default="text")
    s.add_argument("-o", "--output")
    s.add_argument("--only", help="comma-separated rule ids or domains")
    s.add_argument("--domains", help="override the domains (comma-separated)")
    s.add_argument("--preferences", action="store_true", help="also check preference-level rules")
    s.add_argument("--no-kicad", action="store_true", help="skip kicad-cli ERC/DRC")
    s.add_argument("--no-fail", action="store_true", help="exit 0 even with errors")
    s.add_argument("-v", "--verbose", action="store_true")
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("rules", help="list rules or show one")
    s.add_argument("action", nargs="?", choices=["list", "show"], default="list")
    s.add_argument("id", nargs="?")
    s.add_argument("--domain")
    s.add_argument("--level")
    s.set_defaults(fn=cmd_rules)

    s = sub.add_parser("bom", help="grouped BOM (csv), or import files for Mouser / DigiKey")
    proj(s)
    s.add_argument("-f", "--format", choices=["csv", "mouser", "digikey"], default="csv")
    s.add_argument("-n", "--boards", type=int, default=1)
    s.add_argument("--dnp", action="store_true", help="include DNP parts")
    s.add_argument("-o", "--output")
    s.set_defaults(fn=cmd_bom)

    s = sub.add_parser("price", help="price, stock, status and MOQ for every BOM line")
    proj(s)
    s.add_argument("-n", "--boards", type=int, default=1)
    s.add_argument("--supplier", help="digikey,mouser (default: all with credentials)")
    s.add_argument("-f", "--format", choices=["text", "json"], default="text")
    s.add_argument("--strict", action="store_true", help="exit 1 if any line is flagged")
    s.set_defaults(fn=cmd_price)

    s = sub.add_parser("search", help="look up one part number at the suppliers")
    s.add_argument("part")
    s.add_argument("--supplier")
    s.set_defaults(fn=cmd_search)

    s = sub.add_parser("fab", help="Gerbers + drill zip for any board house (all copper layers)")
    proj(s)
    s.add_argument("-o", "--output", help="output folder (default: <project>/fab)")
    s.add_argument("--pos", action="store_true", help="also write a pick-and-place file (KiCad CSV)")
    s.set_defaults(fn=cmd_fab)

    s = sub.add_parser("jlc", help="the fab zip plus BOM/CPL in JLC PCBA format")
    proj(s)
    s.add_argument("-o", "--output", help="output folder (default: <project>/fab/jlc)")
    s.add_argument("--no-pcba", action="store_true")
    s.add_argument("--hand", help="refs to leave out of PCBA (comma-separated)")
    s.add_argument("--all", action="store_true", help="send through-hole parts to PCBA too")
    s.set_defaults(fn=cmd_jlc)

    s = sub.add_parser("assembly", help="PDF assembly guide: list with checkboxes + board map")
    proj(s)
    s.add_argument("-o", "--output")
    s.add_argument("--lang", choices=["en", "es"])
    s.add_argument("-n", "--boards", type=int, default=1)
    s.add_argument("--title")
    s.set_defaults(fn=cmd_assembly)

    for name, fn in (("erc", cmd_erc), ("drc", cmd_drc)):
        s = sub.add_parser(name, help=f"kicad-cli {name.upper()} summary")
        proj(s)
        s.add_argument("--json", action="store_true")
        s.set_defaults(fn=fn)

    s = sub.add_parser("init", help="write a krb.toml with the detected domains")
    proj(s)
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("review", help="bundle netlist + check report + rules for an LLM design review")
    proj(s)
    s.add_argument("-o", "--output")
    s.set_defaults(fn=cmd_review)

    s = sub.add_parser("mcp", help="run the MCP server on stdio")
    s.set_defaults(fn=cmd_mcp)

    s = sub.add_parser("doctor", help="check the installation (kicad-cli, PyMuPDF, supplier credentials)")
    s.set_defaults(fn=cmd_doctor)

    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except (FileNotFoundError, ValueError, RuntimeError) as e:
        print(f"krb: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
