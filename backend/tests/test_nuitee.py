import asyncio
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException
from app import nuitee
from app.duffel import OrderRejected


def test_search_criteria_and_payable_fees():
    assert nuitee.destination("Istanbul") == {
        "cityName": "Istanbul",
        "countryCode": "TR",
    }
    assert nuitee.destination("Paris, US") == {"cityName": "Paris", "countryCode": "US"}
    assert nuitee.destination("CMN") == {"iataCode": "CMN"}
    assert nuitee.occupancies(3, 2, [5]) == [
        {"adults": 2, "children": [5]},
        {"adults": 1},
    ]
    fees = [
        {"amount": 5, "currency": "EUR", "included": True},
        {"amount": 2, "currency": "EUR", "included": False},
        {"amount": 3, "currency": "USD", "included": False},
    ]
    result = nuitee.rate_terms([{"retailRate": {"taxesAndFees": fees}}])
    assert result["due_at_accommodation_amount"] is None
    assert [c["description"] for c in result["conditions"]] == ["2 EUR", "3 USD"]
    assert not nuitee.prepaid([{"paymentTypes": ["PROPERTY_PAY"]}])


def test_http_contract_and_ambiguous_booking(monkeypatch):
    key = "private-test-key"
    settings = SimpleNamespace(NUITEE_API_KEY=key)
    monkeypatch.setattr(nuitee, "get_settings", lambda: settings)
    codes = iter([200, 200, 409, 410, 401])
    calls = []

    def respond(request):
        calls.append((str(request.url), request.headers["X-API-Key"]))
        return httpx.Response(next(codes), json={"data": []})

    client_class = httpx.AsyncClient
    monkeypatch.setattr(
        nuitee.httpx,
        "AsyncClient",
        lambda **kwargs: client_class(transport=httpx.MockTransport(respond), **kwargs),
    )
    asyncio.run(nuitee.request("POST", "/hotels/rates", data={}))
    asyncio.run(nuitee.request("GET", "/bookings/abc", booking_api=True))
    with pytest.raises(HTTPException):
        asyncio.run(nuitee.request("POST", "/rates/book", booking_api=True, data={}))
    with pytest.raises(OrderRejected):
        asyncio.run(nuitee.request("POST", "/rates/book", booking_api=True, data={}))
    with pytest.raises(HTTPException) as denied:
        asyncio.run(nuitee.request("POST", "/hotels/rates", data={}))
    assert "401" in denied.value.detail and key not in denied.value.detail
    assert calls == [
        (nuitee.SEARCH_URL + "/hotels/rates", key),
        (nuitee.BOOK_URL + "/bookings/abc", key),
        (nuitee.BOOK_URL + "/rates/book", key),
        (nuitee.BOOK_URL + "/rates/book", key),
        (nuitee.SEARCH_URL + "/hotels/rates", key),
    ]


def test_mismatched_modes(monkeypatch):
    async def production(*args, **kwargs):
        return {"data": [], "sandbox": False}

    monkeypatch.setattr(nuitee, "request", production)
    with pytest.raises(HTTPException):
        asyncio.run(nuitee.search_rates({}, "sandbox"))
    with pytest.raises(HTTPException):
        nuitee.check_payment_mode(
            SimpleNamespace(
                NUITEE_API_KEY="fixture",
                NUITEE_MODE="sandbox",
                STRIPE_SECRET_KEY="sk_live_fixture",
                STRIPE_PUBLISHABLE_KEY="pk_live_fixture",
            )
        )


def test_one_primary_contact_per_room(monkeypatch):
    sent = {}

    async def send(method, path, *, data, booking_api):
        sent.update(data)
        return {
            "data": {
                "bookingId": "ref",
                "status": "CONFIRMED",
                "price": 220,
                "currency": "EUR",
                "clientReference": data["clientReference"],
                "hotelConfirmationCode": "hotel-code",
            }
        }

    monkeypatch.setattr(nuitee, "request", send)
    record = asyncio.run(
        nuitee.book(
            SimpleNamespace(id="local-ref"),
            {"rooms": 2, "_prebook_id": "session"},
            {
                "email": "guest@example.test",
                "guests": [
                    {"given_name": n, "family_name": "Test"} for n in ("A", "B", "C")
                ],
            },
        )
    )
    assert [(g["occupancyNumber"], g["firstName"]) for g in sent["guests"]] == [
        (1, "A"),
        (2, "B"),
    ]
    assert record["reference"] == "hotel-code"
    assert record["metadata"]["bilikiflight_booking_id"] == "local-ref"
