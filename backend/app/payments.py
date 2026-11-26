"""Paiement en 2 phases : autorisation carte Stripe -> commande Duffel -> capture.
En cas de réponse Duffel ambiguë, revue humaine plutôt qu'un deuxième achat dangereux.
"""

import json
import logging
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from . import stripe_gateway as stripe
from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import update
from .config import get_settings
from .booking_travelers import resolve_travelers
from .models import User, Booking, FlightOffer, Consent
from .duffel import Duffel, DuffelError, OrderRejected

log = logging.getLogger(__name__)
ZERO_DECIMAL = {
    "BIF",
    "CLP",
    "DJF",
    "GNF",
    "JPY",
    "KMF",
    "KRW",
    "MGA",
    "PYG",
    "RWF",
    "UGX",
    "VND",
    "VUV",
    "XAF",
    "XOF",
    "XPF",
}
THREE_DECIMAL = {"BHD", "JOD", "KWD", "OMR", "TND"}


def amount_minor(amount: str, currency: str) -> int:
    scale = (
        0
        if currency.upper() in ZERO_DECIMAL
        else 3
        if currency.upper() in THREE_DECIMAL
        else 2
    )
    q = Decimal("1").scaleb(-scale)
    return int(Decimal(str(amount)).quantize(q, rounding=ROUND_HALF_UP) * 10**scale)


def stripe_enabled():
    s = get_settings()
    if not s.STRIPE_SECRET_KEY or not s.STRIPE_PUBLISHABLE_KEY:
        raise HTTPException(503, "Stripe non configuré")
    stripe.api_key = s.STRIPE_SECRET_KEY


def get_or_create_customer(db: Session, user: User):
    stripe_enabled()
    if not user.stripe_customer_id:
        customer = stripe.Customer.create(
            email=user.email,
            name=user.full_name,
            metadata={"bilikiflight_user_id": user.id},
            idempotency_key=f"bf_customer_{user.id}",
        )
        user.stripe_customer_id = customer.id
        db.commit()
    return user.stripe_customer_id


def get_payment_methods(db: Session, user: User) -> list[dict]:
    stripe_enabled()
    if not user.stripe_customer_id:
        return []
    items = stripe.PaymentMethod.list(
        customer=user.stripe_customer_id, type="card", limit=15
    ).data
    return [
        {
            "id": p.id,
            "brand": p.card.brand,
            "last4": p.card.last4,
            "exp_month": p.card.exp_month,
            "exp_year": p.card.exp_year,
        }
        for p in items
    ]


def setup_card(db: Session, user: User):
    cid = get_or_create_customer(db, user)
    intent = stripe.SetupIntent.create(
        customer=cid,
        usage="off_session",
        metadata={"bilikiflight_user_id": user.id},
    )
    return {
        "client_secret": intent.client_secret,
        "publishable_key": get_settings().STRIPE_PUBLISHABLE_KEY,
    }


def consent_for(db: Session, user_id: str):
    return (
        db.query(Consent)
        .filter(Consent.user_id == user_id, Consent.revoked_at.is_(None))
        .order_by(Consent.accepted_at.desc())
        .first()
    )


def assert_contract(db: Session, user_id: str, amount: int, currency: str, saved: bool):
    consent = consent_for(db, user_id)
    if not consent or not consent.allow_book:
        raise HTTPException(403, "Contrat de réservation non autorisé")
    if saved and (
        not consent.allow_saved_payment
        or amount > consent.payment_limit_minor
        or currency.upper() != consent.payment_currency
    ):
        raise HTTPException(
            403, "Autorisation de paiement enregistré absente ou plafond dépassé"
        )


async def create_checkout(
    db: Session,
    user: User,
    offer_id: str,
    traveler_ids: list[str],
    saved: bool,
    method_id: str | None = None,
):
    s = get_settings()
    # Blocage explicite pour éviter autorisations Stripe non satisfaites par Duffel.
    if not (s.ENABLE_DUFFEL_ORDERS and s.ENABLE_PAYMENT_CAPTURE):
        raise HTTPException(
            503,
            "Paiements/billets non activés : autorisation du gestionnaire requise dans .env",
        )
    from .financial import check_modes

    check_modes(s)
    stripe_enabled()
    offer_cache = db.get(FlightOffer, offer_id)
    if not offer_cache or offer_cache.user_id != user.id:
        raise HTTPException(404, "Offre introuvable dans ton espace")
    current = await Duffel().get_offer(offer_id)
    if (
        current.get("total_amount") != offer_cache.amount
        or current.get("total_currency") != offer_cache.currency
    ):
        raise HTTPException(
            409,
            "Le prix ou la devise a changé. Relance la recherche puis valide la nouvelle offre.",
        )
    from .duffel import Duffel as DuffelAdapter

    cached_slices = json.loads(offer_cache.payload_json or "{}").get("slices")
    if (
        cached_slices
        and DuffelAdapter.summarize_offer(current).get("slices") != cached_slices
    ):
        raise HTTPException(
            409, "Itinéraire modifié. Relance la recherche avant de payer."
        )
    expires_at = current.get("expires_at")
    if expires_at:
        from datetime import datetime, timezone

        expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        if expiry <= datetime.now(timezone.utc):
            raise HTTPException(409, "Cette offre Duffel a expiré")
    passenger_ids = [p.get("id") for p in current.get("passengers", [])]
    travelers = resolve_travelers(
        db,
        user,
        traveler_ids,
        len(passenger_ids),
        solo=len(passenger_ids) == 1,
        service="flight",
    )
    first_slice = (current.get("slices") or [{}])[0]
    first_segment = (first_slice.get("segments") or [{}])[0]
    departure_date = (
        date.fromisoformat(first_segment["departing_at"][:10])
        if first_segment.get("departing_at")
        else date.today()
    )
    for index, t in enumerate(travelers):
        born = date.fromisoformat(t.born_on)
        age = (
            departure_date.year
            - born.year
            - ((departure_date.month, departure_date.day) < (born.month, born.day))
        )
        requested = current["passengers"][index]
        if (
            age < 0
            or (requested.get("age") is not None and age != requested["age"])
            or (
                requested.get("age") is None
                and requested.get("type", "adult") == "adult"
                and age < 18
            )
        ):
            raise HTTPException(
                422,
                "L’âge du voyageur ne correspond pas au passager de l’offre. Vérifiez l’ordre des voyageurs.",
            )
    amount = amount_minor(str(current["total_amount"]), str(current["total_currency"]))
    currency = current["total_currency"].upper()
    assert_contract(db, user.id, amount, currency, saved)
    if amount < 50:
        raise HTTPException(422, "Montant non pris en charge par Stripe")
    active = (
        db.query(Booking)
        .filter(
            Booking.user_id == user.id,
            Booking.offer_id == offer_id,
            Booking.status.in_(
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
            409, "Une commande existe déjà pour cette offre. Consulte Mes voyages."
        )
    pax = []
    for pid, t in zip(passenger_ids, travelers):
        pax.append(
            {
                "id": pid,
                "title": "mr" if t.gender == "m" else "ms",
                "given_name": t.given_name,
                "family_name": t.family_name,
                "born_on": t.born_on,
                "gender": t.gender,
                "email": t.email,
                "phone_number": t.phone_number,
            }
        )
    adults = [
        p
        for p, r in zip(pax, current["passengers"])
        if r.get("type") == "adult" or (r.get("age") or 0) >= 18
    ]
    infants = [
        p
        for p, r in zip(pax, current["passengers"])
        if r.get("type") == "infant_without_seat"
        or (r.get("age") is not None and r["age"] < 2)
    ]
    if len(infants) > len(adults):
        raise HTTPException(422, "Un accompagnant adulte par bébé est requis.")
    for adult, infant in zip(adults, infants):
        adult["infant_passenger_id"] = infant["id"]
    selected_method = None
    if saved:
        methods = get_payment_methods(db, user)
        if not methods:
            raise HTTPException(
                409, "Aucune carte enregistrée. Ajoute une carte avec Stripe."
            )
        selected_method = method_id or methods[0]["id"]
        if selected_method not in [m["id"] for m in methods]:
            raise HTTPException(403, "Carte absente de ce compte.")
    booking = Booking(
        user_id=user.id,
        offer_id=offer_id,
        amount_minor=amount,
        currency=currency,
        passengers_json=json.dumps(pax),
        status="awaiting_payment",
    )
    from .financial import claim_checkout

    claim_checkout(db, booking, offer_id, selected_method)
    try:
        customer_id = get_or_create_customer(db, user)
        options = dict(
            amount=amount,
            currency=currency.lower(),
            customer=customer_id,
            capture_method="manual",
            metadata={
                "bilikiflight_booking_id": booking.id,
                "bilikiflight_user_id": user.id,
            },
            idempotency_key="bf_intent_" + booking.id,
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
            "amount": current["total_amount"],
            "currency": currency,
        }
    except stripe.StripeUncertain as exc:
        booking.status = "manual_review"
        booking.failure_reason = "Résultat Stripe inconnu. Vérifiez l’intention par sa référence avant toute nouvelle tentative."
        db.commit()
        raise HTTPException(502, booking.failure_reason) from exc
    except stripe.StripeError as exc:
        booking.status = "payment_failed"
        booking.failure_reason = str(exc)[:300]
        log.warning("Paiement Stripe refusé pour réservation %s : %s", booking.id, exc)
        db.commit()
        raise HTTPException(
            402, f"Paiement Stripe impossible : {str(exc)[:240]}"
        ) from exc


async def reconcile_payment(db: Session, booking: Booking):
    """Exécuter après preuve Stripe vérifiée, et au plus une fois par réservation.
    Ne jamais relancer automatiquement si la création Duffel est incertaine.
    """
    stripe_enabled()
    s = get_settings()
    if booking.status in (
        "booked",
        "capture_failed",
        "manual_review",
        "fulfilling",
        "payment_failed",
        "capture_failed",
    ):
        return booking
    if not (s.ENABLE_DUFFEL_ORDERS and s.ENABLE_PAYMENT_CAPTURE):
        return booking
    if not booking.stripe_payment_intent_id:
        return booking
    intent = stripe.PaymentIntent.retrieve(booking.stripe_payment_intent_id)
    if (
        intent.status != "requires_capture"
        or intent.amount_capturable != booking.amount_minor
        or intent.currency.upper() != booking.currency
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
    # Changement d'état atomique : empêche deux webhooks concurrents de créer deux commandes.
    row = db.execute(
        update(Booking)
        .where(
            Booking.id == booking.id,
            Booking.status.in_(["awaiting_payment", "requires_action"]),
        )
        .values(status="fulfilling")
    )
    db.commit()
    if row.rowcount != 1:
        db.refresh(booking)
        return booking
    db.refresh(booking)
    cache = db.get(FlightOffer, booking.offer_id)
    try:
        order = await Duffel().create_order(
            booking.offer_id,
            cache.amount,
            cache.currency,
            json.loads(booking.passengers_json),
            booking.id,
        )
        if not order.get("id") or not order.get("booking_reference"):
            raise DuffelError(
                "Commande Duffel incomplète : contrôle manuel obligatoire"
            )
        if (
            order.get("total_currency") != booking.currency
            or amount_minor(order.get("total_amount") or "0", booking.currency)
            != booking.amount_minor
        ):
            raise DuffelError(
                "Montant fournisseur différent du paiement autorisé. Rapprochement requis."
            )
        booking.duffel_order_id = order.get("id")
        booking.booking_reference = order.get("booking_reference")
        db.commit()
        try:
            captured = stripe.PaymentIntent.capture(
                intent.id, idempotency_key="bf_capture_" + booking.id
            )
            if captured.status != "succeeded":
                raise stripe.StripeError("Capture Stripe non confirmée")
            booking.status = "booked"
        except stripe.StripeError:
            booking.status = "capture_failed"
            booking.failure_reason = "Commande aérienne confirmée mais capture Stripe échouée : intervention requise"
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
    except Exception as exc:
        # Une timeout peut cacher une commande émise => NE PAS réessayer sans réconciliation manuelle.
        booking.status = "manual_review"
        booking.failure_reason = "État Duffel inconnu; vérification manuelle requise avant tout nouvel essai."
        db.commit()
        log.exception("Fulfillment uncertain for booking %s", booking.id)
    return booking