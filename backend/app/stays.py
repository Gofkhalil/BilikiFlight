"""Hotel searches, quotes and two-stage settlement for BilikiFlight."""

import hashlib
import json
import logging
from decimal import Decimal
import re
from datetime import date, datetime, timezone
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session
from . import nuitee, stripe_gateway as stripe
from .config import get_settings
from .duffel import Duffel, DuffelError, OrderRejected
from .booking_travelers import resolve_travelers
from .models import StaySearchResult, StayRate, StayQuote, StayBooking, User
from .payments import (
    amount_minor,
    assert_contract,
    stripe_enabled,
    get_or_create_customer,
    get_payment_methods,
)

log = logging.getLogger(__name__)


def _expiry_ok(text):
    if not text:
        return True
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")) > datetime.now(
            timezone.utc
        )
    except (ValueError, TypeError):
        return False


def _key_id(s):
    return hashlib.sha256(s.NUITEE_API_KEY.encode()).hexdigest()


def _owned(db, model, id, user):
    row = db.get(model, id)
    if not row or row.user_id != user:
        raise HTTPException(
            404, "Ce résultat hôtelier est introuvable dans votre compte."
        )
    return row


def _public(meta):
    return {k: v for k, v in meta.items() if not k.startswith("_")}


def _valid_context(meta, s):
    if meta.get("_key") != _key_id(s) or meta.get("_mode") != s.NUITEE_MODE:
        raise HTTPException(
            409, "La configuration Nuitée a changé. Relancez la recherche."
        )


async def search_hotels(db: Session, user_id: str, query):
    s = get_settings()
    if not s.NUITEE_API_KEY:
        raise HTTPException(
            503, "Ajoutez NUITEE_API_KEY dans backend/.env puis redémarrez le backend."
        )
    user = db.get(User, user_id)
    nationality = (user.nationality or "").strip().upper() if user else ""
    if not re.fullmatch("[A-Z]{2}", nationality):
        nationality = s.NUITEE_GUEST_NATIONALITY
    criteria = dict(
        **nuitee.destination(query.city),
        checkin=str(query.check_in_date),
        checkout=str(query.check_out_date),
        occupancies=nuitee.occupancies(query.adults, query.rooms, query.child_ages),
        currency=query.currency,
        guestNationality=nationality,
        refundableRatesOnly=query.free_cancellation,
        includeHotelData=True,
        limit=100,
        maxRatesPerHotel=4,
    )
    result = await nuitee.search_rates(criteria, s.NUITEE_MODE)
    hotels = {h["id"]: h for h in result.get("hotels") or [] if h.get("id")}
    content = await nuitee.hotel_content(
        [h["hotelId"] for h in result["data"] if h.get("hotelId")]
    )
    for hid, details in content.items():
        hotels[hid] = {
            **hotels.get(hid, {}),
            **{k: v for k, v in details.items() if v is not None},
        }
    rows = []
    for hotel in result["data"]:
        hid = hotel.get("hotelId")
        prices = [o for o in nuitee.offers(hotel) if o["currency"] == query.currency]
        if not prices or not hid:
            continue
        best = min(prices, key=lambda o: Decimal(o["amount"]))
        info = hotels.get(hid, {})
        record = {
            "id": "nus_" + uuid4().hex,
            "kind": "hotel",
            "provider": "nuitee",
            "sandbox": s.NUITEE_MODE == "sandbox",
            "name": info.get("name") or f"Hôtel {hid}",
            "address": info.get("address") or query.city,
            "description": nuitee.clean_text(info.get("hotelDescription")),
            "photo": info.get("main_photo") or info.get("thumbnail"),
            "rating": info.get("stars"),
            "review_score": info.get("rating"),
            "amenities": [
                x for x in (info.get("facilities") or []) if isinstance(x, str)
            ],
            "coordinates": {
                "latitude": info["latitude"],
                "longitude": info["longitude"],
            }
            if info.get("latitude") is not None and info.get("longitude") is not None
            else None,
            "amount": best["amount"],
            "currency": best["currency"],
            "nightly": str(
                round(
                    Decimal(best["amount"])
                    / (query.check_out_date - query.check_in_date).days,
                    2,
                )
            ),
            "local_fees": best["due_at_accommodation_amount"],
            "local_fees_currency": best["due_at_accommodation_currency"],
            "check_in_date": criteria["checkin"],
            "check_out_date": criteria["checkout"],
            "adults": query.adults,
            "rooms": query.rooms,
            "guest_nationality": nationality,
            "note": "Tarif Nuitée à confirmer au devis.",
            "_hotel_id": hid,
            "_criteria": criteria,
            "_mode": s.NUITEE_MODE,
            "_key": _key_id(s),
        }
        rows.append(record)
    rows.sort(key=lambda row: Decimal(row["amount"]))
    for row in rows[:12]:
        db.add(
            StaySearchResult(
                id=row["id"], user_id=user_id, summary_json=json.dumps(row)
            )
        )
    db.commit()
    return [_public(row) for row in rows[:12]]


async def fetch_rates(db: Session, user_id: str, search_id: str):
    parent = _owned(db, StaySearchResult, search_id, user_id)
    if not search_id.startswith("nus_"):
        raise HTTPException(
            409,
            "Cette ancienne offre Duffel doit être actualisée. Relancez la recherche avec Nuitée.",
        )
    hotel = json.loads(parent.summary_json)
    s = get_settings()
    _valid_context(hotel, s)
    fields = (
        "checkin",
        "checkout",
        "occupancies",
        "currency",
        "guestNationality",
        "refundableRatesOnly",
    )
    criteria = {k: hotel["_criteria"][k] for k in fields}
    result = await nuitee.search_rates(
        dict(criteria, hotelIds=[hotel["_hotel_id"]], maxRatesPerHotel=30),
        s.NUITEE_MODE,
    )
    rates = []
    for item in result["data"]:
        if item.get("hotelId") != hotel["_hotel_id"]:
            continue
        for rate in nuitee.offers(item):
            if rate["currency"] != criteria["currency"]:
                continue
            rid = "nur_" + uuid4().hex
            rate["_offer_id"] = rate.pop("offer_id")
            rate.update(id=rid, search_result_id=search_id)
            rate["_verified_mode"] = result.get("sandbox") is (
                s.NUITEE_MODE == "sandbox"
            )
            db.add(
                StayRate(
                    id=rid,
                    user_id=user_id,
                    search_result_id=search_id,
                    room_name=rate["room_name"][:180],
                    amount=rate["amount"],
                    currency=rate["currency"],
                    payment_type=rate["payment_type"],
                    details_json=json.dumps(rate),
                )
            )
            rates.append(_public(rate))
    db.commit()
    return {"hotel": _public(hotel), "rates": rates}


async def create_quote(db: Session, user_id: str, rate_id: str):
    rate = _owned(db, StayRate, rate_id, user_id)
    if not rate_id.startswith("nur_"):
        raise HTTPException(409, "Relancez la recherche pour obtenir un tarif Nuitée.")
    hotel = json.loads(
        _owned(db, StaySearchResult, rate.search_result_id, user_id).summary_json
    )
    s = get_settings()
    _valid_context(hotel, s)
    info = json.loads(rate.details_json)
    if rate.payment_type != "pay_now":
        raise HTTPException(422, "Ce tarif est payable à l’hôtel.")
    response = await nuitee.request(
        "POST",
        "/rates/prebook",
        booking_api=True,
        data={"offerId": info["_offer_id"], "usePaymentSdk": False},
    )
    data = response.get("data") or {}
    price = nuitee.amount(data.get("price"))
    if (
        not data.get("prebookId")
        or not price
        or data.get("currency") != rate.currency
        or data.get("hotelId") != hotel["_hotel_id"]
        or data.get("checkin") != hotel["check_in_date"]
        or data.get("checkout") != hotel["check_out_date"]
    ):
        raise HTTPException(
            409,
            "Le devis Nuitée ne correspond plus à ce séjour. Relancez la recherche.",
        )
    final_rates = [r for t in data.get("roomTypes") or [] for r in t.get("rates") or []]
    if not nuitee.prepaid(final_rates):
        raise HTTPException(
            409, "Nuitée ne confirme pas le paiement à la réservation pour ce devis."
        )
    qid = "nuq_" + uuid4().hex
    details = nuitee.rate_terms(final_rates)
    if data.get("termsAndConditions"):
        details["conditions"].append(
            {
                "title": "Conditions du séjour",
                "description": nuitee.clean_text(data["termsAndConditions"]),
            }
        )
    summary = dict(
        id=qid,
        provider="nuitee",
        rate_id=rate_id,
        amount=price,
        currency=rate.currency,
        hotel_name=hotel["name"],
        check_in_date=hotel["check_in_date"],
        check_out_date=hotel["check_out_date"],
        rooms=hotel["rooms"],
        guests=[{"type": "adult"} for _ in range(hotel["adults"])]
        + [
            {"type": "child", "age": age}
            for room in hotel["_criteria"]["occupancies"]
            for age in room.get("children", [])
        ],
        expires_at=data.get("expiresAt") or "",
        rate_payment_type="pay_now",
        board_type=final_rates[0].get("boardName"),
        guest_nationality=hotel["guest_nationality"],
        notice="Devis Nuitée Connect",
        **details,
        _hotel_id=hotel["_hotel_id"],
        _mode=hotel["_mode"],
        _key=hotel["_key"],
        _verified_mode=info["_verified_mode"],
        _prebook_id=data["prebookId"],
    )
    db.add(
        StayQuote(
            id=qid,
            user_id=user_id,
            rate_id=rate_id,
            amount=price,
            currency=rate.currency,
            expires_at=summary["expires_at"],
            summary_json=json.dumps(summary),
        )
    )
    db.commit()
    return _public(summary)


def check_booking_mode(settings, quote_id):
    if quote_id.startswith("nuq_"):
        nuitee.check_payment_mode(settings)
    else:
        from .financial import check_modes

        check_modes(settings)


async def get_booked_stay(booking, remote_id):
    if booking.quote_id.startswith("nuq_"):
        return await nuitee.retrieve(remote_id)
    return await Duffel().get_stay_booking(remote_id)


async def create_stay_checkout(
    db: Session,
    user: User,
    quote_id: str,
    traveler_ids: list[str],
    saved: bool,
    method_id: str | None = None,
):
    settings = get_settings()
    if not (settings.ENABLE_STAY_BOOKINGS and settings.ENABLE_PAYMENT_CAPTURE):
        raise HTTPException(
            503,
            "Réservation des hôtels désactivée dans .env (ENABLE_STAY_BOOKINGS et ENABLE_PAYMENT_CAPTURE)",
        )
    quote = _owned(db, StayQuote, quote_id, user.id)
    if not quote_id.startswith("nuq_"):
        raise HTTPException(409, "Demandez un nouveau devis Nuitée pour réserver.")
    check_booking_mode(settings, quote_id)
    meta = json.loads(quote.summary_json)
    _valid_context(meta, settings)
    if not meta.get("_verified_mode"):
        raise HTTPException(
            409, "Nuitée n’a pas confirmé le mode de la clé pour ce tarif."
        )
    if (
        not _expiry_ok(quote.expires_at)
        or date.fromisoformat(meta["check_in_date"]) < date.today()
    ):
        raise HTTPException(409, "Devis expiré, sélectionnez à nouveau la chambre.")
    rate = db.get(StayRate, quote.rate_id)
    # Only pay-now rates supported: never charge a price that is only due on arrival.
    if rate.payment_type != "pay_now":
        raise HTTPException(
            422,
            "Ce tarif demande un paiement à l’hôtel : non pris en charge par le paiement Stripe intégré",
        )
    guests = meta.get("guests") or []
    num_adults = sum(guest.get("type") == "adult" for guest in guests)
    solo = num_adults == 1 and len(guests) == 1
    if solo and not traveler_ids:
        # Older quotes listed only adults. The original occupancy also includes children.
        hotel = _owned(db, StaySearchResult, rate.search_result_id, user.id)
        rooms = (
            json.loads(hotel.summary_json).get("_criteria", {}).get("occupancies", [])
        )
        solo = (
            len(rooms) == 1
            and rooms[0].get("adults") == 1
            and not rooms[0].get("children")
        )
    travelers = resolve_travelers(
        db, user, traveler_ids, num_adults, solo=solo, service="hotel"
    )
    amount = amount_minor(quote.amount, quote.currency)
    assert_contract(db, user.id, amount, quote.currency, saved)
    if amount < 50:
        raise HTTPException(422, "Montant incompatible avec Stripe")
    active = (
        db.query(StayBooking)
        .filter(
            StayBooking.user_id == user.id,
            StayBooking.quote_id == quote_id,
            StayBooking.status.in_(
                [
                    "awaiting_payment",
                    "requires_action",
                    "fulfilling",
                    "booked",
                    "capture_failed",
                    "manual_review",
                ]
            ),
        )
        .first()
    )
    if active:
        raise HTTPException(
            409, "Une réservation existe déjà pour ce devis. Consulte Mes voyages."
        )
    stripe_enabled()
    for t in travelers:
        if (
            not t.born_on
            or (
                date.today().year
                - date.fromisoformat(t.born_on).year
                - (
                    (date.today().month, date.today().day)
                    < (
                        date.fromisoformat(t.born_on).month,
                        date.fromisoformat(t.born_on).day,
                    )
                )
            )
            < 18
        ):
            raise HTTPException(
                422,
                "La réservation hôtel prend en charge uniquement les voyageurs adultes.",
            )
    guests = [
        {"given_name": t.given_name, "family_name": t.family_name} for t in travelers
    ]
    lead = travelers[0]
    if not lead.email or not re.fullmatch(r"\+[1-9]\d{7,14}", lead.phone_number or ""):
        raise HTTPException(
            422,
            "Le premier voyageur doit fournir un email et un téléphone au format international, ex. +212612345678.",
        )
    selected_method = None
    if saved:
        methods = get_payment_methods(db, user)
        if not methods:
            raise HTTPException(409, "Aucune carte Stripe enregistrée")
        selected_method = method_id or methods[0]["id"]
        if selected_method not in [m["id"] for m in methods]:
            raise HTTPException(403, "Carte absente de ce compte.")
    booking = StayBooking(
        user_id=user.id,
        quote_id=quote.id,
        amount_minor=amount,
        currency=quote.currency,
        guests_json=json.dumps(
            {"guests": guests, "email": lead.email, "phone_number": lead.phone_number}
        ),
    )
    from .financial import claim_checkout

    claim_checkout(db, booking, rate.search_result_id, selected_method)
    try:
        options = dict(
            amount=amount,
            currency=quote.currency.lower(),
            customer=get_or_create_customer(db, user),
            capture_method="manual",
            metadata={
                "bilikiflight_stay_booking_id": booking.id,
                "bilikiflight_user_id": user.id,
            },
            idempotency_key="bf_stay_pi_" + booking.id,
        )
        if saved:
            options.update(payment_method=selected_method, confirm=False)
        options["metadata"]["saved_card"] = "yes" if saved else "no"
        intent = stripe.PaymentIntent.create(**options)
        booking.stripe_payment_intent_id = intent.id
        booking.status = (
            "requires_action"
            if intent.status in ("requires_action", "requires_confirmation")
            else "awaiting_payment"
        )
        db.commit()
        return {
            "booking_id": booking.id,
            "status": booking.status,
            "client_secret": intent.client_secret,
            "amount": quote.amount,
            "currency": quote.currency,
        }
    except stripe.StripeUncertain as exc:
        booking.status = "manual_review"
        booking.failure_reason = "Résultat Stripe inconnu. Vérifiez l’intention par sa référence avant toute nouvelle tentative."
        db.commit()
        raise HTTPException(502, booking.failure_reason) from exc
    except stripe.StripeError as exc:
        log.warning("Erreur Stripe séjour %s : %s", booking.id, exc)
        booking.status = "payment_failed"
        booking.failure_reason = str(exc)[:300]
        db.commit()
        raise HTTPException(402, f"Erreur Stripe : {str(exc)[:240]}") from exc


async def reconcile_stay_payment(db: Session, booking: StayBooking):
    stripe_enabled()
    settings = get_settings()
    if booking.status in (
        "booked",
        "manual_review",
        "fulfilling",
        "payment_failed",
        "capture_failed",
    ):
        return booking
    if not (
        settings.ENABLE_STAY_BOOKINGS
        and settings.ENABLE_PAYMENT_CAPTURE
        and booking.stripe_payment_intent_id
    ):
        return booking
    intent = stripe.PaymentIntent.retrieve(booking.stripe_payment_intent_id)
    if (
        intent.status != "requires_capture"
        or intent.amount_capturable != booking.amount_minor
        or intent.currency.upper() != booking.currency.upper()
    ):
        return booking
    try:
        assert_contract(
            db,
            booking.user_id,
            booking.amount_minor,
            booking.currency,
            (getattr(intent, "metadata", None) or {}).get("saved_card") == "yes",
        )
    except HTTPException:
        booking.status = "manual_review"
        booking.failure_reason = (
            "Autorisation révoquée. Vérifier la libération de l’empreinte Stripe."
        )
        db.commit()
        return booking
    row = db.execute(
        update(StayBooking)
        .where(
            StayBooking.id == booking.id,
            StayBooking.status.in_(["awaiting_payment", "requires_action"]),
        )
        .values(status="fulfilling")
    )
    db.commit()
    if row.rowcount != 1:
        db.refresh(booking)
        return booking
    db.refresh(booking)
    quote = db.get(StayQuote, booking.quote_id)
    guest_data = json.loads(booking.guests_json)
    try:
        if booking.quote_id.startswith("nuq_"):
            meta = json.loads(quote.summary_json)
            check_booking_mode(settings, booking.quote_id)
            _valid_context(meta, settings)
            if not _expiry_ok(quote.expires_at):
                raise OrderRejected("Devis expiré avant la réservation.")
            data = await nuitee.book(booking, meta, guest_data)
            if data["metadata"]["bilikiflight_booking_id"] != booking.id or (
                data["prebook_id"] and data["prebook_id"] != meta["_prebook_id"]
            ):
                raise ValueError(
                    "La confirmation Nuitée correspond à un autre dossier."
                )
        else:
            result = await Duffel().request(
                "POST",
                "/stays/bookings",
                data={
                    "quote_id": booking.quote_id,
                    "phone_number": guest_data["phone_number"],
                    "email": guest_data["email"],
                    "guests": guest_data["guests"],
                    "metadata": {"bilikiflight_booking_id": booking.id},
                },
                headers={"Idempotency-Key": booking.id},
            )
            data = result.get("data") or {}
        if not data.get("id") or data.get("status") != "confirmed":
            raise DuffelError(
                "Confirmation du fournisseur hôtelier indisponible : intervention humaine requise"
            )
        if (
            data.get("total_currency") != booking.currency
            or amount_minor(data.get("total_amount") or "0", booking.currency)
            != booking.amount_minor
        ):
            raise DuffelError(
                "Montant fournisseur différent du paiement autorisé. Rapprochement requis."
            )
        booking.duffel_stay_booking_id = data["id"]
        booking.booking_reference = data.get("reference")
        db.commit()
        try:
            capture = stripe.PaymentIntent.capture(
                intent.id, idempotency_key="bf_stay_capture_" + booking.id
            )
            if capture.status != "succeeded":
                raise stripe.StripeError("Capture non confirmée")
            booking.status = "booked"
        except stripe.StripeError:
            booking.status = "capture_failed"
            booking.failure_reason = "Séjour confirmé, mais capture Stripe incertaine : intervention humaine requise"
        db.commit()
    except OrderRejected:
        try:
            released = stripe.req(
                "POST",
                "/payment_intents/" + intent.id + "/cancel",
                idempotency_key="release_" + booking.id,
            )
            if released.status != "canceled":
                raise stripe.StripeError("Autorisation à vérifier")
            booking.status = "cancelled"
            booking.failure_reason = (
                "Le fournisseur a refusé la réservation. Autorisation Stripe libérée."
            )
        except stripe.StripeError:
            booking.status = "manual_review"
            booking.failure_reason = (
                "Réservation refusée. Libération de l’autorisation à vérifier."
            )
        db.commit()
    except Exception:
        booking.status = "manual_review"
        booking.failure_reason = "État de la réservation hôtel incertain : ne pas recommencer le paiement, contacter le support."
        db.commit()
        log.exception("État incertain réservation hôtel %s", booking.id)
    return booking


def public_stay_booking(b: StayBooking, db: Session):
    quote = db.get(StayQuote, b.quote_id)
    return {
        "id": b.id,
        "kind": "hotel",
        "quote_id": b.quote_id,
        "status": b.status,
        "amount_minor": b.amount_minor,
        "currency": b.currency,
        "booking_reference": b.booking_reference,
        "duffel_booking_id": None
        if b.quote_id.startswith("nuq_")
        else b.duffel_stay_booking_id,
        "failure_reason": b.failure_reason,
        "created_at": b.created_at.isoformat(),
        "hotel": _public(json.loads(quote.summary_json)) if quote else {},
        "provider": "nuitee" if b.quote_id.startswith("nuq_") else "duffel",
        "provider_booking_id": b.duffel_stay_booking_id,
    }