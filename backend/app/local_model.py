"""LM Studio speaks OpenAI-compatible chat. It produces proposals, never purchases."""

import json
from datetime import date
from typing import Literal, Annotated
import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from .config import get_settings


class Changes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origin: str | None = Field(default=None, min_length=2, max_length=80)
    destination: str | None = Field(default=None, min_length=2, max_length=80)
    departure_date: date | None = None
    return_date: date | None = None
    check_in_date: date | None = None
    check_out_date: date | None = None
    adults: int | None = Field(default=None, ge=1, le=9)
    child_ages: list[Annotated[int, Field(ge=0, le=17)]] | None = Field(
        default=None, max_length=8
    )
    rooms: int | None = Field(default=None, ge=1, le=6)
    budget: float | None = Field(default=None, gt=0, le=10000000, allow_inf_nan=False)
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    cabin_class: Literal["economy", "premium_economy", "business", "first"] | None = (
        None
    )
    interests: list[Annotated[str, Field(min_length=1, max_length=80)]] | None = Field(
        default=None, max_length=12
    )
    cheapest: bool | None = None
    morning: bool | None = None
    nonstop: bool | None = None
    checked_bag: bool | None = None
    refundable_hotel: bool | None = None
    one_way: bool | None = None
    scope: Literal["both", "flights", "hotels"] | None = None


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["plan", "advice", "compare", "cheaper", "replace_hotel"]
    patch: Changes
    reply: str = Field(max_length=1800)
    language: Literal["fr", "en"] = "fr"


def headers():
    token = get_settings().BIONIC_API_KEY
    return {"Authorization": "Bearer " + token} if token else {}


async def probe():
    s = get_settings()
    base = s.BIONIC_URL.rstrip("/")
    report = {"model": s.BIONIC_MODEL, "available": False, "loaded": None}
    try:
        async with httpx.AsyncClient(
            trust_env=False, timeout=3, headers=headers()
        ) as client:
            response = await client.get(base + "/models")
            response.raise_for_status()
            report["available"] = any(
                x.get("id") == s.BIONIC_MODEL for x in response.json()["data"]
            )
            native = await client.get(base.removesuffix("/v1") + "/api/v1/models")
            if native.is_success:
                rows = native.json().get("models", [])
                instances = [
                    i.get("id") for m in rows for i in m.get("loaded_instances", [])
                ]
                report["loaded"] = s.BIONIC_MODEL in instances or any(
                    m.get("key") == s.BIONIC_MODEL and m.get("loaded_instances")
                    for m in rows
                )
        report["message"] = (
            (
                "Modèle chargé"
                if report["loaded"]
                else "Modèle visible, chargement à vérifier"
            )
            if report["available"]
            else "Modèle demandé absent de /v1/models"
        )
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        report["message"] = (
            "Vérifiez le serveur LM Studio, son identifiant de modèle, son port et son jeton."
        )
    return report


async def interpret(history, message, criteria, dna):
    s = get_settings()
    if not s.USE_OLLAMA or s.LLM_PROVIDER.lower() != "bionic":
        raise HTTPException(503, "Activez le fournisseur bionic dans backend/.env.")
    schema = Decision.model_json_schema()
    prompt = """You are Biliki, a French/English travel adviser. Return a JSON decision conforming to the schema.
Only patch explicitly mentioned or unambiguously derived criteria. Preserve all other fields. Never assume exact dates, ages,
number of adults, budget or its currency. Use check_in/out for different hotel dates. A change of hotel should preserve the flight.
Return scope both for flight plus hotel. 'with my wife' is 2 adults.
'Pour moi seul', 'une seule personne, moi' or 'just me' means adults=1 and child_ages=[].
When the party size is clear, do not ask the user to select a traveler. The booking screen handles passenger identity. Fields with null are ignored. Interests are requested preferences,
not claims about hotels. Ask one focused question when information is missing. For inspiration or travel advice use advice and offer
relevant destinations with reasons. Explain official formalities need checking. Reply in the user's language without quoting prices,
bookings or availability. Server alone provides factual offers. Never claim a search succeeded or any purchase occurred.
Your listed actions only read/search. Comparisons and cheaper alternatives use the inventory. Travel DNA is consented background.
Today: """ + date.today().isoformat()
    messages = [
        {
            "role": "system",
            "content": prompt
            + "\nSchema: "
            + json.dumps(schema)
            + "\nCurrent trip: "
            + json.dumps(criteria)
            + "\nTravel DNA: "
            + json.dumps(dna),
        }
    ]
    messages.extend(history[-16:])
    messages.append({"role": "user", "content": message})
    body = {
        "model": s.BIONIC_MODEL,
        "messages": messages,
        "temperature": 0.15,
        "max_tokens": 1600,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "trip_decision", "strict": True, "schema": schema},
        },
    }
    try:
        async with httpx.AsyncClient(
            trust_env=False, timeout=s.LLM_TIMEOUT, headers=headers()
        ) as client:
            url = s.BIONIC_URL.rstrip("/") + "/chat/completions"
            res = await client.post(url, json=body)
            if res.status_code in (400, 422):
                body.pop("response_format")
                res = await client.post(url, json=body)
            if res.status_code == 404:
                raise HTTPException(
                    503,
                    "LM Studio ne trouve pas le modèle demandé. Vérifiez son identifiant dans /v1/models.",
                )
            res.raise_for_status()
            raw = res.json()["choices"][0]["message"]["content"].strip()
            if raw.startswith("```") and raw.endswith("```"):
                raw = "\n".join(raw.splitlines()[1:-1])
            return Decision.model_validate_json(raw)
    except httpx.TimeoutException as exc:
        raise HTTPException(
            504,
            "LM Studio a dépassé le délai de génération. Réessayez ou augmentez LLM_TIMEOUT.",
        ) from exc
    except httpx.ConnectError as exc:
        raise HTTPException(
            503,
            "Serveur LM Studio injoignable. Lancez le serveur local sur le port 1235 puis réessayez.",
        ) from exc
    except (
        httpx.HTTPError,
        KeyError,
        IndexError,
        ValueError,
        TypeError,
        AttributeError,
    ) as exc:
        raise HTTPException(
            502,
            "Réponse LM Studio invalide. Vérifiez le modèle, le jeton et la sortie JSON puis réessayez.",
        ) from exc