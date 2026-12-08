"""Project configuration (``krb.toml``) and profiles."""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    try:
        import tomli as tomllib
    except ImportError:  # only needed when a krb.toml or a profile is read
        tomllib = None


def _toml(path: Path) -> dict:
    if tomllib is None:
        raise RuntimeError(f"reading {path.name} needs 'tomli' on Python < 3.11: pip install tomli")
    with open(path, "rb") as f:
        return tomllib.load(f)

DOMAINS = ["core", "power", "analog-audio", "hv-tubes", "mcu-digital", "mixed-signal", "fab-assembly"]
LEVELS = ["required", "recommended", "preference"]
DEFAULT_DOMAINS = ["core", "power"]

PACKAGE_DIR = Path(__file__).resolve().parent


def data_dir(name: str) -> Path:
    """rules/ and profiles/: inside the installed package, or at the repo root during development."""
    inside = PACKAGE_DIR / "data" / name
    if inside.exists():
        return inside
    return PACKAGE_DIR.parent.parent / name


@dataclass
class Config:
    domains: Optional[List[str]] = None      # None = auto-detect
    profile: Optional[str] = None
    levels: List[str] = field(default_factory=lambda: ["required", "recommended"])
    checks: Dict[str, Any] = field(default_factory=dict)    # "RULE-ID" = "off" | "error" | "warning" | {..params..}
    refs_range: Optional[List[int]] = None
    params: Dict[str, Any] = field(default_factory=dict)    # [params] free-form, per-check thresholds
    hv: Dict[str, float] = field(default_factory=dict)      # net name -> working voltage (V)
    assembly: Dict[str, Any] = field(default_factory=dict)
    bom: Dict[str, Any] = field(default_factory=dict)
    preferences: List[str] = field(default_factory=list)   # preference rules switched on (profile + krb.toml)
    all_preferences: bool = False
    schematic: Optional[str] = None             # when the board's schematic has another name
    source: Optional[Path] = None
    profile_data: Dict[str, Any] = field(default_factory=dict)

    def rule_setting(self, rule_id: str):
        s = self.checks.get(rule_id)
        if s is None:
            s = self.profile_data.get("checks", {}).get(rule_id)
        return s

    def param(self, key: str, default=None):
        if key in self.params:
            return self.params[key]
        return self.profile_data.get("params", {}).get(key, default)


def load_profile(name: str, project_dir: Optional[Path] = None) -> Dict[str, Any]:
    for base in ([project_dir] if project_dir else []) + [data_dir("profiles")]:
        p = Path(base) / f"{name}.toml"
        if p.exists():
            return _toml(p)
    raise FileNotFoundError(f"profile '{name}' not found (looked in the project folder and in the built-in profiles)")


def load(project_dir: Path) -> Config:
    path = None
    for name in ("krb.toml", ".krb.toml"):
        if (project_dir / name).exists():
            path = project_dir / name
            break
    if path is None:
        return Config()
    d = _toml(path)
    unknown = [x for x in d.get("domains", []) if x not in DOMAINS]
    if unknown:
        raise ValueError(f"{path.name}: unknown domain(s) {unknown}; valid: {DOMAINS}")
    cfg = Config(domains=d.get("domains"), profile=d.get("profile"), checks=d.get("checks", {}),
                 refs_range=d.get("refs", {}).get("range"), params=d.get("params", {}), hv=d.get("hv", {}).get("nets", {}),
                 assembly=d.get("assembly", {}), bom=d.get("bom", {}), schematic=d.get("schematic"),
                 source=path)
    if "levels" in d:
        cfg.levels = d["levels"]
    if cfg.profile:
        cfg.profile_data = load_profile(cfg.profile, project_dir)
    cfg.preferences = list(cfg.profile_data.get("prefer", [])) + list(d.get("prefer", []))
    return cfg


TEMPLATE = """# kicad-rulebook project settings. Everything is optional.
# Domains that apply to this board (omit to auto-detect: core + power + whatever is found).
# core, power, analog-audio, hv-tubes, mcu-digital, mixed-signal, fab-assembly
domains = {domains}

# Only if the schematic is not <project>.kicad_sch (e.g. two boards drawn from one schematic):
# schematic = "main.kicad_sch"

# Preference profile: style choices are off unless a profile (or `prefer`) turns them on.
# Built-in profiles: example-studio, minimal.
# profile = "example-studio"
# prefer = ["SCH-006"]          # extra preference rules to check

[refs]
# Reference numbers allowed for new parts (e.g. in a clone that keeps the original references).
# range = [640, 699]

[checks]
# Turn a rule off, or change its severity:
# "AUD-013" = "off"
# "PWR-001" = "warning"

[params]
# decoupling_max_mm = 6.0      # PWR-001 on the PCB: cap-to-pin distance
# crystal_max_mm = 10.0        # MCU-001
# guard_mm = 1.5               # PCB-016

[hv.nets]
# Working voltage per net, for hv-tubes clearance checks (IPC-2221B):
# "B+" = 300
# "HEATER" = 60

[assembly]
# title = "My board"
# language = "en"             # en | es
# notes = {{ "R1 R2" = "0.1 %: do not mix with 1 %" }}
"""
