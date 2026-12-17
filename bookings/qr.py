"""QR codes (made with segno): an SVG data URI for the pages, and a PNG for the emails."""

import io

import segno


def qr_image(text: str) -> str:
    """A data URI to put in <img src="...">."""
    return segno.make(text, error="m").svg_data_uri(scale=6, border=1, dark="#0c0d10", light="#ffffff")


def qr_png(text: str, scale: int = 8) -> bytes:
    buffer = io.BytesIO()
    segno.make(text, error="m").save(buffer, kind="png", scale=scale, border=2, dark="#0c0d10", light="#ffffff")
    return buffer.getvalue()
