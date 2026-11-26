"""Starts an isolated Playwright API. Only this test process installs provider doubles."""

from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import sys
import secrets
import uuid

if __name__ != "__main__":
    raise RuntimeError("Run this test server as a script.")
work = TemporaryDirectory()
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.update(
    DATABASE_URL="sqlite:///" + str(Path(work.name) / "browser.db"),
    JWT_SECRET=secrets.token_urlsafe(40),
    FRONTEND_ORIGIN="http://127.0.0.1:5183",
    DUFFEL_TOKEN="duffel_test_fixture",
    NUITEE_API_KEY="fixture-sandbox",
    NUITEE_MODE="sandbox",
    STRIPE_SECRET_KEY="sk_test_fixture",
    STRIPE_PUBLISHABLE_KEY="pk_test_fixture",
    DUFFEL_MODE="test",
    ENABLE_STAY_BOOKINGS="true",
    ENABLE_DUFFEL_ORDERS="true",
    ENABLE_PAYMENT_CAPTURE="true",
    BIONIC_URL="http://127.0.0.1:1/v1",
)
import uvicorn
from fastapi import HTTPException
from app import main, planning, stripe_gateway as sg
from app.duffel import Duffel
from app.local_model import Decision, Changes

start = date.today() + timedelta(days=45)
end = start + timedelta(days=6)
offers = {}
results = {}
rates = {}
quotes = {}
orders = {}
stays = {}
intents = {}
cards = {}
setups = {}


def ident(prefix):
    return prefix + "_" + uuid.uuid4().hex[:18]


async def interpret(history, message, criteria, dna):
    if "panne" in message.lower() and message not in offline:
        offline.add(message)
        raise HTTPException(503, "Serveur LM Studio injoignable (panne simulée).")
    patch = (
        Changes(interests=["piscine"])
        if criteria
        else Changes(
            origin="Casablanca",
            destination="Istanbul",
            departure_date=start,
            return_date=end,
            adults=1,
            budget=1500,
            currency="EUR",
            scope="both",
        )
    )
    return Decision(
        action="plan", patch=patch, reply="Préparons votre séjour.", language="fr"
    )


offline = set()
planning.interpret = interpret


async def duffel(self, method, path, data=None, params=None, headers=None):
    if path == "/places/suggestions":
        code = "CMN" if params["query"] == "Casablanca" else "IST"
        return {
            "data": [dict(type="city", iata_code=code, latitude=41.01, longitude=28.97)]
        }
    if path == "/air/offer_requests":
        id = ident("off")
        slices = [
            dict(
                duration="PT4H45M",
                segments=[
                    dict(
                        origin={"iata_code": s["origin"]},
                        destination={"iata_code": s["destination"]},
                        departing_at=s["departure_date"] + "T09:30",
                        arriving_at=s["departure_date"] + "T16:15",
                        operating_carrier={"name": "Test Air"},
                        operating_carrier_flight_number="21",
                    )
                ],
            )
            for s in data["slices"]
        ]
        offers[id] = dict(
            id=id,
            total_amount="240.00",
            total_currency="EUR",
            slices=slices,
            passengers=[{"id": ident("pas"), "type": "adult"}],
            expires_at="2099-01-01T00:00:00Z",
        )
        return {"data": {"id": ident("orq"), "offers": [offers[id]]}}
    if path.startswith("/air/offers/"):
        return {"data": offers[path.split("/")[-1]]}
    if path == "/air/orders":
        id = ident("ord")
        orders[id] = dict(
            offers[data["selected_offers"][0]],
            id=id,
            booking_reference="TESTPNR",
            documents=[],
            passengers=data["passengers"],
            metadata=data["metadata"],
            live_mode=False,
        )
        return {"data": orders[id]}
    if path.startswith("/air/orders/"):
        return {"data": orders[path.split("/")[-1]]}
    raise AssertionError(path)


from app import nuitee
from nuitee_fixture import HotelService

nuitee.request = HotelService().request
Duffel.request = duffel


def stripe(method, path, **args):
    if path in ("/setup_intents", "/payment_intents"):
        assert "payment_method_types" not in args, "Use the Dashboard configuration"
    if path == "/customers":
        return sg.dot({"id": ident("cus")})
    if path == "/setup_intents":
        assert args["usage"] == "off_session"
        id = ident("seti")
        setups[id] = args["customer"]
        return sg.dot(dict(id=id, client_secret=id + "_secret_ui"))
    if path == "/payment_methods":
        return sg.dot(
            dict(data=[v for v in cards.values() if v["customer"] == args["customer"]])
        )
    if path.startswith("/payment_methods/"):
        id = path.split("/")[2]
        row = cards[id]
        if path.endswith("/detach"):
            cards.pop(id)
        return sg.dot(row)
    if path == "/payment_intents":
        assert args["capture_method"] == "manual"
        if args["metadata"]["saved_card"] == "yes":
            assert cards[args["payment_method"]]["customer"] == args["customer"]
        id = ident("pi")
        intents[id] = dict(
            id=id,
            amount=args["amount"],
            currency=args["currency"],
            amount_capturable=0,
            status="requires_confirmation",
            customer=args["customer"],
            metadata=args["metadata"],
            client_secret=id + "_secret_ui",
        )
        return sg.dot(intents[id])
    if path.startswith("/payment_intents/"):
        id = path.split("/")[2]
        if path.endswith("capture"):
            intents[id]["status"] = "succeeded"
        return sg.dot(intents[id])
    raise AssertionError(path)


sg.req = stripe


@main.app.post("/_fixture/confirm/{secret}")
def confirm(secret: str):
    id = secret.split("_secret_")[0]
    if id in setups:
        mid = ident("pm")
        cards[mid] = dict(
            id=mid,
            customer=setups[id],
            card={"brand": "visa", "last4": "4242", "exp_month": 12, "exp_year": 2031},
        )
    elif id in intents:
        intents[id].update(
            status="requires_capture", amount_capturable=intents[id]["amount"]
        )
    else:
        raise HTTPException(404)
    return {"ok": True}


uvicorn.run(main.app, host="127.0.0.1", port=8103, log_level="warning")
