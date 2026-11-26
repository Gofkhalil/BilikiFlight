import json
import re
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, Request, Response, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response as FileResponse
from sqlalchemy.orm import Session
from . import stripe_gateway as stripe
from .config import get_settings
from .booking_travelers import AccountPassenger, LABELS
from .db import get_db
from .models import (
    User,
    Traveler,
    Consent,
    Conversation,
    Message,
    Booking,
    FlightOffer,
    AuditLog,
    StripeEvent,
    StayBooking,
    StayQuote,
    SessionVersion,
    now,
)
from .security import (
    auth_required,
    guard_csrf,
    hash_password,
    verify_password,
    set_session,
)
from .schemas import (
    RegisterIn,
    LoginIn,
    ProfileIn,
    BookingProfileIn,
    TravelerIn,
    ConsentIn,
    ChatIn,
    FlightSearchIn,
    HotelSearchIn,
    CheckoutIn,
    StayQuoteIn,
    StayCheckoutIn,
)
from .duffel import Duffel, DuffelError
from .planning import owned, plan_turn, snapshot
from .workspace import router
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.exc import IntegrityError
from .payments import (
    setup_card,
    get_payment_methods,
    stripe_enabled,
    create_checkout,
    reconcile_payment,
    consent_for,
)
from .stays import (
    search_hotels,
    fetch_rates,
    create_quote,
    create_stay_checkout,
    reconcile_stay_payment,
    public_stay_booking,
    get_booked_stay,
)
from .ticketing import flight_pdf, stay_pdf

s = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if s.JWT_SECRET.startswith("CHANGE_ME") or len(s.JWT_SECRET) < 32:
        raise RuntimeError(
            "JWT_SECRET doit contenir un secret personnel de 32 caractères minimum. Exécute python bootstrap.py."
        )
    from alembic import command
    from alembic.config import Config
    from pathlib import Path
    from .local_model import probe

    command.upgrade(
        Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head"
    )
    app.state.model_status = await probe()
    yield


app = FastAPI(
    title="BilikiFlight API",
    version="3.0.0",
    description="Plateforme conversationnelle de réservation aérienne.",
    lifespan=lifespan,
)
from . import operations

app.include_router(router)
app.include_router(operations.router)
app.middleware("http")(operations.request_limits)
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(s.origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)


@app.exception_handler(DuffelError)
async def duffel_exception(request: Request, exc: DuffelError):
    return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.exception_handler(stripe.StripeError)
async def stripe_exception(request: Request, exc: stripe.StripeError):
    logging.warning("Requête Stripe en erreur: %s", exc)
    return JSONResponse(
        status_code=502, content={"detail": f"Stripe : {str(exc)[:250]}"}
    )


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "app": "BilikiFlight",
        "llm": "bionic",
        "duffel_configured": bool(s.DUFFEL_TOKEN),
        "stays_enabled": bool(s.NUITEE_API_KEY),
        "hotel_provider": "nuitee",
        "hotel_mode": s.NUITEE_MODE,
        "stay_booking_enabled": s.ENABLE_STAY_BOOKINGS and s.ENABLE_PAYMENT_CAPTURE,
        "stripe_configured": bool(s.STRIPE_SECRET_KEY),
        "bookings_enabled": bool(s.ENABLE_DUFFEL_ORDERS and s.ENABLE_PAYMENT_CAPTURE),
    }


def public_user(u: User):
    passenger = AccountPassenger.from_user(u)
    return {
        "booking_missing": {
            "flight": passenger.missing("flight"),
            "hotel": passenger.missing("hotel"),
        },
        "id": u.id,
        "email": u.email,
        "full_name": u.full_name,
        "phone": u.phone,
        "birth_date": u.birth_date,
        "gender": u.gender,
        "nationality": u.nationality,
        "home_airport": u.home_airport,
        "preferences": json.loads(u.preferences_json or "{}"),
        "admin": u.id in [v.strip() for v in s.ADMIN_USER_IDS.split(",")],
    }


@app.post("/api/auth/register", status_code=201)
def register(data: RegisterIn, response: Response, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == data.email.lower()).first():
        raise HTTPException(409, "Un compte existe déjà avec cet email")
    u = User(
        email=data.email.lower(),
        full_name=data.full_name.strip(),
        password_hash=hash_password(data.password),
    )
    db.add(u)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Un compte existe déjà avec cet email")
    set_session(response, u.id)
    return public_user(u)


@app.post("/api/auth/login")
def login(data: LoginIn, response: Response, db: Session = Depends(get_db)):
    u = db.query(User).filter(User.email == data.email.lower()).first()
    if not u or not verify_password(data.password, u.password_hash):
        raise HTTPException(401, "Identifiants invalides")
    v = db.get(SessionVersion, u.id)
    set_session(response, u.id, v.version if v else 0)
    return public_user(u)


@app.post("/api/auth/logout", dependencies=[Depends(guard_csrf)])
def logout(
    response: Response,
    user: User = Depends(auth_required),
    db: Session = Depends(get_db),
):
    version = db.get(SessionVersion, user.id)
    if version:
        version.version += 1
    else:
        db.add(SessionVersion(user_id=user.id, version=1))
    db.commit()
    response.delete_cookie("bf_session", path="/")
    response.delete_cookie("bf_csrf", path="/")
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: User = Depends(auth_required)):
    return public_user(user)


@app.put("/api/profile", dependencies=[Depends(guard_csrf)])
def profile(
    data: ProfileIn, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    for key in (
        "full_name",
        "phone",
        "birth_date",
        "gender",
        "nationality",
        "home_airport",
    ):
        setattr(user, key, getattr(data, key))
    stored = json.loads(user.preferences_json)
    stored.update(
        {
            k: v
            for k, v in data.preferences.items()
            if k not in ("remember", "dna", "favorites")
        }
    )
    user.preferences_json = json.dumps(stored, ensure_ascii=False)
    db.commit()
    return public_user(user)


@app.patch("/api/profile/booking", dependencies=[Depends(guard_csrf)])
def update_booking_profile(
    data: BookingProfileIn,
    user: User = Depends(auth_required),
    db: Session = Depends(get_db),
):
    updates = data.model_dump(mode="json", exclude_unset=True)
    names = {
        k: updates.pop(k).strip() for k in ("given_name", "family_name") if k in updates
    }
    if names:
        prefs = json.loads(user.preferences_json or "{}")
        prefs.update(names)
        user.preferences_json = json.dumps(prefs, ensure_ascii=False)
    for key, value in updates.items():
        setattr(user, key, (value or "").strip())
    invalid = [
        field
        for field in AccountPassenger.from_user(user).missing("flight")
        if field in data.model_fields_set
    ]
    if invalid:
        db.rollback()
        raise HTTPException(
            422, "À corriger : " + ", ".join(LABELS[k] for k in invalid)
        )
    db.commit()
    return public_user(user)


def public_traveler(t: Traveler):
    return {
        "id": t.id,
        "given_name": t.given_name,
        "family_name": t.family_name,
        "born_on": t.born_on,
        "gender": t.gender,
        "email": t.email,
        "phone_number": t.phone_number,
        "passport_country": t.passport_country,
        "has_passport": bool(t.passport_encrypted),
    }


@app.get("/api/travelers")
def travelers(user: User = Depends(auth_required), db: Session = Depends(get_db)):
    return [
        public_traveler(t)
        for t in db.query(Traveler).filter(Traveler.user_id == user.id).all()
    ]


@app.post("/api/travelers", dependencies=[Depends(guard_csrf)], status_code=201)
def add_traveler(
    data: TravelerIn, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    # Pas de passeport en clair enregistré : module d'identité chiffrée prévu pour une prochaine version.
    if data.passport_number:
        raise HTTPException(
            422,
            "Ne transmets pas de numéro de passeport : stockage désactivé dans cette version",
        )
    t = Traveler(
        user_id=user.id,
        given_name=data.given_name,
        family_name=data.family_name,
        born_on=str(data.born_on),
        gender=data.gender,
        email=data.email,
        phone_number=data.phone_number,
        passport_country=data.passport_country,
    )
    db.add(t)
    db.commit()
    return public_traveler(t)


@app.delete("/api/travelers/{traveler_id}", dependencies=[Depends(guard_csrf)])
def delete_traveler(
    traveler_id: str, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    t = db.get(Traveler, traveler_id)
    if not t or t.user_id != user.id:
        raise HTTPException(404, "Voyageur introuvable")
    db.delete(t)
    db.commit()
    return {"ok": True}


CONTRACT_TEXT = """Contrat BilikiFlight v1.0 — Consentement de mandat limité.
1. Recherche : BilikiFlight peut utiliser vos critères pour consulter les vols et hébergements.
2. Réservation : si vous l'autorisez, le service peut présenter les offres pour achat, sans réservation cachée.
3. Paiement enregistré : si activé séparément, une carte tokenisée conservée exclusivement chez Stripe
   peut être utilisée jusqu'au plafond et dans la devise indiqués, uniquement lorsque vous confirmez
   explicitement un achat précis. Certaines banques peuvent exiger une authentification supplémentaire.
4. Les montants et disponibilités sont réactualisés avant toute tentative de paiement.
5. Le service conserve les conversations, recherches, voyageurs et réservations associées au compte;
   il ne stocke jamais le numéro de carte ou le CVC. Les données sont transmises aux prestataires nécessaires.
6. Vous pouvez révoquer cette autorisation pour les opérations futures.
7. Les annulations/remboursements éventuels sont régis par les conditions du transporteur; BilikiFlight
   n'effectue aucune annulation automatique dans cette première version.
8. Un paiement n'est pas une émission de billet tant que le numéro de réservation Duffel n'est pas reçu.
"""


@app.get("/api/contract")
def contract():
    return {"version": "1.0", "text": CONTRACT_TEXT}


@app.get("/api/consent")
def get_consent(user: User = Depends(auth_required), db: Session = Depends(get_db)):
    c = consent_for(db, user.id)
    if not c:
        return None
    return {
        "version": c.contract_version,
        "allow_search": c.allow_search,
        "allow_book": c.allow_book,
        "allow_saved_payment": c.allow_saved_payment,
        "payment_limit_minor": c.payment_limit_minor,
        "payment_currency": c.payment_currency,
        "accepted_at": c.accepted_at.isoformat(),
    }


@app.post("/api/consent", dependencies=[Depends(guard_csrf)])
def save_consent(
    data: ConsentIn, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    db.query(User).filter_by(id=user.id).with_for_update().first()
    db.query(Consent).filter(
        Consent.user_id == user.id, Consent.revoked_at.is_(None)
    ).update({"revoked_at": now()})
    c = Consent(
        user_id=user.id,
        allow_search=data.allow_search,
        allow_book=data.allow_book,
        allow_saved_payment=data.allow_saved_payment,
        payment_limit_minor=data.payment_limit_minor,
        payment_currency=data.payment_currency.upper(),
    )
    db.add(c)
    db.add(
        AuditLog(
            user_id=user.id,
            action="consent_signed",
            details_json=json.dumps(
                {"version": "1.0", "book": c.allow_book, "saved": c.allow_saved_payment}
            ),
        )
    )
    db.commit()
    return {"ok": True, "version": "1.0"}


@app.post("/api/consent/revoke", dependencies=[Depends(guard_csrf)])
def revoke_consent(user: User = Depends(auth_required), db: Session = Depends(get_db)):
    db.query(User).filter_by(id=user.id).with_for_update().first()
    db.query(Consent).filter(
        Consent.user_id == user.id, Consent.revoked_at.is_(None)
    ).update({"revoked_at": now()})
    db.add(AuditLog(user_id=user.id, action="consent_revoked"))
    db.commit()
    return {"ok": True}


def assert_search(db: Session, user_id: str):
    c = consent_for(db, user_id)
    if not c or not c.allow_search:
        raise HTTPException(403, "Accepte le contrat de recherche avant de commencer")


@app.get("/api/places")
async def places(
    q: str = Query(min_length=2, max_length=80),
    user: User = Depends(auth_required),
    db: Session = Depends(get_db),
):
    assert_search(db, user.id)
    result = await Duffel().request("GET", "/places/suggestions", params={"query": q})
    return [
        {
            "iata_code": p.get("iata_code"),
            "name": p.get("name"),
            "type": p.get("type"),
            "country": p.get("iata_country_code"),
        }
        for p in result.get("data", [])[:10]
    ]


@app.post("/api/flights/search", dependencies=[Depends(guard_csrf)])
async def flight_search(
    data: FlightSearchIn,
    user: User = Depends(auth_required),
    db: Session = Depends(get_db),
):
    assert_search(db, user.id)
    return {"results": await Duffel().search_flights(db, user.id, data)}


@app.post("/api/hotels/search", dependencies=[Depends(guard_csrf)])
async def hotel_search(
    data: HotelSearchIn,
    user: User = Depends(auth_required),
    db: Session = Depends(get_db),
):
    assert_search(db, user.id)
    return {"results": await search_hotels(db, user.id, data)}


@app.post("/api/hotels/results/{search_id}/rates", dependencies=[Depends(guard_csrf)])
async def hotel_rates(
    search_id: str, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    assert_search(db, user.id)
    return await fetch_rates(db, user.id, search_id)


@app.post("/api/hotels/quotes", dependencies=[Depends(guard_csrf)])
async def hotel_quote(
    data: StayQuoteIn,
    user: User = Depends(auth_required),
    db: Session = Depends(get_db),
):
    assert_search(db, user.id)
    return await create_quote(db, user.id, data.rate_id)


@app.post("/api/hotels/checkout", dependencies=[Depends(guard_csrf)])
async def hotel_checkout(
    data: StayCheckoutIn,
    user: User = Depends(auth_required),
    db: Session = Depends(get_db),
):
    if not (data.confirm_purchase and data.accepted_terms):
        raise HTTPException(
            422, "Confirmation explicite et conditions du séjour requises"
        )
    return await create_stay_checkout(
        db,
        user,
        data.quote_id,
        data.travelers,
        data.use_saved_payment,
        data.payment_method_id,
    )


@app.get("/api/hotels/bookings")
def hotel_bookings(user: User = Depends(auth_required), db: Session = Depends(get_db)):
    rows = (
        db.query(StayBooking)
        .filter(StayBooking.user_id == user.id)
        .order_by(StayBooking.created_at.desc())
        .all()
    )
    return [public_stay_booking(b, db) for b in rows]


@app.post("/api/hotels/bookings/{booking_id}/sync", dependencies=[Depends(guard_csrf)])
async def hotel_booking_sync(
    booking_id: str, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    b = db.get(StayBooking, booking_id)
    if not b or b.user_id != user.id:
        raise HTTPException(404, "Séjour introuvable")
    b = await reconcile_stay_payment(db, b)
    return public_stay_booking(b, db)


@app.get("/api/hotels/bookings/{booking_id}/confirmation.pdf")
async def download_hotel_confirmation(
    booking_id: str, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    b = db.get(StayBooking, booking_id)
    if not b or b.user_id != user.id:
        raise HTTPException(404, "Séjour introuvable")
    if b.status != "booked" or not b.duffel_stay_booking_id:
        raise HTTPException(
            409, "La confirmation du séjour n’est pas encore disponible"
        )
    hotel = await get_booked_stay(b, b.duffel_stay_booking_id)
    if b.quote_id.startswith("nuq_"):
        if (hotel.get("metadata") or {}).get("bilikiflight_booking_id") != b.id:
            raise HTTPException(
                409, "La référence Nuitée ne correspond pas à votre séjour."
            )
        hotel["sandbox"] = (
            json.loads(db.get(StayQuote, b.quote_id).summary_json)["_mode"] == "sandbox"
        )
    if (
        hotel.get("id") != b.duffel_stay_booking_id
        or hotel.get("status") != "confirmed"
    ):
        raise HTTPException(409, "Le fournisseur ne confirme plus cette réservation")
    pdf = stay_pdf(hotel, b)
    return FileResponse(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="BilikiFlight-hotel-{b.id[:8]}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@app.get("/api/flights/offers/{offer_id}")
def cached_offer(
    offer_id: str, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    o = db.get(FlightOffer, offer_id)
    if not o or o.user_id != user.id:
        raise HTTPException(404, "Offre introuvable")
    return json.loads(o.payload_json)


@app.get("/api/conversations")
def conversations(user: User = Depends(auth_required), db: Session = Depends(get_db)):
    items = (
        db.query(Conversation)
        .filter(Conversation.user_id == user.id)
        .order_by(Conversation.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {"id": c.id, "title": c.title, "created_at": c.created_at.isoformat()}
        for c in items
    ]


@app.get("/api/conversations/{conversation_id}")
def conversation_messages(
    conversation_id: str,
    user: User = Depends(auth_required),
    db: Session = Depends(get_db),
):
    c = db.get(Conversation, conversation_id)
    if not c or c.user_id != user.id:
        raise HTTPException(404, "Conversation introuvable")
    items = (
        db.query(Message)
        .filter(Message.conversation_id == c.id)
        .order_by(Message.created_at, Message.id)
        .all()
    )
    return {
        "id": c.id,
        "title": c.title,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "cards": json.loads(m.cards_json),
            }
            for m in items
        ],
    }


@app.post("/api/chat", dependencies=[Depends(guard_csrf)])
async def chat(
    data: ChatIn, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    assert_search(db, user.id)
    safe_text = re.sub(
        r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)", "[numéro de carte masqué]", data.message
    )
    safe_text = re.sub(
        r"(?i)\b(?:cvv|cvc)\s*[:=]?\s*\d{3,4}\b", "[code de sécurité masqué]", safe_text
    )
    if data.conversation_id:
        c = db.get(Conversation, data.conversation_id)
        if not c or c.user_id != user.id:
            raise HTTPException(404, "Conversation introuvable")
    else:
        c = Conversation(user_id=user.id, title=safe_text[:75])
        db.add(c)
        db.commit()
    # Évite de conserver les numéros de carte saisis accidentellement dans un message.
    if c.title == "Nouvelle conversation":
        c.title = safe_text[:75]
    plan = owned(db, user.id, c.id)
    previous = (
        db.query(Message)
        .filter(Message.conversation_id == c.id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(16)
        .all()
    )
    previous = [{"role": m.role, "content": m.content} for m in reversed(previous)]
    answer, cards = await plan_turn(db, user, plan, previous, safe_text)
    db.add(Message(conversation_id=c.id, role="user", content=safe_text))
    db.flush()
    msg = Message(
        conversation_id=c.id,
        role="assistant",
        content=answer,
        cards_json=json.dumps(cards, ensure_ascii=False),
    )
    db.add(msg)
    db.commit()
    return {
        "conversation_id": c.id,
        "answer": answer,
        "cards": cards,
        "message_id": msg.id,
        "plan": snapshot(plan),
    }


@app.get("/api/payments/config")
def payment_config(user: User = Depends(auth_required)):
    return {
        "publishable_key": s.STRIPE_PUBLISHABLE_KEY,
        "enabled": bool(s.STRIPE_SECRET_KEY),
        "mode": s.DUFFEL_MODE,
        "hotel_mode": s.NUITEE_MODE,
        "stay_booking_enabled": bool(s.NUITEE_API_KEY)
        and s.ENABLE_STAY_BOOKINGS
        and s.ENABLE_PAYMENT_CAPTURE
        and bool(s.STRIPE_SECRET_KEY and s.STRIPE_PUBLISHABLE_KEY),
        "booking_enabled": s.ENABLE_DUFFEL_ORDERS
        and s.ENABLE_PAYMENT_CAPTURE
        and bool(s.STRIPE_SECRET_KEY and s.STRIPE_PUBLISHABLE_KEY and s.DUFFEL_TOKEN),
    }


@app.post("/api/payments/setup-card", dependencies=[Depends(guard_csrf)])
def setup_payment_method(
    user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    c = consent_for(db, user.id)
    if not c or not c.allow_saved_payment:
        raise HTTPException(403, "Autorisation de paiement enregistré nécessaire")
    return setup_card(db, user)


@app.get("/api/payments/methods")
def methods(user: User = Depends(auth_required), db: Session = Depends(get_db)):
    if not s.STRIPE_SECRET_KEY:
        return []
    return get_payment_methods(db, user)


@app.post("/api/bookings/checkout", dependencies=[Depends(guard_csrf)])
async def checkout(
    data: CheckoutIn, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    if not (data.confirm_purchase and data.accepted_terms):
        raise HTTPException(
            422, "Confirmation explicite du prix et des conditions requise"
        )
    return await create_checkout(
        db,
        user,
        data.offer_id,
        data.travelers,
        data.use_saved_payment,
        data.payment_method_id,
    )


def public_booking(b: Booking):
    return {
        "id": b.id,
        "offer_id": b.offer_id,
        "status": b.status,
        "amount_minor": b.amount_minor,
        "currency": b.currency,
        "booking_reference": b.booking_reference,
        "duffel_order_id": b.duffel_order_id,
        "failure_reason": b.failure_reason,
        "created_at": b.created_at.isoformat(),
    }


@app.get("/api/bookings")
def bookings(user: User = Depends(auth_required), db: Session = Depends(get_db)):
    return [
        public_booking(b)
        for b in db.query(Booking)
        .filter(Booking.user_id == user.id)
        .order_by(Booking.created_at.desc())
        .all()
    ]


@app.get("/api/bookings/{booking_id}")
def booking(
    booking_id: str, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    b = db.get(Booking, booking_id)
    if not b or b.user_id != user.id:
        raise HTTPException(404, "Réservation introuvable")
    return public_booking(b)


@app.get("/api/bookings/{booking_id}/details")
async def flight_booking_details(
    booking_id: str, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    b = db.get(Booking, booking_id)
    if not b or b.user_id != user.id:
        raise HTTPException(404, "Réservation introuvable")
    if not b.duffel_order_id:
        raise HTTPException(409, "Aucune commande Duffel confirmée pour ce voyage")
    order = await Duffel().get_order(b.duffel_order_id)
    docs = [
        {
            "type": d.get("type"),
            "number": d.get("unique_identifier"),
            "passenger_ids": d.get("passenger_ids") or [],
        }
        for d in (order.get("documents") or [])
    ]
    return {
        "reference": order.get("booking_reference") or b.booking_reference,
        "order_id": order.get("id"),
        "passengers": order.get("passengers") or [],
        "slices": order.get("slices") or [],
        "documents": docs,
        "live_mode": order.get("live_mode", False),
        "status": b.status,
    }


@app.get("/api/bookings/{booking_id}/ticket.pdf")
async def download_flight_ticket(
    booking_id: str, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    b = db.get(Booking, booking_id)
    if not b or b.user_id != user.id:
        raise HTTPException(404, "Réservation introuvable")
    if b.status not in ("booked", "capture_failed") or not b.duffel_order_id:
        raise HTTPException(
            409, "Aucun billet disponible : émission Duffel non confirmée"
        )
    order = await Duffel().get_order(b.duffel_order_id)
    if order.get("id") != b.duffel_order_id:
        raise HTTPException(502, "Réponse Duffel incohérente")
    pdf = flight_pdf(order, b)
    return FileResponse(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="BilikiFlight-vol-{b.id[:8]}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@app.post("/api/bookings/{booking_id}/sync", dependencies=[Depends(guard_csrf)])
async def sync_booking(
    booking_id: str, user: User = Depends(auth_required), db: Session = Depends(get_db)
):
    b = db.get(Booking, booking_id)
    if not b or b.user_id != user.id:
        raise HTTPException(404, "Réservation introuvable")
    b = await reconcile_payment(db, b)
    return public_booking(b)


@app.post("/api/payments/webhook", include_in_schema=False)
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    if not s.STRIPE_WEBHOOK_SECRET:
        raise HTTPException(503, "Stripe webhook secret manquant")
    payload = await request.body()
    stripe_enabled()
    try:
        event = stripe.Webhook.construct_event(
            payload,
            request.headers.get("stripe-signature", ""),
            s.STRIPE_WEBHOOK_SECRET,
        )
    except (ValueError, stripe.SignatureVerificationError):
        raise HTTPException(400, "Signature Stripe invalide")
    if db.get(StripeEvent, event.id):
        return {"received": True}
    if event.type == "payment_intent.amount_capturable_updated":
        pi = event.data.object
        b = db.query(Booking).filter(Booking.stripe_payment_intent_id == pi.id).first()
        if b:
            await reconcile_payment(db, b)
        h = (
            db.query(StayBooking)
            .filter(StayBooking.stripe_payment_intent_id == pi.id)
            .first()
        )
        if h:
            await reconcile_stay_payment(db, h)
    elif event.type == "payment_intent.payment_failed":
        pi = event.data.object
        b = db.query(Booking).filter(Booking.stripe_payment_intent_id == pi.id).first()
        if b and b.status in ("awaiting_payment", "requires_action"):
            b.status = "payment_failed"
            db.commit()
        h = (
            db.query(StayBooking)
            .filter(StayBooking.stripe_payment_intent_id == pi.id)
            .first()
        )
        if h and h.status in ("awaiting_payment", "requires_action"):
            h.status = "payment_failed"
            db.commit()
    db.add(StripeEvent(event_id=event.id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if not db.get(StripeEvent, event.id):
            raise
    return {"received": True}


@app.exception_handler(StaleDataError)
async def stale(request, exc):
    return JSONResponse(
        status_code=409,
        content={
            "detail": "Ce dossier a changé dans une autre fenêtre. Actualisez-le."
        },
    )


from fastapi.exceptions import RequestValidationError


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    problems = [
        {"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": problems})