"""Génération locale de QR codes au format PNG."""

from io import BytesIO

import qrcode


def make_qr_png(token: str) -> bytes:
    """Génère une image PNG contenant uniquement le jeton opaque du billet."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(token)
    qr.make(fit=True)

    image = qr.make_image(fill_color="black", back_color="white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
