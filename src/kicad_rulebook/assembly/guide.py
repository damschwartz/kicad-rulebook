"""Printable assembly guide (PDF) from a KiCad project. Rule FAB-007.

Page 1: parts list grouped by type in assembly order (SMD first, resistors from low to high with their colour code,
low parts before tall ones, connectors last), each line with a **real PDF form checkbox**: tick it in Preview,
Acrobat or a browser and save; on paper the printed square is still there.
Page 2 (and 3 if there are parts underneath): map of the component side with reference and value inside each body,
+ of electrolytics, K (cathode) of diodes and pin 1 of ICs, transistors, relays and connectors.

Pure PyMuPDF: no pcbnew, so it runs in any Python and in a single process.
"""
from __future__ import annotations

import html
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from ..bom import Line, build, natural

try:
    import fitz  # PyMuPDF
except ImportError:  # pragma: no cover
    fitz = None

A4 = (595.3, 841.9)
FONT_FILES = ["/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf",
              r"C:\Windows\Fonts\arial.ttf"]
BOLD_FILES = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", r"C:\Windows\Fonts\arialbd.ttf"]

T = {
    "en": dict(
        title="assembly list", map="assembly map (component side)", map_bottom="assembly map (BOTTOM side, seen from below)",
        order="Order: SMD → resistors and diodes → sockets / DIP → capacitors → electrolytics → transistors → relays → "
              "connectors. Position and polarity: see the map.",
        legend="■ = pin 1 (ICs, relays, transistors, connectors) · + = positive of electrolytics (none on NP) · "
               "K = cathode (band) of diodes and LEDs · blue = connectors",
        before="Before powering: with a multimeter, check that no supply rail is shorted to ground.",
        groups=["SMD ICs (solder first)", "SMD parts", "Resistors (low to high)", "Diodes and LEDs", "Fuses", "IC sockets / DIP",
                "Ceramic capacitors", "Film capacitors", "Trimmers", "Electrolytic capacitors", "Transistors and regulators",
                "Relays", "Tubes, sockets and modules", "Connectors", "Other"],
        pol="Polarised: + as on the map", np="Non-polarised: either way", band="Band = cathode (K on the map)",
        dip="Notch / pin 1 as on the map", smdic="Dot = pin 1 (black square on the map)",
        to92="Flat side as the silkscreen; check the pinout of the part you bought", to220="Pin 1 = square; heatsink/insulator?",
        relay="Pin 1 as on the map", trim="Set as the bring-up guide says", precise="0.1 %: do not mix with the 1 % ones",
        colours=["black", "brown", "red", "orange", "yellow", "green", "blue", "violet", "grey", "white"],
        gold="gold", silver="silver", one_side="one board"),
    "es": dict(
        title="lista de montaje", map="mapa de montaje (cara de componentes)", map_bottom="mapa de montaje (cara INFERIOR, vista desde abajo)",
        order="Orden: SMD → resistencias y diodos → zócalos / DIP → condensadores → electrolíticos → transistores → relés → "
              "conectores. Posición y polaridad: ver el mapa.",
        legend="■ = pin 1 (integrados, relés, transistores, conectores) · + = positivo de los electrolíticos (los NP no llevan) · "
               "K = cátodo (banda) de diodos y LED · azul = conectores",
        before="Antes de alimentar: con el polímetro, comprobar que ningún raíl está en corto con masa.",
        groups=["Integrados SMD (soldar primero)", "Piezas SMD", "Resistencias (de menor a mayor)", "Diodos y LED", "Fusibles",
                "Zócalos / DIP", "Condensadores cerámicos", "Condensadores de film", "Trimmers", "Electrolíticos",
                "Transistores y reguladores", "Relés", "Válvulas, zócalos y módulos", "Conectores", "Otros"],
        pol="Polarizado: el + como marca el mapa", np="No polarizado: da igual el sentido", band="Banda = cátodo (K del mapa)",
        dip="Muesca / pin 1 como el mapa", smdic="Punto = pin 1 (cuadrado negro del mapa)",
        to92="Cara plana como la serigrafía; comprobar el patillaje de la pieza comprada", to220="Pin 1 = cuadrado; ¿disipador o aislante?",
        relay="Pin 1 como el mapa", trim="Ajuste: ver la guía de puesta en marcha", precise="0,1 %: no mezclar con las del 1 %",
        colours=["negro", "marrón", "rojo", "naranja", "amarillo", "verde", "azul", "violeta", "gris", "blanco"],
        gold="oro", silver="plata", one_side="una placa"),
}

CONNECTOR = re.compile(r"^(JST|IDC|PinHeader|PinSocket|DIN41612|TerminalBlock|Phoenix|Molex|Conn|USB|BarrelJack|Jack|XLR|"
                       r"RJ|DSUB|Mini-Fit|KK|Banana)", re.I)


def _group(l: Line) -> int:
    fp = l.footprint.split(":")[-1]
    lib = l.footprint.split(":")[0]
    ref = sorted(l.refs, key=natural)[0]
    pre = re.match(r"[A-Za-z]*", ref).group(0)
    if l.smd and pre in ("U", "IC"):
        return 0
    if l.smd:
        return 1
    if pre == "R" or fp.startswith("R_"):
        return 2
    if pre in ("D", "LED") or fp.startswith(("D_", "LED")):
        return 3
    if pre == "F" or fp.startswith("Fuse"):
        return 4
    if fp.startswith("DIP") or lib.startswith("Package_DIP"):
        return 5
    if fp.startswith("C_Disc"):
        return 6
    if fp.startswith(("C_Rect", "C_Axial", "C_Film")):
        return 7
    if pre == "RV" or fp.startswith("Potentiometer"):
        return 8
    if fp.startswith("CP_") or pre == "CP":
        return 9
    if fp.startswith(("TO-", "SOT-")) or pre == "Q":
        return 10
    if pre in ("K", "RL") or fp.startswith("Relay"):
        return 11
    if pre in ("V", "A", "M", "MOD") or fp.startswith(("Valve", "Module", "Arduino")):
        return 12
    if pre in ("J", "P", "CN") or CONNECTOR.match(fp):
        return 13
    if pre == "C":
        return 6
    return 14


def ohms(value: str) -> Optional[float]:
    v = value.strip().replace(",", ".").replace("Ω", "").replace("ohm", "")
    m = re.match(r"^(\d*)(?:\.(\d+))?\s*([RrkKmM]?)(\d*)", v)
    if not m or not (m.group(1) or m.group(2)):
        return None
    whole, frac, mult, tail = m.group(1) or "0", m.group(2), m.group(3), m.group(4)
    num = float(f"{whole}.{frac or tail or 0}")
    return num * {"": 1, "R": 1, "r": 1, "k": 1e3, "K": 1e3, "m": 1e6, "M": 1e6}[mult]


def colour_code(value: str, lang: str = "en", bands: int = 5) -> str:
    r = ohms(value)
    t = T[lang]
    if r is None or r <= 0:
        return ""
    digits = 3 if bands == 5 else 2
    exp = 0
    x = r
    while x >= 10 ** digits - 0.5:
        x /= 10
        exp += 1
    while x < 10 ** (digits - 1) - 1e-9:
        x *= 10
        exp -= 1
    sig = f"{int(round(x)):0{digits}d}"
    names = [t["colours"][int(d)] for d in sig]
    mult = t["colours"][exp] if 0 <= exp <= 9 else t["gold"] if exp == -1 else t["silver"] if exp == -2 else "?"
    tol = t["colours"][1] if bands == 5 else t["gold"]
    return "-".join(names + [mult, tol])


def note_for(l: Line, lang: str, extra: Dict[str, str]) -> str:
    t = T[lang]
    fp = l.footprint.split(":")[-1]
    ref0 = sorted(l.refs, key=natural)[0]
    pre = re.match(r"[A-Za-z]*", ref0).group(0)
    notes = [v for k, v in extra.items() if set(k.split()) & set(l.refs)]
    text = f"{l.value} {' '.join(l.fields.values())}"
    if "0.1%" in text.replace(" ", "") or "0,1%" in text.replace(" ", ""):
        notes.append(t["precise"])
    if (pre == "R" or fp.startswith("R_Axial")) and not l.smd:
        bands = 4 if re.search(r"\b5\s?%", text) else 5
        cc = colour_code(l.value, lang, bands)
        if cc:
            notes.append(cc)
    elif fp.startswith("CP_") or pre == "CP":
        notes.append(t["np"] if "NP" in l.value.upper() or "BP" in l.value.upper() else t["pol"])
    elif pre in ("D", "LED") or fp.startswith(("D_", "LED")):
        notes.append(t["band"])
    elif fp.startswith("DIP"):
        notes.append(t["dip"])
    elif l.smd and pre in ("U", "IC"):
        notes.append(t["smdic"])
    elif fp.startswith("TO-92"):
        notes.append(t["to92"])
    elif fp.startswith("TO-220"):
        notes.append(t["to220"])
    elif pre in ("K", "RL") or fp.startswith("Relay"):
        notes.append(t["relay"])
    elif pre == "RV" or fp.startswith("Potentiometer"):
        notes.append(t["trim"])
    return " · ".join(notes)


@dataclass
class Row:
    qty: int
    refs: str
    value: str
    note: str
    group: int
    sort: tuple


def rows_for(lines: List[Line], lang: str, notes: Dict[str, str], boards: int = 1) -> List[Row]:
    out = []
    for l in lines:
        g = _group(l)
        key = (ohms(l.value) or 0,) if g == 2 else natural(sorted(l.refs, key=natural)[0])
        out.append(Row(l.qty * boards, l.refs_text, l.value, note_for(l, lang, notes), g, (g, key)))
    return sorted(out, key=lambda r: r.sort)


# -- page 1: list with checkboxes -----------------------------------------------------------------------------------
def add_checkboxes(doc, first_page: int = 0, last_page: Optional[int] = None) -> int:
    """Put a real checkbox form field over every ☐ glyph. The glyph stays for printing."""
    n = 0
    for i in range(first_page, (last_page if last_page is not None else len(doc))):
        page = doc[i]
        for r in page.search_for("☐"):
            side = r.width + 1.0
            ym = (r.y0 + r.y1) / 2 + 0.6
            w = fitz.Widget()
            w.field_type = fitz.PDF_WIDGET_TYPE_CHECKBOX
            w.field_name = f"p{i + 1}_item{n + 1}"
            w.rect = fitz.Rect(r.x0 - 0.5, ym - side / 2, r.x0 - 0.5 + side, ym + side / 2)
            w.border_width = 0
            w.border_color = None
            w.fill_color = None
            w.text_color = (0, 0.35, 0)
            w.field_value = False
            page.add_widget(w)
            n += 1
    return n


# -- page 2: board map ----------------------------------------------------------------------------------------------
def _font_file(bold=False) -> Optional[str]:
    for f in (BOLD_FILES if bold else FONT_FILES):
        if os.path.exists(f):
            return f
    return None


def draw_map(doc, board, values: Dict[str, str], title: str, lang: str, side: str = "top") -> bool:
    t = T[lang]
    fps = [f for f in board.footprints.values() if f.side == side]
    if not fps:
        return False
    page = doc.new_page(width=A4[1], height=A4[0])
    ff, fb = _font_file(), _font_file(True)
    reg, bold = ("krb", "krbb") if ff and fb else ("helv", "hebo")
    if ff and fb:
        page.insert_font(fontname="krb", fontfile=ff)
        page.insert_font(fontname="krbb", fontfile=fb)
    ob = board.outline() or (min(f.body()[0] for f in fps), min(f.body()[1] for f in fps),
                             max(f.body()[2] for f in fps), max(f.body()[3] for f in fps))
    bw, bh = ob[2] - ob[0], ob[3] - ob[1]
    top, margin = 60, 20
    s = min((A4[1] - 2 * margin) / (bw + 4), (A4[0] - top - margin) / (bh + 4))
    mirror = side == "bottom"

    def P(x, y):
        xx = (ob[2] - x) if mirror else (x - ob[0])
        return fitz.Point(margin + (xx + 2) * s, top + (y - ob[1] + 2) * s)

    sh = page.new_shape()
    for kind, pts in board.edge_shapes:
        if kind == "gr_circle" and len(pts) == 2:
            c = P((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2)
            sh.draw_circle(c, (pts[1][0] - pts[0][0]) / 2 * s)
        elif kind == "gr_rect" or kind == "gr_poly":
            sh.draw_polyline([P(*p) for p in pts] + [P(*pts[0])])
        else:
            sh.draw_polyline([P(*p) for p in pts])
        sh.finish(color=(0, 0, 0), width=1.2, closePath=False)
    k = min(1.0, 160.0 / max(bw, bh * 1.45))
    labels = []
    for f in fps:
        name = f.name
        if name.startswith(("NetTie", "MountingHole", "Fiducial")) or f.ref.startswith(("H", "NT", "#", "FID", "LOGO", "G")):
            continue
        if name.startswith("TestPoint"):
            c = P(f.x, f.y)
            sh.draw_circle(c, 0.9 * s)
            sh.finish(color=(0.4, 0.4, 0.4), fill=(1, 1, 1), width=0.5)
            labels.append((fitz.Point(c.x + 1.2 * s, c.y + 2), f"{f.ref} {values.get(f.ref, f.value)}", 4.5, (0.35, 0.35, 0.35), 0, reg))
            continue
        x0, y0, x1, y1 = f.body()
        a, b = P(x0, y0), P(x1, y1)
        r = fitz.Rect(min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y))
        conn = bool(CONNECTOR.match(name)) or f.ref.startswith(("J", "P", "CN"))
        sh.draw_rect(r)
        sh.finish(color=(0, 0, 0), fill=(0.93, 0.95, 1) if conn else (1, 1, 1), width=0.6)
        pin1_marked = name.startswith(("DIP", "SOIC", "SOP", "TSSOP", "MSOP", "QFN", "LQFP", "CP_", "D_", "LED", "TO-",
                                       "SOT-", "Relay", "JST", "IDC", "PinHeader", "PinSocket", "Valve")) or conn
        for pd in f.pads:
            c = P(pd.x, pd.y)
            if pd.number == "1" and pin1_marked:
                sh.draw_rect(fitz.Rect(c.x - 0.6 * s, c.y - 0.6 * s, c.x + 0.6 * s, c.y + 0.6 * s))
                sh.finish(color=None, fill=(0, 0, 0))
            else:
                sh.draw_circle(c, (0.4 if pd.kind == "smd" else 0.5) * s)
                sh.finish(color=None, fill=(0.55, 0.55, 0.55))
        val = values.get(f.ref, f.value)
        p1 = f.pad("1")
        if p1 is not None:
            c = P(p1.x, p1.y)
            if name.startswith("CP_") and "NP" not in val.upper():
                labels.append((fitz.Point(c.x - 3, c.y - 1.5 * s), "+", 10, (0, 0, 0), 0, bold))
            elif name.startswith(("D_", "LED")):
                labels.append((fitz.Point(c.x - 2, c.y - 1.4 * s), "K", 6, (0, 0, 0), 0, bold))
        vert = r.height > r.width * 1.3
        span = (r.height if vert else r.width) / max(1, len(max(f"{f.ref}", val[:18], key=len)))
        fs = max(3.2, min(7.5, span * 1.6 * (1 if k >= 0.6 else 0.9)))
        labels.append((r, f"{f.ref}\n{val[:18]}", fs, (0, 0, 0), 90 if vert else 0, bold))
    sh.commit()
    for item in labels:
        pos, text, fs, col, rot, font = item
        if isinstance(pos, fitz.Rect):
            box = fitz.Rect(pos.x0 - 4, pos.y0 - 4, pos.x1 + 4, pos.y1 + 4)
            rc = page.insert_textbox(box, text, fontsize=fs, fontname=font, color=col, align=1, rotate=rot)
            tries = 0
            while rc < 0 and tries < 5:   # shrink until it fits
                fs *= 0.8
                tries += 1
                rc = page.insert_textbox(box, text, fontsize=fs, fontname=font, color=col, align=1, rotate=rot)
        else:
            page.insert_text(pos, text, fontsize=fs, fontname=font, color=col)
    page.insert_text((margin, 24), f"{title} – {t['map_bottom'] if mirror else t['map']}", fontsize=12, fontname=bold)
    page.insert_text((margin, 40), t["legend"], fontsize=7.5, fontname=reg)
    return True


def make(project, out: Path, lang: Optional[str] = None, boards: int = 1, title: Optional[str] = None) -> dict:
    if fitz is None:
        raise RuntimeError("the assembly guide needs PyMuPDF: pip install 'kicad-rulebook[pdf]'")
    cfg = project.config.assembly or {}
    lang = lang or cfg.get("language", "en")
    if lang not in T:
        raise ValueError(f"language '{lang}' not available ({', '.join(T)})")
    title = title or cfg.get("title") or project.name
    lines = build(project.netlist)
    board = project.board if project.has_pcb else None
    if board is not None:   # parts on the board but not in the BOM (rule FAB-008)
        bom_refs = {r for l in lines for r in l.refs}
        skip = re.compile(r"^(H|MH|NT|FID|LOGO|G|TP|#)\d")
        missing = sorted({f.ref for f in board.footprints.values() if f.ref not in bom_refs and not skip.match(f.ref)
                          and "exclude_from_bom" not in f.attrs and "dnp" not in f.attrs}, key=natural)
    else:
        missing = []
    rows = rows_for(lines, lang, cfg.get("notes", {}), boards)
    doc = fitz.open()
    n_list = _list_pages(doc, title, rows, lang, cfg.get("intro", ""))
    boxes = add_checkboxes(doc, 0, n_list)
    maps = 0
    if board is not None:
        values = {r: l.value for l in lines for r in l.refs}
        for side in ("top", "bottom"):
            maps += draw_map(doc, board, values, title, lang, side)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out, garbage=3, deflate=True)
    listed = sum(r.qty for r in rows) // max(1, boards)
    return {"pdf": out, "list_pages": n_list, "map_pages": maps, "checkboxes": boxes, "parts": listed,
            "lines": len(rows), "missing_from_bom": missing}


def _list_pages(doc, title, rows, lang, intro) -> int:
    """Render the list with insert_htmlbox: one A4 if it fits at ≥ 60 %, else split rows over several pages."""
    t = T[lang]
    chunks, start = [], 0
    while start < len(rows):
        # try the largest chunk that fits at 60 % scale
        lo, hi, best = start + 1, len(rows), start + 1
        while lo <= hi:
            mid = (lo + hi) // 2
            if _fits(title, rows[start:mid], lang, intro if not chunks else ""):
                best, lo = mid, mid + 1
            else:
                hi = mid - 1
        chunks.append(rows[start:best])
        start = best
    for i, ch in enumerate(chunks or [[]]):
        page = doc.new_page(width=A4[0], height=A4[1])
        page.insert_htmlbox(fitz.Rect(26, 26, A4[0] - 26, A4[1] - 26),
                            _html(title + (f" ({i + 1}/{len(chunks)})" if len(chunks) > 1 else ""), ch, lang,
                                  intro if i == 0 else None),
                            css=CSS, scale_low=0.6)
    return len(chunks or [[]])


CSS = """
body{font-family:Helvetica,Arial,sans-serif;font-size:7.2pt;}
h1{font-size:11pt;margin:0 0 2pt 0;} p{margin:0 0 3pt 0;font-size:7pt;}
tr.g td{font-weight:bold;font-size:7.6pt;background:#e3e3e3;padding-top:2pt;}
table{border-collapse:collapse;width:100%;}
td{border-bottom:0.3pt solid #bbb;padding:0.6pt 2pt;vertical-align:top;}
td.v{font-weight:bold;}
"""


def _html(title, rows, lang, intro) -> str:
    t = T[lang]
    W = (34, 200, 85, 224)
    trs, last = [], None
    for r in rows:
        if r.group != last:
            trs.append(f'<tr class="g"><td></td><td>{html.escape(t["groups"][r.group])}</td><td></td><td></td></tr>')
            last = r.group
        trs.append(f'<tr><td style="width:{W[0]}pt">☐&nbsp;{r.qty}</td><td style="width:{W[1]}pt">{html.escape(r.refs)}</td>'
                   f'<td style="width:{W[2]}pt" class="v">{html.escape(r.value)}</td>'
                   f'<td style="width:{W[3]}pt">{html.escape(r.note)}</td></tr>')
    head = f'<h1>{html.escape(title)} – {html.escape(t["title"])}</h1>'
    if intro is not None:
        head += f'<p>{html.escape(t["order"])} {html.escape(intro or t["before"])}</p>'
    return head + f'<table>{"".join(trs)}</table>'


def _fits(title, rows, lang, intro) -> bool:
    d = fitz.open()
    p = d.new_page(width=A4[0], height=A4[1])
    spare, scale = p.insert_htmlbox(fitz.Rect(26, 26, A4[0] - 26, A4[1] - 26), _html(title, rows, lang, intro), css=CSS,
                                    scale_low=0.6)
    return spare >= 0
