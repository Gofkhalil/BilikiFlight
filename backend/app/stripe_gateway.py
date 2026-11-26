"""Stripe REST adapter: form encoding, idempotency and verified webhook signatures.
Do not send PAN/CVC to this backend; use Stripe Elements in the browser.
"""

import hashlib
import hmac
import json
import time
from urllib.parse import urlencode, quote
import httpx

api_key = ""
BASE = "https://api.stripe.com/v1"


class StripeError(Exception):
    pass


class StripeUncertain(StripeError):
    pass


class SignatureVerificationError(StripeError):
    pass


class DotDict(dict):
    __getattr__ = dict.get


def dot(data):
    if isinstance(data, dict):
        return DotDict({k: dot(v) for k, v in data.items()})
    if isinstance(data, list):
        return [dot(v) for v in data]
    return data


def encode_values(params):
    """Stripe expects nested form keys, e.g. metadata[user_id], arr[0][name]."""
    result = []

    def visit(key, value):
        if value is None:
            return
        if isinstance(value, dict):
            for k, v in value.items():
                visit(f"{key}[{k}]", v)
        elif isinstance(value, (list, tuple)):
            for i, v in enumerate(value):
                visit(f"{key}[{i}]", v)
        elif isinstance(value, bool):
            result.append((key, "true" if value else "false"))
        else:
            result.append((key, str(value)))

    for key, value in params.items():
        if key != "idempotency_key":
            visit(key, value)
    return result


def req(method, path, **params):
    if not api_key:
        raise StripeError("Stripe non configuré")
    idem = params.pop("idempotency_key", None)
    headers = {"Authorization": "Bearer " + api_key}
    if idem:
        headers["Idempotency-Key"] = str(idem)
    try:
        with httpx.Client(timeout=35.0) as client:
            if method == "DELETE":
                response = client.delete(BASE + path, headers=headers)
            elif method == "GET":
                response = client.get(
                    BASE + path, params=encode_values(params), headers=headers
                )
            else:
                response = client.post(
                    BASE + path,
                    content=urlencode(encode_values(params)),
                    headers={
                        **headers,
                        "Content-Type": "application/x-www-form-urlencoded",
                    },
                )
        payload = response.json()
    except httpx.HTTPError as exc:
        raise StripeUncertain("Stripe temporairement inaccessible") from exc
    except ValueError as exc:
        raise StripeUncertain("Réponse Stripe invalide") from exc
    if response.status_code >= 500:
        raise StripeUncertain("Réponse Stripe incertaine. Vérification requise.")
    if response.status_code >= 400:
        error = payload.get("error") or {}
        detail = str(error.get("message") or "Requête Stripe refusée")[:300]
        code = str(error.get("code") or error.get("type") or "")[:55]
        raise StripeError(f"{code}: {detail}" if code else detail)
    return dot(payload)


class Customer:
    @staticmethod
    def create(**kwargs):
        return req("POST", "/customers", **kwargs)


class SetupIntent:
    @staticmethod
    def create(**kwargs):
        return req("POST", "/setup_intents", **kwargs)


class PaymentMethod:
    @staticmethod
    def list(**kwargs):
        return req("GET", "/payment_methods", **kwargs)


class PaymentIntent:
    @staticmethod
    def create(**kwargs):
        return req("POST", "/payment_intents", **kwargs)

    @staticmethod
    def retrieve(id):
        return req("GET", "/payment_intents/" + quote(id, safe=""))

    @staticmethod
    def capture(id, **kwargs):
        return req(
            "POST", "/payment_intents/" + quote(id, safe="") + "/capture", **kwargs
        )


class Webhook:
    @staticmethod
    def construct_event(payload, header, secret):
        fields = {}
        for chunk in header.split(","):
            if "=" in chunk:
                k, v = chunk.strip().split("=", 1)
                fields.setdefault(k, []).append(v)
        if not fields.get("t") or not fields.get("v1"):
            raise SignatureVerificationError("Signature manquante")
        try:
            stamp = int(fields["t"][0])
        except ValueError:
            raise SignatureVerificationError("Horodatage invalide")
        if abs(time.time() - stamp) > 300:
            raise SignatureVerificationError("Signature expirée")
        expected = hmac.new(
            secret.encode(), str(stamp).encode() + b"." + payload, hashlib.sha256
        ).hexdigest()
        if not any(hmac.compare_digest(x, expected) for x in fields["v1"]):
            raise SignatureVerificationError("Signature invalide")
        try:
            return dot(json.loads(payload))
        except ValueError as exc:
            raise SignatureVerificationError("JSON invalide") from exc
