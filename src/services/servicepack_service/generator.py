"""Printable Service Pack — PDF + QR (plan §10, §14).

Generates a clean, printable checklist/journey pack a citizen can take to the
office. A QR code links back to the live digital version. Degrades to a plain
text pack when reportlab/qrcode are unavailable.
"""

from __future__ import annotations

import io

from src.infrastructure.log import get_logger
from src.services.checklist_service.generator import generate_checklist

log = get_logger(__name__)


def _qr_image(data: str):
    try:
        import qrcode

        return qrcode.make(data)
    except Exception as exc:  # pragma: no cover
        log.debug(f"QR generation unavailable: {exc}")
        return None


async def build_service_pack(service: str, district: str | None, base_url: str = "") -> bytes:
    checklist = await generate_checklist(service, district)
    link = f"{base_url}/services/{service}/checklist" + (f"?district={district}" if district else "")

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        from reportlab.pdfgen import canvas
    except Exception as exc:  # pragma: no cover
        log.warning(f"reportlab unavailable, returning text pack: {exc}")
        return _text_pack(service, district, checklist).encode("utf-8")

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 25 * mm

    c.setFont("Helvetica-Bold", 18)
    c.drawString(20 * mm, y, f"Purawasi Service Pack — {service.replace('_', ' ').title()}")
    y -= 8 * mm
    c.setFont("Helvetica", 11)
    if district:
        c.drawString(20 * mm, y, f"District: {district}")
        y -= 8 * mm

    qr = _qr_image(link or service)
    if qr is not None:
        qr_buf = io.BytesIO()
        qr.save(qr_buf, format="PNG")
        qr_buf.seek(0)
        from reportlab.lib.utils import ImageReader

        c.drawImage(ImageReader(qr_buf), width - 50 * mm, height - 50 * mm,
                    35 * mm, 35 * mm)

    c.setFont("Helvetica-Bold", 13)
    c.drawString(20 * mm, y, "Required documents")
    y -= 7 * mm
    c.setFont("Helvetica", 10)
    for it in checklist["items"]:
        tag = "[community]" if it.get("source") == "community" else ""
        c.drawString(24 * mm, y, f"[ ]  {it['label']}  {tag}")
        y -= 6 * mm
        if y < 30 * mm:
            c.showPage()
            y = height - 25 * mm

    if checklist.get("journey"):
        y -= 4 * mm
        c.setFont("Helvetica-Bold", 13)
        c.drawString(20 * mm, y, "Your journey")
        y -= 7 * mm
        c.setFont("Helvetica", 10)
        for i, step in enumerate(checklist["journey"], 1):
            c.drawString(24 * mm, y, f"{i}. {step}")
            y -= 6 * mm

    c.setFont("Helvetica-Oblique", 8)
    c.drawString(20 * mm, 15 * mm,
                 "Confirm current fees and procedures with the relevant department. Scan QR for the live version.")
    c.showPage()
    c.save()
    buf.seek(0)
    return buf.read()


def _text_pack(service: str, district: str | None, checklist: dict) -> str:
    lines = [f"Purawasi Service Pack — {service}"]
    if district:
        lines.append(f"District: {district}")
    lines.append("\nRequired documents:")
    for it in checklist["items"]:
        tag = " [community]" if it.get("source") == "community" else ""
        lines.append(f"  [ ] {it['label']}{tag}")
    if checklist.get("journey"):
        lines.append("\nJourney:")
        for i, s in enumerate(checklist["journey"], 1):
            lines.append(f"  {i}. {s}")
    return "\n".join(lines)
