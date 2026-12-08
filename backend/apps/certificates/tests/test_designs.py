"""
Design-pack documents: rendering, sanitising, QR codes, verification,
idempotency, eligibility and privacy on cards (BR-CRT-007 … BR-CRT-011).
"""

import re
from datetime import date, timedelta

import pytest
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone

from apps.certificates.designs import CERTIFICATE_DESIGNS, ID_CARD_DESIGNS
from apps.certificates.designs.render import (
    DesignError,
    load_asset,
    render_certificate,
    render_id_card,
)
from apps.certificates.models import CertificateTemplate, IdCardTemplate, IssuedDocument
from apps.certificates.services import issuing_service
from apps.certificates.services.issuing_service import CertificateError

# ------------------------------------------------------------------ helpers


def _decode_qr(svg: str) -> str:
    """Rasterise the QR path in a rendered SVG and read it back."""
    zxingcpp = pytest.importorskip("zxingcpp")
    from PIL import Image, ImageDraw

    match = re.search(r'aria-label="Verification code">.*?d="([^"]+)"', svg)
    assert match, "no verification code in the artwork"
    runs = re.findall(r"M(\d+) (\d+)h(\d+)", match.group(1))
    modules = max(int(c) + int(w) for c, _, w in runs) + 2  # + right quiet zone
    px = 8
    image = Image.new("L", (modules * px, modules * px), 255)
    draw = ImageDraw.Draw(image)
    for c, r, w in runs:
        c, r, w = int(c), int(r), int(w)
        draw.rectangle([c * px, r * px, (c + w) * px - 1, (r + 1) * px - 1], fill=0)
    results = zxingcpp.read_barcodes(image)
    assert results, "the QR code did not decode"
    return results[0].text


def _texts(svg: str) -> str:
    return " ".join(re.findall(r">([^<>]+)<", svg))


@pytest.fixture
def designed_certificate(db, seeded):
    return CertificateTemplate.objects.create(
        name="Merit award", audience="learner", design="merit",
        body="for consistent effort in [class] during the year.",
        status="approved",
    )


@pytest.fixture
def designed_card(db, seeded):
    return IdCardTemplate.objects.create(
        name="Student card", audience="learner", design="student-navy",
        title="Student Identity Card",
        visible_fields=["admission_no", "name", "class", "dob", "blood_group", "address"],
        valid_months=12,
        status="approved",
    )


# ------------------------------------------------------------ pure rendering


@pytest.mark.parametrize("key", sorted(CERTIFICATE_DESIGNS))
def test_every_certificate_design_renders_both_ways(key):
    design = CERTIFICATE_DESIGNS[key]
    common = dict(
        school_name="Test School", school_motto="Learn well", title=design.title,
        recipient_name="Test Learner", wording=design.default_wording,
        award_date_label="Awarded on 1 March 2026",
    )
    sample = render_certificate(design, **common, sample=True).svg
    assert "SAMPLE" in sample and "{{" not in sample

    issued = render_certificate(
        design, **common, serial="CRT-000123",
        verify_url="http://localhost:3000/verify/abcDEF123", sample=False,
    ).svg
    assert "{{" not in issued
    assert "SAMPLE" not in issued and "NOT VALID" not in issued
    assert "CRT-000123" in issued
    assert _decode_qr(issued) == "http://localhost:3000/verify/abcDEF123"


@pytest.mark.parametrize("key", sorted(ID_CARD_DESIGNS))
def test_every_card_design_renders_front_and_back(key):
    design = ID_CARD_DESIGNS[key]
    common = dict(
        school_name="Test School", school_contact="+263 000 000",
        cardholder_name="Test Holder", role_detail="Form 1 A",
        card_number="IDC-000001", validity_label="31 December 2026",
    )
    front = render_id_card(design, side="front", sample=False, **common)
    back = render_id_card(design, side="back", sample=False,
                          verify_url="http://localhost:3000/verify/tok", **common)
    for svg in (front.svg, back.svg):
        assert "{{" not in svg and "SAMPLE" not in svg and "/ FRONT" not in svg
    assert "no_photo" in front.warnings
    assert _decode_qr(back.svg) == "http://localhost:3000/verify/tok"
    assert "does not grant access" not in _texts(back.svg).replace("does not by itself grant", "")


def test_values_are_escaped_not_interpreted():
    design = CERTIFICATE_DESIGNS["merit"]
    svg = render_certificate(
        design, school_name="A & B <School>", school_motto="", title="Merit",
        recipient_name='<script>alert(1)</script>', wording="ok",
        award_date_label="today", sample=True,
    ).svg
    assert "<script>" not in svg
    assert "&lt;script&gt;" in svg
    assert "A &amp; B &lt;School&gt;" in svg


def test_a_long_name_is_shrunk_not_cut():
    design = CERTIFICATE_DESIGNS["graduation"]
    result = render_certificate(
        design, school_name="S", school_motto="", title="Graduation",
        recipient_name="Anesu Tinotenda Mufaro Chiedza Nyasha Makoni-Chikwanha",
        wording="ok", award_date_label="today", sample=True,
    )
    assert "Anesu Tinotenda Mufaro Chiedza Nyasha Makoni-Chikwanha" in result.svg
    assert any(w.endswith("_shrunk") for w in result.warnings)


def test_wording_that_cannot_fit_is_refused():
    design = CERTIFICATE_DESIGNS["merit"]
    with pytest.raises(DesignError) as exc:
        render_certificate(
            design, school_name="S", school_motto="", title="Merit",
            recipient_name="A Learner", wording="far too many words " * 80,
            award_date_label="today", sample=True,
        )
    assert exc.value.code == "text_too_long"


@pytest.mark.parametrize("payload", [
    '<svg><script>alert(1)</script></svg>',
    '<svg><foreignObject/></svg>',
    '<svg><image href="http://x/y.png"/></svg>',
    '<svg onload="alert(1)"></svg>',
    '<svg><style>@import url(http://x)</style></svg>',
    '<!DOCTYPE svg [<!ENTITY x "y">]><svg/>',
])
def test_the_asset_loader_refuses_active_content(tmp_path, payload):
    path = tmp_path / "bad.svg"
    path.write_text(payload, encoding="utf-8")
    with pytest.raises(DesignError):
        load_asset(path)


def test_the_shipped_assets_pass_the_loader():
    for design in CERTIFICATE_DESIGNS.values():
        assert load_asset(design.path).startswith("<svg")
    for design in ID_CARD_DESIGNS.values():
        load_asset(design.front_path)
        load_asset(design.back_path)


# ------------------------------------------------------------------- issuing


def test_a_designed_certificate_freezes_its_artwork(designed_certificate, tapiwa, tapiwa_enrolment):
    doc = issuing_service.issue_certificate(
        template=designed_certificate, learner=tapiwa, issued_on=date(2026, 3, 1)
    )
    assert doc.rendered_svg and doc.artwork_sha256 and len(doc.artwork_sha256) == 64
    assert "Tapiwa Ncube" in doc.rendered_svg
    assert "Grade 4 A" in _texts(doc.rendered_svg) or "Grade 4" in _texts(doc.rendered_svg)
    assert _decode_qr(doc.rendered_svg).endswith(f"/verify/{doc.verification_token}")
    assert doc.rendered_design["artwork_revision"]

    designed_certificate.design = "sports"
    designed_certificate.save()
    doc.refresh_from_db()
    assert "Tapiwa Ncube" in doc.rendered_svg, "a later template edit cannot restyle it"


def test_an_empty_body_uses_the_designs_own_wording(db, seeded, tapiwa):
    template = CertificateTemplate.objects.create(
        name="Attendance", audience="learner", design="attendance", body="", status="approved",
    )
    doc = issuing_service.issue_certificate(template=template, learner=tapiwa)
    assert "exemplary attendance" in doc.rendered_svg
    assert "exemplary attendance" in doc.rendered_body, "the printed wording is frozen as text too"


def test_a_designed_card_never_prints_private_details(designed_card, tapiwa, tapiwa_enrolment):
    doc = issuing_service.issue_id_card(template=designed_card, learner=tapiwa)
    everything = doc.rendered_body + doc.rendered_svg + doc.rendered_svg_back
    assert "Samora Machel" not in everything, "no home address"
    assert "2014" not in everything, "no birth date"
    assert "Blood group" not in doc.rendered_body
    assert "Admission No" in doc.rendered_body or "ADM01101" in doc.rendered_body
    assert doc.rendered_svg_back and _decode_qr(doc.rendered_svg_back).endswith(doc.verification_token)


def test_the_plain_card_layout_is_unchanged(learner_card, tapiwa):
    """Existing design-less templates keep printing what the school chose."""
    doc = issuing_service.issue_id_card(template=learner_card, learner=tapiwa)
    assert "Date of birth" in doc.rendered_body or "dob" in doc.rendered_body.lower()
    assert doc.rendered_svg == ""


def test_a_withdrawn_learner_cannot_be_issued_documents(designed_certificate, tapiwa):
    tapiwa.is_active = False
    tapiwa.save()
    with pytest.raises(CertificateError) as exc:
        issuing_service.issue_certificate(template=designed_certificate, learner=tapiwa)
    assert exc.value.code == "recipient_inactive"
    assert not IssuedDocument.objects.exists()


def test_a_staff_design_cannot_be_used_for_learner_cards(db, seeded):
    with pytest.raises(CertificateError) as exc:
        issuing_service.save_id_card_template(
            name="Wrong", audience="learner", design="staff-plum",
            visible_fields=["name"],
        )
    assert exc.value.code == "design_audience_mismatch"


def test_a_repeated_request_issues_once(admin_client, designed_certificate, tapiwa):
    url = reverse("v1:certificates:issued-certificate")
    payload = {"template": designed_certificate.pk, "learner": tapiwa.pk,
               "request_key": "retry-key-0001"}
    first = admin_client.post(url, payload, format="json")
    second = admin_client.post(url, payload, format="json")
    assert first.status_code == 201 and second.status_code == 201
    assert first.data["id"] == second.data["id"]
    assert IssuedDocument.objects.count() == 1


def test_tokens_are_unique_and_unguessable(designed_certificate, tapiwa, rudo):
    a = issuing_service.issue_certificate(template=designed_certificate, learner=tapiwa)
    b = issuing_service.issue_certificate(template=designed_certificate, learner=rudo)
    assert a.verification_token != b.verification_token
    assert len(a.verification_token) >= 16


# -------------------------------------------------------------- verification


@pytest.fixture
def anon(db):
    from rest_framework.test import APIClient

    cache.clear()
    return APIClient()


def _verify(client, token):
    return client.get(reverse("v1:certificates:verify", args=[token]))


def test_verification_says_valid_and_reveals_only_initials(anon, designed_certificate, tapiwa):
    doc = issuing_service.issue_certificate(template=designed_certificate, learner=tapiwa)
    r = _verify(anon, doc.verification_token)
    assert r.status_code == 200
    assert r.data["status"] == "valid"
    assert r.data["holder_initials"] == "T.N."
    assert r.data["serial"] == doc.serial
    body = str(r.data)
    assert "Tapiwa" not in body and "Ncube" not in body and "ADM01101" not in body
    assert r["Cache-Control"] == "no-store"


def test_verification_reports_revoked_and_expired(anon, designed_card, tapiwa):
    revoked = issuing_service.issue_id_card(template=designed_card, learner=tapiwa)
    issuing_service.revoke(document=revoked, reason="Issued in error")
    expired = issuing_service.issue_id_card(
        template=designed_card, learner=tapiwa,
        issued_on=timezone.localdate() - timedelta(days=800),
    )
    assert _verify(anon, revoked.verification_token).data["status"] == "revoked"
    assert _verify(anon, expired.verification_token).data["status"] == "expired"


def test_an_unknown_code_is_not_found(anon):
    assert _verify(anon, "doesNotExist12345").status_code == 404


def test_verification_is_rate_limited(anon, settings):
    rates = dict(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"])
    assert rates["document_verify"]
    from rest_framework.throttling import ScopedRateThrottle

    original = ScopedRateThrottle.THROTTLE_RATES
    ScopedRateThrottle.THROTTLE_RATES = {**original, "document_verify": "3/min"}
    try:
        codes = [_verify(anon, f"unknownToken{i:05d}").status_code for i in range(5)]
    finally:
        ScopedRateThrottle.THROTTLE_RATES = original
    assert codes[:3] == [404, 404, 404]
    assert 429 in codes[3:]


# ------------------------------------------------------- catalogue / artwork


def test_catalogue_shows_every_design_as_a_sample(admin_client):
    certs = admin_client.get(reverse("v1:certificates:catalogue"))
    cards = admin_client.get(reverse("v1:certificates:catalogue"), {"kind": "id_card"})
    assert certs.status_code == 200 and len(certs.data) == 12
    assert all("SAMPLE" in row["front"] for row in certs.data)
    assert cards.status_code == 200 and len(cards.data) == 4
    assert all(row["front"] and row["back"] for row in cards.data)


def test_catalogue_and_artwork_need_a_grant(teacher_client, designed_certificate, tapiwa):
    doc = issuing_service.issue_certificate(template=designed_certificate, learner=tapiwa)
    assert teacher_client.get(reverse("v1:certificates:catalogue")).status_code == 403
    assert teacher_client.get(
        reverse("v1:certificates:issued-artwork", args=[doc.pk])
    ).status_code == 403


def test_artwork_returns_the_frozen_svg(admin_client, designed_card, tapiwa):
    doc = issuing_service.issue_id_card(template=designed_card, learner=tapiwa)
    r = admin_client.get(reverse("v1:certificates:issued-artwork", args=[doc.pk]))
    assert r.status_code == 200
    assert r.data["front"] == doc.rendered_svg and r.data["back"] == doc.rendered_svg_back
    assert r.data["width_mm"] == pytest.approx(85.6)


def test_plain_documents_have_no_artwork(admin_client, issued_certificate):
    r = admin_client.get(reverse("v1:certificates:issued-artwork", args=[issued_certificate.pk]))
    assert r.status_code == 404


def test_preview_of_a_designed_template_includes_the_artwork(admin_client, designed_certificate, tapiwa):
    r = admin_client.post(
        reverse("v1:certificates:issued-preview"),
        {"template": designed_certificate.pk, "learner": tapiwa.pk}, format="json",
    )
    assert r.status_code == 200
    assert "SAMPLE" in r.data["svg"] and "Tapiwa Ncube" in r.data["svg"]
    assert not IssuedDocument.objects.exists()
