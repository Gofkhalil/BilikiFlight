from datetime import timedelta, date
from hashlib import sha256
import json
import secrets
import smtplib
from email.message import EmailMessage
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import update
from sqlalchemy.orm import Session
from . import stripe_gateway as stripe
from .config import get_settings
from .db import get_db
from .models import (
    User,
    Conversation,
    TripPlan,
    Message,
    Consent,
    Traveler,
    AuditLog,
    Booking,
    StayBooking,
    AccountToken,
    SessionVersion,
    StripeEvent,
    StayQuote,
    StayRate,
    FlightOffer,
    StaySearchResult,
    CheckoutClaim,
    now,
)
from .local_model import probe
from .payments import stripe_enabled
from .planning import owned, snapshot, select
from .security import guard_csrf, auth_required, verify_password, hash_password
from .ticketing import _render

router = APIRouter(prefix="/api")
csrf = [Depends(guard_csrf)]
Auth = Depends(auth_required)
DB = Depends(get_db)


class Pick(BaseModel):
    revision: int
    flight: str | None = None
    hotel: str | None = None


@router.post("/conversations", dependencies=csrf)
def create(user: User = Auth, db: Session = DB):
    c = Conversation(user_id=user.id)
    db.add(c)
    db.flush()
    db.add(TripPlan(conversation_id=c.id))
    db.commit()
    return {"id": c.id}


@router.get("/plans")
def plans(user: User = Auth, db: Session = DB):
    rows = (
        db.query(TripPlan, Conversation)
        .join(Conversation, Conversation.id == TripPlan.conversation_id)
        .filter(Conversation.user_id == user.id)
        .order_by(TripPlan.updated_at.desc())
        .all()
    )
    return [
        dict(
            id=c.id,
            title=c.title,
            updated_at=p.updated_at,
            favorite=c.id in json.loads(user.preferences_json).get("favorites", []),
            **{"criteria": json.loads(p.criteria), "state": snapshot(p)["state"]},
        )
        for p, c in rows
    ]


@router.get("/plans/{cid}")
def get_plan(cid: str, user: User = Auth, db: Session = DB):
    plan = owned(db, user.id, cid)
    result = snapshot(plan)
    flight, hotel = linked_bookings(db, user.id, plan)
    bookings = [x for x in (flight, hotel) if x]
    result["bookings"] = [
        dict(
            kind="flight" if isinstance(x, Booking) else "hotel",
            status=x.status,
            reference=x.booking_reference,
        )
        for x in bookings
    ]
    if bookings:
        if len(bookings) == len(result["selection"]) and all(
            x.status == "booked" for x in bookings
        ):
            result["state"] = "confirmed"
        elif any(x.status in ("manual_review", "capture_failed") for x in bookings):
            result["state"] = "review"
        else:
            result["state"] = "booking"
    return result


@router.put("/plans/{cid}/selection", dependencies=csrf)
def choose(cid: str, data: Pick, user: User = Auth, db: Session = DB):
    plan = owned(db, user.id, cid)
    select(
        plan, data.model_dump(exclude_unset=True, exclude={"revision"}), data.revision
    )
    db.commit()
    return snapshot(plan)


def as_pdf(content, name):
    return Response(
        content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{name}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/plans/{cid}/summary.pdf")
def summary(cid: str, user: User = Auth, db: Session = DB):
    data = snapshot(owned(db, user.id, cid))
    c = data["criteria"]
    rows = [
        ("Départ", c.get("origin")),
        ("Destination", c.get("destination")),
        ("Dates", f"{c.get('departure_date', '?')} / {c.get('return_date', '?')}"),
        ("Budget", f"{c.get('budget', '—')} {c.get('currency', '')}"),
        (
            "Estimation",
            ", ".join(f"{v} {k}" for k, v in data["totals"].items()) or "À construire",
        ),
    ]
    parts = []
    for k, v in data["selection"].items():
        parts.append(
            (
                "Vol" if k == "flight" else "Hôtel",
                [
                    v.get("name") or v.get("slices", [{}])[0].get("carrier", ""),
                    f"{v['amount']} {v['currency']}",
                ],
            )
        )
    return as_pdf(
        _render(
            "Dossier de préparation",
            cid[:8],
            rows,
            parts,
            "Projet de voyage. Retrouvez les confirmations fournisseur dans Mes voyages.",
            data["demo"],
        ),
        "BilikiFlight-dossier",
    )


@router.post("/demo", dependencies=csrf)
def demo(user: User = Auth, db: Session = DB):
    """Isolated sample inventory. Demo IDs never enter the provider offer tables."""
    c = Conversation(user_id=user.id, title="Démonstration · Istanbul")
    db.add(c)
    db.flush()
    dep = date.today() + timedelta(days=40)
    ret = dep + timedelta(days=6)
    criteria = dict(
        origin="Casablanca",
        destination="Istanbul",
        adults=2,
        budget=1500,
        currency="EUR",
        departure_date=str(dep),
        return_date=str(ret),
        demo=True,
        interests=["piscine"],
    )
    flights = []
    hotels = []
    for i, (carrier, amount, hour, stops, duration) in enumerate(
        [
            ("Ligne Azur", 420, "08:20", 1, "PT7H20M"),
            ("Atlas Démo", 560, "09:15", 0, "PT4H45M"),
            ("Ailes du Levant", 680, "14:10", 0, "PT4H40M"),
        ]
    ):
        slices = []
        for a, b, d in [("CMN", "IST", dep), ("IST", "CMN", ret)]:
            slices.append(
                dict(
                    origin=a,
                    destination=b,
                    departure=f"{d}T{hour}",
                    arrival="",
                    carrier=carrier,
                    stops=stops,
                    duration=duration,
                    segments=[],
                )
            )
        flights.append(
            dict(
                id=f"demo-f{i}",
                kind="flight",
                amount=str(amount),
                currency="EUR",
                slices=slices,
                passenger_count=2,
                demo=True,
            )
        )
    for i, (name, price, amenities) in enumerate(
        [
            ("Maison Safran", 390, ["Wi-Fi"]),
            ("Rives de Galata", 585, ["Wi-Fi", "Piscine"]),
            ("Jardin du Bosphore", 720, ["Piscine", "Spa"]),
        ]
    ):
        hotels.append(
            dict(
                id=f"demo-h{i}",
                kind="hotel",
                name=name,
                currency="EUR",
                amount=str(price),
                nightly=str(price / 6),
                amenities=amenities,
                matches=["piscine"] if "Piscine" in amenities else [],
                address="Istanbul · exemple fictif",
                check_in_date=str(dep),
                check_out_date=str(ret),
                rooms=1,
                adults=2,
                demo=True,
            )
        )
    db.add(
        TripPlan(
            conversation_id=c.id,
            criteria=json.dumps(criteria),
            inventory=json.dumps(dict(flights=flights, hotels=hotels)),
        )
    )
    db.add(
        Message(
            conversation_id=c.id,
            role="assistant",
            content="Démonstration avec données fictives. Comparez les hébergements, sélectionnez une combinaison et téléchargez votre dossier.",
            cards_json=json.dumps(flights + hotels),
        )
    )
    db.commit()
    return {"id": c.id}


@router.get("/consent/history")
def history(user: User = Auth, db: Session = DB):
    return [
        dict(
            version=c.contract_version,
            accepted=c.accepted_at,
            revoked=c.revoked_at,
            book=c.allow_book,
            saved=c.allow_saved_payment,
        )
        for c in db.query(Consent)
        .filter_by(user_id=user.id)
        .order_by(Consent.accepted_at.desc())
        .all()
    ]


@router.get("/contract/document.pdf")
def mandate(user: User = Auth, db: Session = DB):
    from .main import CONTRACT_TEXT

    return as_pdf(
        _render(
            "Mandat limité BilikiFlight",
            user.id[:8],
            [("Titulaire", user.full_name)],
            [
                ("Version 1.0", CONTRACT_TEXT.splitlines()),
                (
                    "Historique personnel",
                    [
                        f"{x['accepted']} · version {x['version']} · révocation {x['revoked'] or '—'}"
                        for x in history(user, db)
                    ],
                ),
            ],
            "Consentement enregistré dans le compte.",
        ),
        "BilikiFlight-contrat",
    )


@router.delete("/payments/methods/{method}", dependencies=csrf)
def remove_method(method: str, user: User = Auth, db: Session = DB):
    from urllib.parse import quote

    stripe_enabled()
    if not user.stripe_customer_id:
        raise HTTPException(404, "Carte introuvable.")
    path = "/payment_methods/" + quote(method, safe="")
    result = stripe.req("GET", path)
    if result.customer != user.stripe_customer_id:
        raise HTTPException(404, "Carte introuvable.")
    stripe.req("POST", path + "/detach")
    db.add(AuditLog(user_id=user.id, action="payment_method_detached"))
    db.commit()
    return {"ok": True}


class Preferences(BaseModel):
    remember: bool = False
    style: str = Field(default="", max_length=100)
    airline: str = Field(default="", max_length=100)
    currency: str = Field(default="EUR", pattern="^[A-Z]{3}$")
    budget: int | None = Field(default=None, gt=0, le=10000000)


@router.put("/preferences", dependencies=csrf)
def save_preferences(data: Preferences, user: User = Auth, db: Session = DB):
    prefs = json.loads(user.preferences_json)
    prefs.update(
        remember=data.remember,
        dna=data.model_dump(exclude={"remember"}) if data.remember else {},
    )
    user.preferences_json = json.dumps(prefs)
    db.add(
        AuditLog(
            user_id=user.id,
            action="preferences_consent" if data.remember else "preferences_revoked",
        )
    )
    db.commit()
    return prefs


@router.get("/account/export")
def export(user: User = Auth, db: Session = DB):
    from .main import (
        public_user,
        public_traveler,
        public_booking,
        conversation_messages,
    )
    from .stays import public_stay_booking

    def rows(model):
        return db.query(model).filter_by(user_id=user.id).all()

    data = dict(
        profile=public_user(user),
        travelers=[public_traveler(x) for x in rows(Traveler)],
        contracts=history(user, db),
        plans=[
            snapshot(p)
            for p in db.query(TripPlan)
            .join(Conversation)
            .filter(Conversation.user_id == user.id)
        ],
        flights=[public_booking(b) for b in rows(Booking)],
        hotels=[public_stay_booking(b, db) for b in rows(StayBooking)],
        conversations=[
            conversation_messages(c.id, user, db) for c in rows(Conversation)
        ],
    )
    return Response(
        json.dumps(data, ensure_ascii=False, default=str),
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="BilikiFlight-export.json"',
            "Cache-Control": "no-store",
        },
    )


class Password(BaseModel):
    password: str = Field(min_length=1, max_length=128)


@router.post("/account/delete", dependencies=csrf)
def delete_account(
    data: Password, response: Response, user: User = Auth, db: Session = DB
):
    if not verify_password(data.password, user.password_hash):
        raise HTTPException(403, "Mot de passe incorrect.")
    if any(
        db.query(t).filter_by(user_id=user.id).first() for t in (Booking, StayBooking)
    ):
        raise HTTPException(
            409,
            "Ce compte contient des opérations financières. Contactez le gestionnaire pour la clôture accompagnée.",
        )
    if user.stripe_customer_id:
        stripe_enabled()
        stripe.req("DELETE", "/customers/" + user.stripe_customer_id)
    ids = db.query(Conversation.id).filter_by(user_id=user.id)
    for t in (Message, TripPlan):
        db.query(t).filter(t.conversation_id.in_(ids.statement)).delete(
            synchronize_session=False
        )
    for model in (
        AccountToken,
        SessionVersion,
        CheckoutClaim,
        StayQuote,
        StayRate,
        StaySearchResult,
        FlightOffer,
        Consent,
        AuditLog,
        Conversation,
    ):
        db.query(model).filter_by(user_id=user.id).delete(synchronize_session=False)
    db.delete(user)
    db.commit()
    for k in ("bf_session", "bf_csrf"):
        response.delete_cookie(k, path="/")
    return {"ok": True}


class ResetRequest(BaseModel):
    email: EmailStr


class Reset(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    password: str = Field(min_length=10, max_length=128)


@router.post("/auth/forgot")
def forgot(data: ResetRequest, db: Session = DB):
    s = get_settings()
    if not (s.SMTP_HOST and s.SMTP_FROM):
        raise HTTPException(
            503,
            "L’envoi des liens nécessite la configuration SMTP par le gestionnaire.",
        )
    u = db.query(User).filter_by(email=str(data.email).lower()).first()
    if u:
        raw = secrets.token_urlsafe(48)
        digest = sha256(raw.encode()).hexdigest()
        db.add(
            AccountToken(
                user_id=u.id, digest=digest, expires_at=now() + timedelta(minutes=20)
            )
        )
        mail = EmailMessage()
        mail["Subject"] = "Réinitialiser votre accès BilikiFlight"
        mail["From"] = s.SMTP_FROM
        mail["To"] = u.email
        mail.set_content(
            "Ce lien personnel expire dans 20 minutes.\n"
            + s.FRONTEND_ORIGIN.rstrip("/")
            + "/reset#token="
            + raw
        )
        try:
            import ssl

            with smtplib.SMTP(s.SMTP_HOST, s.SMTP_PORT, timeout=10) as server:
                server.starttls(context=ssl.create_default_context())
                if s.SMTP_USER:
                    server.login(s.SMTP_USER, s.SMTP_PASSWORD)
                server.send_message(mail)
            db.commit()
        except (OSError, smtplib.SMTPException):
            db.rollback()
    return {"message": "Si ce compte existe, un lien vous sera envoyé."}


@router.post("/auth/reset")
def reset(data: Reset, db: Session = DB):
    digest = sha256(data.token.encode()).hexdigest()
    res = db.execute(
        update(AccountToken)
        .where(
            AccountToken.digest == digest,
            AccountToken.used == False,
            AccountToken.expires_at > now(),
        )
        .values(used=True)
    )
    if res.rowcount != 1:
        raise HTTPException(400, "Lien expiré ou déjà utilisé.")
    u = db.get(User, db.get(AccountToken, digest).user_id)
    u.password_hash = hash_password(data.password)
    db.query(AccountToken).filter_by(user_id=u.id).update({"used": True})
    version = db.get(SessionVersion, u.id)
    if version:
        version.version += 1
    else:
        db.add(SessionVersion(user_id=u.id, version=1))
    db.commit()
    return {"ok": True}


@router.get("/admin/diagnostics")
async def diagnostics(request: Request, user: User = Auth, db: Session = DB):
    s = get_settings()
    if user.id not in [x.strip() for x in s.ADMIN_USER_IDS.split(",")]:
        raise HTTPException(403, "Accès administrateur requis.")
    from .main import health

    report = await probe()
    request.app.state.model_status = report
    return dict(
        configuration=health(),
        model=report,
        mode=s.DUFFEL_MODE,
        users=db.query(User).count(),
        flights=db.query(Booking).count(),
        stays=db.query(StayBooking).count(),
        review=sum(
            db.query(t)
            .filter(t.status.in_(["manual_review", "capture_failed", "fulfilling"]))
            .count()
            for t in (Booking, StayBooking)
        ),
        webhooks=db.query(StripeEvent).count(),
        events=[
            dict(action=x.action, date=x.created_at)
            for x in db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(30)
        ],
    )


@router.post("/plans/{cid}/favorite", dependencies=csrf)
def favorite(cid: str, user: User = Auth, db: Session = DB):
    owned(db, user.id, cid)
    prefs = json.loads(user.preferences_json)
    ids = set(prefs.get("favorites", []))
    if cid in ids:
        ids.remove(cid)
    else:
        ids.add(cid)
    prefs["favorites"] = sorted(ids)
    user.preferences_json = json.dumps(prefs)
    db.commit()
    return {"favorite": cid in ids}


def linked_bookings(db, user_id, plan):
    selection = json.loads(plan.selection)
    flight_id = (selection.get("flight") or {}).get("id")
    hotel_id = (selection.get("hotel") or {}).get("id")
    flight = (
        db.query(Booking)
        .filter_by(user_id=user_id, offer_id=flight_id)
        .order_by(Booking.created_at.desc())
        .first()
        if flight_id
        else None
    )
    hotel = (
        (
            db.query(StayBooking)
            .join(StayQuote, StayBooking.quote_id == StayQuote.id)
            .join(StayRate, StayQuote.rate_id == StayRate.id)
            .filter(
                StayBooking.user_id == user_id, StayRate.search_result_id == hotel_id
            )
            .order_by(StayBooking.created_at.desc())
            .first()
        )
        if hotel_id
        else None
    )
    return flight, hotel


@router.get("/plans/{cid}/documents.zip")
async def dossier(cid: str, user: User = Auth, db: Session = DB):
    from io import BytesIO
    from zipfile import ZipFile, ZIP_DEFLATED
    from .main import download_flight_ticket, download_hotel_confirmation

    p = owned(db, user.id, cid)
    flight, hotel = linked_bookings(db, user.id, p)
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as z:
        z.writestr("Recapitulatif.pdf", summary(cid, user, db).body)
        records = {b.id: b for b in (flight, hotel) if b}
        audit = db.query(AuditLog).filter_by(
            user_id=user.id, action="purchase_authorized"
        )
        for event in audit:
            proof = json.loads(event.details_json)
            if cid in proof.get("plans", []):
                bid = proof["booking"]
                b = db.get(Booking, bid) or db.get(StayBooking, bid)
                if b and b.user_id == user.id:
                    records[bid] = b
        for b in records.values():
            if (
                isinstance(b, Booking)
                and b.status in ("booked", "capture_failed")
                and b.duffel_order_id
            ):
                z.writestr(
                    f"Vol-{b.id[:8]}.pdf",
                    (await download_flight_ticket(b.id, user, db)).body,
                )
            if isinstance(b, StayBooking) and b.status == "booked":
                z.writestr(
                    f"Hotel-{b.id[:8]}.pdf",
                    (await download_hotel_confirmation(b.id, user, db)).body,
                )
    return Response(
        out.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="BilikiFlight-{cid[:8]}.zip"',
            "Cache-Control": "no-store",
        },
    )


class ScopedMandate(BaseModel):
    scope: Literal["flight", "hotel"]
    limit_minor: int = Field(gt=0, le=100000000)
    currency: str = Field(pattern="^[A-Z]{3}$")
    method: str = Field(pattern=r"^pm_[A-Za-z0-9]+$")
    until: date
    trigger: str = Field(min_length=8, max_length=200)
    agree: Literal[True]


@router.get("/authorizations")
def mandates(user: User = Auth, db: Session = DB):
    rows = (
        db.query(AuditLog)
        .filter(
            AuditLog.user_id == user.id,
            AuditLog.action.in_(["mandate_granted", "mandate_revoked"]),
        )
        .order_by(AuditLog.created_at)
        .all()
    )
    result = {}
    for row in rows:
        item = json.loads(row.details_json)
        if row.action == "mandate_granted":
            result[row.id] = dict(
                id=row.id, created=row.created_at, revoked=False, **item
            )
        elif item["grant"] in result:
            result[item["grant"]]["revoked"] = True
    from .payments import consent_for

    consent = consent_for(db, user.id)
    for item in result.values():
        if (
            not consent
            or not consent.allow_saved_payment
            or str(consent.id) != item.get("consent_id")
        ):
            item["revoked"] = True
    return list(result.values())


@router.post("/authorizations", dependencies=csrf)
def grant(data: ScopedMandate, user: User = Auth, db: Session = DB):
    from .payments import get_payment_methods, assert_contract, consent_for

    if data.until < date.today():
        raise HTTPException(422, "L’autorisation a déjà expiré.")
    assert_contract(db, user.id, data.limit_minor, data.currency, True)
    cards = get_payment_methods(db, user)
    if not any(c["id"] == data.method for c in cards):
        raise HTTPException(404, "Carte introuvable.")
    row = AuditLog(
        user_id=user.id,
        action="mandate_granted",
        details_json=json.dumps(
            dict(data.model_dump(mode="json"), consent_id=consent_for(db, user.id).id)
        ),
    )
    db.add(row)
    db.commit()
    return {"id": row.id}


@router.delete("/authorizations/{grant_id}", dependencies=csrf)
def revoke_grant(grant_id: str, user: User = Auth, db: Session = DB):
    row = db.get(AuditLog, grant_id)
    if not row or row.user_id != user.id or row.action != "mandate_granted":
        raise HTTPException(404, "Autorisation introuvable.")
    db.add(
        AuditLog(
            user_id=user.id,
            action="mandate_revoked",
            details_json=json.dumps({"grant": grant_id}),
        )
    )
    db.commit()
    return {"ok": True}


@router.get("/notifications")
def notifications(user: User = Auth, db: Session = DB):
    labels = {
        "booked": "Réservation confirmée",
        "manual_review": "Un rapprochement fournisseur est en cours",
        "capture_failed": "Votre règlement doit être vérifié",
        "payment_failed": "Le paiement demande une intervention",
        "requires_action": "Votre banque peut demander une confirmation",
        "awaiting_payment": "Paiement à compléter",
        "cancelled": "Autorisation libérée",
        "refunded": "Remboursement confirmé",
        "refund_pending": "Remboursement en cours",
        "fulfilling": "Demande envoyée au fournisseur",
    }
    result = []
    for model, title in [(Booking, "Vol"), (StayBooking, "Hôtel")]:
        for b in (
            db.query(model)
            .filter_by(user_id=user.id)
            .order_by(model.created_at.desc())
            .limit(30)
        ):
            result.append(
                dict(
                    id=b.id,
                    title=title + " · " + labels.get(b.status, b.status),
                    reference=b.booking_reference,
                    created_at=b.created_at,
                )
            )
    return sorted(result, key=lambda b: b["created_at"], reverse=True)
