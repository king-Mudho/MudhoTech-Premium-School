"""
School logo and signatory signatures (BR-CRT-017 … BR-CRT-019): safe uploads,
signature elements in layouts, and what happens when a signatory is withdrawn.
"""

import io
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.certificates.branding import ImageRejected, clean_image
from apps.certificates.layouts import LayoutError, validate_layout
from apps.certificates.models import Signatory
from apps.certificates.services import issuing_service, layout_service, signatory_service
from apps.certificates.services.issuing_service import CertificateError
from apps.certificates.tests.conftest import approved


def _upload(img=None, *, fmt="PNG", name="sig.png", size=(400, 160), exif=None, data=None):
    if data is None:
        img = img or _signature_image(size)
        buf = io.BytesIO()
        kwargs = {"exif": exif} if exif is not None else {}
        img.save(buf, format=fmt, **kwargs)
        data = buf.getvalue()
    return SimpleUploadedFile(name, data, content_type="image/png" if fmt == "PNG" else "image/jpeg")


def _signature_image(size=(400, 160)):
    """Dark ink strokes on white paper, with a white margin."""
    img = Image.new("RGB", size, (255, 255, 255))
    for x in range(40, size[0] - 40):
        y = size[1] // 2 + (x % 30) - 15
        for dy in range(3):
            img.putpixel((x, y + dy), (20, 30, 90))
    return img


# ------------------------------------------------------------ sanitising


def test_uploads_are_reencoded_without_metadata():
    exif = Image.Exif()
    exif[0x010E] = "secret description"  # ImageDescription
    out = clean_image(_upload(fmt="JPEG", name="logo.jpg", size=(300, 300), exif=exif.tobytes()), kind="logo")
    reopened = Image.open(io.BytesIO(out.png))
    assert reopened.format == "PNG"
    assert "exif" not in reopened.info and b"secret" not in out.png


@pytest.mark.parametrize("data, code", [
    (b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", "not_an_image"),
    (b"GIF89a" + b"\x00" * 50, "not_an_image"),
    (b"", "empty_file"),
])
def test_non_images_are_refused(data, code):
    with pytest.raises(ImageRejected) as exc:
        clean_image(SimpleUploadedFile("x.png", data), kind="logo")
    assert exc.value.code == code


def test_size_limits_are_enforced():
    with pytest.raises(ImageRejected) as exc:
        clean_image(_upload(size=(60, 40)), kind="signature")
    assert exc.value.code == "image_too_small"
    with pytest.raises(ImageRejected) as exc:
        clean_image(_upload(size=(4100, 50)), kind="logo")
    assert exc.value.code == "image_too_big"
    big = SimpleUploadedFile("big.png", b"\x89PNG" + b"0" * (2 * 1024 * 1024 + 1))
    with pytest.raises(ImageRejected) as exc:
        clean_image(big, kind="logo")
    assert exc.value.code == "file_too_large"
    gif = io.BytesIO()
    Image.new("RGB", (200, 200)).save(gif, format="GIF")
    with pytest.raises(ImageRejected) as exc:
        clean_image(SimpleUploadedFile("a.gif", gif.getvalue()), kind="logo")
    assert exc.value.code == "unsupported_format"


def test_signature_white_becomes_transparent_and_margins_are_trimmed():
    out = clean_image(_upload(size=(400, 160)), kind="signature", transparent_white=True)
    img = Image.open(io.BytesIO(out.png))
    assert img.mode == "RGBA"
    assert out.width < 400 and out.height < 160, "white margins trimmed"
    assert img.getpixel((0, 0))[3] in (0, 255)
    alpha_counts = img.getchannel("A").histogram()
    assert alpha_counts[0] > 0 and alpha_counts[255] > 0, "paper transparent, ink opaque"
    with pytest.raises(ImageRejected) as exc:
        clean_image(_upload(Image.new("RGB", (300, 300), "white")), kind="signature", transparent_white=True)
    assert exc.value.code == "blank_image"


# ------------------------------------------------------------ signatories and layouts


@pytest.fixture
def head(db, seeded):
    return signatory_service.create(name="T. Head", title="Headteacher", signature=_upload())


def _sig_element(signatory_id, **kw):
    return {"id": "sig", "type": "image", "source": "signature", "signatory": signatory_id,
            "x": 40, "y": 160, "w": 60, "h": 18, **kw}


def test_signature_elements_must_name_a_signatory():
    base = {"page": "a4-landscape", "background": "none", "primary": "#000000", "accent": "#000000"}
    with pytest.raises(LayoutError) as exc:
        validate_layout(**base, elements=[{**_sig_element(1), "signatory": None}])
    assert exc.value.code == "signatory_required"
    with pytest.raises(LayoutError) as exc:
        validate_layout(**base, elements=[{"id": "l", "type": "image", "source": "school_logo", "signatory": 3,
                                           "x": 20, "y": 20, "w": 20, "h": 20}])
    assert exc.value.code == "unknown_property"


@pytest.fixture
def signed_layout(head):
    layout = layout_service.create_layout(name="Signed", start="frame-landscape")
    data = layout.latest_version.as_layout()
    data["elements"].append(_sig_element(head.pk))
    version, _ = layout_service.save_version(layout=layout, data=data)
    return layout, version


def test_an_active_signature_is_drawn_and_recorded(signed_layout, head, tapiwa, tapiwa_enrolment):
    layout, version = signed_layout
    preview = layout_service.preview(version.as_layout())
    assert 'href="data:image/png;base64,' in preview.svg
    assert not [f for f in preview.findings if f["severity"] == "error"]

    template = approved(issuing_service.save_certificate_template(name="Signed award", audience="learner",
                                                                  body="", layout_version=version))
    doc = issuing_service.issue_certificate(template=template, learner=tapiwa, issued_on=date(2026, 3, 1))
    assert doc.rendered_svg.count("data:image/png;base64,") >= 1
    assert doc.rendered_design["signatories"] == [{"id": head.pk, "name": "T. Head", "title": "Headteacher"}]


def test_a_withdrawn_signatory_blocks_new_use_and_issuing(signed_layout, head, tapiwa, tapiwa_enrolment):
    layout, version = signed_layout
    template = approved(issuing_service.save_certificate_template(name="Signed award", audience="learner",
                                                                  body="", layout_version=version))
    earlier = issuing_service.issue_certificate(template=template, learner=tapiwa, issued_on=date(2026, 3, 1))

    signatory_service.update(signatory=head, is_active=False)
    preview = layout_service.preview(version.as_layout())
    assert [f["code"] for f in preview.findings if f["severity"] == "error"] == ["signatory_unavailable"]
    with pytest.raises(CertificateError) as exc:
        issuing_service.save_certificate_template(name="Another", audience="learner", body="",
                                                  layout_version=version)
    assert exc.value.code == "layout_has_problems"
    with pytest.raises(CertificateError) as exc:
        issuing_service.issue_certificate(template=template, learner=tapiwa)
    assert exc.value.code == "layout_problem"

    earlier.refresh_from_db()
    assert "data:image/png;base64," in earlier.rendered_svg, "issued artwork keeps its signature"


def test_a_signatory_used_by_a_layout_cannot_be_deleted(signed_layout, head):
    with pytest.raises(CertificateError) as exc:
        signatory_service.delete(signatory=head)
    assert exc.value.code == "signatory_in_use"
    spare = signatory_service.create(name="Spare", title="Deputy", signature=_upload())
    signatory_service.delete(signatory=spare)
    assert not Signatory.objects.filter(pk=spare.pk).exists()


def test_a_low_resolution_signature_is_warned_about(db, seeded):
    small = signatory_service.create(name="Small", title="Coach", signature=_upload(size=(130, 60)))
    layout = layout_service.create_layout(name="Small sig", start="frame-landscape")
    data = layout.latest_version.as_layout()
    data["elements"].append(_sig_element(small.pk, w=120, h=40))
    codes = [f["code"] for f in layout_service.preview(data).findings]
    assert "low_resolution_signature" in codes


# ------------------------------------------------------------ API


def test_signatory_api(admin_client, teacher_client):
    created = admin_client.post("/api/v1/certificates/signatories/",
                                {"name": "R. Moyo", "title": "Head of Sport", "signature": _upload()},
                                format="multipart")
    assert created.status_code == 201, created.content
    assert created.data["signature"].startswith("data:image/png;base64,")
    sid = created.data["id"]

    bad = admin_client.post("/api/v1/certificates/signatories/",
                            {"name": "X", "title": "Y",
                             "signature": SimpleUploadedFile("x.svg", b"<svg><script/></svg>")},
                            format="multipart")
    assert bad.status_code == 400 and bad.data["error"]["code"] == "not_an_image"

    patched = admin_client.patch(f"/api/v1/certificates/signatories/{sid}/", {"is_active": False},
                                 format="multipart")
    assert patched.status_code == 200 and patched.data["is_active"] is False
    listed = admin_client.get("/api/v1/certificates/signatories/?is_active=false")
    assert [s["id"] for s in listed.data] == [sid]
    options = admin_client.get("/api/v1/certificates/layouts/editor-options/")
    assert sid not in [s["id"] for s in options.data["signatories"]], "only active signatories are offered"

    assert teacher_client.get("/api/v1/certificates/signatories/").status_code == 403
    assert admin_client.delete(f"/api/v1/certificates/signatories/{sid}/").status_code == 204


def test_school_logo_upload_is_sanitised_and_raw_logo_writes_are_ignored(admin_client, settings, tmp_path):
    from apps.schoolsettings.models import School

    settings.MEDIA_ROOT = tmp_path
    raw = admin_client.patch("/api/v1/settings/school/",
                             {"logo": SimpleUploadedFile("evil.svg", b"<svg onload='x'/>"), "motto": "Learn well"},
                             format="multipart")
    assert raw.status_code == 200
    school = School.load()
    assert not school.logo, "the profile update cannot set the logo directly"
    assert school.motto == "Learn well"

    up = admin_client.post("/api/v1/settings/school/logo/", {"file": _upload(name="logo.png", size=(600, 600))},
                           format="multipart")
    assert up.status_code == 200, up.content
    school.refresh_from_db()
    assert school.logo.name.endswith(".png")
    with school.logo.open("rb") as fh:
        assert Image.open(fh).format == "PNG"
    shown = admin_client.get("/api/v1/settings/school/logo/").data
    assert shown["logo"].startswith("data:image/png;base64,") and shown["width_px"] == 600
    refused = admin_client.post("/api/v1/settings/school/logo/",
                                {"file": SimpleUploadedFile("x.png", b"not an image")}, format="multipart")
    assert refused.status_code == 400
    assert admin_client.delete("/api/v1/settings/school/logo/").status_code == 200
    school.refresh_from_db()
    assert not school.logo
    assert admin_client.get("/api/v1/settings/school/logo/").data["logo"] is None
