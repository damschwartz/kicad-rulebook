"""Read a .kicad_pcb without pcbnew: footprints, pads (absolute positions and nets), tracks, vias, texts, outline.

Coordinates in mm, KiCad orientation (y grows downwards; footprint angles counter-clockwise on screen).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import sexpr as sx

BBox = Tuple[float, float, float, float]  # x0, y0, x1, y1


def _net(node) -> str:
    n = sx.child(node, "net")
    if n is None:
        return ""
    strs = [x for x in n[1:] if isinstance(x, str)]
    return strs[-1] if strs else ""  # KiCad 10: (net "GND"); older: (net 3 "GND")


def _xy(node, name="at") -> Tuple[float, float, float]:
    a = sx.child(node, name)
    if a is None:
        return 0.0, 0.0, 0.0
    return sx.num(a[1]), sx.num(a[2]), sx.num(a[3]) if len(a) > 3 and not isinstance(a[3], list) else 0.0


def rotate(x: float, y: float, deg: float) -> Tuple[float, float]:
    """Rotate a local footprint point by the footprint angle (KiCad: CCW on screen, y down)."""
    if not deg:
        return x, y
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return x * c + y * s, -x * s + y * c


def _hidden(node) -> bool:
    if "hide" in node:
        return True
    h = sx.child(node, "hide")
    if h is not None and (len(h) == 1 or h[1] == "yes"):
        return True
    eff = sx.child(node, "effects")
    return eff is not None and ("hide" in eff or sx.value(eff, "hide") == "yes")


@dataclass
class Pad:
    number: str
    x: float
    y: float
    w: float
    h: float
    angle: float
    shape: str
    kind: str  # smd | thru_hole | np_thru_hole | connect
    layers: List[str]
    net: str
    drill: float = 0.0

    def bbox(self) -> BBox:
        a = math.radians(self.angle)
        hw = abs(self.w / 2 * math.cos(a)) + abs(self.h / 2 * math.sin(a))
        hh = abs(self.w / 2 * math.sin(a)) + abs(self.h / 2 * math.cos(a))
        return self.x - hw, self.y - hh, self.x + hw, self.y + hh

    @property
    def radius(self) -> float:
        return min(self.w, self.h) / 2


@dataclass
class Text:
    text: str
    layer: str
    x: float
    y: float
    height: float
    thickness: float
    hidden: bool = False
    owner: str = ""      # footprint reference, "" for board texts
    name: str = ""       # property name for footprint fields (Reference, Value, ...)


@dataclass
class Footprint:
    ref: str
    value: str
    fpid: str
    layer: str
    x: float
    y: float
    angle: float
    pads: List[Pad] = field(default_factory=list)
    fab: List[BBox] = field(default_factory=list)
    courtyard: List[BBox] = field(default_factory=list)
    texts: List[Text] = field(default_factory=list)
    attrs: List[str] = field(default_factory=list)
    graphics: List[tuple] = field(default_factory=list)  # (layer, kind, points) in absolute mm

    @property
    def name(self) -> str:
        return self.fpid.split(":")[-1]

    @property
    def side(self) -> str:
        return "bottom" if self.layer.startswith("B.") else "top"

    @property
    def is_smd(self) -> bool:
        return "smd" in self.attrs or (bool(self.pads) and all(p.kind == "smd" for p in self.pads))

    def body(self) -> BBox:
        boxes = self.fab or self.courtyard or [p.bbox() for p in self.pads] or [(self.x, self.y, self.x, self.y)]
        return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))

    def pad(self, number: str) -> Optional[Pad]:
        return next((p for p in self.pads if p.number == number), None)


@dataclass
class Segment:
    x0: float
    y0: float
    x1: float
    y1: float
    width: float
    layer: str
    net: str


@dataclass
class Via:
    x: float
    y: float
    size: float
    drill: float
    net: str
    layers: List[str]


class Board:
    def __init__(self, path):
        self.path = path
        root = sx.load(path)
        self.version = sx.value(root, "version", "")
        self.thickness = sx.num(sx.value(sx.child(root, "general") or [], "thickness", 1.6), 1.6)
        self.copper_layers = [l[1] for l in (sx.child(root, "layers") or [])[1:]
                              if isinstance(l, list) and len(l) > 2 and l[2] in ("signal", "power", "mixed", "jumper")]
        self.footprints: Dict[str, Footprint] = {}
        self.segments: List[Segment] = []
        self.vias: List[Via] = []
        self.texts: List[Text] = []
        self.edges: List[Tuple[float, float]] = []
        self.edge_shapes: List[tuple] = []
        self.zones: List[Tuple[str, str]] = []  # (net, layer)
        for node in root[1:]:
            t = sx.tag(node)
            if t == "footprint":
                fp = self._footprint(node)
                key = fp.ref
                if key in self.footprints:
                    key = f"{fp.ref}@{fp.x:.2f},{fp.y:.2f}"
                self.footprints[key] = fp
            elif t == "segment" or t == "arc":
                s, e = sx.child(node, "start"), sx.child(node, "end")
                self.segments.append(Segment(sx.num(s[1]), sx.num(s[2]), sx.num(e[1]), sx.num(e[2]),
                                             sx.num(sx.value(node, "width")), sx.value(node, "layer", ""), _net(node)))
            elif t == "via":
                x, y, _ = _xy(node)
                lay = sx.child(node, "layers")
                self.vias.append(Via(x, y, sx.num(sx.value(node, "size")), sx.num(sx.value(node, "drill")), _net(node),
                                     list(lay[1:]) if lay else []))
            elif t == "gr_text":
                self.texts.append(self._text(node, node[1] if len(node) > 1 else ""))
            elif t in ("gr_line", "gr_rect", "gr_arc", "gr_circle", "gr_poly") and sx.value(node, "layer") == "Edge.Cuts":
                pts = self._shape_points(node, 0, 0, 0)
                self.edge_shapes.append((t, pts))
                self.edges.extend(pts)
            elif t == "zone":
                lay = sx.value(node, "layer") or " ".join(x for x in (sx.child(node, "layers") or [])[1:])
                self.zones.append((_net(node) or (sx.value(node, "net_name") or ""), lay))

    # -- parsing helpers -------------------------------------------------------------------------------------------
    @staticmethod
    def _text(node, text, owner="", name="", ox=0.0, oy=0.0, oa=0.0) -> Text:
        x, y, _ = _xy(node)
        if owner:
            x, y = rotate(x, y, oa)
            x, y = x + ox, y + oy
        eff = sx.child(node, "effects")
        font = sx.child(eff, "font") if eff else None
        size = sx.child(font, "size") if font else None
        th = sx.num(sx.value(font, "thickness"), 0.15) if font else 0.15
        return Text(text, sx.value(node, "layer", ""), x, y, sx.num(size[2]) if size else 1.0, th, _hidden(node), owner, name)

    @staticmethod
    def _shape_points(node, ox, oy, oa) -> List[Tuple[float, float]]:
        t = sx.tag(node)
        pts: List[Tuple[float, float]] = []
        if t.endswith("_poly"):
            p = sx.child(node, "pts")
            pts = [(sx.num(q[1]), sx.num(q[2])) for q in (p or [])[1:] if sx.tag(q) == "xy"]
        elif t.endswith("_circle"):
            c, e = sx.child(node, "center"), sx.child(node, "end")
            cx, cy = sx.num(c[1]), sx.num(c[2])
            r = math.hypot(sx.num(e[1]) - cx, sx.num(e[2]) - cy)
            pts = [(cx - r, cy - r), (cx + r, cy + r)]
        elif t.endswith("_rect"):
            s, e = sx.child(node, "start"), sx.child(node, "end")
            x0, y0, x1, y1 = sx.num(s[1]), sx.num(s[2]), sx.num(e[1]), sx.num(e[2])
            pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        else:
            for k in ("start", "mid", "end"):
                c = sx.child(node, k)
                if c is not None:
                    pts.append((sx.num(c[1]), sx.num(c[2])))
        out = []
        for x, y in pts:
            x, y = rotate(x, y, oa)
            out.append((x + ox, y + oy))
        return out

    def _footprint(self, node) -> Footprint:
        fpid = node[1] if len(node) > 1 and isinstance(node[1], str) else ""
        x, y, a = _xy(node)
        props = {p[1]: p[2] for p in sx.children(node, "property") if len(p) > 2}
        attr = sx.child(node, "attr")
        fp = Footprint(ref=props.get("Reference", ""), value=props.get("Value", ""), fpid=fpid,
                       layer=sx.value(node, "layer", "F.Cu"), x=x, y=y, angle=a,
                       attrs=[s for s in (attr or [])[1:] if isinstance(s, str)])
        for p in sx.children(node, "property"):
            if len(p) > 2:
                fp.texts.append(self._text(p, p[2], fp.ref, p[1], x, y, a))
        for t in sx.children(node, "fp_text"):
            if len(t) > 2:
                fp.texts.append(self._text(t, t[2], fp.ref, t[1], x, y, a))
        for p in sx.children(node, "pad"):
            px, py, pa = _xy(p)
            rx, ry = rotate(px, py, a)
            size = sx.child(p, "size")
            lay = sx.child(p, "layers")
            drill = sx.child(p, "drill")
            fp.pads.append(Pad(number=str(p[1]), x=x + rx, y=y + ry,
                               w=sx.num(size[1]) if size else 0, h=sx.num(size[2]) if size and len(size) > 2 else 0,
                               angle=pa, shape=p[3] if len(p) > 3 and isinstance(p[3], str) else "",
                               kind=p[2] if len(p) > 2 and isinstance(p[2], str) else "",
                               layers=list(lay[1:]) if lay else [], net=_net(p),
                               drill=sx.num(drill[1]) if drill and len(drill) > 1 and not isinstance(drill[1], list) else 0))
        for g in node[1:]:
            t = sx.tag(g)
            if t in ("fp_line", "fp_rect", "fp_circle", "fp_arc", "fp_poly"):
                layer = sx.value(g, "layer", "")
                pts = self._shape_points(g, x, y, a)
                if not pts:
                    continue
                bb = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
                fp.graphics.append((layer, t, pts))
                if layer.endswith(".Fab"):
                    fp.fab.append(bb)
                elif layer.endswith(".CrtYd"):
                    fp.courtyard.append(bb)
        return fp

    # -- queries -------------------------------------------------------------------------------------------------
    def outline(self) -> Optional[BBox]:
        if not self.edges:
            return None
        xs, ys = [p[0] for p in self.edges], [p[1] for p in self.edges]
        return min(xs), min(ys), max(xs), max(ys)

    def pads_on(self, net: str) -> List[Tuple[Footprint, Pad]]:
        return [(f, p) for f in self.footprints.values() for p in f.pads if p.net == net]

    def get(self, ref: str) -> Optional[Footprint]:
        return self.footprints.get(ref)


def dist(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def seg_point_dist(px, py, x0, y0, x1, y1) -> float:
    dx, dy = x1 - x0, y1 - y0
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / L))
    return math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))


def seg_seg_dist(a: Segment, b: Segment) -> float:
    def inter(p1, p2, p3, p4):
        def ccw(A, B, C):
            return (C[1] - A[1]) * (B[0] - A[0]) - (B[1] - A[1]) * (C[0] - A[0])
        d1, d2 = ccw(p3, p4, p1), ccw(p3, p4, p2)
        d3, d4 = ccw(p1, p2, p3), ccw(p1, p2, p4)
        return (d1 * d2 < 0) and (d3 * d4 < 0)
    if inter((a.x0, a.y0), (a.x1, a.y1), (b.x0, b.y0), (b.x1, b.y1)):
        return 0.0
    return min(seg_point_dist(a.x0, a.y0, b.x0, b.y0, b.x1, b.y1), seg_point_dist(a.x1, a.y1, b.x0, b.y0, b.x1, b.y1),
               seg_point_dist(b.x0, b.y0, a.x0, a.y0, a.x1, a.y1), seg_point_dist(b.x1, b.y1, a.x0, a.y0, a.x1, a.y1))


def bbox_gap(a: BBox, b: BBox) -> float:
    dx = max(0.0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0.0, max(a[1], b[1]) - min(a[3], b[3]))
    return math.hypot(dx, dy)
