"""Confirmation PDF built from fresh Duffel data (never a fabricated boarding pass).
The authoritative e-ticket numbers are order.documents[type=electronic_ticket].
"""

from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from .models import Booking
from .config import get_settings

NAVY = colors.HexColor("#13263f")
TEAL = colors.HexColor("#009e9e")
LIGHT = colors.HexColor("#ebf6f5")
GRAY = colors.HexColor("#586a7b")


def _clean(text):
    return escape(str(text or "—"))


def _render(title, reference, rows, sections, footer, test=False, provider="Duffel"):
    out = BytesIO()
    doc = SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=19 * mm,
        rightMargin=19 * mm,
        topMargin=18 * mm,
        bottomMargin=22 * mm,
        title=title,
    )
    title_style = ParagraphStyle(
        "bf_title", fontName="Helvetica-Bold", fontSize=21, leading=26, textColor=NAVY
    )
    lead = ParagraphStyle(
        "bf_lead", fontName="Helvetica", fontSize=10, leading=15, textColor=GRAY
    )
    body = ParagraphStyle(
        "bf_body",
        fontName="Helvetica",
        fontSize=9.2,
        leading=14,
        textColor=NAVY,
        spaceAfter=2,
    )
    sub = ParagraphStyle(
        "bf_sub",
        fontName="Helvetica-Bold",
        fontSize=11.5,
        leading=16,
        textColor=TEAL,
        spaceBefore=12,
        spaceAfter=6,
    )
    story = [
        Paragraph("BILIKIFLIGHT  /  DOCUMENT DE VOYAGE", lead),
        Spacer(1, 11),
        Paragraph(_clean(title), title_style),
        Spacer(1, 7),
        Paragraph("Référence du dossier · <b>" + _clean(reference) + "</b>", body),
        Spacer(1, 12),
    ]
    if test:
        story += [
            Paragraph(
                "<b>MODE TEST — Document de demonstration, non valable pour voyager.</b>",
                ParagraphStyle(
                    "test", parent=body, textColor=colors.HexColor("#a1481c")
                ),
            ),
            Spacer(1, 10),
        ]
    for key, value in rows:
        story.append(Paragraph("<b>" + _clean(key) + "</b> : " + _clean(value), body))
    for label, records in sections:
        story.append(Paragraph(_clean(label), sub))
        if not records:
            story.append(Paragraph("Information non fournie par le prestataire.", body))
        for record in records:
            story.append(Paragraph(_clean(record), body))
    story += [
        Spacer(1, 16),
        Paragraph(_clean(footer), lead),
        Paragraph(
            f"Ce document est genere par BilikiFlight a partir des informations de {provider}.",
            lead,
        ),
    ]

    def page(canvas, doc):
        canvas.setStrokeColor(colors.HexColor("#dce7e9"))
        canvas.line(19 * mm, 18 * mm, A4[0] - 19 * mm, 18 * mm)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(GRAY)
        canvas.drawString(
            19 * mm,
            13 * mm,
            "BilikiFlight · "
            + ("ENVIRONNEMENT TEST" if test else "Confirmation de voyage"),
        )
        canvas.drawRightString(A4[0] - 19 * mm, 13 * mm, "Page " + str(doc.page))

    doc.build(story, onFirstPage=page, onLaterPages=page)
    return out.getvalue()


def flight_pdf(order: dict, booking: Booking):
    docs = [
        d for d in order.get("documents") or [] if d.get("type") == "electronic_ticket"
    ]
    rows = [
        ("Statut BilikiFlight", booking.status),
        ("Commande Duffel", order.get("id", booking.duffel_order_id)),
        (
            "Compagnie proprietaire",
            (order.get("owner") or {}).get("name", "Non indiquee"),
        ),
        (
            "Montant",
            f"{order.get('total_amount') or ''} {order.get('total_currency') or booking.currency}",
        ),
    ]
    pax_ids = {
        p.get("id"): f"{p.get('given_name', '')} {p.get('family_name', '')}".strip()
        for p in order.get("passengers") or []
    }
    sections = []
    for index, slc in enumerate(order.get("slices") or [], 1):
        recs = []
        for seg in slc.get("segments") or []:
            op = seg.get("operating_carrier") or seg.get("marketing_carrier") or {}
            recs.append(
                f"{(seg.get('origin') or {}).get('iata_code', '')} - {(seg.get('destination') or {}).get('iata_code', '')} | {seg.get('departing_at', '')} -> {seg.get('arriving_at', '')} | {op.get('name', '')} {seg.get('operating_carrier_flight_number') or seg.get('marketing_carrier_flight_number') or ''}"
            )
        sections.append((f"Vol / trajet {index}", recs))
    sections.append(("Passagers", list(pax_ids.values())))
    if docs:
        sections.append(
            (
                "Numero(s) de billet electronique fournis par Duffel",
                [
                    str(doc.get("unique_identifier"))
                    + " — "
                    + ", ".join(
                        pax_ids.get(pid, pid) for pid in doc.get("passenger_ids") or []
                    )
                    for doc in docs
                ],
            )
        )
        title = "Confirmation et références de billet électronique"
    else:
        sections.append(
            (
                "Billet electronique",
                [
                    "Aucun numero de billet electronique fourni par Duffel pour cette commande. Le document est une confirmation, PAS un billet electronique."
                ],
            )
        )
        title = "Confirmation de reservation aerienne"
    return _render(
        title,
        order.get("booking_reference") or booking.booking_reference,
        rows,
        sections,
        "Ce document n'est pas une carte d'embarquement. Consultez le transporteur pour les formalites.",
        test=not bool(order.get("live_mode")),
    )


def stay_pdf(stay: dict, booking):
    acc = stay.get("accommodation") or {}
    addr = (acc.get("location") or {}).get("address") or {}
    rows = [
        ("Hotel", acc.get("name") or "Hebergement"),
        (
            "Adresse",
            ", ".join(
                str(v)
                for v in [
                    addr.get("line_one"),
                    addr.get("city_name"),
                    addr.get("country_code"),
                ]
                if v
            ),
        ),
        ("Arrivee", stay.get("check_in_date")),
        ("Depart", stay.get("check_out_date")),
        ("Chambres", stay.get("rooms")),
        ("Reference fournisseur", stay.get("id", booking.duffel_stay_booking_id)),
        ("Statut du sejour", stay.get("status")),
    ]
    names = [
        f"{g.get('given_name', '')} {g.get('family_name', '')}".strip()
        for g in stay.get("guests") or []
    ]
    key_info = (acc.get("key_collection") or {}).get("instructions")
    sections = [
        ("Voyageurs", names),
        ("Instructions pour les cles", [key_info] if key_info else []),
    ]
    return _render(
        "Confirmation de reservation hotel",
        stay.get("reference") or booking.booking_reference,
        rows,
        sections,
        "Ce document est une confirmation de reservation, pas un justificatif de paiement ni une carte bancaire.",
        test=stay.get("sandbox", get_settings().DUFFEL_MODE == "test"),
        provider=stay.get("provider") or "Duffel",
    )
