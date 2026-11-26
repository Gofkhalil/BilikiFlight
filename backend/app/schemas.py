from datetime import date
from typing import Literal, Annotated
from pydantic import BaseModel, EmailStr, Field, model_validator


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=2, max_length=140)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ProfileIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=140)
    phone: str = Field(default="", max_length=40)
    birth_date: str = ""
    gender: str = ""
    nationality: str = ""
    home_airport: str = ""
    preferences: dict = Field(default_factory=dict)


class BookingProfileIn(BaseModel):
    given_name: str = Field(default="", max_length=100)
    family_name: str = Field(default="", max_length=100)
    birth_date: date | None = None
    phone: str = Field(default="", max_length=40)
    gender: Literal["m", "f", ""] = ""


class TravelerIn(BaseModel):
    given_name: str = Field(min_length=1, max_length=100)
    family_name: str = Field(min_length=1, max_length=100)
    born_on: date
    gender: Literal["m", "f"]
    email: EmailStr
    phone_number: str = Field(min_length=6, max_length=40)
    passport_country: str = ""
    passport_number: str = ""


class ConsentIn(BaseModel):
    allow_search: bool = True
    allow_book: bool = False
    allow_saved_payment: bool = False
    payment_limit_minor: int = Field(default=0, ge=0, le=100_000_000)
    payment_currency: str = Field(default="EUR", min_length=3, max_length=3)
    agree_contract: bool

    @model_validator(mode="after")
    def check(self):
        if not self.agree_contract:
            raise ValueError("Le contrat doit être accepté explicitement.")
        if self.allow_saved_payment and (
            not self.allow_book or self.payment_limit_minor <= 0
        ):
            raise ValueError(
                "Le paiement enregistré nécessite autorisation de réserver et plafond positif."
            )
        return self


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2500)
    conversation_id: str | None = None


class Leg(BaseModel):
    origin: str = Field(min_length=3, max_length=80)
    destination: str = Field(min_length=3, max_length=80)
    departure_date: date


class FlightSearchIn(BaseModel):
    via: list[Leg] = Field(default_factory=list, max_length=4)
    child_ages: list[Annotated[int, Field(ge=0, le=17)]] = Field(
        default_factory=list, max_length=8
    )
    origin: str = Field(min_length=3, max_length=80)
    destination: str = Field(min_length=3, max_length=80)
    departure_date: date
    return_date: date | None = None
    adults: int = Field(default=1, ge=1, le=9)
    cabin_class: Literal["economy", "premium_economy", "business", "first"] = "economy"

    @model_validator(mode="after")
    def check(self):
        if (
            self.adults + len(self.child_ages) > 9
            or sum(x < 2 for x in self.child_ages) > self.adults
        ):
            raise ValueError("Vérifiez le nombre de passagers et de bébés.")
        if self.via and (
            self.return_date
            or any(
                leg.departure_date < prior
                for leg, prior in zip(
                    self.via,
                    [self.departure_date] + [l.departure_date for l in self.via],
                )
            )
        ):
            raise ValueError("Vérifiez la chronologie du trajet multi-destinations.")
        if self.return_date and self.return_date < self.departure_date:
            raise ValueError("La date de retour précède le départ")
        if self.departure_date < date.today():
            raise ValueError("La date de départ est passée")
        return self


class HotelSearchIn(BaseModel):
    currency: str = Field(default="EUR", pattern=r"^[A-Z]{3}$")
    child_ages: list[Annotated[int, Field(ge=0, le=17)]] = Field(
        default_factory=list, max_length=8
    )
    free_cancellation: bool = False
    city: str = Field(min_length=2, max_length=80)
    check_in_date: date
    check_out_date: date
    adults: int = Field(default=2, ge=1, le=12)
    rooms: int = Field(default=1, ge=1, le=6)

    @model_validator(mode="after")
    def check(self):
        if (
            self.check_out_date <= self.check_in_date
            or self.check_in_date < date.today()
        ):
            raise ValueError("Dates de séjour invalides")
        if self.rooms > self.adults:
            raise ValueError("Au moins un adulte par chambre")
        return self


class CheckoutIn(BaseModel):
    offer_id: str
    travelers: list[str] = Field(default_factory=list, max_length=9)
    confirm_purchase: bool
    accepted_terms: bool
    use_saved_payment: bool = False
    payment_method_id: str | None = Field(default=None, pattern=r"^pm_[A-Za-z0-9]+$")


class CheckoutOut(BaseModel):
    booking_id: str
    status: str
    client_secret: str | None = None
    amount: str
    currency: str


class StayQuoteIn(BaseModel):
    rate_id: str = Field(pattern=r"^(rat|nur)_[A-Za-z0-9]+$", max_length=110)


class StayCheckoutIn(BaseModel):
    quote_id: str = Field(pattern=r"^(quo|nuq)_[A-Za-z0-9]+$", max_length=110)
    travelers: list[str] = Field(default_factory=list, max_length=12)
    confirm_purchase: bool
    accepted_terms: bool
    use_saved_payment: bool = False
    payment_method_id: str | None = Field(default=None, pattern=r"^pm_[A-Za-z0-9]+$")