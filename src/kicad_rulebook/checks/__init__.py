"""Check registry and runner.

A check is a function ``fn(project) -> iterable of Finding`` registered with ``@check``. It carries the id of the rule
it enforces, the domain and level (copied from the rule card when present) and what it needs: ``sch`` (netlist),
``pcb`` (board file) or both. Checks whose inputs are missing are skipped and listed as such.
"""
from __future__ import annotations

import importlib
import traceback
from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Tuple

SEVERITY_OF_LEVEL = {"required": "error", "recommended": "warning", "preference": "info"}


@dataclass
class Finding:
    rule: str
    message: str
    refs: List[str] = field(default_factory=list)
    nets: List[str] = field(default_factory=list)
    where: Optional[Tuple[float, float]] = None    # PCB position in mm
    severity: str = ""                            # filled by the runner from the rule level unless set
    domain: str = ""
    level: str = ""

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v not in (None, [], "")}


@dataclass
class Check:
    rule: str
    domain: str
    level: str
    needs: Tuple[str, ...]
    fn: Callable
    title: str = ""


class Skip(Exception):
    """Raised by a check that cannot run here (a missing optional tool): listed as skipped, not as an error."""


REGISTRY: Dict[str, Check] = {}
_MODULES = ["core", "layout", "power", "analog_audio", "hv_tubes", "mcu_digital", "mixed_signal", "fab_assembly", "kicad_reports"]


def check(rule: str, domain: str, level: str, needs: Tuple[str, ...] = ("sch",), title: str = ""):
    def deco(fn):
        REGISTRY[rule + ":" + fn.__name__] = Check(rule, domain, level, tuple(needs), fn, title or (fn.__doc__ or "").strip())
        return fn
    return deco


def load_checks() -> Dict[str, Check]:
    for m in _MODULES:
        importlib.import_module(f"{__name__}.{m}")
    return REGISTRY


@dataclass
class Report:
    project: str
    domains: List[str]
    findings: List[Finding] = field(default_factory=list)
    ran: List[str] = field(default_factory=list)
    skipped: List[Tuple[str, str]] = field(default_factory=list)
    errors: List[Tuple[str, str]] = field(default_factory=list)
    detected: bool = False

    def count(self, sev: str) -> int:
        return sum(1 for f in self.findings if f.severity == sev)

    @property
    def ok(self) -> bool:
        return self.count("error") == 0 and not self.errors


def run(project, only: Optional[Iterable[str]] = None, with_kicad: bool = True) -> Report:
    from .. import rules as rulesmod
    cards = rulesmod.load_all()
    cfg = project.config
    rep = Report(project=project.name, domains=project.domains, detected=cfg.domains is None)
    only = {o.upper() for o in only} if only else None
    for key, c in sorted(load_checks().items()):
        card = cards.get(c.rule)
        domain = card.domain if card else c.domain
        level = card.level if card else c.level
        name = f"{c.rule} {c.fn.__name__}"
        if only and c.rule not in only and domain.upper() not in only:
            continue
        if c.domain == "kicad" and not with_kicad:
            continue
        if domain not in project.domains and c.domain != "kicad":
            continue
        setting = cfg.rule_setting(c.rule)
        if setting == "off":
            rep.skipped.append((name, "off in krb.toml"))
            continue
        if level == "preference":
            if not (cfg.all_preferences or c.rule in cfg.preferences or setting in ("error", "warning", "info", "on")):
                rep.skipped.append((name, "preference not enabled (profile or `prefer` in krb.toml)"))
                continue
        elif level not in cfg.levels and setting is None:
            rep.skipped.append((name, f"level {level} not enabled"))
            continue
        missing = [n for n in c.needs if (n == "sch" and not project.has_sch) or (n == "pcb" and not project.has_pcb)]
        if missing:
            rep.skipped.append((name, f"no {'/'.join(missing)} file"))
            continue
        try:
            found = list(c.fn(project) or [])
        except Skip as e:
            rep.skipped.append((name, str(e)))
            continue
        except Exception as e:  # a broken check must not hide the others
            rep.errors.append((name, f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}"))
            continue
        rep.ran.append(name)
        for f in found:
            f.rule = f.rule or c.rule
            f.domain = f.domain or domain
            f.level = f.level or level
            if isinstance(setting, str) and setting in ("error", "warning", "info"):
                f.severity = setting
            f.severity = f.severity or SEVERITY_OF_LEVEL.get(f.level, "warning")
            rep.findings.append(f)
    order = {"error": 0, "warning": 1, "info": 2}
    rep.findings.sort(key=lambda f: (order.get(f.severity, 3), f.rule, f.refs[:1]))
    return rep
