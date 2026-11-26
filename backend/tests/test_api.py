"""Tests d'intégration sans API payante : les vraies API sont mockées."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.db import Base, get_db
from app.duffel import Duffel
from app import main


@pytest.fixture
def client(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    engine.dispose()


def register(c):
    r = c.post(
        "/api/auth/register",
        json={
            "email": "testing@example.com",
            "password": "S3cur3Pass!",
            "full_name": "Amina Test",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def csrf(c):
    return {"X-CSRF-Token": c.cookies.get("bf_csrf") or ""}


def accept(c, book=False, saved=False):
    return c.post(
        "/api/consent",
        json={
            "allow_search": True,
            "allow_book": book,
            "allow_saved_payment": saved,
            "payment_limit_minor": 30000 if saved else 0,
            "payment_currency": "EUR",
            "agree_contract": True,
        },
        headers=csrf(c),
    )


def test_registration_login_profile_and_logout(client):
    assert client.get("/api/auth/me").status_code == 401
    register(client)
    assert client.get("/api/auth/me").json()["email"] == "testing@example.com"
    assert (
        client.put("/api/profile", json={"full_name": "Amina Nouvelle"}).status_code
        == 403
    )
    r = client.put(
        "/api/profile",
        json={"full_name": "Amina Nouvelle", "home_airport": "CMN"},
        headers=csrf(client),
    )
    assert r.status_code == 200, r.text
    assert r.json()["home_airport"] == "CMN"
    assert client.post("/api/auth/logout", headers=csrf(client)).status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "testing@example.com", "password": "wrong"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "testing@example.com", "password": "S3cur3Pass!"},
        ).status_code
        == 200
    )


def test_contract_and_travelers(client):
    register(client)
    assert (
        client.post(
            "/api/consent",
            json={
                "allow_search": True,
                "allow_book": False,
                "allow_saved_payment": False,
                "agree_contract": False,
            },
            headers=csrf(client),
        ).status_code
        == 422
    )
    assert accept(client).status_code == 200
    assert client.get("/api/consent").json()["allow_search"] is True
    data = {
        "given_name": "Amina",
        "family_name": "El Idrissi",
        "born_on": "1999-03-04",
        "gender": "f",
        "email": "amina@example.com",
        "phone_number": "+212612345678",
    }
    assert (
        client.post(
            "/api/travelers",
            json={**data, "passport_number": "SECRET"},
            headers=csrf(client),
        ).status_code
        == 422
    )
    r = client.post("/api/travelers", json=data, headers=csrf(client))
    assert r.status_code == 201, r.text
    assert "passport_number" not in r.json()
    assert len(client.get("/api/travelers").json()) == 1
    assert (
        client.delete(
            "/api/travelers/" + r.json()["id"], headers=csrf(client)
        ).status_code
        == 200
    )
    assert client.post("/api/consent/revoke", headers=csrf(client)).status_code == 200
    assert client.get("/api/consent").json() is None


def test_book_without_authorization_is_blocked(client):
    register(client)
    r = client.post(
        "/api/bookings/checkout",
        json={
            "offer_id": "off_abc123",
            "travelers": ["traveler"],
            "confirm_purchase": False,
            "accepted_terms": True,
        },
        headers=csrf(client),
    )
    assert r.status_code == 422
    r = client.post(
        "/api/bookings/checkout",
        json={
            "offer_id": "off_abc123",
            "travelers": ["traveler"],
            "confirm_purchase": True,
            "accepted_terms": True,
        },
        headers=csrf(client),
    )
    assert r.status_code == 503  # Gate disabled by default: no accidental charge.


def test_flight_search_requires_contract_and_uses_duffel_mock(client, monkeypatch):
    register(client)
    payload = {
        "origin": "Casablanca",
        "destination": "Paris",
        "departure_date": "2027-05-01",
        "adults": 1,
    }
    assert (
        client.post(
            "/api/flights/search", json=payload, headers=csrf(client)
        ).status_code
        == 403
    )
    accept(client)

    async def mocked(self, db, user_id, request):
        assert request.destination == "Paris"
        return [
            {
                "kind": "flight",
                "id": "off_example",
                "amount": "155.00",
                "currency": "EUR",
            }
        ]

    monkeypatch.setattr(Duffel, "search_flights", mocked)
    r = client.post("/api/flights/search", json=payload, headers=csrf(client))
    assert r.status_code == 200 and r.json()["results"][0]["amount"] == "155.00"


def test_chat_history_and_context(client, monkeypatch):
    register(client)
    accept(client)
    calls = []

    async def mocked(db, user, plan, previous, message):
        calls.append(previous)
        return "Je peux rechercher les vols. Quelle date préfères-tu ?", []

    monkeypatch.setattr(main, "plan_turn", mocked)
    r = client.post(
        "/api/chat", json={"message": "Je veux aller à Paris"}, headers=csrf(client)
    )
    assert r.status_code == 200, r.text
    id = r.json()["conversation_id"]
    r = client.post(
        "/api/chat",
        json={"conversation_id": id, "message": "Au mois de mai"},
        headers=csrf(client),
    )
    assert r.status_code == 200
    assert len(calls[1]) == 2
    history = client.get("/api/conversations/" + id).json()["messages"]
    assert len(history) == 4


def test_money_minor_and_webhook_signature():
    from app.payments import amount_minor
    from app.stripe_gateway import Webhook, SignatureVerificationError
    import hmac, hashlib, json, time

    assert amount_minor("120.50", "EUR") == 12050
    assert amount_minor("120.50", "JPY") == 121
    assert amount_minor("1.234", "KWD") == 1234
    data = json.dumps({"id": "evt_test", "type": "test"}).encode()
    stamp = int(time.time())
    sig = hmac.new(
        b"whsec_secret", f"{stamp}.".encode() + data, hashlib.sha256
    ).hexdigest()
    event = Webhook.construct_event(data, f"t={stamp},v1={sig}", "whsec_secret")
    assert event.id == "evt_test"
    with pytest.raises(SignatureVerificationError):
        Webhook.construct_event(data, f"t={stamp},v1=bad", "whsec_secret")


def test_flight_pdf_endpoint_is_private_and_based_on_duffel(client, monkeypatch):
    """The download route must reject visitors and return an actual PDF for owner."""
    assert client.get("/api/bookings/missing/ticket.pdf").status_code == 401
    user = register(client)
    from app.models import FlightOffer, Booking

    override_gen = app.dependency_overrides[get_db]()
    db = next(override_gen)
    try:
        db.add(
            FlightOffer(
                id="off_pdf",
                user_id=user["id"],
                offer_request_id="orq_pdf",
                amount="130.00",
                currency="EUR",
                payload_json="{}",
            )
        )
        booking = Booking(
            user_id=user["id"],
            offer_id="off_pdf",
            status="booked",
            amount_minor=13000,
            currency="EUR",
            passengers_json="[]",
            duffel_order_id="ord_pdf",
            booking_reference="PDFABC",
        )
        db.add(booking)
        db.commit()
        booking_id = booking.id
    finally:
        override_gen.close()

    async def fake_order(self, order_id):
        assert order_id == "ord_pdf"
        return {
            "id": order_id,
            "booking_reference": "PDFABC",
            "live_mode": False,
            "passengers": [
                {"id": "pas_pdf", "given_name": "Amina", "family_name": "Test"}
            ],
            "documents": [
                {
                    "type": "electronic_ticket",
                    "unique_identifier": "ETICKET-MOCK",
                    "passenger_ids": ["pas_pdf"],
                }
            ],
            "slices": [],
        }

    monkeypatch.setattr(Duffel, "get_order", fake_order)
    response = client.get(f"/api/bookings/{booking_id}/ticket.pdf")
    assert response.status_code == 200, response.text[:120]
    assert response.headers["content-type"] == "application/pdf"
    assert response.content[:4] == b"%PDF"
    assert client.post("/api/auth/logout", headers=csrf(client)).status_code == 200
    assert client.get(f"/api/bookings/{booking_id}/ticket.pdf").status_code == 401


def test_owned_trip_and_two_currency_budget(client):
    register(client)
    cid = client.post("/api/demo", headers=csrf(client)).json()["id"]
    p = client.get("/api/plans/" + cid).json()
    pack = p["packages"][0]
    choice = client.put(
        "/api/plans/" + cid + "/selection",
        headers=csrf(client),
        json={
            "revision": p["revision"],
            "flight": pack["flight"],
            "hotel": pack["hotel"],
        },
    )
    assert choice.json()["totals"] == {"EUR": "810"}
    assert (
        client.put(
            "/api/plans/" + cid + "/selection",
            headers=csrf(client),
            json={"revision": p["revision"], "flight": None},
        ).status_code
        == 409
    )
    zipfile = client.get("/api/plans/" + cid + "/documents.zip")
    assert zipfile.content.startswith(b"PK")
    client.post("/api/auth/logout", headers=csrf(client))
    client.post(
        "/api/auth/register",
        json={
            "email": "other@example.org",
            "full_name": "Other Test",
            "password": "SecurePassword123",
        },
    )
    assert client.get("/api/plans/" + cid).status_code == 404
    assert client.get("/api/plans/" + cid + "/documents.zip").status_code == 404
    assert (
        client.post("/api/plans/" + cid + "/favorite", headers=csrf(client)).status_code
        == 404
    )


def test_strict_origin_and_admin(client):
    register(client)
    h = csrf(client)
    assert (
        client.put(
            "/api/profile",
            headers={**h, "Origin": "https://unexpected.invalid"},
            json={"full_name": "Test Name"},
        ).status_code
        == 403
    )
    from app.config import get_settings

    assert (
        client.put(
            "/api/profile",
            headers={**h, "Origin": get_settings().FRONTEND_ORIGIN},
            json={"full_name": "Test Name"},
        ).status_code
        == 200
    )
    assert client.get("/api/admin/diagnostics").status_code == 403
    assert client.post("/api/admin/check-providers", headers=h).status_code == 403


def test_privacy_and_reset(client, monkeypatch):
    u = register(client)
    assert (
        client.put(
            "/api/preferences",
            headers=csrf(client),
            json={"remember": True, "style": "spa", "currency": "EUR"},
        ).status_code
        == 200
    )
    assert (
        client.get("/api/account/export").json()["profile"]["preferences"]["dna"][
            "style"
        ]
        == "spa"
    )
    assert (
        client.put(
            "/api/preferences", headers=csrf(client), json={"remember": False}
        ).json()["dna"]
        == {}
    )
    from app.models import AccountToken, now
    from datetime import timedelta
    from hashlib import sha256

    raw = "password-reset-unit-test-fixture-valid"
    gen = app.dependency_overrides[get_db]()
    with next(gen) as db:
        db.add(
            AccountToken(
                digest=sha256(raw.encode()).hexdigest(),
                user_id=u["id"],
                expires_at=now() + timedelta(minutes=5),
            )
        )
        db.commit()
    gen.close()
    change = {"token": raw, "password": "ChangedLongPassword1"}
    assert client.post("/api/auth/reset", json=change).status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/reset", json=change).status_code == 400
    assert (
        client.post(
            "/api/auth/login",
            json={"email": u["email"], "password": change["password"]},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/account/delete",
            headers=csrf(client),
            json={"password": change["password"]},
        ).status_code
        == 200
    )


def test_duffel_webhook_signed_idempotent(client, monkeypatch):
    import time, hmac, hashlib, json
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "DUFFEL_WEBHOOK_SECRET", "testing-signatures")
    event = json.dumps({"id": "evt_local_unique", "type": "ping", "data": {}}).encode()
    stamp = str(int(time.time()))
    sig = hmac.new(
        b"testing-signatures", stamp.encode() + b"." + event, hashlib.sha256
    ).hexdigest()
    assert client.post("/api/duffel/webhook", content=event).status_code == 400
    for _ in range(2):
        assert (
            client.post(
                "/api/duffel/webhook",
                content=event,
                headers={"x-duffel-signature": f"t={stamp},v1={sig}"},
            ).status_code
            == 200
        )
