"""Distributor clients with one interface: ``lookup(part_number) -> PartInfo | None``.

Every supplier is optional: it is enabled only when its credentials are in the environment. Credentials are read
from environment variables only, never printed, logged or written to disk. Responses are cached (without secrets)
in ``~/.cache/kicad-rulebook`` (or ``$KRB_CACHE``) for six hours.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

CACHE_TTL = 6 * 3600


def cache_dir() -> Path:
    d = Path(os.environ.get("KRB_CACHE") or Path.home() / ".cache" / "kicad-rulebook")
    d.mkdir(parents=True, exist_ok=True)
    return d


def cached(supplier: str, key: str, fetch):
    f = cache_dir() / f"{supplier}-{hashlib.sha1(key.encode()).hexdigest()}.json"
    if f.exists() and time.time() - f.stat().st_mtime < CACHE_TTL:
        with open(f, encoding="utf-8") as fh:
            return json.load(fh)
    data = fetch()
    with open(f, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    return data


@dataclass
class PartInfo:
    supplier: str
    supplier_pn: str
    mpn: str
    manufacturer: str = ""
    description: str = ""
    status: str = ""                 # Active, NRND, Obsolete, Last Time Buy...
    stock: Optional[int] = None
    moq: Optional[int] = None
    breaks: List[Tuple[int, float]] = field(default_factory=list)
    currency: str = ""
    url: str = ""
    params: Dict[str, str] = field(default_factory=dict)

    def unit_price(self, qty: int) -> Optional[float]:
        price = None
        for q, p in sorted(self.breaks):
            if qty >= q:
                price = p
        return price if price is not None else (self.breaks[0][1] if self.breaks else None)

    @property
    def risky_status(self) -> bool:
        s = self.status.lower()
        return any(w in s for w in ("obsolete", "not recommended", "nrnd", "last time", "discontinued", "eol"))

    def to_dict(self):
        return asdict(self)


class Supplier:
    name = "base"
    env: Tuple[str, ...] = ()

    @classmethod
    def available(cls) -> bool:
        return all(os.environ.get(e) for e in cls.env)

    def lookup(self, part_number: str) -> Optional[PartInfo]:
        raise NotImplementedError


def enabled(names: Optional[List[str]] = None) -> List[Supplier]:
    from .digikey import DigiKey
    from .mouser import Mouser
    out = []
    for cls in (DigiKey, Mouser):
        if (names is None or cls.name in names) and cls.available():
            out.append(cls())
    return out


def status() -> Dict[str, bool]:
    from .digikey import DigiKey
    from .mouser import Mouser
    return {c.name: c.available() for c in (DigiKey, Mouser)}
