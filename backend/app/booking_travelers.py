"""Resolve a solo passenger from the authenticated account at checkout."""

import json
import re
from dataclasses import dataclass
from datetime import date
from typing import Literal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import Traveler, User

Service = Literal["flight", "hotel"]
LABELS = {
    "given_name": "prénom",
    "family_name": "nom de famille",
    "birth_date": "date de naissance",
    "phone": "téléphone au format international",
    "gender": "sexe indiqué sur le document de voyage",
}


@dataclass(frozen=True)
class AccountPassenger:
    given_name: str
    family_name: str
    born_on: str
    email: str
    phone_number: str
    gender: str

    @classmethod
    def from_user(cls, user: User):
        prefs = json.loads(user.preferences_json or "{}")

        def name(key):
            value = prefs.get(key)
            return value.strip() if isinstance(value, str) else ""

        return cls(
            given_name=name("given_name"),
            family_name=name("family_name"),
            born_on=(user.birth_date or "").strip(),
            email=user.email,
            phone_number=re.sub(r"[\s().-]", "", user.phone or ""),
            gender=(user.gender or "").strip().lower(),
        )

    def missing(self, service: Service) -> list[str]:
        try:
            birth = date.fromisoformat(self.born_on)
            valid_birth = birth.isoformat() == self.born_on and birth <= date.today()
        except ValueError:
            valid_birth = False
        valid = {
            "given_name": 0 < len(self.given_name) <= 100,
            "family_name": 0 < len(self.family_name) <= 100,
            "birth_date": valid_birth,
            "phone": bool(re.fullmatch(r"\+[1-9][0-9]{7,14}", self.phone_number)),
            "gender": service == "hotel" or self.gender in {"m", "f"},
        }
        return [field for field, ok in valid.items() if not ok]


def resolve_travelers(
    db: Session, user: User, ids: list[str], count: int, *, solo: bool, service: Service
) -> list[Traveler | AccountPassenger]:
    if not ids and solo and count == 1:
        passenger = AccountPassenger.from_user(user)
        missing = passenger.missing(service)
        if missing:
            labels = ", ".join(LABELS[field] for field in missing)
            raise HTTPException(
                422, f"Complétez votre profil avant de réserver : {labels}."
            )
        return [passenger]
    if count < 1 or len(ids) != count or len(set(ids)) != count:
        raise HTTPException(
            422, f"Sélectionnez {count} voyageur(s) distinct(s) pour cette offre."
        )
    travelers = []
    for tid in ids:
        traveler = db.get(Traveler, tid)
        if traveler is None or traveler.user_id != user.id:
            raise HTTPException(403, "Voyageur absent de ce compte")
        travelers.append(traveler)
    return travelers