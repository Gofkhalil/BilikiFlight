"""Nuitée Connect v3 hotel inventory, checkout sessions and booking evidence."""

from functools import lru_cache
from html import unescape
from decimal import Decimal, InvalidOperation
from urllib.parse import quote
from time import monotonic
import re

import httpx
from fastapi import HTTPException
from geonamescache import GeonamesCache

from .config import get_settings
from .duffel import OrderRejected

SEARCH_URL = "https://api.liteapi.travel/v3.0"
BOOK_URL = "https://book.liteapi.travel/v3.0"


@lru_cache(maxsize=256)
def destination(city):
    city = city.strip()
    if re.fullmatch(r"[A-Z]{3}", city):
        return {"iataCode": city}
    name, comma, country = city.rpartition(",")
    if comma and re.fullmatch(r"[a-zA-Z]{2}", country.strip()) and name.strip():
        if country.strip().upper() == "US" and name.strip().casefold() == "new york city":
            return {"cityName": "New York", "countryCode": "US"}
        return {"cityName": name.strip(), "countryCode": country.strip().upper()}
    cities = GeonamesCache()
    matches = cities.search_cities(city, "name", contains_search=False)
    if not matches:
        matches = cities.search_cities(city, contains_search=False)
    if not matches:
        raise HTTPException(
            422,
            "Précisez la destination au format « Ville, code pays », par exemple « Paris, FR ».",
        )
    match = max(matches, key=lambda x: x["population"])
    if match["countrycode"] == "US" and match["name"] == "New York City":
        return {"cityName": "New York", "countryCode": "US"}
    return {"cityName": match["name"], "countryCode": match["countrycode"]}


def occupancies(adults, rooms, children):
    per_room = [
        {"adults": adults // rooms + int(i < adults % rooms)} for i in range(rooms)
    ]
    for i, age in enumerate(children):
        per_room[i % rooms].setdefault("children", []).append(age)
    return per_room


def check_payment_mode(s):
    stripe_mode = "test" if s.NUITEE_MODE == "sandbox" else "live"
    if not s.NUITEE_API_KEY or not (
        s.STRIPE_SECRET_KEY.startswith("sk_" + stripe_mode + "_")
        and s.STRIPE_PUBLISHABLE_KEY.startswith("pk_" + stripe_mode + "_")
    ):
        raise HTTPException(
            503, "Vérifiez la clé Nuitée et les deux clés Stripe du même environnement."
        )


async def request(method, path, *, data=None, params=None, booking_api=False):
    settings = get_settings()
    if not settings.NUITEE_API_KEY:
        raise HTTPException(
            503, "Ajoutez NUITEE_API_KEY dans backend/.env puis redémarrez le backend."
        )
    host = BOOK_URL if booking_api else SEARCH_URL
    timeout = 130.0 if booking_api else 35.0
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            res = await client.request(
                method,
                host + path,
                json=data,
                params=params,
                headers={
                    "X-API-Key": settings.NUITEE_API_KEY,
                    "Accept": "application/json",
                },
            )
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Nuitée est momentanément injoignable.") from exc
    if res.status_code == 410 and path == "/rates/book":
        raise OrderRejected("Nuitée a refusé le tarif expiré.")
    try:
        result = res.json()
    except ValueError:
        result = None
    error = result.get("error") if isinstance(result, dict) else None
    code_value = error.get("code") if isinstance(error, dict) else None
    code = str(code_value) if re.fullmatch(r"[0-9]{1,12}", str(code_value)) else ""
    rate_search = method == "POST" and path == "/hotels/rates"
    if (
        rate_search
        and res.status_code == 200
        and code == "2001"
        and not result.get("data")
    ):
        # Nuitée documents HTTP 200 / error.code 2001 as no rates for this search.
        return {**result, "error": None, "data": []}
    if res.status_code >= 400:
        hints = {
            401: "Vérifiez NUITEE_API_KEY dans backend/.env.",
            403: "Vérifiez les droits et le mode de la clé dans Nuitée Connect.",
            429: "Quota Nuitée atteint. Réessayez plus tard.",
            410: "Ce tarif a expiré. Relancez la recherche.",
        }
        hint = hints.get(
            res.status_code, "Consultez la requête dans le tableau de bord Nuitée."
        )
        code_info = f" · code {code}" if code else ""
        raise HTTPException(
            409 if res.status_code == 410 else 502,
            f"Nuitée {res.status_code}{code_info} ({path.split('?')[0]}) · {hint}",
        )
    if not isinstance(result, dict):
        raise HTTPException(
            502, f"Réponse Nuitée illisible ({path}, HTTP {res.status_code})."
        )
    if error:
        code_info = f"code {code}" if code else "code non précisé"
        raise HTTPException(
            502,
            f"Nuitée a signalé une erreur ({path}, HTTP {res.status_code}, {code_info}). "
            "Consultez le détail de la requête dans le tableau de bord Nuitée.",
        )
    return result


def amount(value):
    try:
        number = Decimal(str(value))
    except (ValueError, InvalidOperation):
        return None
    return format(number, "f") if number.is_finite() and number > 0 else None


def clean_text(value):
    return unescape(re.sub(r"<[^>]+>", " ", str(value or ""))).strip()


def rate_terms(rates):
    conditions, fees = [], {}
    for i, rate in enumerate(rates, 1):
        label = f"Chambre {i}"
        policy = rate.get("cancellationPolicies") or {}
        tag = policy.get("refundableTag")
        if tag:
            conditions.append(
                {
                    "title": label,
                    "description": {
                        "RFN": "Remboursable sous conditions",
                        "NRFN": "Non remboursable",
                    }.get(tag, tag),
                }
            )
        for rule in policy.get("cancelPolicyInfos") or []:
            unit = "%" if rule.get("type") == "percent" else rule.get("currency", "")
            conditions.append(
                {
                    "title": f"Annulation · {label}",
                    "description": f"Frais de {rule.get('amount')} {unit} à partir du {rule.get('cancelTime')} {rule.get('timezone') or ''}".strip(),
                }
            )
        if rate.get("remarks"):
            conditions.append(
                {"title": label, "description": clean_text(rate["remarks"])}
            )
        for fee in (rate.get("retailRate") or {}).get("taxesAndFees") or []:
            if (
                fee.get("included") is False
                and amount(fee.get("amount"))
                and fee.get("currency")
            ):
                cur = fee["currency"]
                fees[cur] = fees.get(cur, Decimal(0)) + Decimal(str(fee["amount"]))
    for cur, value in fees.items():
        conditions.append(
            {"title": "À régler à l’hôtel", "description": f"{value} {cur}"}
        )
    local = next(iter(fees.items())) if len(fees) == 1 else (None, None)
    return {
        "conditions": conditions,
        "due_at_accommodation_amount": str(local[1]) if local[1] is not None else None,
        "due_at_accommodation_currency": local[0],
    }


def prepaid(rates):
    return bool(rates) and all(
        "NUITEE_PAY" in (r.get("paymentTypes") or []) for r in rates
    )


def offers(hotel):
    for offer in hotel.get("roomTypes") or []:
        price = offer.get("offerRetailRate") or {}
        rates = offer.get("rates") or []
        value = amount(price.get("amount"))
        if value and price.get("currency") and rates and offer.get("offerId"):
            yield {
                "offer_id": offer["offerId"],
                "room_name": " + ".join(r.get("name") or "Chambre" for r in rates),
                "name": rates[0].get("boardName") or "Chambre",
                "board_type": rates[0].get("boardType"),
                "payment_type": "pay_now" if prepaid(rates) else "pay_at_property",
                "amount": value,
                "currency": price["currency"],
                **rate_terms(rates),
            }


async def search_rates(criteria, mode):
    result = await request("POST", "/hotels/rates", data=criteria)
    if result.get("sandbox") is not None and result["sandbox"] is not (
        mode == "sandbox"
    ):
        raise HTTPException(
            503,
            "La clé Nuitée et NUITEE_MODE appartiennent à deux environnements différents.",
        )
    if not isinstance(result.get("data"), list):
        raise HTTPException(502, "Nuitée n’a pas renvoyé la liste des hôtels.")
    return result


_facility_cache = {}
_facility_refresh = 0.0


async def hotel_content(ids):
    """Fetch static descriptions and facilities in one batch for the priced hotels."""
    global _facility_cache, _facility_refresh
    if not ids:
        return {}
    try:
        result = await request(
            "GET", "/data/hotels", params={"hotelIds": ",".join(ids), "limit": len(ids)}
        )
    except HTTPException:
        return {}
    hotels = {item["id"]: item for item in result.get("data") or [] if item.get("id")}
    if not any(h.get("facilityIds") for h in hotels.values()):
        return hotels
    if monotonic() >= _facility_refresh:
        try:
            facilities = await request("GET", "/data/facilities")
            names = {}
            for item in facilities.get("data") or []:
                label = next(
                    (
                        t["facility"]
                        for t in item.get("translation") or []
                        if t.get("lang") == "fr" and t.get("facility")
                    ),
                    item.get("facility"),
                )
                if label:
                    names[str(item["facility_id"])] = label
            _facility_cache = names
            _facility_refresh = monotonic() + 86400
        except HTTPException:
            pass
    for item in hotels.values():
        item["facilities"] = [
            _facility_cache[str(fid)]
            for fid in item.get("facilityIds") or []
            if str(fid) in _facility_cache
        ]
    return hotels


def booking_record(response):
    data = response.get("data") or {}
    hotel = data.get("hotel") or {}
    rooms = data.get("bookedRooms") or []
    return {
        "id": data.get("bookingId"),
        "reference": data.get("hotelConfirmationCode") or data.get("bookingId"),
        "status": str(data.get("status", "")).lower(),
        "total_amount": amount(data.get("price")),
        "total_currency": data.get("currency"),
        "metadata": {"bilikiflight_booking_id": data.get("clientReference")},
        "prebook_id": data.get("prebookId"),
        "hotel_id": hotel.get("hotelId") or data.get("hotelId"),
        "check_in_date": data.get("checkin"),
        "check_out_date": data.get("checkout"),
        "accommodation": {"name": hotel.get("name") or data.get("hotelName")},
        "rooms": len(rooms),
        "guests": [
            {"given_name": r.get("firstName"), "family_name": r.get("lastName")}
            for r in rooms
        ],
        "provider": "Nuitée Connect",
    }


async def book(booking, meta, guests):
    primary = guests["guests"][: meta["rooms"]]
    contacts = [
        {
            "firstName": g["given_name"],
            "lastName": g["family_name"],
            "email": guests["email"],
            "occupancyNumber": i,
        }
        for i, g in enumerate(primary, 1)
    ]
    response = await request(
        "POST",
        "/rates/book",
        booking_api=True,
        data={
            "prebookId": meta["_prebook_id"],
            "clientReference": booking.id,
            "holder": {
                "firstName": primary[0]["given_name"],
                "lastName": primary[0]["family_name"],
                "email": guests["email"],
            },
            "guests": contacts,
            "payment": {"method": "ACC_CREDIT_CARD"},
        },
    )
    return booking_record(response)


async def retrieve(remote_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,110}", remote_id):
        raise HTTPException(422, "Référence Nuitée invalide.")
    return booking_record(
        await request("GET", "/bookings/" + quote(remote_id, safe=""), booking_api=True)
    )
