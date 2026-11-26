"""BilikiFlight v2 - provider APIs mocked; no purchases or live keys involved."""

import asyncio
from types import SimpleNamespace
from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db import Base
from app.models import User, Traveler, Consent, StayBooking
from app import stays, stripe_gateway
from app.ticketing import flight_pdf, stay_pdf


def store(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'stays_test.db'}")
    Base.metadata.create_all(engine)
    db = Session(engine, expire_on_commit=False)
    user = User(
        email="hotel@example.test", password_hash="hash", full_name="Test Client"
    )
    db.add(user)
    db.commit()
    db.add(
        Consent(
            user_id=user.id,
            allow_search=True,
            allow_book=True,
            allow_saved_payment=True,
            payment_limit_minor=999999,
            payment_currency="EUR",
        )
    )
    t = Traveler(
        user_id=user.id,
        given_name="Amira",
        family_name="Test",
        born_on="1997-05-12",
        gender="f",
        email="amira@example.test",
        phone_number="+212612345678",
    )
    db.add(t)
    db.commit()
    return engine, db, user, t


def test_stripe_request_form_encoding(monkeypatch):
    content = {}

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, **kwargs):
            content.update(kwargs)
            return SimpleNamespace(status_code=200, json=lambda: {"id": "cus_mock"})

    monkeypatch.setattr(stripe_gateway.httpx, "Client", FakeClient)
    monkeypatch.setattr(stripe_gateway, "api_key", "sk_test_fake")
    response = stripe_gateway.Customer.create(
        email="test@example.com",
        metadata={"user_id": "test"},
        expand=["invoice_settings.default_payment_method"],
        idempotency_key="bf_test",
    )
    assert response.id == "cus_mock"
    assert "metadata%5Buser_id%5D=test" in content["content"]
    assert "expand%5B0%5D=invoice_settings.default_payment_method" in content["content"]
    assert content["headers"]["Idempotency-Key"] == "bf_test"
    assert content["headers"]["Content-Type"] == "application/x-www-form-urlencoded"


def test_stays_search_rates_quote_and_checkout(tmp_path, monkeypatch):
    engine, db, user, traveler = store(tmp_path)
    from app.config import Settings
    from app.schemas import HotelSearchIn
    from app import nuitee
    from nuitee_fixture import HotelService
    from datetime import timedelta
    from fastapi import HTTPException
    import pytest

    settings = Settings(
        _env_file=None,
        NUITEE_API_KEY="sandbox-example",
        DUFFEL_TOKEN="",
        STRIPE_SECRET_KEY="sk_test_mock",
        STRIPE_PUBLISHABLE_KEY="pk_test_mock",
        ENABLE_STAY_BOOKINGS=True,
        ENABLE_PAYMENT_CAPTURE=True,
    )
    monkeypatch.setattr(stays, "get_settings", lambda: settings)
    provider = HotelService()
    monkeypatch.setattr(nuitee, "request", provider.request)
    start = date.today() + timedelta(days=30)
    query = HotelSearchIn(
        city="Paris",
        check_in_date=start,
        check_out_date=start + timedelta(days=2),
        adults=1,
    )
    cards = asyncio.run(stays.search_hotels(db, user.id, query))
    assert cards[0]["name"] == "Maison Test" and not any(
        k.startswith("_") for k in cards[0]
    )
    with pytest.raises(HTTPException) as denied:
        asyncio.run(stays.fetch_rates(db, "other-user", cards[0]["id"]))
    assert denied.value.status_code == 404
    rates = asyncio.run(stays.fetch_rates(db, user.id, cards[0]["id"]))["rates"]
    quote = asyncio.run(stays.create_quote(db, user.id, rates[0]["id"]))
    assert quote["amount"] == "300" and quote["currency"] == "EUR"
    monkeypatch.setattr(stays, "stripe_enabled", lambda: None)
    monkeypatch.setattr(stays, "get_or_create_customer", lambda db, user: "cus_fake")
    monkeypatch.setattr(
        stays.stripe.PaymentIntent,
        "create",
        lambda **kwargs: SimpleNamespace(
            id="pi_hotel", status="requires_confirmation", client_secret="secret_fake"
        ),
    )
    monkeypatch.setattr(
        stays.stripe.PaymentIntent,
        "retrieve",
        lambda id: SimpleNamespace(
            id=id, status="requires_capture", amount_capturable=30000, currency="eur"
        ),
    )
    captures = []
    monkeypatch.setattr(
        stays.stripe.PaymentIntent,
        "capture",
        lambda id, **kw: (captures.append(id), SimpleNamespace(status="succeeded"))[1],
    )
    out = asyncio.run(
        stays.create_stay_checkout(db, user, quote["id"], [traveler.id], False)
    )
    booking = db.get(StayBooking, out["booking_id"])
    assert booking.status == "requires_action"
    asyncio.run(stays.reconcile_stay_payment(db, booking))
    assert booking.status == "booked"
    assert booking.booking_reference == "STAYREF"
    asyncio.run(stays.reconcile_stay_payment(db, booking))
    assert captures == ["pi_hotel"]
    assert stay_pdf(
        {
            "id": "bok_12345",
            "status": "confirmed",
            "reference": "STAYREF",
            "total_amount": "150.00",
            "total_currency": "EUR",
            "accommodation": {"name": "Hotel Demo"},
        },
        booking,
    ).startswith(b"%PDF")
    db.close()
    engine.dispose()


def test_flight_pdf_only_uses_real_eticket_identifier():
    order = {
        "id": "ord_mock",
        "booking_reference": "PNRTEST",
        "live_mode": False,
        "passengers": [{"id": "pas1", "given_name": "Amira", "family_name": "Test"}],
        "documents": [
            {
                "type": "electronic_ticket",
                "unique_identifier": "1234567890",
                "passenger_ids": ["pas1"],
            }
        ],
        "slices": [
            {
                "segments": [
                    {
                        "origin": {"iata_code": "CMN"},
                        "destination": {"iata_code": "LHR"},
                        "departing_at": "2027-01-10T09:00",
                        "arriving_at": "2027-01-10T13:00",
                    }
                ]
            }
        ],
    }
    booking = SimpleNamespace(
        duffel_order_id="ord_mock",
        booking_reference="PNRTEST",
        status="booked",
        currency="EUR",
    )
    pdf = flight_pdf(order, booking)
    assert pdf.startswith(b"%PDF") and len(pdf) > 1000
    order["documents"] = []
    pdf2 = flight_pdf(order, booking)
    assert pdf2.startswith(b"%PDF") and pdf != pdf2
