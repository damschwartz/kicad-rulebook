"""fab-assembly: data the BOM needs before ordering."""
from __future__ import annotations

from . import Finding, check
from ._util import is_nettie, is_testpoint, short

MPN_FIELDS = ("MPN", "Manufacturer Part Number", "Manufacturer_Part_Number", "MFR PN", "Mfr. No", "PartNumber",
              "DigiKey", "Digi-Key_PN", "DigiKey Part", "Mouser", "Mouser Part Number", "LCSC", "LCSC Part", "JLCPCB")


@check("FAB-004", "fab-assembly", "recommended")
def parts_without_mpn(p):
    """BOM lines with no manufacturer or distributor part number."""
    n = p.netlist
    miss = [c.ref for c in n.components.values()
            if not c.dnp and not c.exclude_from_bom and not is_testpoint(c) and not is_nettie(c)
            and c.prefix not in ("H", "MH", "FID", "LOGO", "G")
            and not c.field(*MPN_FIELDS)]
    if miss:
        yield Finding("", f"{len(miss)} part(s) without MPN/distributor field (needed for `krb price` and ordering): "
                          f"{short(miss)}", refs=miss, severity="info")
