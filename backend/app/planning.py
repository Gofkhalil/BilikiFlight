import json
import re
import unicodedata
from decimal import Decimal
from fastapi import HTTPException
from pydantic import ValidationError
from .duffel import Duffel, DuffelError
from .stays import search_hotels
from .local_model import interpret
from .models import Conversation, TripPlan
from .schemas import FlightSearchIn, HotelSearchIn


def owned(db, user_id, cid):
    conversation = db.get(Conversation, cid)
    if not conversation or conversation.user_id != user_id:
        raise HTTPException(404, "Conversation introuvable.")
    plan = db.get(TripPlan, cid)
    if not plan:
        plan = TripPlan(conversation_id=cid)
        db.add(plan)
        db.commit()
    return plan


def norm(text):
    return "".join(
        c
        for c in unicodedata.normalize("NFKD", str(text).lower())
        if not unicodedata.combining(c)
    )


SYNONYMS = [
    ("piscine", "pool"),
    ("wifi", "wi-fi", "internet"),
    ("plage", "beach"),
    ("parking", "car park"),
    ("romantique", "romantic", "honeymoon"),
    ("famille", "family", "familial"),
    ("spa", "wellness"),
    ("petit dejeuner", "breakfast"),
    ("vue sur mer", "sea view", "ocean view"),
    ("centre-ville", "city centre", "city center", "downtown"),
    ("luxe", "luxury"),
]


def matches(hotel, interests):
    source = norm(" ".join(hotel.get("amenities", [])))
    result = []
    for pref in interests:
        word = norm(pref)
        terms = next(
            (group for group in SYNONYMS if any(t in word for t in group)), (word,)
        )
        if any(
            re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", source) for t in terms if t
        ):
            result.append(pref)
    return result


def minutes(flight):
    total = 0
    for sl in flight.get("slices", []):
        match = re.fullmatch(
            r"P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?", sl.get("duration") or ""
        )
        if not match:
            return 10**6
        days, hours, mins = [int(x or 0) for x in match.groups()]
        total += days * 1440 + hours * 60 + mins
    return total or 10**6


def packages(criteria, inventory):
    pairs = []
    for flight in inventory["flights"]:
        for hotel in inventory["hotels"]:
            if (
                not flight.get("amount")
                or not hotel.get("amount")
                or flight["currency"] != hotel["currency"]
            ):
                continue
            pairs.append(
                (Decimal(flight["amount"]) + Decimal(hotel["amount"]), flight, hotel)
            )
    if not pairs:
        return []
    # Totals in different currencies cannot be ranked together.
    currency = criteria.get("currency") or pairs[0][1]["currency"]
    pairs = [row for row in pairs if row[1]["currency"] == currency]
    if not pairs:
        return []
    by_price = sorted(pairs, key=lambda p: p[0])

    def value(row):
        price, flight, hotel = row
        return (
            price / by_price[0][0]
            + Decimal(minutes(flight)) / max(1, min(minutes(r[1]) for r in pairs))
            - Decimal(len(hotel.get("matches", []))) / 2
        )

    comfort = sorted(
        pairs,
        key=lambda p: (
            -len(p[2].get("matches", [])),
            sum(s["stops"] for s in p[1]["slices"]),
            minutes(p[1]),
            p[0],
        ),
    )
    seen = set()
    result = []
    for name, options in [
        ("Économique", by_price),
        ("Équilibré", sorted(pairs, key=value)),
        ("Confort", comfort),
    ]:
        chosen = next(
            (r for r in options if (r[1]["id"], r[2]["id"]) not in seen), None
        )
        if chosen:
            price, f, h = chosen
            seen.add((f["id"], h["id"]))
            budget = criteria.get("budget")
            result.append(
                dict(
                    name=name,
                    flight=f["id"],
                    hotel=h["id"],
                    total=str(price),
                    currency=currency,
                    remaining=str(Decimal(str(budget)) - price)
                    if budget and criteria.get("currency") == currency
                    else None,
                    explanation=f"{f['slices'][0]['carrier']} · {sum(s['stops'] for s in f['slices'])} escale(s) · {h['name']}",
                    matches=h.get("matches", []),
                    price_difference=str(price - by_price[0][0]),
                    duration_minutes=minutes(f) if minutes(f) < 10**6 else None,
                    local_fees=h.get("local_fees"),
                    local_fees_currency=h.get("local_fees_currency"),
                    bag=f.get("checked_bag"),
                    cabin=f.get("cabin"),
                )
            )
    return result


def snapshot(plan):
    c, inv, sel = map(json.loads, [plan.criteria, plan.inventory, plan.selection])
    components = [v for v in sel.values() if isinstance(v, dict) and v.get("amount")]
    totals = {}
    for item in components:
        cur = item["currency"]
        totals[cur] = totals.get(cur, Decimal("0")) + Decimal(item["amount"])
    return dict(
        id=plan.conversation_id,
        revision=plan.revision,
        criteria=c,
        inventory=inv,
        selection=sel,
        packages=packages(c, inv),
        totals={k: str(v) for k, v in totals.items()},
        state="selected"
        if components
        else "offers"
        if any(inv.values())
        else "collecting",
        demo=bool(c.get("demo")),
    )


def select(plan, picks, revision):
    if plan.revision != revision:
        raise HTTPException(409, "Le voyage a changé. Actualisez les propositions.")
    inv = json.loads(plan.inventory)
    sel = json.loads(plan.selection)
    for kind, offer_id in picks.items():
        if offer_id is None:
            sel.pop(kind, None)
            continue
        row = next((x for x in inv[kind + "s"] if x["id"] == offer_id), None)
        if row is None:
            raise HTTPException(
                409, "Cette proposition ne figure plus dans la recherche."
            )
        sel[kind] = row
    plan.selection = json.dumps(sel)
    return sel


def criteria_question(kind, values, language):
    labels = {
        "origin": ("la ville de départ", "the departure city"),
        "destination": ("la destination", "the destination"),
        "city": ("la ville", "the city"),
        "departure_date": ("la date du vol", "the flight date"),
        "check_in_date": ("la date d’arrivée", "the check-in date"),
        "check_out_date": ("la date de départ", "the check-out date"),
        "adults": ("le nombre d’adultes", "the number of adults"),
    }
    en = language == "en"
    missing = ", ".join(
        labels[key][1 if en else 0] for key, value in values.items() if not value
    )
    if not missing:
        return ""
    if en:
        return f"To search for {kind}, please specify {missing}."
    product = "les vols" if kind == "flights" else "les hôtels"
    return f"Pour rechercher {product}, précisez {missing}."


async def plan_turn(db, user, plan, history, message):
    criteria = json.loads(plan.criteria)
    if criteria.get("demo"):
        raise HTTPException(
            409,
            "Ouvrez une conversation pour utiliser LM Studio avec des recherches fournisseur.",
        )
    prefs = json.loads(user.preferences_json)
    decision = await interpret(
        history,
        message,
        criteria,
        prefs.get("dna", {}) if prefs.get("remember") else {},
    )
    patch = decision.patch.model_dump(mode="json", exclude_none=True)
    changed = {k for k, v in patch.items() if criteria.get(k) != v}
    if changed & {"destination", "departure_date", "return_date"}:
        for key in ["check_in_date", "check_out_date"]:
            if key not in patch:
                criteria.pop(key, None)
    if patch.get("return_date") and "one_way" not in patch:
        criteria["one_way"] = False
    criteria.update(patch)
    if criteria.get("one_way"):
        criteria.pop("return_date", None)
    inv = json.loads(plan.inventory)
    sel = json.loads(plan.selection)
    common = {"destination", "adults", "child_ages", "departure_date", "return_date"}
    flight_changed = bool(
        changed
        & (
            common
            | {"origin", "one_way", "cabin_class", "morning", "nonstop", "checked_bag"}
        )
    )
    hotel_changed = (
        bool(
            changed
            & (
                common
                | {
                    "rooms",
                    "check_in_date",
                    "check_out_date",
                    "interests",
                    "refundable_hotel",
                }
            )
        )
        or decision.action == "replace_hotel"
    )
    if flight_changed:
        inv["flights"] = []
        sel.pop("flight", None)
    previous_hotel = sel.get("hotel")
    if hotel_changed:
        inv["hotels"] = []
        sel.pop("hotel", None)
    msg = []
    cards = []
    found = {}
    scope = criteria.get("scope", "both")
    if decision.action != "advice":
        for kind in ("flights", "hotels"):
            if scope not in ("both", kind):
                continue
            if (
                inv[kind]
                and decision.action not in ("compare", "cheaper")
                and not (flight_changed if kind == "flights" else hotel_changed)
            ):
                continue
            try:
                if inv[kind]:
                    results = inv[kind]
                elif kind == "flights":
                    required = {
                        k: criteria.get(k)
                        for k in ("origin", "destination", "departure_date", "adults")
                    }
                    question = criteria_question(kind, required, decision.language)
                    if question:
                        msg.append(question)
                        continue
                    query = FlightSearchIn.model_validate(
                        {
                            k: v
                            for k, v in criteria.items()
                            if k in FlightSearchIn.model_fields
                        }
                    )
                    results = await Duffel().search_flights(db, user.id, query)
                    if criteria.get("morning"):
                        results = [
                            x
                            for x in results
                            if 5 <= int(x["slices"][0]["departure"][11:13]) < 12
                        ]
                    if criteria.get("nonstop"):
                        results = [
                            x
                            for x in results
                            if all(not s["stops"] for s in x["slices"])
                        ]
                    if criteria.get("checked_bag"):
                        results = [x for x in results if x.get("checked_bag")]
                else:
                    args = dict(
                        city=criteria.get("destination"),
                        check_in_date=criteria.get("check_in_date")
                        or criteria.get("departure_date"),
                        check_out_date=criteria.get("check_out_date")
                        or criteria.get("return_date"),
                        adults=criteria.get("adults"),
                    )
                    question = criteria_question(kind, args, decision.language)
                    if question:
                        msg.append(question)
                        continue
                    query = HotelSearchIn(
                        **args,
                        rooms=criteria.get("rooms", 1),
                        currency=criteria.get("currency") or "EUR",
                        child_ages=criteria.get("child_ages", []),
                        free_cancellation=criteria.get("refundable_hotel", False),
                    )
                    results = await search_hotels(db, user.id, query)
                    if decision.action == "replace_hotel" and previous_hotel:
                        others = [
                            r
                            for r in results
                            if (r.get("name"), r.get("address"))
                            != (
                                previous_hotel.get("name"),
                                previous_hotel.get("address"),
                            )
                        ]
                        results = others
                    for row in results:
                        row["matches"] = matches(row, criteria.get("interests", []))
                    results.sort(
                        key=lambda row: (
                            -len(row["matches"]),
                            row.get("currency") or "",
                            Decimal(row.get("amount") or "Infinity"),
                        )
                    )
                if decision.action == "cheaper" or (
                    decision.action == "replace_hotel" and kind == "hotels"
                ):
                    results = sorted(
                        results, key=lambda x: (x["currency"], Decimal(x["amount"]))
                    )
                inv[kind] = results
                cards.extend(results[:4])
                found[kind] = len(results)
                if kind == "hotels" and not results:
                    msg.append(
                        "No matching hotel rate was found for these criteria."
                        if decision.language == "en"
                        else "Aucun tarif hôtelier correspondant à ces critères n’a été trouvé."
                    )
            except (HTTPException, DuffelError, ValidationError) as exc:
                msg.append(
                    str(getattr(exc, "detail", exc))
                    if not isinstance(exc, ValidationError)
                    else "Vérifiez les dates, les âges et le nombre de voyageurs."
                )
    if decision.action == "cheaper":
        for kind, old in list(sel.items()):
            same = [
                row
                for row in inv[kind + "s"]
                if row.get("currency") == old.get("currency") and row.get("amount")
            ]
            if same:
                cheapest = min(same, key=lambda row: Decimal(row["amount"]))
                if Decimal(cheapest["amount"]) < Decimal(old["amount"]):
                    sel[kind] = cheapest
                    msg.append(
                        (
                            "Lower-priced selection"
                            if decision.language == "en"
                            else "Sélection moins chère"
                        )
                        + f" · {old['amount']} → {cheapest['amount']} {old['currency']}."
                    )
    if found:
        if decision.language == "en":
            if decision.action == "replace_hotel" and "hotels" in found:
                summary = f"I updated the hotels and ordered the {found['hotels']} offers by price within each currency."
            else:
                counts = []
                if "flights" in found:
                    counts.append(f"{found['flights']} flights")
                if "hotels" in found:
                    counts.append(f"{found['hotels']} hotels")
                summary = "I found " + " and ".join(counts) + ". The current offers are shown below."
            if decision.action in ("replace_hotel", "cheaper") and "hotels" in found and inv.get("flights"):
                summary += (
                    " Your selected flight is preserved."
                    if sel.get("flight")
                    else " No flight is selected yet; choose one below to keep it."
                )
        else:
            if decision.action == "replace_hotel" and "hotels" in found:
                summary = f"J’ai actualisé les hôtels et classé les {found['hotels']} offres par prix dans chaque devise."
            else:
                counts = []
                if "flights" in found:
                    counts.append(f"{found['flights']} vols")
                if "hotels" in found:
                    counts.append(f"{found['hotels']} hôtels")
                summary = "J’ai trouvé " + " et ".join(counts) + ". Les offres actuelles sont affichées ci-dessous."
            if decision.action in ("replace_hotel", "cheaper") and "hotels" in found and inv.get("flights"):
                summary += (
                    " Le vol sélectionné est conservé."
                    if sel.get("flight")
                    else " Aucun vol n’est encore sélectionné : clique sur « Ajouter le vol » pour le conserver."
                )
        msg.insert(0, summary)
    # Use the model's conversation text only when there is no search outcome to report.
    if not msg and decision.reply:
        msg.append(decision.reply)
    plan.criteria = json.dumps(criteria)
    plan.inventory = json.dumps(inv)
    plan.selection = json.dumps(sel)
    return "\n\n".join(msg), cards
