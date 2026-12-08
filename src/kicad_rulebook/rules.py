"""Rule cards: one markdown file per rule with a small front-matter block."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .config import data_dir


@dataclass
class Rule:
    id: str
    domain: str
    level: str
    title: str
    check: str = ""            # sch | pcb | bom | sch/pcb | "" (guidance only)
    since: str = ""
    sources: List[str] = field(default_factory=list)
    body: str = ""
    path: Optional[Path] = None

    @property
    def summary(self) -> str:
        return f"{self.id} [{self.domain}/{self.level}] {self.title}"


def _front(text: str):
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        return {}, text
    meta: Dict[str, object] = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        v = v.strip()
        if v.startswith(("[", '"')):
            try:
                meta[k.strip()] = json.loads(v)
                continue
            except ValueError:
                pass
        meta[k.strip()] = v.strip("\"'")
    return meta, m.group(2).strip()


def load_all(root: Optional[Path] = None) -> Dict[str, Rule]:
    root = root or data_dir("rules")
    out: Dict[str, Rule] = {}
    for p in sorted(root.glob("*/*.md")):
        if p.name.lower() == "readme.md":
            continue
        meta, body = _front(p.read_text(encoding="utf-8"))
        rid = str(meta.get("id", p.stem))
        out[rid] = Rule(id=rid, domain=str(meta.get("domain", p.parent.name)), level=str(meta.get("level", "recommended")),
                        title=str(meta.get("title", "")), check=str(meta.get("check", "")), since=str(meta.get("since", "")),
                        sources=list(meta.get("sources", [])) if isinstance(meta.get("sources"), list) else [],
                        body=body, path=p)
    return out


def find(rule_id: str) -> Optional[Rule]:
    rules = load_all()
    return rules.get(rule_id) or rules.get(rule_id.upper())


def automated() -> set:
    """Ids of rules with an automatic check (own checks plus ERC/DRC violations mapped to a rule)."""
    from .checks import load_checks
    from .checks.kicad_reports import DRC_RULE, ERC_RULE
    return {c.rule for c in load_checks().values()} | set(ERC_RULE.values()) | set(DRC_RULE.values())
