from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from .models import CheckoutClaim, uid


def claim_checkout(db, booking, offer, saved_method=None):
    booking.id = uid()
    from .models import AuditLog, Conversation, TripPlan
    from .payments import consent_for
    import json

    plans = (
        db.query(TripPlan)
        .join(Conversation)
        .filter(Conversation.user_id == booking.user_id)
    )
    dossiers = [
        p.conversation_id
        for p in plans
        if any(item.get("id") == offer for item in json.loads(p.selection).values())
    ]
    consent = consent_for(db, booking.user_id)
    db.add(
        AuditLog(
            user_id=booking.user_id,
            action="purchase_authorized",
            details_json=json.dumps(
                {
                    "booking": booking.id,
                    "offer": offer,
                    "plans": dossiers,
                    "amount_minor": booking.amount_minor,
                    "currency": booking.currency,
                    "consent": consent.id if consent else None,
                    "saved_method": saved_method,
                }
            ),
        )
    )
    db.add(booking)
    db.add(CheckoutClaim(key=offer, user_id=booking.user_id, booking_id=booking.id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            409, "Une demande existe déjà. Consultez son statut dans Mes voyages."
        )


def check_modes(settings):
    mode = settings.DUFFEL_MODE
    if mode not in ("test", "live"):
        raise HTTPException(503, "DUFFEL_MODE doit être test ou live.")
    if not (
        settings.DUFFEL_TOKEN.startswith("duffel_" + mode + "_")
        and settings.STRIPE_SECRET_KEY.startswith("sk_" + mode + "_")
        and settings.STRIPE_PUBLISHABLE_KEY.startswith("pk_" + mode + "_")
    ):
        raise HTTPException(
            503,
            "Les clés Duffel et Stripe doivent toutes correspondre au mode configuré.",
        )


def capture_verified(db, booking, intent):
    """Resume capture only for an externally confirmed order and matching authorization."""
    from . import stripe_gateway as stripe
    from .models import StayBooking

    ref = (
        booking.duffel_stay_booking_id
        if isinstance(booking, StayBooking)
        else booking.duffel_order_id
    )
    if not ref or not intent or intent.id != booking.stripe_payment_intent_id:
        raise HTTPException(
            409, "Confirmation fournisseur ou identité du paiement absente."
        )
    if (
        intent.currency.upper() != booking.currency
        or intent.amount != booking.amount_minor
    ):
        raise HTTPException(409, "Le montant autorisé et le dossier divergent.")
    if (
        intent.status == "requires_capture"
        and intent.amount_capturable == booking.amount_minor
    ):
        prefix = (
            "bf_stay_capture_" if isinstance(booking, StayBooking) else "bf_capture_"
        )
        intent = stripe.PaymentIntent.capture(
            intent.id, idempotency_key=prefix + booking.id
        )
    if intent.status == "succeeded":
        booking.status = "booked"
        booking.failure_reason = ""
    else:
        booking.status = "capture_failed"
        booking.failure_reason = (
            "Commande fournisseur confirmée, règlement à rapprocher."
        )
    db.commit()
