"""One-way company import from a CRM. The hosts are fixed, so a user cannot point the server elsewhere."""

import httpx

MAX_COMPANIES = 2000
HUBSPOT = "https://api.hubapi.com/crm/v3/objects/companies"
AFFINITY = "https://api.affinity.co/v2/companies"


class CRMError(Exception):
    """The message is safe to show."""


async def _get(client: httpx.AsyncClient, url: str, token: str, **params) -> dict:
    try:
        response = await client.get(url, params=params or None, headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError:
        raise CRMError("The CRM could not be reached. Try again.") from None
    if response.status_code in (401, 403):
        raise CRMError("The CRM rejected the token. Check it and its permissions.")
    if response.status_code == 429:
        raise CRMError("The CRM is rate limiting requests. Try again in a few minutes.")
    if response.status_code != 200:
        raise CRMError(f"The CRM answered with an error ({response.status_code}).")
    return response.json()


def _website(domain: str | None) -> str | None:
    if not domain:
        return None
    return domain if domain.startswith(("http://", "https://")) else f"https://{domain}"


async def _hubspot(client, token: str):
    after, count = None, 0
    while count < MAX_COMPANIES:
        params = {"limit": 100, "properties": "name,domain,industry,description"}
        if after:
            params["after"] = after
        page = await _get(client, HUBSPOT, token, **params)
        for item in page.get("results", []):
            fields = item.get("properties") or {}
            count += 1
            yield {"name": fields.get("name"), "website": _website(fields.get("domain")),
                   "sector": (fields.get("industry") or "").replace("_", " ").title() or None,
                   "description": fields.get("description")}
        after = ((page.get("paging") or {}).get("next") or {}).get("after")
        if not after:
            return


async def _affinity(client, token: str):
    url, count, params = AFFINITY, 0, {"limit": 100}
    while url and count < MAX_COMPANIES:
        page = await _get(client, url, token, **params)
        for item in page.get("data", []):
            count += 1
            yield {"name": item.get("name"), "website": _website(item.get("domain")),
                   "sector": None, "description": None}
        url, params = (page.get("pagination") or {}).get("nextUrl"), {}
        if url and not url.startswith(f"{AFFINITY}?"):
            raise CRMError("The CRM sent an unexpected next-page address.")


PROVIDERS = {"hubspot": _hubspot, "affinity": _affinity}


async def fetch_companies(provider: str, token: str) -> list[dict]:
    async with httpx.AsyncClient(timeout=30) as client:
        return [company async for company in PROVIDERS[provider](client, token)]
