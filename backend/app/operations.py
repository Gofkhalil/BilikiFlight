"""Service-side recovery. A provider event never creates a second reservation."""

import json
from collections import defaultdict, deque
from time import monotonic
from threading import Lock
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .config import get_settings
from .db import get_db
from .models import Booking, StayBooking, User, StripeEvent, AuditLog
from .security import auth_required, guard_csrf
from . import stripe_gateway as stripe
from .payments import stripe_enabled

router = APIRouter(prefix="/api")
_windows = defaultdict(deque)
_lock = Lock()


async def request_limits(request, call_next):
    path = request.url.path
    origin = request.headers.get("origin", "").rstrip("/")
    if (
        path.startswith("/api/auth/")
        and request.method == "POST"
        and origin
        and origin not in get_settings().origins
    ):
        return JSONResponse(
            {"detail": "Origine non autorisée. Vérifiez FRONTEND_ORIGIN."},
            status_code=403,
        )
    if path in (
        "/api/auth/register",
        "/api/auth/login",
        "/api/auth/forgot",
        "/api/auth/reset",
        "/api/chat",
    ):
        key = (request.client.host if request.client else "local", path)
        now = monotonic()
        with _lock:
            q = _windows[key]
            while q and q[0] <= now - 60:
                q.popleft()
            if len(q) >= 20:
                return JSONResponse(
                    {"detail": "Trop de demandes. Réessayez dans une minute."},
                    status_code=429,
                    headers={"Retry-After": "60"},
                )
            q.append(now)
            if len(_windows) > 1024:
                for k in [k for k, v in _windows.items() if not v or v[-1] < now - 60]:
                    del _windows[k]
    response = await call_next(request)
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@router.post("/duffel/webhook", include_in_schema=False)
async def duffel_event(request: Request, db: Session = Depends(get_db)):
    secret = get_settings().DUFFEL_WEBHOOK_SECRET
    if not secret:
        raise HTTPException(503, "Signature Duffel non configurée.")
    try:
        ev = stripe.Webhook.construct_event(
            await request.body(), request.headers.get("x-duffel-signature", ""), secret
        )
    except stripe.SignatureVerificationError:
        raise HTTPException(400, "Signature Duffel invalide.")
    if not ev.id or not isinstance(ev.type, str):
        raise HTTPException(400, "Événement Duffel invalide.")
    key = "duffel:" + ev.id
    if db.get(StripeEvent, key):
        return {"received": True}
    db.add(StripeEvent(event_id=key))
    data = ev.get("data") or {}
    db.add(
        AuditLog(
            action="duffel." + ev.type[:85],
            details_json=json.dumps(
                {
                    k: data[k]
                    for k in ("id", "quote_id", "booking_id", "order_id")
                    if isinstance(data.get(k), str)
                }
            ),
        )
    )
    # A late positive event may resolve a previously ambiguous order. Never submit a new creation here.
    if ev.type in ("order.created", "stays.booking.created"):
        is_hotel = ev.type.startswith("stays")
        b = (
            db.query(StayBooking).filter_by(quote_id=data.get("quote_id")).first()
            if is_hotel
            else db.query(Booking).filter_by(offer_id=data.get("offer_id")).first()
        )
        remote_id = data.get("booking_id" if is_hotel else "order_id")
        if b and b.status in ("manual_review", "capture_failed") and remote_id:
            await attach_provider_result(
                db, "hotel" if is_hotel else "flight", b, remote_id
            )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if not db.get(StripeEvent, key):
            raise
    return {"received": True}


@router.get("/payments/history")
def transactions(user: User = Depends(auth_required), db: Session = Depends(get_db)):
    rows = []
    for model, kind in [(Booking, "flight"), (StayBooking, "hotel")]:
        for b in db.query(model).filter_by(user_id=user.id).all():
            rows.append(
                dict(
                    id=b.id,
                    kind=kind,
                    status=b.status,
                    amount_minor=b.amount_minor,
                    currency=b.currency,
                    created_at=b.created_at,
                    resumable=bool(
                        b.stripe_payment_intent_id
                        and b.status
                        in ("awaiting_payment", "requires_action", "payment_failed")
                    ),
                    receipt_available=bool(
                        b.stripe_payment_intent_id and b.status == "booked"
                    ),
                )
            )
    return sorted(rows, key=lambda x: x["created_at"], reverse=True)


@router.get("/payments/{kind}/{bid}/receipt")
def receipt(
    kind: str,
    bid: str,
    user: User = Depends(auth_required),
    db: Session = Depends(get_db),
):
    model = {"flight": Booking, "hotel": StayBooking}.get(kind)
    b = db.get(model, bid) if model else None
    if not b or b.user_id != user.id or not b.stripe_payment_intent_id:
        raise HTTPException(404, "Paiement introuvable.")
    stripe_enabled()
    intent = stripe.req(
        "GET",
        "/payment_intents/" + b.stripe_payment_intent_id,
        expand=["latest_charge"],
    )
    charge = intent.latest_charge
    url = charge.get("receipt_url") if isinstance(charge, dict) else None
    if not url or not url.startswith("https://pay.stripe.com/"):
        raise HTTPException(409, "Reçu Stripe indisponible.")
    return {"url": url}


def _payment_mode(settings, kind, booking):
    from .financial import check_modes
    from .stays import check_booking_mode

    if kind == "hotel":
        check_booking_mode(settings, booking.quote_id)
    else:
        check_modes(settings)


async def attach_provider_result(db, kind, booking, remote_id):
    """Verify independent supplier evidence before attaching or capturing."""
    from .duffel import Duffel
    from .stays import get_booked_stay
    from .financial import capture_verified
    from .payments import amount_minor

    s = get_settings()
    if not (
        s.ENABLE_PAYMENT_CAPTURE
        and (s.ENABLE_STAY_BOOKINGS if kind == "hotel" else s.ENABLE_DUFFEL_ORDERS)
    ):
        raise HTTPException(409, "Les opérations financières sont désactivées.")
    _payment_mode(s, kind, booking)
    result = await (
        get_booked_stay(booking, remote_id)
        if kind == "hotel"
        else Duffel().get_order(remote_id)
    )
    if (
        result.get("id") != remote_id
        or (result.get("metadata") or {}).get("bilikiflight_booking_id") != booking.id
        or result.get("total_currency") != booking.currency
        or amount_minor(result.get("total_amount") or "0", booking.currency)
        != booking.amount_minor
    ):
        raise HTTPException(
            409, "Les références ou les montants ne correspondent pas au dossier."
        )
    if kind == "hotel":
        if result.get("status") != "confirmed":
            raise HTTPException(409, "Séjour non confirmé.")
        booking.duffel_stay_booking_id = remote_id
    else:
        if not result.get("booking_reference") or result.get("cancelled_at"):
            raise HTTPException(409, "Commande aérienne non confirmée.")
        booking.duffel_order_id = remote_id
    booking.booking_reference = result.get("booking_reference") or result.get(
        "reference"
    )
    db.commit()
    stripe_enabled()
    capture_verified(
        db, booking, stripe.PaymentIntent.retrieve(booking.stripe_payment_intent_id)
    )


from pydantic import BaseModel, Field
from typing import Literal


class Recovery(BaseModel):
    kind: Literal["flight", "hotel"]
    booking_id: str
    action: Literal["attach", "refund", "release"]
    remote_id: str = Field(default="", max_length=120)
    reason: str = Field(min_length=12, max_length=240)
    verified: Literal[True]


@router.get("/admin/review")
def review(user: User = Depends(auth_required), db: Session = Depends(get_db)):
    if user.id not in get_settings().ADMIN_USER_IDS.replace(" ", "").split(","):
        raise HTTPException(403, "Administrateur requis.")
    return [
        dict(
            kind=kind,
            id=b.id,
            status=b.status,
            reason=b.failure_reason,
            amount_minor=b.amount_minor,
            currency=b.currency,
        )
        for model, kind in [(Booking, "flight"), (StayBooking, "hotel")]
        for b in db.query(model)
        .filter(
            model.status.in_(
                ["fulfilling", "capture_failed", "manual_review", "refund_pending"]
            )
        )
        .all()
    ]


@router.post("/admin/reconcile", dependencies=[Depends(guard_csrf)])
async def recover(
    data: Recovery, user: User = Depends(auth_required), db: Session = Depends(get_db)
):

    s = get_settings()
    if user.id not in s.ADMIN_USER_IDS.replace(" ", "").split(","):
        raise HTTPException(403, "Administrateur requis.")
    if not s.ENABLE_PAYMENT_CAPTURE:
        raise HTTPException(409, "Transactions désactivées.")
    model = StayBooking if data.kind == "hotel" else Booking
    b = db.query(model).filter_by(id=data.booking_id).with_for_update().first()
    if not b or b.status not in (
        "capture_failed",
        "manual_review",
        "fulfilling",
        "refund_pending",
    ):
        raise HTTPException(409, "Aucune opération à rapprocher dans cet état.")
    _payment_mode(s, data.kind, b)
    if not b.stripe_payment_intent_id:
        raise HTTPException(409, "Identifier d’abord le paiement dans Stripe.")
    db.add(
        AuditLog(
            user_id=user.id,
            action="recovery_" + data.action,
            details_json=json.dumps({"booking": b.id, "reason": data.reason}),
        )
    )
    if data.action == "attach":
        await attach_provider_result(db, data.kind, b, data.remote_id)
    else:
        if b.status == "fulfilling":
            raise HTTPException(
                409, "Une émission est en cours. Attendez la réponse du fournisseur."
            )
        if b.duffel_stay_booking_id if data.kind == "hotel" else b.duffel_order_id:
            raise HTTPException(
                409,
                "Une confirmation fournisseur existe. Vérifiez d’abord son annulation et ses pénalités auprès du fournisseur.",
            )
        stripe_enabled()
        pi = stripe.PaymentIntent.retrieve(b.stripe_payment_intent_id)
        if pi.currency.upper() != b.currency or pi.amount != b.amount_minor:
            raise HTTPException(409, "Montants incohérents.")
        if data.action == "release" and pi.status in (
            "requires_capture",
            "requires_payment_method",
            "requires_confirmation",
            "canceled",
        ):
            result = (
                pi
                if pi.status == "canceled"
                else stripe.req(
                    "POST",
                    "/payment_intents/" + pi.id + "/cancel",
                    idempotency_key="release_" + b.id,
                )
            )
            if result.status != "canceled":
                raise HTTPException(409, "Libération à vérifier.")
            b.status = "cancelled"
        elif data.action == "refund" and pi.status == "succeeded":
            result = stripe.req(
                "POST",
                "/refunds",
                payment_intent=pi.id,
                amount=b.amount_minor,
                idempotency_key="refund_" + b.id,
            )
            b.status = "refunded" if result.status == "succeeded" else "refund_pending"
        else:
            raise HTTPException(409, "Le statut Stripe ne permet pas cette opération.")
    db.commit()
    return {"status": b.status}


@router.post("/payments/{kind}/{bid}/resume", dependencies=[Depends(guard_csrf)])
def resume(
    kind: str,
    bid: str,
    user: User = Depends(auth_required),
    db: Session = Depends(get_db),
):
    from .payments import assert_contract

    s = get_settings()
    model = {"flight": Booking, "hotel": StayBooking}.get(kind)
    b = db.get(model, bid) if model else None
    if not b or b.user_id != user.id:
        raise HTTPException(404, "Opération introuvable.")
    if (
        b.status not in ("awaiting_payment", "requires_action", "payment_failed")
        or not b.stripe_payment_intent_id
    ):
        raise HTTPException(409, "Vérifiez le statut de ce dossier.")
    if not (
        s.ENABLE_PAYMENT_CAPTURE
        and (s.ENABLE_STAY_BOOKINGS if kind == "hotel" else s.ENABLE_DUFFEL_ORDERS)
    ):
        raise HTTPException(503, "Transactions désactivées.")
    _payment_mode(s, kind, b)
    stripe_enabled()
    pi = stripe.PaymentIntent.retrieve(b.stripe_payment_intent_id)
    if (
        pi.customer != user.stripe_customer_id
        or pi.amount != b.amount_minor
        or pi.currency.upper() != b.currency
    ):
        raise HTTPException(409, "Le dossier et le paiement doivent être rapprochés.")
    assert_contract(
        db,
        user.id,
        b.amount_minor,
        b.currency,
        (pi.metadata or {}).get("saved_card") == "yes",
    )
    if pi.status not in (
        "requires_payment_method",
        "requires_action",
        "requires_confirmation",
        "requires_capture",
    ):
        raise HTTPException(409, "Cette transaction ne peut plus être reprise.")
    if b.status == "payment_failed":
        b.status = "awaiting_payment"
        b.failure_reason = ""
        db.commit()
    return {
        "client_secret": pi.client_secret,
        "publishable_key": s.STRIPE_PUBLISHABLE_KEY,
        "status": pi.status,
        "saved": (pi.metadata or {}).get("saved_card") == "yes",
    }


@router.post("/admin/check-providers", dependencies=[Depends(guard_csrf)])
async def check_providers(user: User = Depends(auth_required)):
    """Read-only account checks plus a priced hotel search; creates no order or payment."""
    from datetime import date, timedelta
    from .duffel import Duffel, DuffelError
    from .local_model import probe

    s = get_settings()
    if user.id not in s.ADMIN_USER_IDS.replace(" ", "").split(","):
        raise HTTPException(403, "Administrateur requis.")
    results = {"lm_studio": (await probe())["message"]}

    async def attempt(name, path, data=None):
        try:
            reply = await Duffel().request(
                "POST" if data else "GET",
                path,
                data=data,
                params=None if data else {"limit": 1},
            )
            rows = (
                (reply.get("data") or {}).get("results", [])
                if data
                else reply.get("data", [])
            )
            results[name] = f"Accès vérifié · {len(rows)} résultat(s) pour le contrôle."
        except (HTTPException, DuffelError) as exc:
            results[name] = str(getattr(exc, "detail", exc))[:280]

    await attempt("duffel_flights", "/air/airlines")
    from . import nuitee

    if s.NUITEE_API_KEY:
        try:
            day = date.today() + timedelta(days=45)
            result = await nuitee.search_rates(
                dict(
                    cityName="Paris",
                    countryCode="FR",
                    checkin=str(day),
                    checkout=str(day + timedelta(days=2)),
                    currency="EUR",
                    guestNationality=s.NUITEE_GUEST_NATIONALITY,
                    occupancies=[{"adults": 1}],
                    limit=10,
                ),
                s.NUITEE_MODE,
            )
            results["nuitee_hotels"] = (
                f"Accès vérifié · {len(result['data'])} hôtel(s) pour le contrôle."
            )
        except HTTPException as exc:
            results["nuitee_hotels"] = exc.detail
    else:
        results["nuitee_hotels"] = "Ajoutez NUITEE_API_KEY dans backend/.env."
    try:
        stripe_enabled()
        stripe.req("GET", "/balance")
        results["stripe"] = "Clé acceptée par Stripe."
    except (HTTPException, stripe.StripeError) as exc:
        results["stripe"] = str(getattr(exc, "detail", exc))[:280]
    return results
