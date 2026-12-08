"""Mouser Search API v1 (API key). Environment: MOUSER_API_KEY. See docs/purchasing-apis.md."""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Optional

from . import PartInfo, Supplier, cached

API = "https://api.mouser.com/api/v1/search/partnumber"


def _price(text: str) -> Optional[float]:
    t = re.sub(r"[^\d,.]", "", text or "")
    if not t:
        return None
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    else:
        t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


class Mouser(Supplier):
    name = "mouser"
    env = ("MOUSER_API_KEY",)

    def _search(self, pn: str) -> dict:
        def fetch():
            body = {"SearchByPartRequest": {"mouserPartNumber": pn, "partSearchOptions": "Exact"}}
            req = urllib.request.Request(API + "?apiKey=" + os.environ["MOUSER_API_KEY"], data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json", "Accept": "application/json"},
                                         method="POST")
            try:
                r = json.load(urllib.request.urlopen(req, timeout=40))
            except urllib.error.HTTPError as e:
                raise RuntimeError(f"Mouser HTTP {e.code}") from None  # never echo the URL: it holds the key
            errors = r.get("Errors") or []
            if errors:                                  # e.g. an invalid API key: say so, and do not cache it
                e = errors[0]
                raise RuntimeError(f"Mouser: {e.get('Message', 'error')} ({e.get('PropertyName') or e.get('Code', '')})")
            return r
        return cached(self.name, f"exact {pn}", fetch)

    def lookup(self, part_number: str) -> Optional[PartInfo]:
        r = self._search(part_number)
        parts = ((r.get("SearchResults") or {}).get("Parts") or [])
        if not parts:
            return None
        p = parts[0]
        breaks = [(int(b.get("Quantity", 0)), _price(b.get("Price", ""))) for b in p.get("PriceBreaks") or []]
        stock = p.get("AvailabilityInStock")
        return PartInfo(supplier=self.name, supplier_pn=p.get("MouserPartNumber", ""), mpn=p.get("ManufacturerPartNumber", ""),
                        manufacturer=p.get("Manufacturer", ""), description=p.get("Description", ""),
                        status=p.get("LifecycleStatus") or "", stock=int(stock) if str(stock or "").isdigit() else None,
                        moq=int(p["Min"]) if str(p.get("Min", "")).isdigit() else None,
                        breaks=[b for b in breaks if b[1] is not None],
                        currency=(p.get("PriceBreaks") or [{}])[0].get("Currency", ""), url=p.get("ProductDetailUrl", ""))
