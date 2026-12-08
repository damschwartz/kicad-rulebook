"""DigiKey Product Information API v4, 2-legged OAuth (client credentials).

Environment: DIGIKEY_CLIENT_ID, DIGIKEY_CLIENT_SECRET (required); DIGIKEY_SITE (US), DIGIKEY_LANGUAGE (en),
DIGIKEY_CURRENCY (USD) optional. See docs/purchasing-apis.md.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

from . import PartInfo, Supplier, cached

API = "https://api.digikey.com"


class DigiKey(Supplier):
    name = "digikey"
    env = ("DIGIKEY_CLIENT_ID", "DIGIKEY_CLIENT_SECRET")

    def __init__(self):
        self._token, self._exp = None, 0.0
        self.site = os.environ.get("DIGIKEY_SITE", "US")
        self.lang = os.environ.get("DIGIKEY_LANGUAGE", "en")
        self.currency = os.environ.get("DIGIKEY_CURRENCY", "USD")

    def _auth(self) -> str:
        if self._token and time.time() < self._exp - 30:
            return self._token
        data = urllib.parse.urlencode({"client_id": os.environ["DIGIKEY_CLIENT_ID"],
                                       "client_secret": os.environ["DIGIKEY_CLIENT_SECRET"],
                                       "grant_type": "client_credentials"}).encode()
        r = json.load(urllib.request.urlopen(urllib.request.Request(API + "/v1/oauth2/token", data=data), timeout=30))
        self._token, self._exp = r["access_token"], time.time() + int(r.get("expires_in", 600))
        return self._token

    def _request(self, method: str, path: str, body=None) -> dict:
        def fetch():
            headers = {"Authorization": "Bearer " + self._auth(), "X-DIGIKEY-Client-Id": os.environ["DIGIKEY_CLIENT_ID"],
                       "X-DIGIKEY-Locale-Site": self.site, "X-DIGIKEY-Locale-Language": self.lang,
                       "X-DIGIKEY-Locale-Currency": self.currency, "Content-Type": "application/json"}
            req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None,
                                         headers=headers, method=method)
            for i in range(4):
                try:
                    return json.load(urllib.request.urlopen(req, timeout=40))
                except urllib.error.HTTPError as e:
                    if e.code == 429:
                        time.sleep(5 * (i + 1))
                        continue
                    if e.code == 404:
                        return {"_404": True}
                    raise RuntimeError(f"DigiKey HTTP {e.code}") from None
            raise RuntimeError("DigiKey: rate limited")
        key = f"{method} {path} {json.dumps(body, sort_keys=True)} {self.site} {self.currency}"
        return cached(self.name, key, fetch)

    def details(self, pn: str) -> dict:
        return self._request("GET", "/products/v4/search/" + urllib.parse.quote(pn, safe="") + "/productdetails")

    def keyword(self, query: str, limit: int = 20) -> dict:
        return self._request("POST", "/products/v4/search/keyword", {"Keywords": query, "Limit": limit, "Offset": 0})

    def lookup(self, part_number: str) -> Optional[PartInfo]:
        r = self.details(part_number)
        p = r.get("Product")
        if not p:
            return None
        # the cut-tape / bulk variation that allows small quantities
        vs = sorted(p.get("ProductVariations") or [], key=lambda v: v.get("MinimumOrderQuantity") or 1e9)
        v = vs[0] if vs else {}
        breaks = [(b.get("BreakQuantity"), b.get("UnitPrice")) for b in (v.get("StandardPricing") or [])]
        return PartInfo(supplier=self.name, supplier_pn=v.get("DigiKeyProductNumber", ""),
                        mpn=p.get("ManufacturerProductNumber", ""), manufacturer=(p.get("Manufacturer") or {}).get("Name", ""),
                        description=(p.get("Description") or {}).get("ProductDescription", ""),
                        status=(p.get("ProductStatus") or {}).get("Status", ""), stock=p.get("QuantityAvailable"),
                        moq=v.get("MinimumOrderQuantity"), breaks=[b for b in breaks if b[0] is not None],
                        currency=self.currency, url=p.get("ProductUrl", ""),
                        params={x.get("ParameterText"): x.get("ValueText") for x in p.get("Parameters", [])})
