"""One test per problem found in the Phase 1 audit, named by its ID."""

from datetime import date

import pytest
from .conftest import POSTGRES

API = "/api/v1"


async def company(client, name="Acme"):
    response = await client.post(f"{API}/companies", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_p01_a_mistyped_year_is_refused(client):
    cid = await company(client)
    for day in ("0025-01-01", "1900-01-01"):
        response = await client.post(f"{API}/companies/{cid}/cashflows",
                                     json={"kind": "investment", "amount": 1, "on_date": day})
        assert response.status_code == 422, day
    assert (await client.get(f"{API}/portfolio")).status_code == 200


def test_p01_returns_maths_survives_rows_saved_before_the_date_limit():
    from app.engine.analytics import xirr

    assert xirr([(date(1, 1, 1), -100.0), (date(2026, 1, 1), 200.0)]) is None


async def test_p01_a_wrong_cash_flow_can_be_removed_and_rebooked(client):
    cid = await company(client)
    url = f"{API}/companies/{cid}/cashflows"
    body = {"kind": "investment", "amount": 5, "on_date": "2025-01-01", "reference": "wire-1"}
    flow = (await client.post(url, json=body)).json()["id"]
    assert (await client.delete(f"{url}/{flow}")).status_code == 204
    assert (await client.get(url)).json()["flows"] == []
    assert (await client.post(url, json=body)).status_code == 201


async def test_p02_absurd_amounts_are_refused(client):
    cid = await company(client)
    response = await client.post(f"{API}/deals", json={"company_id": cid, "amount": 1e308})
    assert response.status_code == 422
    response = await client.post(f"{API}/companies/{cid}/cashflows",
                                 json={"kind": "investment", "amount": 1e308, "on_date": "2025-01-01"})
    assert response.status_code == 422
    response = await client.post(f"{API}/companies/{cid}/metrics",
                                 json={"name": "arr", "value": 1e308, "as_of": "2025-01-01"})
    assert response.status_code == 422


@pytest.mark.skipif(not POSTGRES, reason="only PostgreSQL refuses NUL bytes")
async def test_p04_a_nul_byte_is_refused_not_a_server_error(client):
    response = await client.post(f"{API}/companies", json={"name": "bad\u0000name"})
    assert response.status_code == 422, response.text


async def test_p14_gross_margin_over_100_percent_is_refused(client):
    cid = await company(client)
    url = f"{API}/companies/{cid}/metrics"
    assert (await client.post(url, json={"name": "gross_margin", "value": 5000, "as_of": "2025-01-01"})
            ).status_code == 422
    link = (await client.post(f"{API}/companies/{cid}/report-link")).json()["path"].split("token=")[1]
    response = await client.post(f"{API}/report",
                                 json={"token": link, "as_of": "2025-01-01", "values": {"gross_margin": 5000}})
    assert response.status_code == 422


async def test_p15_thesis_entries_have_a_length_limit(client):
    assert (await client.put(f"{API}/firm/thesis", json={"sectors": ["x" * 100_000]})).status_code == 422
