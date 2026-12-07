import asyncio
import json
import httpx
import pytest
from fastapi import HTTPException
from app import local_model as lm
from app.planning import packages, matches
from app import planning
from app import financial, payments
from app.models import Booking
from app.schemas import FlightSearchIn
from pydantic import ValidationError
from types import SimpleNamespace


def test_model_fallback_and_local_only(monkeypatch):
    calls = []
    factory = httpx.AsyncClient

    def response(request):
        body = json.loads(request.content)
        calls.append(str(request.url))
        if "response_format" in body:
            return httpx.Response(422)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                dict(
                                    action="plan",
                                    patch={"destination": "Istanbul"},
                                    reply="Quelles dates ?",
                                )
                            )
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(
        lm.httpx,
        "AsyncClient",
        lambda **opts: factory(transport=httpx.MockTransport(response), **opts),
    )
    result = asyncio.run(lm.interpret([], "Istanbul", {}, {}))
    assert result.patch.destination == "Istanbul" and len(calls) == 2
    assert all("127.0.0.1:1235" in x for x in calls)


def test_model_invalid_output_action(monkeypatch):
    factory = httpx.AsyncClient

    def reply(request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"action":"purchase","reply":"confirmed","patch":{}}'
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(
        lm.httpx,
        "AsyncClient",
        lambda **opts: factory(transport=httpx.MockTransport(reply), **opts),
    )
    with pytest.raises(HTTPException) as err:
        asyncio.run(lm.interpret([], "Réserve", {}, {}))
    assert err.value.status_code == 502


def test_diagnostics_visible_vs_loaded(monkeypatch):
    factory = httpx.AsyncClient

    def reply(request):
        if request.url.path.startswith("/api/"):
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"key": lm.get_settings().BIONIC_MODEL, "loaded_instances": []}
                    ]
                },
            )
        return httpx.Response(
            200, json={"data": [{"id": lm.get_settings().BIONIC_MODEL}]}
        )

    monkeypatch.setattr(
        lm.httpx,
        "AsyncClient",
        lambda **opts: factory(transport=httpx.MockTransport(reply), **opts),
    )
    r = asyncio.run(lm.probe())
    assert r["available"] is True and not r["loaded"]


def test_different_currencies_not_added_and_amenities_grounded():
    flights = [
        {
            "id": "f",
            "amount": "320",
            "currency": "USD",
            "slices": [dict(carrier="A", duration="PT2H", stops=0)],
        }
    ]
    hotels = [
        {
            "id": "h",
            "name": "H",
            "amount": "400",
            "currency": "EUR",
            "amenities": ["Swimming pool"],
        }
    ]
    assert (
        packages(
            {"budget": 1500, "currency": "EUR"}, dict(flights=flights, hotels=hotels)
        )
        == []
    )
    assert matches(hotels[0], ["piscine", "petit déjeuner"]) == ["piscine"]


def test_hotel_change_keeps_flight_inventory_without_claiming_selection(monkeypatch):
    from datetime import date, timedelta

    start = (date.today() + timedelta(days=40)).isoformat()
    end = (date.today() + timedelta(days=47)).isoformat()
    criteria = dict(
        origin="Casablanca",
        destination="Paris",
        departure_date=start,
        return_date=end,
        adults=1,
        scope="both",
    )
    plan = SimpleNamespace(
        criteria=json.dumps(criteria),
        inventory=json.dumps({"flights": [{"id": "flight-1"}], "hotels": []}),
        selection="{}",
    )
    user = SimpleNamespace(id=1, preferences_json="{}")

    async def interpret(*_):
        return lm.Decision(
            action="replace_hotel",
            patch=lm.Changes(scope="hotels"),
            reply="Je conserve ce vol.",
        )

    async def search(*_):
        return [
            dict(id="expensive", name="A", address="Paris", amount="220", currency="EUR"),
            dict(id="cheap", name="B", address="Paris", amount="120", currency="EUR"),
        ]

    monkeypatch.setattr(planning, "interpret", interpret)
    monkeypatch.setattr(planning, "search_hotels", search)
    reply, cards = asyncio.run(planning.plan_turn(None, user, plan, [], "Un hôtel moins cher"))
    assert "Aucun vol n’est encore sélectionné" in reply
    assert "Le vol sélectionné est conservé" not in reply
    assert [row["id"] for row in cards] == ["cheap", "expensive"]
    assert json.loads(plan.inventory)["flights"][0]["id"] == "flight-1"


def test_mixed_payment_modes_rejected():
    config = SimpleNamespace(
        DUFFEL_MODE="test",
        DUFFEL_TOKEN="duffel_test_fixture",
        STRIPE_SECRET_KEY="sk_live_fixture",
        STRIPE_PUBLISHABLE_KEY="pk_test_fixture",
    )
    with pytest.raises(HTTPException):
        financial.check_modes(config)


def test_children_dates_validation():
    from datetime import date, timedelta

    with pytest.raises(ValidationError):
        FlightSearchIn(
            origin="CMN",
            destination="IST",
            departure_date=date.today() + timedelta(days=20),
            adults=1,
            child_ages=[0, 1],
        )


def test_checkout_claim_survives_repeated_submit(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.db import Base
    from app.models import User, CheckoutClaim

    engine = create_engine("sqlite:///" + str(tmp_path / "race.db"))
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(email="claim@example.test", password_hash="fixture")
        db.add(user)
        db.commit()
        uid = user.id

    def booking():
        return Booking(
            user_id=uid,
            offer_id="off_sample",
            amount_minor=2000,
            currency="EUR",
            passengers_json="[]",
        )

    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    barrier = Barrier(2)

    def attempt(_):
        with Session(engine) as db:
            barrier.wait()
            try:
                financial.claim_checkout(db, booking(), "off_sample")
                return "won"
            except HTTPException as error:
                return error.status_code

    with ThreadPoolExecutor(2) as pool:
        result = list(pool.map(attempt, range(2)))
    assert 409 in result and "won" in result
    with Session(engine) as db:
        assert db.query(Booking).count() == db.query(CheckoutClaim).count() == 1
    engine.dispose()


def test_accepted_provider_request_never_reposted(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.db import Base
    from app.models import User, FlightOffer, Consent
    from app.duffel import Duffel, DuffelError

    engine = create_engine("sqlite:///" + str(tmp_path / "unknown.db"))
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        u = User(email="pending@example.test", password_hash="fixture")
        db.add(u)
        db.flush()
        db.add(Consent(user_id=u.id, allow_search=True, allow_book=True))
        db.add(
            FlightOffer(
                id="off_test",
                offer_request_id="orq_test",
                user_id=u.id,
                amount="20",
                currency="EUR",
                payload_json="{}",
            )
        )
        b = Booking(
            user_id=u.id,
            offer_id="off_test",
            amount_minor=2000,
            currency="EUR",
            passengers_json="[]",
            stripe_payment_intent_id="pi_fixture",
        )
        db.add(b)
        db.commit()
        monkeypatch.setattr(payments, "stripe_enabled", lambda: None)
        monkeypatch.setattr(
            payments,
            "get_settings",
            lambda: SimpleNamespace(
                ENABLE_PAYMENT_CAPTURE=True, ENABLE_DUFFEL_ORDERS=True
            ),
        )
        monkeypatch.setattr(
            payments.stripe.PaymentIntent,
            "retrieve",
            lambda _: SimpleNamespace(
                id="pi_fixture",
                status="requires_capture",
                currency="eur",
                amount_capturable=2000,
            ),
        )
        calls = []

        async def pending(self, *args):
            calls.append(1)
            raise DuffelError("HTTP 202")

        monkeypatch.setattr(Duffel, "create_order", pending)
        asyncio.run(payments.reconcile_payment(db, b))
        asyncio.run(payments.reconcile_payment(db, b))
        assert (
            calls == [1] and b.status == "manual_review" and b.duffel_order_id is None
        )
    engine.dispose()
