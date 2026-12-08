"""Schematic readability checks: geometry helpers and the checks on a hand-made sheet (no KiCad needed)."""
from pathlib import Path

from helpers import FakeProject, run
from kicad_rulebook.checks import layout
from kicad_rulebook.sheet_layout import Body, Sheet, Text, rect_dist, seg_hits_rect


def test_segment_through_rectangle():
    r = (0, 0, 10, 2)
    assert seg_hits_rect(((5, -5), (5, 5)), r)          # crosses
    assert not seg_hits_rect(((12, -5), (12, 5)), r)    # beside
    assert not seg_hits_rect(((5, -5), (5, 0)), r)      # ends on the edge
    assert rect_dist((0, 0, 1, 1), (4, 5, 6, 6)) == 5.0


def sheet(**kw):
    sh = Sheet(file=Path("x.kicad_sch"), page=1, size=(420, 297), frame=(12, 12, 408, 285),
               title_block=(298, 255, 408, 285))
    for k, v in kw.items():
        setattr(sh, k, v)
    return sh


class P(FakeProject):
    def __init__(self, sh, pro=None):
        super().__init__(pro=pro)
        self.sheets = [sh]


def test_text_over_wire_and_text():
    sh = sheet(wires=[((100, 50), (100, 80))],
               bodies=[Body("R1", "Device:R", (110, 60, 111, 63))],
               texts=[Text("10k", (98, 60, 104, 61.3), "field", "R2"),
                      Text("R3", (130, 60, 133, 61.3), "field", "R3"),
                      Text("47k", (132, 60.5, 136, 61.8), "field", "R3")])
    msgs = [f.message for f in run(layout.text_overlaps, P(sh))]
    assert any("over a wire" in m for m in msgs)
    assert any("overlaps" in m for m in msgs)


def test_text_clear_of_everything_passes():
    sh = sheet(wires=[((100, 50), (100, 80))], texts=[Text("10k", (102, 60, 106, 61.3), "field", "R2")])
    assert run(layout.text_overlaps, P(sh)) == []


def test_note_too_close():
    sh = sheet(wires=[((100, 50), (200, 50))], texts=[Text("a note", (100, 52, 140, 53.3), "note")])
    assert run(layout.note_clearance, P(sh))
    sh.texts[0].box = (100, 60, 140, 61.3)
    assert run(layout.note_clearance, P(sh)) == []


def test_drawing_off_centre():
    off = sheet(wires=[((20, 30), (120, 30)), ((20, 30), (20, 90))])
    assert any("not centred" in f.message for f in run(layout.sheet_placement, P(off)))
    centred = sheet(wires=[((160, 100), (260, 100)), ((160, 100), (160, 167))])
    assert run(layout.sheet_placement, P(centred)) == []


def test_wire_through_symbol():
    sh = sheet(wires=[((100, 50), (100, 80))], bodies=[Body("R1", "Device:R", (99, 60, 101, 66))])
    assert run(layout.wire_through_symbol, P(sh))


def test_erc_settings():
    pro = {"erc": {"rule_severities": {"pin_not_connected": "ignore", "similar_labels": "ignore"},
                   "erc_exclusions": [["pin_to_pin|1|2|abc", "two outputs tied on purpose"], "wire_dangling|3|4|def"]}}
    msgs = [f.message for f in run(layout.erc_settings, P(sheet(), pro))]
    assert any("pin_not_connected" in m and "similar_labels" not in m for m in msgs)
    assert any("1 ERC exclusion" in m and "wire_dangling" in m for m in msgs)
    assert run(layout.erc_settings, P(sheet(), {})) == []
