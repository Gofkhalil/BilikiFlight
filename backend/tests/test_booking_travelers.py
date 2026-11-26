import asyncio
import json
from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from app import nuitee, stays
from app.booking_travelers import resolve_travelers
from app.config import Settings
from app.models import User, StayBooking, StayQuote
from app.schemas import HotelSearchIn
from nuitee_fixture import HotelService
from test_api import client, csrf, register
from test_new_features import store


def test_inline_correction_merges_legacy_profile(client):
    register(client)
    known = {
        "full_name": "Nom affiché",
        "birth_date": "1994-01-01",
        "phone": "+212 6 12 34 56 78",
        "preferences": {
            "given_name": "Mohamed Khalil",
            "family_name": "Rafik",
            "currency": "MAD",
        },
    }
    result = client.put("/api/profile", json=known, headers=csrf(client)).json()
    assert result["booking_missing"] == {"hotel": [], "flight": ["gender"]}
    patch = "/api/profile/booking"
    assert client.patch(patch, json={"gender": "m"}).status_code == 403
    invalid = client.patch(
        patch, headers=csrf(client), json={"phone": "local", "gender": "m"}
    )
    assert invalid.status_code == 422
    assert client.get("/api/auth/me").json()["phone"] == known["phone"]
    result = client.patch(patch, headers=csrf(client), json={"gender": "m"}).json()
    assert result["booking_missing"] == {"hotel": [], "flight": []}
    assert result["preferences"] == known["preferences"]
    assert client.get("/api/travelers").json() == []


def test_personal_identity_and_explicit_selection(tmp_path):
    engine, db, user, companion = store(tmp_path)
    with db:
        with pytest.raises(HTTPException, match="Complétez votre profil"):
            resolve_travelers(db, user, [], 1, solo=True, service="flight")
        user.preferences_json = json.dumps(
            {"given_name": "Mohamed Khalil", "family_name": "Rafik"}
        )
        user.birth_date = "1997-03-02"
        user.phone = "+212 6-12-34-56-78"
        user.gender = "m"
        db.commit()
        (passenger,) = resolve_travelers(db, user, [], 1, solo=True, service="flight")
        assert (passenger.given_name, passenger.family_name) == (
            "Mohamed Khalil",
            "Rafik",
        )
        assert (passenger.email, passenger.phone_number) == (
            user.email,
            "+212612345678",
        )
        assert resolve_travelers(
            db, user, [companion.id], 1, solo=True, service="hotel"
        ) == [companion]
        for ids in ([], [companion.id], [companion.id, companion.id]):
            with pytest.raises(HTTPException) as invalid:
                resolve_travelers(db, user, ids, 2, solo=False, service="flight")
            assert invalid.value.status_code == 422
        other = User(email="other@example.test", password_hash="test")
        db.add(other)
        db.commit()
        with pytest.raises(HTTPException) as forbidden:
            resolve_travelers(db, other, [companion.id], 1, solo=True, service="flight")
        assert forbidden.value.status_code == 403
    engine.dispose()


@pytest.mark.parametrize("child_ages,legacy", [([], False), ([7], False), ([7], True)])
def test_hotel_checkout_checks_identity_before_payment(
    tmp_path, monkeypatch, child_ages, legacy
):
    engine, db, user, _ = store(tmp_path)
    settings = Settings(
        _env_file=None,
        NUITEE_API_KEY="sandbox-example",
        STRIPE_SECRET_KEY="sk_test_fixture",
        STRIPE_PUBLISHABLE_KEY="pk_test_fixture",
        ENABLE_STAY_BOOKINGS=True,
        ENABLE_PAYMENT_CAPTURE=True,
    )
    monkeypatch.setattr(stays, "get_settings", lambda: settings)
    monkeypatch.setattr(nuitee, "request", HotelService().request)
    monkeypatch.setattr(
        stays.stripe.PaymentIntent,
        "create",
        lambda **_: pytest.fail("Unexpected payment"),
    )
    with db:
        start = date.today() + timedelta(days=20)
        query = HotelSearchIn(
            city="Paris",
            check_in_date=start,
            check_out_date=start + timedelta(days=4),
            adults=1,
            child_ages=child_ages,
        )
        hotel = asyncio.run(stays.search_hotels(db, user.id, query))[0]
        rates = asyncio.run(stays.fetch_rates(db, user.id, hotel["id"]))
        quote = asyncio.run(stays.create_quote(db, user.id, rates["rates"][0]["id"]))
        assert len(quote["guests"]) == 1 + len(child_ages)
        if legacy:
            row = db.get(StayQuote, quote["id"])
            meta = json.loads(row.summary_json)
            meta["guests"] = [{"type": "adult"}]
            row.summary_json = json.dumps(meta)
            db.commit()
        with pytest.raises(HTTPException) as error:
            asyncio.run(stays.create_stay_checkout(db, user, quote["id"], [], False))
        assert error.value.status_code == 422
        assert (
            "Sélectionnez" if child_ages else "Complétez votre profil"
        ) in error.value.detail
        assert db.query(StayBooking).count() == 0
    engine.dispose()
