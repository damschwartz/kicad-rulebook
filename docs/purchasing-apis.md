# Distributor APIs: setup and what `krb` does with them

`krb price`, `krb search` and the MCP tools `price_bom` / `search_part` look parts up at distributors to check
**lifecycle status, stock, minimum order quantity, price breaks and lead pitch** before you order (rule FAB-004).

**Credentials are read from environment variables only.** They are never printed, logged, written to the cache or
put in a URL that is shown. Put them in your shell profile (e.g. `~/.zshrc`) or a secrets manager, never in the
repository or in `krb.toml` (rule FAB-006). `krb doctor` tells you which suppliers it can see.

Responses are cached for 6 hours in `~/.cache/kicad-rulebook` (or `$KRB_CACHE`), without secrets. Delete the folder
to force fresh data.

Quotas and portals change: the numbers below were right when written; check the provider's page.

| Supplier | Status in `krb` | Auth | Environment variables |
|---|---|---|---|
| DigiKey | supported | OAuth 2 client credentials (2-legged) | `DIGIKEY_CLIENT_ID`, `DIGIKEY_CLIENT_SECRET`; optional `DIGIKEY_SITE` (US), `DIGIKEY_LANGUAGE` (en), `DIGIKEY_CURRENCY` (USD) |
| Mouser | supported | API key | `MOUSER_API_KEY` |
| LCSC / JLCPCB | part numbers only | no open self-service API | – |
| Nexar (Octopart) | planned | OAuth 2 client credentials, GraphQL | `NEXAR_CLIENT_ID`, `NEXAR_CLIENT_SECRET` |
| Farnell / element14 | planned | API key | `ELEMENT14_API_KEY` |

## DigiKey (Product Information API v4)

1. Create an account at <https://developer.digikey.com>, then an **organization** and a **production app**.
2. In the app, enable **ProductInformation V4**. The OAuth callback URL is not used by the 2-legged flow (any
   https URL is accepted).
3. Copy the Client ID and Client Secret into your environment:
   ```sh
   export DIGIKEY_CLIENT_ID=...        # in ~/.zshrc or ~/.bashrc
   export DIGIKEY_CLIENT_SECRET=...
   export DIGIKEY_SITE=ES DIGIKEY_LANGUAGE=es DIGIKEY_CURRENCY=EUR   # optional: local site and currency
   ```
4. `krb doctor` → `supplier digikey: credentials found`.

How it works: `POST /v1/oauth2/token` with `grant_type=client_credentials` returns a token valid for a few minutes;
then `GET /products/v4/search/{part}/productdetails` returns the product with its **ProductVariations** (cut tape,
reel, Digi-Reel, bulk), each with its own MOQ and price breaks. `krb` picks the variation with the lowest MOQ, so
the MOQ flag means there is no small-quantity packaging at all. Keyword search (`/products/v4/search/keyword`) is
available in the client for finding substitutes.

Limits: a daily and per-minute quota per app (on the order of 1 000 requests/day). `krb` retries on HTTP 429 and
caches every answer.

## Mouser (Search API v1)

1. Sign in at mouser.com, open **API Hub** (<https://www.mouser.com/api-hub/>) and request a **Search API** key
   (the Cart/Order API key is a different one and is not needed).
2. `export MOUSER_API_KEY=...`

How it works: `POST /api/v1/search/partnumber?apiKey=...` with `{"SearchByPartRequest": {"mouserPartNumber": "<MPN or
Mouser number>", "partSearchOptions": "Exact"}}`. The answer carries `AvailabilityInStock`, `Min` (MOQ), `Mult`,
`PriceBreaks` (prices as localised strings, e.g. `"0,12 €"`, which `krb` parses) and `LifecycleStatus`.

Limits: about 30 calls per minute and 1 000 per day per key.

Ordering: Mouser's BOM tool imports a CSV. **Put the quantity in the first column**, otherwise it sets every
quantity to 1 or reads the references as part numbers (rule FAB-005). `krb bom -f mouser` writes
`Quantity, Mouser Part Number, Manufacturer Part Number, Customer Part Number`.

## LCSC and JLCPCB

There is no open self-service API: LCSC and JLCPCB grant API access to approved business accounts on request.
Without it:

- put the LCSC number (`C1525`…) in a symbol field named `LCSC`; `krb jlc` copies it to the JLC BOM;
- lines without an LCSC number go to JLC's BOM with the MPN in *Comment*, and JLC's matcher proposes a part:
  check every proposal (value, package, voltage) before confirming;
- check rotations in JLC's preview (rule FAB-003).

## Nexar / Octopart (planned)

One query covers many distributors. Register at <https://nexar.com>, create an app with the *Supply* scope, and
use client credentials against the GraphQL endpoint. The free tier has a small monthly part quota. Contributions
welcome: implement `suppliers/nexar.py` with the same `lookup()` interface.

## Adding a supplier

A supplier is a class in `src/kicad_rulebook/suppliers/` with `name`, `env` (the variables it needs) and
`lookup(part_number) -> PartInfo | None`. Use `suppliers.cached()` for HTTP calls. Never include the credentials in
exceptions or messages (Mouser's key travels in the URL, so its errors only show the status code).

## Creating the BOM

`krb bom` groups parts by value, footprint, MPN and manufacturer. Part numbers are read from symbol fields:

| Data | Field names recognised (case-insensitive) |
|---|---|
| Manufacturer part number | `MPN`, `Manufacturer Part Number`, `Manufacturer_Part_Number`, `MFR PN`, `PartNumber` |
| Manufacturer | `Manufacturer`, `MFR`, `Mfr` |
| DigiKey | `DigiKey`, `Digi-Key_PN`, `DigiKey Part`, `DigiKey_PN` |
| Mouser | `Mouser`, `Mouser Part Number`, `Mouser_PN` |
| LCSC / JLC | `LCSC`, `LCSC Part`, `LCSC Part #`, `JLCPCB` |

Parts marked *DNP* or *Exclude from BOM* are left out; mounting holes, fiducials, logos, test points and net ties
too. `-n` multiplies quantities by the number of boards.
