"""Schematic readability: text overlaps, notes, placement on the sheet, wires through symbols; ERC settings."""
from __future__ import annotations

from . import Finding, Skip, check
from ..sheet_layout import overlap, rect_dist, seg_box, seg_hits_rect, grow

MAX_REPORTED = 40


def _sheets(p):
    try:
        return p.sheets
    except ImportError:
        raise Skip('needs PyMuPDF: pip install "kicad-rulebook[pdf]"') from None


def _where(sh, box):
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    page = f"{sh.file.name} " if sh.page != 1 else ""
    return f"{page}({x:.0f}, {y:.0f}) mm"


def _name(t):
    if t.kind == "note":
        return f"note '{t.text[:40]}{'…' if len(t.text) > 40 else ''}'"
    if t.kind == "pin":
        return f"pin number '{t.text}' of {t.owner}"
    if t.owner and t.owner != t.text and not t.owner.startswith("#"):
        return f"{t.owner} '{t.text}'"
    return f"'{t.text}'"


@check("SCH-004", "core", "recommended")
def text_overlaps(p):
    """Texts that overlap other texts, wires or symbol bodies, as KiCad draws them."""
    tol = float(p.config.param("text_overlap_mm", 0.1))
    gap = float(p.config.param("text_clearance_mm", 0.5))
    found = []
    for sh in _sheets(p):
        texts = sh.texts
        for i, a in enumerate(texts):
            for b in texts[i + 1:]:
                w, h = overlap(a.box, b.box)
                if w > tol and h > tol:
                    found.append((f"{_name(a)} overlaps {_name(b)} at {_where(sh, a.box)}", [a.owner, b.owner]))
                elif w > -gap and h > -gap and (w > 0 or h > 0):
                    found.append((f"{_name(a)} touches {_name(b)} (less than {gap:g} mm apart) at "
                                  f"{_where(sh, a.box)}", [a.owner, b.owner]))
        for t in texts:
            if t.kind in ("pin", "label"):
                continue                       # pin numbers sit on their pins, labels on their wires, by design
            near = grow(t.box, gap)
            for s in sh.wires:
                if seg_hits_rect(s, near):
                    word = "over" if seg_hits_rect(s, grow(t.box, -tol)) else "against"
                    found.append((f"{_name(t)} is drawn {word} a wire at {_where(sh, t.box)}", [t.owner]))
                    break
            for bd in sh.bodies:
                if bd.ref == t.owner and t.kind == "power":
                    continue
                w, h = overlap(near, grow(bd.box, -0.15))
                if w > 0 and h > 0:
                    what = "its own symbol" if bd.ref == t.owner else f"symbol {bd.ref}"
                    found.append((f"{_name(t)} is drawn over {what} at {_where(sh, t.box)}", [t.owner, bd.ref]))
                    break
    for msg, refs in found[:MAX_REPORTED]:
        yield Finding("", msg + ": move the text", refs=sorted({r for r in refs if r and not r.startswith("#")}))
    if len(found) > MAX_REPORTED:
        yield Finding("", f"… and {len(found) - MAX_REPORTED} more text overlaps")


@check("SCH-026", "core", "recommended")
def note_clearance(p):
    """Free text (notes) kept clear of the drawing."""
    need = float(p.config.param("note_clearance_mm", 5.0))
    for sh in _sheets(p):
        others = [t.box for t in sh.texts if t.kind != "note"] + [b.box for b in sh.bodies] + \
                 [seg_box(s) for s in sh.wires]
        for t in sh.texts:
            if t.kind != "note":
                continue
            d = min((rect_dist(t.box, o) for o in others), default=1e9)
            if d < need:
                yield Finding("", f"{_name(t)} is {d:.1f} mm from the drawing at {_where(sh, t.box)}: keep notes at "
                                  f"least {need:g} mm away (or in their own frame)")


@check("SCH-005", "core", "recommended")
def sheet_placement(p):
    """The drawing sits inside the frame, clear of the title block, and centred."""
    margin = float(p.config.param("frame_clearance_mm", 5.0))
    tol = float(p.config.param("centre_tolerance_mm", 10.0))
    for sh in _sheets(p):
        box = sh.drawing_box()
        if box is None:
            continue
        f = sh.frame
        name = "" if sh.page == 1 else f"{sh.file.name}: "
        gaps = {"left": box[0] - f[0], "top": box[1] - f[1], "right": f[2] - box[2], "bottom": f[3] - box[3]}
        tight = {k: v for k, v in gaps.items() if v < margin}
        if tight:
            yield Finding("", name + "drawing too close to (or over) the frame: " +
                          ", ".join(f"{k} {v:.1f} mm" for k, v in tight.items()) + f"; keep {margin:g} mm")
        tb = sh.title_block
        if tb:
            w, h = overlap(box, tb)
            if w > 0 and h > 0:
                # only real items count, not the drawing's bounding box
                items = [t.box for t in sh.texts] + [b.box for b in sh.bodies] + [seg_box(s) for s in sh.wires]
                hit = [i for i in items if overlap(i, grow(tb, margin))[0] > 0 and overlap(i, grow(tb, margin))[1] > 0]
                if hit:
                    yield Finding("", name + f"{len(hit)} item(s) of the drawing within {margin:g} mm of the title block")
        # centred in the frame, or in the band above the title block
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        fx = (f[0] + f[2]) / 2
        fys = [(f[1] + f[3]) / 2] + ([(f[1] + tb[1]) / 2] if tb and box[3] - box[1] < tb[1] - f[1] else [])
        dx = fx - cx
        dy = min((fy - cy for fy in fys), key=abs)
        if abs(dx) > tol or abs(dy) > tol:
            yield Finding("", name + f"drawing is not centred on the sheet: move it by ({dx:+.0f}, {dy:+.0f}) mm")


@check("SCH-027", "core", "recommended")
def wire_through_symbol(p):
    """Wires that pass through a symbol body (they look connected to it, or hide a connection)."""
    for sh in _sheets(p):
        for bd in sh.bodies:
            inner = grow(bd.box, -0.3)
            if inner[2] <= inner[0] or inner[3] <= inner[1]:
                continue
            for s in sh.wires:
                if seg_hits_rect(s, inner):
                    yield Finding("", f"a wire runs through the body of {bd.ref} at {_where(sh, bd.box)}: route it around",
                                  refs=[bd.ref] if not bd.ref.startswith("#") else [])
                    break


CRITICAL_ERC = ("pin_not_connected", "pin_not_driven", "power_pin_not_driven", "pin_to_pin", "wire_dangling",
                "unconnected_wire_endpoint", "label_dangling", "global_label_dangling", "duplicate_reference",
                "different_unit_net", "multiple_net_names", "no_connect_connected", "endpoint_off_grid",
                "lib_symbol_issues", "footprint_link_issues")


@check("CORE-014", "core", "required")
def erc_settings(p):
    """ERC at full strength: no important check turned off, every exclusion explained."""
    erc = (p.pro_settings or {}).get("erc") or {}
    sev = erc.get("rule_severities") or {}
    off = sorted(k for k in CRITICAL_ERC if sev.get(k) == "ignore")
    if off:
        yield Finding("", f"ERC checks turned off in the project settings: {', '.join(off)}. Turn them back on and "
                          "fix or exclude the individual cases, with a comment")
    exc = erc.get("erc_exclusions") or []
    bare = []
    for e in exc:
        if isinstance(e, str):
            bare.append(e)
        elif isinstance(e, (list, tuple)) and (len(e) < 2 or not str(e[1]).strip()):
            bare.append(str(e[0]) if e else "?")
    if bare:
        kinds = sorted({b.split("|")[0] for b in bare})
        yield Finding("", f"{len(bare)} ERC exclusion(s) without a comment ({', '.join(kinds)}): say why each one is "
                          "acceptable (right-click the marker → Exclude with comment)", severity="warning")
