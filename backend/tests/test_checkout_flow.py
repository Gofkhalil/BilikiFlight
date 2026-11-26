"""Chaîne de réservation simulée : aucun débit ni commande réelle lors des tests."""

import asyncio
from types import SimpleNamespace
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db import Base
from app.models import User, Consent, FlightOffer, Traveler, Booking
from app import payments
from app.duffel import Duffel


def test_checkout_then_authorization_ticket_and_capture(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'checkout.db'}")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        u = User(
            email="testcheckout@example.org", password_hash="fixture", full_name="Amina"
        )
        db.add(u)
        db.commit()
        t = Traveler(
            user_id=u.id,
            given_name="Amina",
            family_name="Test",
            born_on="1990-01-01",
            gender="f",
            email=u.email,
            phone_number="+212600000000",
        )
        db.add(t)
        db.add(
            Consent(
                user_id=u.id,
                allow_search=True,
                allow_book=True,
                allow_saved_payment=False,
            )
        )
        db.add(
            FlightOffer(
                id="off_12345",
                user_id=u.id,
                offer_request_id="orq_123",
                amount="222.30",
                currency="EUR",
                payload_json="{}",
                passengers_json='["pas_test"]',
            )
        )
        db.commit()
        fake_settings = SimpleNamespace(
            DUFFEL_MODE="test",
            DUFFEL_TOKEN="duffel_test_fixture",
            STRIPE_SECRET_KEY="sk_test_fixture",
            STRIPE_PUBLISHABLE_KEY="pk_test_fixture",
            ENABLE_DUFFEL_ORDERS=True,
            ENABLE_PAYMENT_CAPTURE=True,
        )
        monkeypatch.setattr(payments, "get_settings", lambda: fake_settings)
        monkeypatch.setattr(payments, "stripe_enabled", lambda: None)
        monkeypatch.setattr(
            payments, "get_or_create_customer", lambda db, user: "cus_demo"
        )
        order_calls = []

        async def get_offer(self, offer_id):
            return {
                "id": offer_id,
                "total_amount": "222.30",
                "total_currency": "EUR",
                "passengers": [{"id": "pas_test"}],
                "expires_at": "2099-01-01T00:00:00Z",
            }

        async def create_order(
            self, offer_id, amount, currency, passengers, booking_id
        ):
            order_calls.append(booking_id)
            assert passengers[0]["given_name"] == "Amina"
            return {
                "id": "ord_test",
                "booking_reference": "TESTPNR",
                "total_amount": "222.30",
                "total_currency": "EUR",
            }

        monkeypatch.setattr(Duffel, "get_offer", get_offer)
        monkeypatch.setattr(Duffel, "create_order", create_order)
        monkeypatch.setattr(
            payments.stripe.PaymentIntent,
            "create",
            lambda **k: SimpleNamespace(
                id="pi_test",
                status="requires_confirmation",
                client_secret="pi_test_secret",
            ),
        )
        monkeypatch.setattr(
            payments.stripe.PaymentIntent,
            "retrieve",
            lambda id: SimpleNamespace(
                id="pi_test",
                status="requires_capture",
                amount_capturable=22230,
                currency="eur",
            ),
        )
        captured = []
        monkeypatch.setattr(
            payments.stripe.PaymentIntent,
            "capture",
            lambda id, **k: (captured.append(id), SimpleNamespace(status="succeeded"))[
                1
            ],
        )
        out = asyncio.run(payments.create_checkout(db, u, "off_12345", [t.id], False))
        assert out["amount"] == "222.30"
        booking = db.get(Booking, out["booking_id"])
        assert booking.status == "requires_action"
        asyncio.run(payments.reconcile_payment(db, booking))
        assert booking.status == "booked"
        assert booking.booking_reference == "TESTPNR"
        assert captured == ["pi_test"]
        asyncio.run(payments.reconcile_payment(db, booking))
        assert order_calls == [booking.id]
        assert captured == ["pi_test"]
    engine.dispose()
