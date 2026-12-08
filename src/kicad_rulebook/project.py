"""A KiCad project on disk: finds its files and loads netlist, board, ERC and DRC on demand."""
from __future__ import annotations

import json
import os
import re
from functools import cached_property
from pathlib import Path
from typing import List, Optional

from . import config as cfgmod
from . import kicad
from . import netlist as nl
from .pcb import Board

MCU_PATTERN = re.compile(r"ATtiny|ATmega|AT90|ATSAM|STM32|STM8|ESP32|ESP8266|RP2040|RP2350|PIC\d|dsPIC|nRF5|"
                         r"MSP430|EFM32|LPC\d|SAMD|CH32|GD32|NUCLEO|Arduino|Teensy|Pico", re.I)

AUDIO_PARTS = re.compile(r"XLR|Jack|Audio|OPA\d|NE5532|NE5534|TL07|LM4562|OPA16|THAT|INA21|DRV13|LME49", re.I)
# words in the schematic title or notes: catches discrete audio circuits with no audio-specific part
AUDIO_WORDS = re.compile(r"\b(audio|RIAA|phono|preamp|pre-amp|equali[sz]er|microphone|headphone|line level|"
                         r"mixer|guitar|turntable|loudspeaker|crossover)\b", re.I)

TUBE = re.compile(r"ECC8\d|12A[XTU]7|EL34|6L6|EF86|6SN7|KT88|6V6|EL84|E88CC|6922|Valve|Tube|Noval|Octal", re.I)


class Project:
    def __init__(self, path: str | os.PathLike):
        p = Path(path).expanduser().resolve()
        if p.is_dir():
            pros = sorted(p.glob("*.kicad_pro"))
            if not pros:
                raise FileNotFoundError(f"no .kicad_pro in {p}")
            p = pros[0]
        if p.suffix not in (".kicad_pro", ".kicad_sch", ".kicad_pcb"):
            raise ValueError(f"expected a KiCad project, schematic or board, got {p.name}")
        self.dir = p.parent
        self.name = p.stem
        self.pro = self.dir / f"{self.name}.kicad_pro"
        self.sch = self.dir / f"{self.name}.kicad_sch"
        self.pcb = self.dir / f"{self.name}.kicad_pcb"
        self.config = cfgmod.load(self.dir)
        if self.config.schematic:
            self.sch = self.dir / self.config.schematic
        self._netlist_path: Optional[str] = None

    # -- lazily loaded data ------------------------------------------------------------------------------------
    @property
    def has_sch(self) -> bool:
        return self.sch.exists()

    @property
    def has_pcb(self) -> bool:
        return self.pcb.exists()

    @cached_property
    def netlist(self) -> nl.Netlist:
        if not self.has_sch:
            raise FileNotFoundError(f"{self.sch.name} not found")
        path = kicad.netlist_xml(self.sch)
        try:
            return nl.load(path)
        finally:
            os.unlink(path)

    @cached_property
    def board(self) -> Board:
        if not self.has_pcb:
            raise FileNotFoundError(f"{self.pcb.name} not found")
        return Board(self.pcb)

    @cached_property
    def erc(self) -> dict:
        return kicad.erc(self.sch)

    @cached_property
    def sheets(self):
        """Layout of every schematic sheet (texts as KiCad draws them): see sheet_layout. Needs PyMuPDF."""
        from . import sheet_layout
        return sheet_layout.load(self.sch)

    @cached_property
    def drc(self) -> dict:
        return kicad.drc(self.pcb, schematic_parity=self.has_sch)

    @cached_property
    def pro_settings(self) -> dict:
        if not self.pro.exists():
            return {}
        with open(self.pro, encoding="utf-8") as f:
            return json.load(f)

    # -- domains ---------------------------------------------------------------------------------------------
    def detect_domains(self) -> List[str]:
        found = list(cfgmod.DEFAULT_DOMAINS)
        if self.has_sch:
            n = self.netlist
            if any(MCU_PATTERN.search(f"{c.value} {c.part} {c.lib}") or c.lib.startswith("MCU_")
                   for c in n.components.values()):
                found.append("mcu-digital")
            volts = [nl.rail_voltage(x) or 0 for x in n.nets]
            tubes = any(TUBE.search(f"{c.value} {c.lib} {c.footprint}") for c in n.components.values())
            if tubes or max(volts, default=0) > 60 or self.config.hv:
                found.append("hv-tubes")
            if any(AUDIO_PARTS.search(f"{c.value} {c.part} {c.lib} {c.footprint}") for c in n.components.values()) \
                    or AUDIO_WORDS.search(self.sch_words()):
                found.append("analog-audio")
            if "mcu-digital" in found and "analog-audio" in found:
                found.append("mixed-signal")
        elif self.has_pcb:
            fps = self.board.footprints.values()
            nets = {pd.net for f in fps for pd in f.pads}
            text = " ".join(f"{f.value} {f.fpid}" for f in fps)
            if MCU_PATTERN.search(text):
                found.append("mcu-digital")
            if TUBE.search(text) or max((nl.rail_voltage(x) or 0 for x in nets), default=0) > 60 or self.config.hv:
                found.append("hv-tubes")
        found.append("fab-assembly")
        return [d for d in cfgmod.DOMAINS if d in found]

    def sch_words(self) -> str:
        """Title block and free text of the schematic sheets (for domain detection)."""
        out = []
        for f in sorted(self.sch.parent.glob("*.kicad_sch")):
            try:
                t = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            out += re.findall(r'\((?:title|comment \d+|text) "((?:[^"\\]|\\.)*)"', t)
        return " ".join(out)

    @cached_property
    def domains(self) -> List[str]:
        return self.config.domains or self.detect_domains()
