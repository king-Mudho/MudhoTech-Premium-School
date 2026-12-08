"""
Signatories: who may sign certificates, and their signature images.

BR-CRT-017  A signature is stored only as a checked, re-encoded PNG, never at a
            public URL. Scans on white paper have the white made transparent
            and the margins trimmed.
BR-CRT-018  Only active signatories' signatures can be drawn. A layout naming an
            inactive one has a problem, so no template can newly use it and
            issuing from it is refused. Documents already issued keep their
            artwork.
BR-CRT-019  A signatory named by any layout version cannot be deleted; they are
            deactivated instead, which keeps the history readable.
"""

from __future__ import annotations

from django.db import transaction

from apps.certificates.branding import ImageRejected, clean_image
from apps.certificates.models import CertificateLayoutVersion, Signatory
from apps.certificates.services.issuing_service import CertificateError


def _image(upload):
    try:
        return clean_image(upload, kind="signature", transparent_white=True)
    except ImageRejected as exc:
        raise CertificateError(exc.code, exc.message) from exc


def _text(value, label):
    value = (value or "").strip()
    if not value:
        raise CertificateError(f"{label}_required", f"Give the signatory's {label}.")
    return value


@transaction.atomic
def create(*, name, title, signature, user=None) -> Signatory:
    if signature is None:
        raise CertificateError("signature_required", "Upload a scan or photo of the signature.")
    image = _image(signature)
    return Signatory.objects.create(
        name=_text(name, "name"), title=_text(title, "title"), signature_png=image.png,
        width_px=image.width, height_px=image.height, created_by=user, updated_by=user,
    )


@transaction.atomic
def update(*, signatory: Signatory, user=None, **fields) -> Signatory:
    if "name" in fields:
        signatory.name = _text(fields["name"], "name")
    if "title" in fields:
        signatory.title = _text(fields["title"], "title")
    if "is_active" in fields:
        signatory.is_active = fields["is_active"]
    if fields.get("signature") is not None:
        image = _image(fields["signature"])
        signatory.signature_png = image.png
        signatory.width_px, signatory.height_px = image.width, image.height
    signatory.updated_by = user
    signatory.save()
    return signatory


def layouts_using(signatory: Signatory) -> list[int]:
    """Ids of layouts with any version that places this signature."""
    found = set()
    for layout_id, elements in CertificateLayoutVersion.objects.values_list("layout_id", "elements"):
        if any(e.get("type") == "image" and e.get("source") == "signature"
               and e.get("signatory") == signatory.pk for e in elements or []):
            found.add(layout_id)
    return sorted(found)


def delete(*, signatory: Signatory):
    """BR-CRT-019."""
    if layouts_using(signatory):
        raise CertificateError("signatory_in_use",
                               "Layouts use this signature. Deactivate the signatory instead.")
    signatory.delete()
