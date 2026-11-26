"""Adaptateur Duffel v2. Aucune offre factice n'est présentée comme prix réel."""

import json
import re
from decimal import Decimal
import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session
from .config import get_settings
from .db import cache_owned
from .models import FlightOffer
from .schemas import FlightSearchIn


class DuffelError(Exception):
    pass


class OrderRejected(DuffelError):
    pass


class Duffel:
    def __init__(self):
        self.settings = get_settings()

    def configured(self):
        if not self.settings.DUFFEL_TOKEN:
            raise HTTPException(
                503, "Duffel non configuré : renseigne DUFFEL_TOKEN dans backend/.env"
            )

    async def request(
        self,
        method: str,
        path: str,
        data: dict | None = None,
        params: dict | None = None,
        headers: dict | None = None,
    ):
        self.configured()
        standard_headers = {
            "Authorization": f"Bearer {self.settings.DUFFEL_TOKEN}",
            "Duffel-Version": "v2",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        standard_headers.update(headers or {})
        try:
            async with httpx.AsyncClient(
                timeout=150.0
                if (path == "/air/orders" or path == "/stays/bookings")
                else 45.0
            ) as client:
                r = await client.request(
                    method,
                    self.settings.DUFFEL_BASE_URL.rstrip("/") + path,
                    headers=standard_headers,
                    params=params,
                    json={"data": data} if data is not None else None,
                )
        except httpx.HTTPError:
            raise DuffelError("Service Duffel temporairement inaccessible")
        if r.status_code == 202 and path in ("/stays/bookings", "/air/orders"):
            raise DuffelError(
                "Duffel a accepté la demande, mais la confirmation est en attente. Ne pas réessayer : intervention humaine requise."
            )
        if r.status_code >= 400:
            errs = []
            try:
                errs = r.json().get("errors", [])
                detail = "; ".join(str(x.get("message", "Erreur")) for x in errs[:2])
            except ValueError:
                detail = "Erreur Duffel"
            if (
                path in ("/stays/bookings", "/air/orders")
                and r.status_code == 422
                and any(
                    x.get("code")
                    in (
                        "offer_expired",
                        "order_not_created",
                        "insufficient_balance",
                        "rate_unavailable",
                        "quote_expired",
                    )
                    for x in errs
                )
            ):
                raise OrderRejected("Offre ou règlement refusé par le fournisseur.")
            raise DuffelError(f"Duffel {r.status_code}: {detail[:320]}")
        return r.json()

    async def resolve_place(self, query: str) -> dict:
        # Le fournisseur valide le code; ne pas laisser le LLM inventer les aéroports.
        response = await self.request(
            "GET", "/places/suggestions", params={"query": query}
        )
        places = response.get("data", [])
        if not places:
            raise DuffelError(f"Ville ou aéroport introuvable : {query}")
        exact = [
            p for p in places if (p.get("iata_code") or "").lower() == query.lower()
        ]
        cities = [p for p in places if p.get("type") == "city"]
        return (exact or cities or places)[0]

    @staticmethod
    def summarize_offer(offer: dict) -> dict:
        slices = []
        for s in offer.get("slices", []):
            segs = s.get("segments", [])
            if not segs:
                continue
            first, last = segs[0], segs[-1]
            slices.append(
                {
                    "origin": (first.get("origin") or {}).get("iata_code", ""),
                    "destination": (last.get("destination") or {}).get("iata_code", ""),
                    "departure": first.get("departing_at", ""),
                    "arrival": last.get("arriving_at", ""),
                    "stops": max(len(segs) - 1, 0),
                    "duration": s.get("duration", ""),
                    "carrier": (
                        first.get("operating_carrier")
                        or first.get("marketing_carrier")
                        or {}
                    ).get("name", "Compagnie non indiquée"),
                    "segments": [
                        {
                            "carrier": (x.get("operating_carrier") or {}).get(
                                "name", ""
                            ),
                            "flight": x.get("operating_carrier_flight_number", ""),
                            "origin": (x.get("origin") or {}).get("iata_code", ""),
                            "destination": (x.get("destination") or {}).get(
                                "iata_code", ""
                            ),
                        }
                        for x in segs
                    ],
                }
            )
        passengers = [
            p
            for sl in offer.get("slices", [])
            for seg in sl.get("segments", [])
            for p in seg.get("passengers", [])
        ]
        return {
            "checked_bag": bool(passengers)
            and all(
                any(
                    b.get("type") == "checked" and b.get("quantity", 0) > 0
                    for b in p.get("baggages", [])
                )
                for p in passengers
            ),
            "cabin": passengers[0].get("cabin_class") if passengers else None,
            "fare_conditions": offer.get("conditions") or {},
            "logo": (offer.get("owner") or {}).get("logo_symbol_url"),
            "kind": "flight",
            "id": offer.get("id"),
            "amount": offer.get("total_amount"),
            "currency": offer.get("total_currency"),
            "expires_at": offer.get("expires_at"),
            "slices": slices,
            "passenger_count": len(offer.get("passengers") or []),
            "conditions": "Tarif susceptible de changer. Consultez les règles avant paiement.",
        }

    async def search_flights(
        self, db: Session, user_id: str, query: FlightSearchIn
    ) -> list[dict]:
        src = await self.resolve_place(query.origin)
        dst = await self.resolve_place(query.destination)
        if src["iata_code"] == dst["iata_code"]:
            raise DuffelError("Le point de départ et la destination sont identiques")
        slices = [
            {
                "origin": src["iata_code"],
                "destination": dst["iata_code"],
                "departure_date": str(query.departure_date),
            }
        ]
        for leg in query.via:
            a, b = (
                await self.resolve_place(leg.origin),
                await self.resolve_place(leg.destination),
            )
            slices.append(
                {
                    "origin": a["iata_code"],
                    "destination": b["iata_code"],
                    "departure_date": str(leg.departure_date),
                }
            )
        if query.return_date:
            slices.append(
                {
                    "origin": dst["iata_code"],
                    "destination": src["iata_code"],
                    "departure_date": str(query.return_date),
                }
            )
        result = await self.request(
            "POST",
            "/air/offer_requests",
            data={
                "slices": slices,
                "passengers": [{"type": "adult"} for _ in range(query.adults)]
                + [{"age": age} for age in query.child_ages],
                "cabin_class": query.cabin_class,
            },
            params={"return_offers": "true"},
        )
        data = result.get("data", {})
        offers = data.get("offers", [])
        # Retours de l'API garantis par Duffel; pas de prix inventés.
        offers = sorted(
            offers, key=lambda x: Decimal(x.get("total_amount") or "999999")
        )[:8]
        cards = []
        for offer in offers:
            card = self.summarize_offer(offer)
            if not card["id"]:
                continue
            cache_owned(
                db,
                FlightOffer(
                    id=card["id"],
                    user_id=user_id,
                    offer_request_id=data.get("id", ""),
                    amount=str(card["amount"]),
                    currency=str(card["currency"]),
                    payload_json=json.dumps(card, ensure_ascii=False),
                    passengers_json=json.dumps(
                        [p.get("id") for p in offer.get("passengers", [])]
                    ),
                    expires_at=card["expires_at"] or "",
                ),
            )
            cards.append(card)
        db.commit()
        return cards

    async def get_offer(self, offer_id: str) -> dict:
        if not re.fullmatch(r"off_[A-Za-z0-9]+", offer_id):
            raise HTTPException(400, "Identifiant offre invalide")
        result = await self.request("GET", "/air/offers/" + offer_id)
        return result.get("data", {})

    async def get_order(self, order_id: str) -> dict:
        if not re.fullmatch(r"ord_[A-Za-z0-9]+", order_id):
            raise DuffelError("Identifiant commande Duffel invalide")
        return (await self.request("GET", "/air/orders/" + order_id)).get("data") or {}

    async def get_stay_booking(self, booking_id: str) -> dict:
        if not re.fullmatch(r"bok_[A-Za-z0-9]+", booking_id):
            raise DuffelError("Identifiant séjour Duffel invalide")
        return (await self.request("GET", "/stays/bookings/" + booking_id)).get(
            "data"
        ) or {}

    async def create_order(
        self,
        offer_id: str,
        amount: str,
        currency: str,
        passengers: list[dict],
        booking_id: str,
    ):
        if not self.settings.ENABLE_DUFFEL_ORDERS:
            raise DuffelError("Émission de billets désactivée dans la configuration.")
        data = {
            "type": "instant",
            "selected_offers": [offer_id],
            "payments": [{"type": "balance", "currency": currency, "amount": amount}],
            "passengers": passengers,
            "metadata": {"bilikiflight_booking_id": booking_id},
        }
        result = await self.request(
            "POST", "/air/orders", data=data, headers={"Idempotency-Key": booking_id}
        )
        return result["data"]
