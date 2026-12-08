"""Where things are drawn on each schematic sheet, for the readability checks (SCH-004, SCH-005, SCH-026, SCH-027).

Geometry of wires, symbol bodies and pins comes from the .kicad_sch files. Text extents come from KiCad itself: the
sheets are plotted to PDF with kicad-cli, and the PDF carries every visible text with its real box (KiCad's stroke
font, justification and rotation already applied). A second plot without the drawing sheet tells schematic text
from title-block text. Needs PyMuPDF (``pip install "kicad-rulebook[pdf]"``).

All coordinates are millimetres on the sheet, origin at the top-left corner, y down.
"""
from __future__ import annotations

import math
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import kicad
from . import sexpr as sx

PT = 25.4 / 72.0
Rect = Tuple[float, float, float, float]          # x0, y0, x1, y1
Seg = Tuple[Tuple[float, float], Tuple[float, float]]


# -- small geometry ------------------------------------------------------------------------------------------------
def union(a: Optional[Rect], b: Rect) -> Rect:
    return b if a is None else (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def grow(r: Rect, d: float) -> Rect:
    return (r[0] - d, r[1] - d, r[2] + d, r[3] + d)


def overlap(a: Rect, b: Rect) -> Tuple[float, float]:
    """Width and height of the intersection (negative: apart)."""
    return min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])


def rect_dist(a: Rect, b: Rect) -> float:
    dx = max(0.0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0.0, max(a[1], b[1]) - min(a[3], b[3]))
    return math.hypot(dx, dy)


def seg_box(s: Seg) -> Rect:
    (x0, y0), (x1, y1) = s
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def seg_hits_rect(s: Seg, r: Rect) -> bool:
    """True if the segment passes through the inside of the rectangle (Liang-Barsky clip)."""
    (x0, y0), (x1, y1) = s
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - r[0]), (dx, r[2] - x0), (-dy, y0 - r[1]), (dy, r[3] - y0)):
        if p == 0:
            if q < 0:
                return False
        else:
            t = q / p
            if p < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 > t1:
                return False
    return t1 - t0 > 1e-9


# -- model ----------------------------------------------------------------------------------------------------------
@dataclass
class Text:
    text: str
    box: Rect
    kind: str = "field"        # field | power | label | note | pin | sheet
    owner: str = ""            # reference of the symbol the text belongs to


@dataclass
class Body:
    ref: str
    lib_id: str
    box: Rect
    power: bool = False


@dataclass
class Sheet:
    file: Path
    page: int
    size: Tuple[float, float] = (0.0, 0.0)
    frame: Rect = (0.0, 0.0, 0.0, 0.0)         # inner frame of the drawing sheet
    title_block: Optional[Rect] = None
    wires: List[Seg] = field(default_factory=list)
    bodies: List[Body] = field(default_factory=list)
    pins: List[Tuple[str, Seg]] = field(default_factory=list)
    texts: List[Text] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    labels: List[str] = field(default_factory=list)
    pin_words: Dict[str, set] = field(default_factory=dict)       # ref -> pin numbers and names
    fields: Dict[str, List[Tuple[str, Tuple[float, float]]]] = field(default_factory=dict)  # ref -> [(text, at)]

    def drawing_box(self, with_notes: bool = True) -> Optional[Rect]:
        box = None
        for a, b in self.wires:
            box = union(box, seg_box((a, b)))
        for bd in self.bodies:
            box = union(box, bd.box)
        for _, s in self.pins:
            box = union(box, seg_box(s))
        for t in self.texts:
            if with_notes or t.kind != "note":
                box = union(box, t.box)
        return box


# -- parsing the schematic ------------------------------------------------------------------------------------------
def _xy(node) -> Tuple[float, float]:
    return float(node[1]), float(node[2])


def _hidden(node) -> bool:
    """A property or effects node that is hidden (KiCad 9+ `(hide yes)`, older bare `hide`)."""
    for n in (node, sx.child(node, "effects")):
        if n is None:
            continue
        if "hide" in n[1:]:
            return True
        h = sx.child(n, "hide")
        if h is not None and (len(h) < 2 or h[1] == "yes"):
            return True
    return False


def _place(pt, at, rot, mirror):
    px, py = pt[0], -pt[1]
    if mirror == "x":
        py = -py
    elif mirror == "y":
        px = -px
    c, s = round(math.cos(math.radians(rot))), round(math.sin(math.radians(rot)))
    return (at[0] + px * c + py * s, at[1] - px * s + py * c)


class _Lib:
    """Body outline points and pins of the symbols embedded in a schematic."""

    def __init__(self, root):
        self.syms = {}
        ls = sx.child(root, "lib_symbols")
        for s in sx.children(ls, "symbol") if ls is not None else []:
            self.syms[s[1]] = s

    def _resolve(self, lib_id):
        s = self.syms.get(lib_id)
        ext = sx.value(s, "extends") if s is not None else None
        if ext:
            base = self.syms.get(ext) or self.syms.get(lib_id.split(":")[0] + ":" + ext)
            return s, base
        return s, s

    def is_power(self, lib_id) -> bool:
        s, base = self._resolve(lib_id)
        return any(sx.child(x, "power") is not None for x in (s, base) if x is not None)

    def shapes(self, lib_id, unit):
        """(points of the body outline, [(number, name, (start, end))]) in library coordinates."""
        _, base = self._resolve(lib_id)
        pts, pins = [], []
        if base is None:
            return pts, pins
        for sub in sx.children(base, "symbol"):
            m = re.search(r"_(\d+)_(\d+)$", sub[1])
            if not m or int(m.group(1)) not in (0, unit) or int(m.group(2)) not in (0, 1):
                continue
            for g in sub[1:]:
                if not isinstance(g, list):
                    continue
                t = sx.tag(g)
                if t == "rectangle":
                    pts += [_xy(sx.child(g, "start")), _xy(sx.child(g, "end"))]
                elif t in ("polyline", "bezier"):
                    pts += [_xy(p) for p in sx.children(sx.child(g, "pts"), "xy")]
                elif t == "circle":
                    cx, cy = _xy(sx.child(g, "center"))
                    r = float(sx.value(g, "radius", 0))
                    pts += [(cx - r, cy - r), (cx + r, cy + r)]
                elif t == "arc":
                    pts += [_xy(sx.child(g, k)) for k in ("start", "mid", "end") if sx.child(g, k) is not None]
                elif t == "pin":
                    a = sx.child(g, "at")
                    x, y, ang = float(a[1]), float(a[2]), float(a[3]) if len(a) > 3 else 0.0
                    ln = float(sx.value(g, "length", 0))
                    end = (x + ln * math.cos(math.radians(ang)), y + ln * math.sin(math.radians(ang)))
                    name = sx.child(g, "name")
                    num = sx.child(g, "number")
                    pins.append((num[1] if num else "", name[1] if name else "", ((x, y), end)))
        return pts, pins


def parse_sheet(path: Path, page: int = 1) -> Sheet:
    root = sx.load(path)
    lib = _Lib(root)
    sh = Sheet(file=Path(path), page=page)
    for w in sx.children(root, "wire"):
        p = [_xy(q) for q in sx.children(sx.child(w, "pts"), "xy")]
        sh.wires += list(zip(p, p[1:]))
    for t in sx.children(root, "text"):
        sh.notes += [" ".join(x.split()) for x in str(t[1]).split("\n") if x.strip()]
    for t in sx.children(root, "text_box"):
        sh.notes += [" ".join(x.split()) for x in str(t[1]).split("\n") if x.strip()]
    for tag in ("label", "global_label", "hierarchical_label"):
        sh.labels += [str(t[1]) for t in sx.children(root, tag)]
    for s in sx.children(root, "symbol"):
        lib_id = sx.value(s, "lib_id", "")
        a = sx.child(s, "at")
        at, rot = (float(a[1]), float(a[2])), float(a[3]) if len(a) > 3 else 0.0
        mirror = sx.value(s, "mirror")
        unit = int(sx.value(s, "unit", 1))
        props = {p[1]: p for p in sx.children(s, "property")}
        ref = str(props["Reference"][2]) if "Reference" in props else "?"
        pts, pins = lib.shapes(lib_id, unit)
        if pts:
            box = None
            for q in pts:
                x, y = _place(q, at, rot, mirror)
                box = union(box, (x, y, x, y))
            sh.bodies.append(Body(ref, lib_id, box, lib.is_power(lib_id)))
        words = set()
        for num, name, (p0, p1) in pins:
            sh.pins.append((ref, (_place(p0, at, rot, mirror), _place(p1, at, rot, mirror))))
            words.update(w for w in (num, name) if w and w != "~")
        sh.pin_words[ref] = words
        sh.fields[ref] = []
        for p in props.values():
            if not _hidden(p) and len(p) > 2 and str(p[2]):
                pa = sx.child(p, "at")
                sh.fields[ref].append((str(p[2]), (float(pa[1]), float(pa[2])) if pa else at))
    for s in sx.children(root, "sheet"):
        a, sz = sx.child(s, "at"), sx.child(s, "size")
        x, y, w, h = float(a[1]), float(a[2]), float(sz[1]), float(sz[2])
        name = next((str(p[2]) for p in sx.children(s, "property") if p[1] in ("Sheetname", "Sheet name")), "sheet")
        sh.bodies.append(Body(name, "sheet", (x, y, x + w, y + h)))
    return sh


def sheet_files(root_sch: Path) -> List[Tuple[int, Path]]:
    """Root and sub-sheets with their page numbers, in page order."""
    out, seen = [(1, Path(root_sch))], set()

    def walk(f: Path):
        if f in seen or not f.exists():
            return
        seen.add(f)
        for s in sx.children(sx.load(f), "sheet"):
            file = next((str(p[2]) for p in sx.children(s, "property") if p[1] in ("Sheetfile", "Sheet file")), "")
            pages = [str(n[1]) for n in sx.walk(s) if sx.tag(n) == "page"]
            sub = f.parent / file
            try:
                pg = int(pages[0]) if pages else len(out) + 1
            except ValueError:
                pg = len(out) + 1
            out.append((pg, sub))
            walk(sub)
    walk(Path(root_sch))
    return sorted(out, key=lambda x: x[0])


# -- texts from KiCad's plot ----------------------------------------------------------------------------------------
def _spans(pdf_path):
    import fitz  # PyMuPDF
    doc = fitz.open(pdf_path)
    pages = []
    for page in doc:
        spans = []
        for b in page.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                horiz = abs(ln["dir"][0]) > 0.5
                for s in ln["spans"]:
                    if not s["text"].strip():
                        continue
                    x0, y0, x1, y1 = s["bbox"]
                    # the PDF box has room for accents and descenders: trim it to the glyphs (measured on KiCad plots)
                    sz = s["size"]
                    if horiz:
                        box = (x0 + 0.15 * sz, y0 + 0.15 * sz, x1 - 0.05 * sz, y1 - 0.35 * sz)
                    else:
                        box = (x0 + 0.15 * sz, y0 + 0.05 * sz, x1 - 0.35 * sz, y1 - 0.15 * sz)
                    if ln["dir"][0] < -0.5 or ln["dir"][1] > 0.5:      # upside down or top-to-bottom
                        box = (x0 + 0.35 * sz, y0 + 0.15 * sz, x1 - 0.15 * sz, y1 - 0.05 * sz) if not horiz else \
                            (x0 + 0.05 * sz, y0 + 0.35 * sz, x1 - 0.15 * sz, y1 - 0.15 * sz)
                    spans.append((s["text"].strip(), tuple(v * PT for v in box), tuple(round(v) for v in ln["dir"]),
                                  sz * PT))
        seen, uniq = set(), []
        for sp in spans:                       # KiCad writes some texts twice at the same place
            key = (sp[0], tuple(round(v, 2) for v in sp[1]))
            if key not in seen:
                seen.add(key)
                uniq.append(sp)
        spans = uniq
        frame = _frame(page)
        pages.append((spans, (page.rect.width * PT, page.rect.height * PT), frame))
    return pages


def _frame(page) -> Optional[Rect]:
    """Inner frame of the drawing sheet, from its long border lines."""
    W, H = page.rect.width, page.rect.height
    xs, ys = [], []
    for d in page.get_drawings():
        for it in d["items"]:
            if it[0] == "re" and d.get("fill") is None:          # (the filled one is the page background)
                r = it[1]
                if r.width > 0.8 * W and r.height > 0.8 * H:
                    xs += [r.x0, r.x1]
                    ys += [r.y0, r.y1]
            elif it[0] == "l":
                p, q = it[1], it[2]
                if abs(p.y - q.y) < 0.1 and abs(p.x - q.x) > 0.8 * W:
                    ys.append(p.y)
                if abs(p.x - q.x) < 0.1 and abs(p.y - q.y) > 0.8 * H:
                    xs.append(p.x)
    left = [x for x in xs if x < W / 2]
    right = [x for x in xs if x > W / 2]
    top = [y for y in ys if y < H / 2]
    bottom = [y for y in ys if y > H / 2]
    if not (left and right and top and bottom):
        return None
    return (max(left) * PT, max(top) * PT, min(right) * PT, min(bottom) * PT)


def _join(spans, known: set):
    """KiCad plots each word on its own: put back together the words of one text (same baseline, word spacing),
    preferring groups that spell a text of the schematic."""
    rows: Dict[tuple, list] = {}
    for t, b, d, sz in spans:
        across = (b[1] + b[3]) / 2 if d[1] == 0 else (b[0] + b[2]) / 2
        along = b[0] if d[1] == 0 else -b[3]
        if d[0] < 0 or d[1] > 0:
            along = -along
        rows.setdefault((d, round(sz, 2), round(across, 1)), []).append((along, t, b))
    out = []
    for (d, sz, _), words in rows.items():
        words.sort()

        def gap(i):        # space between word i-1 and word i, along the text
            a, b = words[i - 1][2], words[i][2]
            if d[1] == 0:
                return b[0] - a[2] if d[0] > 0 else a[0] - b[2]
            return a[1] - b[3] if d[1] < 0 else b[1] - a[3]
        i = 0
        while i < len(words):
            j = i + 1
            while j < len(words) and -0.05 < gap(j) < 2.5 * sz:
                j += 1
            # the run i..j-1 is one line of words; split it into known texts, longest first
            k = i
            pieces = []
            while k < j:
                best = k + 1
                for e in range(j, k + 1, -1):
                    if " ".join(w[1] for w in words[k:e]) in known:
                        best = e
                        break
                text = " ".join(w[1] for w in words[k:best])
                box = None
                for w in words[k:best]:
                    box = union(box, w[2])
                pieces.append((text, box, text in known))
                k = best
            if len(pieces) > 1 and not any(kn for _, _, kn in pieces):     # nothing known: keep the line whole
                box = None
                for _, bx, _ in pieces:
                    box = union(box, bx)
                pieces = [(" ".join(p[0] for p in pieces), box, False)]
            out += [(t, bx) for t, bx, _ in pieces]
            i = j
    return out


def _classify(sh: Sheet, text: str, box: Rect) -> Text:
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    if text in sh.notes:
        return Text(text, box, "note")
    best, bd = None, 1e9
    for ref, fl in sh.fields.items():
        for s, (fx, fy) in fl:
            if s == text or (text.startswith(s) and len(text) - len(s) <= 1):
                d = math.hypot(fx - cx, fy - cy)
                if d < bd:
                    best, bd = ref, d
    if best is not None and bd < 15:
        power = any(b.power for b in sh.bodies if b.ref == best)
        return Text(text, box, "power" if power else "field", best)
    for b in sh.bodies:
        if text in sh.pin_words.get(b.ref, ()) and overlap(grow(b.box, 4.0), box)[0] > 0 and \
                overlap(grow(b.box, 4.0), box)[1] > 0:
            return Text(text, box, "pin", b.ref)
    if text in sh.labels:
        return Text(text, box, "label")
    if any(b.lib_id == "sheet" and overlap(grow(b.box, 3.0), box)[0] > 0 and overlap(grow(b.box, 3.0), box)[1] > 0
           for b in sh.bodies):
        return Text(text, box, "sheet")
    return Text(text, box, "field")


def load(root_sch: Path) -> List[Sheet]:
    """Every sheet of the schematic, with KiCad's text boxes. Raises ImportError without PyMuPDF."""
    import fitz  # noqa: F401  (fail early with a clear ImportError)
    files = sheet_files(Path(root_sch))
    with tempfile.TemporaryDirectory() as d:
        full, bare = os.path.join(d, "full.pdf"), os.path.join(d, "bare.pdf")
        kicad.run("sch", "export", "pdf", "-o", full, str(root_sch))
        kicad.run("sch", "export", "pdf", "-e", "-o", bare, str(root_sch))
        full_pages, bare_pages = _spans(full), _spans(bare)
    if len(full_pages) != len(files):
        files = files[:1]
    sheets = []
    for i, (page, path) in enumerate(files):
        sh = parse_sheet(path, page)
        spans, size, frame = full_pages[i]
        bare_spans = bare_pages[i][0] if i < len(bare_pages) else []
        sh.size = size
        sh.frame = frame or (12.0, 12.0, size[0] - 12.0, size[1] - 12.0)
        content = {(t, tuple(round(v, 1) for v in b)) for t, b, _, _ in bare_spans}
        tb = None
        for t, b, _, _ in spans:
            if (t, tuple(round(v, 1) for v in b)) in content:
                continue
            inside = sh.frame[0] < b[0] and b[2] < sh.frame[2] and sh.frame[1] < b[1] and b[3] < sh.frame[3]
            if inside:
                tb = union(tb, b)
        if tb is not None:
            sh.title_block = (tb[0] - 2.0, tb[1] - 2.0, sh.frame[2], sh.frame[3])
        known = set(sh.notes) | set(sh.labels) | {f for fl in sh.fields.values() for f, _ in fl} | \
            {w for ws in sh.pin_words.values() for w in ws}
        sh.texts = [_classify(sh, t, b) for t, b in _join(bare_spans, known)]
        sheets.append(sh)
    return sheets
