"""MCP server (stdio, JSON-RPC 2.0, no dependencies). Same functions as the CLI.

Register in Claude Code:  claude mcp add kicad-rulebook -- krb mcp
"""
from __future__ import annotations

import io
import json
import sys
import traceback
from contextlib import redirect_stdout
from pathlib import Path

from . import __version__

SERVER = {"name": "kicad-rulebook", "version": __version__}
PROJECT = {"type": "string", "description": "Path to a .kicad_pro, .kicad_sch, .kicad_pcb or project folder"}

TOOLS = [
    {"name": "check_project", "description": "Run kicad-rulebook checks (rules + kicad-cli ERC/DRC) on a KiCad project. "
                                             "Returns the findings as JSON.",
     "inputSchema": {"type": "object", "properties": {
         "project": PROJECT, "only": {"type": "string", "description": "comma-separated rule ids or domains"},
         "domains": {"type": "string", "description": "override domains, comma-separated"},
         "preferences": {"type": "boolean", "description": "also check preference-level rules"},
         "kicad": {"type": "boolean", "description": "include kicad-cli ERC/DRC (default true)"}},
         "required": ["project"]}},
    {"name": "run_erc", "description": "kicad-cli ERC of the project schematic, as JSON.",
     "inputSchema": {"type": "object", "properties": {"project": PROJECT}, "required": ["project"]}},
    {"name": "run_drc", "description": "kicad-cli DRC (with schematic parity) of the project board, as JSON.",
     "inputSchema": {"type": "object", "properties": {"project": PROJECT}, "required": ["project"]}},
    {"name": "list_rules", "description": "List the rules (id, domain, level, title), optionally filtered.",
     "inputSchema": {"type": "object", "properties": {"domain": {"type": "string"}, "level": {"type": "string"}}}},
    {"name": "get_rule", "description": "Full text of one rule: what, why (with the real incident behind it), alternatives.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
    {"name": "make_bom", "description": "Grouped BOM from the schematic (csv, or Mouser/DigiKey import format).",
     "inputSchema": {"type": "object", "properties": {"project": PROJECT, "format": {"type": "string", "enum": ["csv", "mouser", "digikey"]},
                                                      "boards": {"type": "integer"}}, "required": ["project"]}},
    {"name": "price_bom", "description": "Price, stock, lifecycle status and MOQ for each BOM line (needs supplier credentials "
                                         "in the server's environment).",
     "inputSchema": {"type": "object", "properties": {"project": PROJECT, "boards": {"type": "integer"},
                                                      "supplier": {"type": "string"}}, "required": ["project"]}},
    {"name": "search_part", "description": "Look up one part number at the configured suppliers.",
     "inputSchema": {"type": "object", "properties": {"part": {"type": "string"}, "supplier": {"type": "string"}},
                     "required": ["part"]}},
    {"name": "make_fab_package", "description": "Gerbers + drill zip for any board house, optionally with a "
                                         "pick-and-place file.",
     "inputSchema": {"type": "object", "properties": {"project": PROJECT, "output": {"type": "string"},
                                                      "pos": {"type": "boolean"}}, "required": ["project"]}},
    {"name": "make_jlc_package", "description": "The fab zip plus BOM/CPL in JLC PCBA format, into a folder.",
     "inputSchema": {"type": "object", "properties": {"project": PROJECT, "output": {"type": "string"},
                                                      "pcba": {"type": "boolean"}}, "required": ["project"]}},
    {"name": "make_assembly_guide", "description": "PDF assembly guide: parts list with real checkboxes + board map.",
     "inputSchema": {"type": "object", "properties": {"project": PROJECT, "output": {"type": "string"},
                                                      "lang": {"type": "string", "enum": ["en", "es"]},
                                                      "boards": {"type": "integer"}}, "required": ["project"]}},
    {"name": "review_bundle", "description": "Netlist + check report + applicable rules, as material for a design review.",
     "inputSchema": {"type": "object", "properties": {"project": PROJECT}, "required": ["project"]}},
]


def _project(path):
    from .project import Project
    return Project(path)


def call(name: str, args: dict) -> str:
    if name == "check_project":
        from . import checks, report
        p = _project(args["project"])
        if args.get("domains"):
            p.domains = args["domains"].split(",")
        if args.get("preferences"):
            p.config.all_preferences = True
        rep = checks.run(p, only=args["only"].split(",") if args.get("only") else None, with_kicad=args.get("kicad", True))
        return report.as_json(rep)
    if name == "run_erc":
        return json.dumps(_project(args["project"]).erc, ensure_ascii=False)
    if name == "run_drc":
        return json.dumps(_project(args["project"]).drc, ensure_ascii=False)
    if name == "list_rules":
        from . import rules
        rs = [r for r in rules.load_all().values() if (not args.get("domain") or r.domain == args["domain"])
              and (not args.get("level") or r.level == args["level"])]
        return "\n".join(r.summary for r in sorted(rs, key=lambda r: (r.domain, r.id)))
    if name == "get_rule":
        from . import rules
        r = rules.find(args["id"])
        return f"{r.summary}\n\n{r.body}" if r else f"no rule {args['id']}"
    if name == "make_bom":
        from . import bom
        p = _project(args["project"])
        fmt = {"csv": bom.to_csv, "mouser": bom.to_mouser, "digikey": bom.to_digikey}[args.get("format", "csv")]
        return fmt(bom.build(p.netlist), int(args.get("boards", 1)))
    if name == "price_bom":
        from . import bom, pricing
        p = _project(args["project"])
        rows = pricing.price(bom.build(p.netlist), int(args.get("boards", 1)),
                             args["supplier"].split(",") if args.get("supplier") else None)
        return pricing.as_text(rows)
    if name == "search_part":
        from . import suppliers
        cl = suppliers.enabled(args["supplier"].split(",") if args.get("supplier") else None)
        if not cl:
            return "no supplier credentials in the MCP server's environment (see docs/purchasing-apis.md)"
        res = [c.lookup(args["part"]) for c in cl]
        return json.dumps([r.to_dict() if r else None for r in res], indent=2, ensure_ascii=False)
    if name == "make_fab_package":
        from .fab import gerbers
        p = _project(args["project"])
        out = Path(args.get("output") or (p.dir / "fab"))
        res = gerbers.package(p, out, pos=bool(args.get("pos", False)))
        return json.dumps({k: str(v) if isinstance(v, Path) else v for k, v in res.items()}, indent=2, ensure_ascii=False)
    if name == "make_jlc_package":
        from .fab import jlc
        p = _project(args["project"])
        out = Path(args.get("output") or (p.dir / "fab" / "jlc"))
        res = jlc.package(p, out, with_pcba=args.get("pcba", True))
        return json.dumps({k: str(v) if isinstance(v, Path) else v for k, v in res.items()}, indent=2, ensure_ascii=False)
    if name == "make_assembly_guide":
        from .assembly import guide
        p = _project(args["project"])
        out = Path(args.get("output") or (p.dir / f"Assembly_{p.name}.pdf"))
        res = guide.make(p, out, lang=args.get("lang"), boards=int(args.get("boards", 1)))
        return json.dumps({k: str(v) if isinstance(v, Path) else v for k, v in res.items()}, indent=2, ensure_ascii=False)
    if name == "review_bundle":
        from . import checks, review
        p = _project(args["project"])
        return review.bundle(p, checks.run(p))
    raise ValueError(f"unknown tool {name}")


def _resources():
    from . import rules
    return [{"uri": f"rule://{r.id}", "name": r.id, "description": r.title, "mimeType": "text/markdown"}
            for r in sorted(rules.load_all().values(), key=lambda r: r.id)]


def handle(msg: dict):
    method, mid, params = msg.get("method"), msg.get("id"), msg.get("params") or {}
    if mid is None:  # notification
        return None
    try:
        if method == "initialize":
            result = {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "serverInfo": SERVER,
                      "capabilities": {"tools": {}, "resources": {}},
                      "instructions": "KiCad design rules and checks. Start with check_project on the user's project; "
                                      "use get_rule to explain a finding."}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            buf = io.StringIO()
            try:
                with redirect_stdout(buf):   # stdout is the protocol channel: nothing else may print there
                    text = call(params["name"], params.get("arguments") or {})
                result = {"content": [{"type": "text", "text": text}], "isError": False}
            except Exception as e:
                result = {"content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}], "isError": True}
        elif method == "resources/list":
            result = {"resources": _resources()}
        elif method == "resources/read":
            from . import rules
            rid = params["uri"].split("://", 1)[-1]
            r = rules.find(rid)
            if not r:
                raise ValueError(f"no rule {rid}")
            result = {"contents": [{"uri": params["uri"], "mimeType": "text/markdown", "text": f"# {r.summary}\n\n{r.body}"}]}
        else:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": str(e)}}


def serve(inp=None, out=None):
    inp, out = inp or sys.stdin, out or sys.stdout
    for line in inp:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            resp = handle(msg)
        if resp is not None:
            out.write(json.dumps(resp, ensure_ascii=False) + "\n")
            out.flush()
