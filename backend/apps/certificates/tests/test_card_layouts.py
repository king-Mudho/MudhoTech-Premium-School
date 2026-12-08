"""
ID-card layouts in the template editor: a CR80 front and back, card-only
fields, the cardholder photo, and issuing cards from a layout (BR-CRT-024).
"""

import io
import re
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.certificates.designs import ID_CARD_DESIGNS
from apps.certificates.layouts import CARD_FIELDS, PAGES, LayoutError, validate_layout
from apps.certificates.layouts.render import draw
from apps.certificates.models import CertificateLayout, IdCardTemplate
from apps.certificates.services import issuing_service, layout_service
from apps.certificates.services.issuing_service import CertificateError
from apps.certificates.tests.conftest import approved
from apps.certificates.tests.test_designs import _decode_qr, _texts

CARD = {"page": "card-landscape", "background": "frame", "primary": "#14283e", "accent": "#b38b42"}
PRIVATE_TOKENS = ("address", "dob", "phone", "blood_group", "guardian", "date_of_birth", "medical")


def _text(eid, text, **kw):
    return {"id": eid, "type": "text", "text": text, "x": 5, "y": 5, "w": 60, "h": 6, "size_pt": 8,
            "min_size_pt": 6, **kw}


def _card(front=None, back=None, **kw):
    return validate_layout(**{**CARD, "back_background": "none", **kw}, elements=front or [],
                           back_elements=back or [])


# ------------------------------------------------------------ pages and schema


def test_card_pages_are_cr80_in_both_orientations():
    land, port = PAGES["card-landscape"], PAGES["card-portrait"]
    assert (land.width_mm, land.height_mm) == (85.6, 53.98)
    assert (port.width_mm, port.height_mm) == (53.98, 85.6)
    assert land.kind == port.kind == "id_card"
    assert land.safe_margin_mm == 3 and land.min_qr_mm == 12
    assert PAGES["a4-landscape"].safe_margin_mm == 10 and PAGES["a4-landscape"].min_qr_mm == 18


@pytest.mark.parametrize("start", list(layout_service.CARD_STARTS) + [f"card-design:{k}" for k in ID_CARD_DESIGNS])
@pytest.mark.parametrize("stress", [False, True])
def test_every_card_start_draws_both_sides_cleanly(db, seeded, start, stress):
    data = layout_service.clean(layout_service._start(start))
    assert data["elements"] and data["back_elements"], "a new card has a front and a back"
    preview = layout_service.preview(data, stress=stress)
    assert preview.svg.startswith("<svg") and preview.back_svg.startswith("<svg")
    assert {f["side"] for f in preview.findings} <= {"front", "back"}
    problems = [f for f in preview.findings if f["severity"] == "error"]
    assert not problems, problems
    assert 'width="85.6mm"' in preview.svg or 'width="53.98mm"' in preview.svg


def test_private_details_cannot_be_printed_on_a_card():
    """BR-CRT-024: no address, birth date, phone, medical or guardian field exists for cards."""
    for token in PRIVATE_TOKENS:
        assert token not in CARD_FIELDS
        with pytest.raises(LayoutError) as exc:
            _card(front=[_text("t", "{{" + token + "}}")])
        assert exc.value.code == "unknown_field", token
    with pytest.raises(LayoutError) as exc:
        _card(back=[_text("t", "{{recipient_name}}")])
    assert exc.value.code == "unknown_field", "certificate fields are not card fields"
    with pytest.raises(LayoutError) as exc:
        validate_layout(page="a4-landscape", background="frame", primary="#000000", accent="#000000",
                        elements=[_text("t", "{{cardholder_name}}")])
    assert exc.value.code == "unknown_field", "and card fields are not certificate fields"


def test_only_cards_have_a_back_and_a_photo():
    with pytest.raises(LayoutError) as exc:
        validate_layout(page="a4-landscape", background="frame", primary="#000000", accent="#000000",
                        elements=[], back_elements=[_text("t", "Back")])
    assert exc.value.code == "no_back"
    with pytest.raises(LayoutError) as exc:
        validate_layout(page="a4-landscape", background="frame", primary="#000000", accent="#000000",
                        elements=[{"id": "p", "type": "image", "source": "photo", "x": 20, "y": 20, "w": 30,
                                   "h": 40}])
    assert exc.value.code == "invalid_choice"


def test_one_photo_one_code_and_unique_ids_across_both_sides():
    photo = {"id": "p", "type": "image", "source": "photo", "x": 4, "y": 10, "w": 20, "h": 28}
    qr = {"id": "q", "type": "qr", "x": 60, "y": 10, "w": 14, "h": 14}
    with pytest.raises(LayoutError) as exc:
        _card(front=[photo], back=[{**photo, "id": "p2"}])
    assert exc.value.code == "one_photo"
    with pytest.raises(LayoutError) as exc:
        _card(front=[qr], back=[{**qr, "id": "q2"}])
    assert exc.value.code == "one_qr"
    with pytest.raises(LayoutError) as exc:
        _card(front=[_text("same", "A")], back=[_text("same", "B")])
    assert exc.value.code == "duplicate_id"


def test_card_code_size_and_safe_margin():
    with pytest.raises(LayoutError) as exc:
        _card(back=[{"id": "q", "type": "qr", "x": 60, "y": 10, "w": 11, "h": 11}])
    assert exc.value.code == "qr_too_small"
    layout = _card(front=[_text("edge", "Hello", x=2)],
                   back=[{"id": "q", "type": "qr", "x": 60, "y": 10, "w": 12, "h": 12}])
    front = draw(layout, values={}, sample=True, side="front")
    assert [f.code for f in front.problems] == ["outside_safe_area"]
    assert "3 mm" in front.problems[0].message
    assert not draw(layout, values={}, sample=True, side="back").problems


def test_pack_card_artwork_is_only_for_landscape_cards():
    _card(background="design:student-navy")
    with pytest.raises(LayoutError) as exc:
        validate_layout(**{**CARD, "page": "card-portrait", "background": "design:student-navy"}, elements=[])
    assert exc.value.code == "invalid_background"
    with pytest.raises(LayoutError) as exc:
        _card(background="design:merit")
    assert exc.value.code == "invalid_background", "certificate artwork is not card artwork"


def test_a_card_layout_stays_a_card(db, seeded):
    layout = layout_service.create_layout(name="Card", start="card-frame-landscape")
    assert layout.kind == "id_card"
    data = layout.latest_version.as_layout()
    data["page"] = "card-portrait"
    data["elements"] = data["back_elements"] = []
    assert layout_service.save_version(layout=layout, data=data)[1], "portrait is still a card"
    cert = {"page": "a4-landscape", "background": "frame", "primary": "#000000", "accent": "#000000",
            "elements": []}
    with pytest.raises(CertificateError) as exc:
        layout_service.save_version(layout=layout, data=cert)
    assert exc.value.code == "wrong_kind"
    assert layout_service.create_layout(name="Cert", start="frame-landscape").kind == "certificate"


# ------------------------------------------------------------ templates and issuing


@pytest.fixture
def card_layout(db, seeded):
    return layout_service.create_layout(name="Card layout", start="card-design:student-navy")


@pytest.fixture
def card_template(card_layout):
    return approved(issuing_service.save_id_card_template(
        name="Learner card (editor)", audience="learner", title="Student Identity Card",
        visible_fields=["name", "admission_no", "address", "dob"], valid_months=12,
        layout_version=card_layout.latest_version,
    ))


def _photo_upload():
    buf = io.BytesIO()
    Image.new("RGB", (300, 400), (90, 120, 160)).save(buf, format="JPEG")
    return SimpleUploadedFile("face.jpg", buf.getvalue(), content_type="image/jpeg")


def test_templates_take_only_their_own_kind_of_layout(card_layout):
    cert_layout = layout_service.create_layout(name="Cert layout", start="frame-landscape")
    with pytest.raises(CertificateError) as exc:
        issuing_service.save_id_card_template(name="X", audience="learner", title="X",
                                              layout_version=cert_layout.latest_version)
    assert exc.value.code == "wrong_kind"
    with pytest.raises(CertificateError) as exc:
        issuing_service.save_certificate_template(name="Y", audience="learner", body="",
                                                  layout_version=card_layout.latest_version)
    assert exc.value.code == "wrong_kind"
    with pytest.raises(CertificateError) as exc:
        issuing_service.save_id_card_template(name="Z", audience="learner", title="Z", design="student-navy",
                                              layout_version=card_layout.latest_version)
    assert exc.value.code == "design_or_layout"


def test_issuing_a_card_from_a_layout(card_template, tapiwa, tapiwa_enrolment, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    tapiwa.photo = _photo_upload()
    tapiwa.save()
    doc = issuing_service.issue_id_card(template=card_template, learner=tapiwa, issued_on=date(2026, 1, 15))

    front, back = doc.rendered_svg, doc.rendered_svg_back
    assert 'width="85.6mm"' in front and 'width="85.6mm"' in back
    front_text = _texts(front)
    assert "Tapiwa Ncube" in front_text and "ADM01101" in front_text and doc.serial in front_text
    assert "Grade 4" in front_text, "the class is the role detail"
    assert "15 January 2027" in front_text, "valid until, a year on"
    assert "SAMPLE" not in front_text + _texts(back)
    assert "data:image/jpeg;base64," in front, "the cardholder's photo, re-encoded"
    assert _decode_qr(back).endswith(f"/verify/{doc.verification_token}")
    assert len(doc.artwork_sha256) == 64
    assert doc.rendered_design["width_mm"] == 85.6 and doc.rendered_design["layout"] == "Card layout"


def test_a_layout_card_never_carries_private_details(card_template, tapiwa, tapiwa_enrolment):
    """Even when the template's old field list asks for address and birth date."""
    doc = issuing_service.issue_id_card(template=card_template, learner=tapiwa, issued_on=date(2026, 1, 15))
    everything = doc.rendered_svg + doc.rendered_svg_back + doc.rendered_body
    assert "Samora Machel" not in everything
    assert "2014-05-20" not in everything and "20 May 2014" not in everything
    assert "Address" not in doc.rendered_body and "Date of birth" not in doc.rendered_body


def test_a_card_without_a_photo_still_issues_with_a_warning(card_template, tapiwa, tapiwa_enrolment):
    drawn = layout_service.render_card_for_template(
        template=card_template, values={"cardholder_name": "Tapiwa Ncube", "card_number": "IDC1"},
        verify_url="https://school.test/verify/abc", sample=False,
    )
    assert "no_photo" in drawn.warnings
    doc = issuing_service.issue_id_card(template=card_template, learner=tapiwa)
    assert doc.rendered_svg


def test_a_staff_card_shows_the_employee_id(card_layout, teacher_profile):
    template = approved(issuing_service.save_id_card_template(
        name="Staff card (editor)", audience="staff", title="Staff Identity Card",
        layout_version=card_layout.latest_version,
    ))
    doc = issuing_service.issue_id_card(template=template, staff=teacher_profile)
    assert teacher_profile.employee_id in _texts(doc.rendered_svg)


def test_a_name_that_cannot_fit_refuses_to_issue(card_layout, tapiwa, tapiwa_enrolment):
    data = card_layout.latest_version.as_layout()
    for el in data["elements"]:
        if el["id"] == "name":
            el["w"], el["h"], el["min_size_pt"] = 20, 4, el["size_pt"]
    version, _ = layout_service.save_version(layout=card_layout, data=data)
    template = IdCardTemplate.objects.create(name="Tight card", audience="learner", title="Card",
                                             layout_version=version, status="approved")
    tapiwa.first_name = "Nokuthula Tendai Chiedza"
    tapiwa.save()
    with pytest.raises(CertificateError) as exc:
        issuing_service.issue_id_card(template=template, learner=tapiwa)
    assert exc.value.code == "layout_problem" and "front" in exc.value.message


def test_a_layout_used_by_a_card_template_cannot_be_deleted(card_template, card_layout):
    with pytest.raises(CertificateError) as exc:
        layout_service.delete_layout(layout=card_layout)
    assert exc.value.code == "layout_in_use"
    assert CertificateLayout.objects.filter(pk=card_layout.pk).exists()


# ------------------------------------------------------------ API


def test_the_card_layout_api(admin_client):
    created = admin_client.post("/api/v1/certificates/layouts/",
                                {"name": "API card", "start": "card-design:staff-slate"}, format="json")
    assert created.status_code == 201, created.data
    assert created.data["kind"] == "id_card"
    latest = created.data["latest"]
    assert latest["back_background"] == "design:staff-slate" and latest["back_elements"]

    preview = admin_client.post("/api/v1/certificates/layouts/preview/", {
        k: latest[k] for k in ("page", "background", "primary", "accent", "elements", "back_background",
                               "back_elements")
    }, format="json")
    assert preview.status_code == 200
    assert preview.data["back_svg"].startswith("<svg") and preview.data["width_mm"] == 85.6

    options = admin_client.get("/api/v1/certificates/layouts/editor-options/").data
    assert {p["key"] for p in options["pages"] if p["kind"] == "id_card"} == {"card-landscape", "card-portrait"}
    assert "address" not in options["card_fields"] and "cardholder_name" in options["card_fields"]
    assert len(options["card_designs"]) == 4

    cards = admin_client.get("/api/v1/certificates/layouts/", {"kind": "id_card"}).data["results"]
    assert [c["name"] for c in cards] == ["API card"]

    template = admin_client.post("/api/v1/certificates/id-card-designs/", {
        "name": "API card template", "audience": "staff", "title": "Staff card",
        "layout_version": latest["id"],
    }, format="json")
    assert template.status_code == 201, template.data
    assert template.data["layout"]["name"] == "API card" and template.data["layout"]["page"] == "card-landscape"


def test_certificate_layouts_are_unchanged(db, seeded):
    """Existing certificate layouts load with an empty back and draw as before."""
    layout = layout_service.create_layout(name="Plain", start="frame-landscape")
    data = layout.latest_version.as_layout()
    assert data["back_background"] == "" and data["back_elements"] == []
    preview = layout_service.preview(data)
    assert preview.back_svg == "" and 'width="297mm"' in preview.svg
    assert not re.search(r"cardholder", preview.svg)


# ------------------------------------------------------------ copies and issuer previews


def test_copying_a_card_layout_keeps_it_a_card(card_layout):
    copy = layout_service.duplicate_layout(layout=card_layout, name="Card layout copy")
    assert copy.kind == "id_card"
    assert copy.latest_version.back_elements == card_layout.latest_version.back_elements
    data = copy.latest_version.as_layout()
    assert layout_service.save_version(layout=copy, data={**data, "primary": "#222222"})[1], \
        "the copy can be saved again as a card"


def test_the_issuer_previews_a_layout_card_and_is_told_about_a_missing_photo(
        admin_client, card_template, tapiwa, tapiwa_enrolment):
    """BR-CRT-026: the warning reaches the person issuing, before anything is issued."""
    from apps.certificates.models import IssuedDocument

    before = IssuedDocument.objects.count()
    response = admin_client.post("/api/v1/certificates/issued/preview-card/",
                                 {"template": card_template.pk, "learner": tapiwa.pk}, format="json")
    assert response.status_code == 200, response.data
    data = response.data
    assert "Tapiwa Ncube" in _texts(data["front"]) and "SAMPLE" in _texts(data["front"])
    assert data["back"].startswith("<svg")
    assert (data["width_mm"], data["height_mm"]) == (85.6, 53.98)
    assert any("no usable photo" in note for note in data["notes"])
    assert "Address" not in data["body"] and "Date of birth" not in data["body"]
    assert IssuedDocument.objects.count() == before, "a preview issues nothing"


def test_a_preview_with_a_photo_has_no_photo_warning(card_template, tapiwa, tapiwa_enrolment, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    tapiwa.photo = _photo_upload()
    tapiwa.save()
    result = issuing_service.preview_id_card(template=card_template, learner=tapiwa)
    assert "data:image/jpeg;base64," in result["front"]
    assert not any("photo" in note for note in result["notes"])


def test_pack_and_plain_cards_preview_too(db, seeded, tapiwa, tapiwa_enrolment):
    pack = issuing_service.save_id_card_template(name="Pack card", audience="learner", title="Student card",
                                                 design="student-navy")
    result = issuing_service.preview_id_card(template=pack, learner=tapiwa)
    assert result["front"].startswith("<svg") and result["width_mm"] == ID_CARD_DESIGNS["student-navy"].width_mm
    assert any("no usable photo" in note for note in result["notes"])

    plain = issuing_service.save_id_card_template(name="Plain card", audience="learner", title="Student card",
                                                  visible_fields=["name", "admission_no"])
    result = issuing_service.preview_id_card(template=plain, learner=tapiwa)
    assert "front" not in result and "ADM01101" in result["body"]

    with pytest.raises(CertificateError) as exc:
        issuing_service.preview_id_card(template=plain)
    assert exc.value.code == "one_recipient"


def test_the_certificate_preview_explains_its_warnings(admin_client, layout_template_with_logo_gap, tapiwa):
    response = admin_client.post("/api/v1/certificates/issued/preview/",
                                 {"template": layout_template_with_logo_gap.pk, "learner": tapiwa.pk},
                                 format="json")
    assert response.status_code == 200, response.data
    assert "logo_missing" in response.data["warnings"]
    assert any("No school logo" in note for note in response.data["notes"])


@pytest.fixture
def layout_template_with_logo_gap(db, seeded):
    layout = layout_service.create_layout(name="Logo gap", start="frame-landscape")
    data = layout.latest_version.as_layout()
    data["elements"].append({"id": "logo-x", "type": "image", "source": "school_logo",
                             "x": 20, "y": 20, "w": 20, "h": 20})
    version, _ = layout_service.save_version(layout=layout, data=data)
    return issuing_service.save_certificate_template(name="Logo gap cert", audience="learner", body="",
                                                     layout_version=version)


# ------------------------------------------------------------ telling the issuer


def _school_without_contact():
    school = layout_service._school()
    school.phone = school.email = school.website = ""
    school.save()
    return school


def test_an_empty_field_is_explained_not_printed_silently(card_template, tapiwa, tapiwa_enrolment):
    """B-07: with no school contact, the card back says "Contact:" and nothing more. Say so."""
    _school_without_contact()
    notes = issuing_service.preview_id_card(template=card_template, learner=tapiwa)["notes"]
    contact = [n for n in notes if "school phone, email and website are empty" in n]
    assert contact, notes
    assert "Fill them in under school settings." in contact[0]


def test_empty_field_names_a_missing_class(card_layout, tapiwa):
    """A learner with no class this year: the role line is blank, and the issuer is told."""
    template = issuing_service.save_id_card_template(name="No class", audience="learner", title="Card",
                                                     layout_version=card_layout.latest_version)
    notes = issuing_service.preview_id_card(template=template, learner=tapiwa)["notes"]
    assert any("the class or job title is empty" in n for n in notes), notes


def test_issuing_returns_what_to_check(admin_client, card_template, tapiwa, tapiwa_enrolment):
    response = admin_client.post("/api/v1/certificates/issued/id-card/",
                                 {"template": card_template.pk, "learner": tapiwa.pk}, format="json")
    assert response.status_code == 201, response.data
    assert response.data["serial"]
    assert any("no usable photo" in n for n in response.data["notes"])


def test_a_batch_lists_the_cards_that_need_a_look(card_template, tapiwa, tapiwa_enrolment, settings, tmp_path,
                                                   year, grade4):
    from apps.learners.models import Enrolment, Learner

    settings.MEDIA_ROOT = tmp_path
    rudo = Learner.objects.create(admission_no="ADM01102", first_name="Rudo", last_name="Banda", gender="female",
                                  date_of_birth=date(2014, 3, 2), admitted_on=date(2020, 1, 13),
                                  photo=_photo_upload())
    Enrolment.objects.create(learner=rudo, academic_year=year, class_section=grade4)
    result = issuing_service.issue_batch(template=card_template, learners=[tapiwa, rudo], kind="id_card")
    assert result["issued"] == 2 and not result["skipped"]
    flagged = {w["learner"]: w for w in result["warnings"]}
    assert "Tapiwa Ncube" in flagged and any("photo" in n for n in flagged["Tapiwa Ncube"]["notes"])
    assert not any("photo" in n for n in flagged.get("Rudo Banda", {"notes": []})["notes"])
    assert flagged["Tapiwa Ncube"]["serial"] in result["serials"]
    assert len(result["documents"]) == 2, "ids, so the new cards can be printed together"
