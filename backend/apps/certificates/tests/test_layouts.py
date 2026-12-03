"""
Template editor layouts: validation, drawing, fitting, safe area, versions,
pinning templates to versions, issuing from a layout (BR-CRT-013 … BR-CRT-016).
"""

import copy
import io
import re
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.certificates.designs import CERTIFICATE_DESIGNS
from apps.certificates.layouts import (
    PAGES,
    SAMPLE_VALUES,
    STRESS_VALUES,
    LayoutError,
    starter_elements,
    starter_from_design,
    validate_layout,
)
from apps.certificates.layouts.render import draw, fit_text
from apps.certificates.models import (
    CertificateLayout,
    CertificateLayoutVersion,
    CertificateTemplate,
    IssuedDocument,
)
from apps.certificates.services import issuing_service, layout_service
from apps.certificates.services.issuing_service import CertificateError
from apps.certificates.tests.test_designs import _decode_qr, _texts
from apps.certificates.tests.conftest import approved

VALUES = {**SAMPLE_VALUES, "school_name": "Test School", "school_motto": "Learn well"}


def _layout(elements=None, page="a4-landscape", background="frame"):
    return {"page": page, "background": background, "primary": "#14283e", "accent": "#b38b42",
            "elements": elements if elements is not None else starter_elements(page)}


def _text(eid="t", **kw):
    return {"id": eid, "type": "text", "name": eid, "text": "Hello", "x": 50, "y": 50, "w": 100, "h": 10,
            **kw}


def _clean(**kw):
    return validate_layout(**_layout(**kw))


# ------------------------------------------------------------ validation


@pytest.mark.parametrize("bad, code", [
    ({"type": "html"}, "invalid_choice"),
    ({"onclick": "x"}, "unknown_property"),
    ({"text": "{{date_of_birth}}"}, "unknown_field"),
    ({"color": "red; fill:url(http://x)"}, "invalid_colour"),
    ({"x": 250}, "off_page"),
    ({"w": -5}, "out_of_range"),
    ({"size_pt": "12"}, "invalid_number"),
    ({"text": "   "}, "empty_text"),
    ({"text": "x" * 601}, "text_too_long"),
    ({"id": "Bad Id"}, "invalid_id"),
])
def test_validation_rejects_bad_elements(bad, code):
    with pytest.raises(LayoutError) as exc:
        _clean(elements=[_text(**bad)])
    assert exc.value.code == code


def test_validation_rejects_layout_level_problems():
    qr = {"id": "q", "type": "qr", "x": 20, "y": 20, "w": 20, "h": 20}
    with pytest.raises(LayoutError, match="at most one"):
        _clean(elements=[qr, {**qr, "id": "q2", "x": 60}])
    with pytest.raises(LayoutError) as exc:
        _clean(elements=[{**qr, "w": 12, "h": 12}])
    assert exc.value.code == "qr_too_small"
    with pytest.raises(LayoutError) as exc:
        _clean(elements=[{**qr, "h": 25}])
    assert exc.value.code == "qr_not_square"
    with pytest.raises(LayoutError) as exc:
        _clean(elements=[_text("a"), _text("a")])
    assert exc.value.code == "duplicate_id"
    with pytest.raises(LayoutError) as exc:
        _clean(elements=[_text(f"e{i}") for i in range(61)])
    assert exc.value.code == "too_many_elements"
    with pytest.raises(LayoutError, match="landscape"):
        _clean(page="a4-portrait", background="design:merit")
    with pytest.raises(LayoutError):
        _clean(background="design:not-a-design")


def test_validation_fills_defaults_and_rounds():
    cleaned = _clean(elements=[_text(x=10.123456)])
    el = cleaned["elements"][0]
    assert el["x"] == 10.12
    assert el["font"] == "serif" and el["align"] == "center" and el["essential"] is True


# ------------------------------------------------------------ starting points


@pytest.mark.parametrize("key", sorted(CERTIFICATE_DESIGNS))
def test_every_pack_design_gives_a_clean_editable_starter(key):
    design = CERTIFICATE_DESIGNS[key]
    layout = validate_layout(page="a4-landscape", background=f"design:{key}", primary=design.primary,
                             accent=design.accent, elements=starter_from_design(key))
    ids = {e["id"] for e in layout["elements"]}
    assert {"school", "title", "recipient", "wording", "date", "serial", "qr"} <= ids
    for values in (VALUES, {**STRESS_VALUES, "school_name": "Test School", "school_motto": ""}):
        drawn = draw(layout, values=values, sample=True)
        assert not drawn.problems, [p.message for p in drawn.problems]
    # The pack's own sample text never survives into the background.
    assert "DEMO-" not in drawn.svg and "{{" not in drawn.svg


@pytest.mark.parametrize("page", sorted(PAGES))
def test_frame_and_blank_starters_draw_without_problems(page):
    for background in ("frame", "none"):
        layout = _clean(page=page, background=background)
        for values in (VALUES, {**STRESS_VALUES, "school_name": "Test School", "school_motto": ""}):
            drawn = draw(layout, values=values, sample=True)
            assert not drawn.problems, [p.message for p in drawn.problems]


def test_drawing_uses_millimetres():
    drawn = draw(_clean(page="a4-portrait"), values=VALUES, sample=True)
    assert 'width="210mm" height="297mm" viewBox="0 0 210 297"' in drawn.svg


# ------------------------------------------------------------ text


def test_a_long_name_shrinks_and_wraps_but_is_never_cut():
    name = "Nokuthula Tendai Chiedza Mupfumira-Hlongwane Ndlovu"
    el = _clean(elements=[_text(text="{{recipient_name}}", w=120, h=24, size_pt=36, min_size_pt=18)])
    drawn = draw(el, values={**VALUES, "recipient_name": name}, sample=False)
    assert not drawn.problems
    assert drawn.fitted["t"] < 36
    printed = " ".join(re.findall(r">([^<>]+)</text>", drawn.svg))
    for word in name.split():
        assert word in printed


def test_a_word_wider_than_the_box_is_broken_not_dropped():
    word = "Ntombizodwa" * 4
    el = validate_layout(**_layout([_text(text=word, w=40, h=30, size_pt=14, min_size_pt=12)]))["elements"][0]
    fitted = fit_text(word, el)
    assert fitted is not None
    assert "".join(fitted[1]) == word


def test_text_that_cannot_fit_is_a_problem_not_a_silent_overflow():
    layout = _clean(elements=[_text(text="{{wording}}", w=40, h=6, size_pt=14, min_size_pt=12)])
    drawn = draw(layout, values={**VALUES, "wording": "word " * 80}, sample=True)
    assert [p.code for p in drawn.problems] == ["text_overflow"]


def test_unicode_and_hostile_text_are_kept_and_escaped():
    layout = _clean(elements=[_text(text="{{recipient_name}}", w=200, h=20)])
    drawn = draw(layout, values={**VALUES, "recipient_name": 'Ũtheri 優秀 <script>alert(1)</script> "x"'},
                 sample=False)
    assert "Ũtheri 優秀" in drawn.svg
    assert "<script" not in drawn.svg and "&lt;script&gt;" in drawn.svg


# ------------------------------------------------------------ safe area, overlap, logo, sample


def test_essential_items_outside_the_safe_area_are_problems():
    layout = _clean(elements=[_text("near-edge", x=3, y=50), _text("decor", x=3, y=80, essential=False)])
    drawn = draw(layout, values=VALUES, sample=True)
    assert [(p.code, p.element) for p in drawn.problems] == [("outside_safe_area", "near-edge")]


def test_overlapping_items_are_warned_about():
    layout = _clean(elements=[_text("a"), _text("b", x=60, y=52)])
    codes = [w.code for w in draw(layout, values=VALUES, sample=True).warnings]
    assert "overlap" in codes


def _png(size):
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", size, (20, 40, 60)).save(buf, format="PNG")
    return SimpleUploadedFile("logo.png", buf.getvalue(), content_type="image/png")


def test_logo_is_reencoded_and_low_resolution_is_warned(db, seeded, settings, tmp_path):
    from apps.schoolsettings.models import School

    settings.MEDIA_ROOT = tmp_path
    logo = {"id": "logo", "type": "image", "x": 20, "y": 20, "w": 30, "h": 30}
    layout = _clean(elements=[logo])

    school = School.load()
    missing = draw(layout, values=VALUES, sample=True, logo=school.logo)
    assert [w.code for w in missing.warnings] == ["logo_missing"]

    school.logo = _png((60, 60))  # 60 px over 30 mm is about 51 dpi
    school.save()
    small = draw(layout, values=VALUES, sample=True, logo=school.logo)
    assert [w.code for w in small.warnings] == ["low_resolution_logo"]
    assert 'href="data:image/png;base64,' in small.svg

    school.logo = _png((600, 600))  # about 508 dpi
    school.save()
    assert not draw(layout, values=VALUES, sample=True, logo=school.logo).warnings


def test_samples_are_marked_and_the_code_is_only_real_when_issued():
    layout = _clean()
    sample = draw(layout, values=VALUES, sample=True, verify_url="http://x/verify/abc")
    assert "SAMPLE · NOT VALID" in sample.svg and "Verification code" not in sample.svg
    issued = draw(layout, values=VALUES, sample=False, verify_url="http://x/verify/abc")
    assert "SAMPLE" not in _texts(issued.svg).replace("Serial SAMPLE", "")
    assert _decode_qr(issued.svg) == "http://x/verify/abc"


# ------------------------------------------------------------ versions


@pytest.fixture
def layout(db, seeded):
    return layout_service.create_layout(name="Merit layout", start="design:merit")


def test_saving_writes_numbered_versions_and_never_edits_one(layout):
    v1 = layout.latest_version
    assert v1.number == 1 and v1.note == "Created"
    data = v1.as_layout()
    same, created = layout_service.save_version(layout=layout, data=copy.deepcopy(data))
    assert not created and same.pk == v1.pk, "an unchanged save writes nothing"

    data["elements"][0]["x"] += 5
    v2, created = layout_service.save_version(layout=layout, data=data, note="Nudged")
    assert created and v2.number == 2

    v3 = layout_service.restore_version(layout=layout, number=1)
    assert v3.number == 3 and v3.as_layout() == v1.as_layout()
    assert v3.note == "Restored version 1"

    v1.note = "changed"
    with pytest.raises(ValueError):
        v1.save()


def test_starts_and_names_are_checked(db, seeded):
    with pytest.raises(CertificateError) as exc:
        layout_service.create_layout(name="X", start="design:nope")
    assert exc.value.code == "invalid_start"
    layout_service.create_layout(name="Portrait", start="frame-portrait")
    with pytest.raises(CertificateError) as exc:
        layout_service.create_layout(name="portrait", start="blank-landscape")
    assert exc.value.code == "name_taken"


def test_duplicate_copies_the_latest_version(layout):
    copy_ = layout_service.duplicate_layout(layout=layout, name="Merit copy")
    assert copy_.latest_version.number == 1
    assert copy_.latest_version.as_layout() == layout.latest_version.as_layout()


# ------------------------------------------------------------ templates and issuing


@pytest.fixture
def layout_template(layout):
    return approved(issuing_service.save_certificate_template(
        name="Merit (editor)", audience="learner", body="for consistent effort in [class].",
        design_title="Certificate of Merit", layout_version=layout.latest_version,
    ))


def test_a_template_stays_on_its_version_until_moved(layout, layout_template, tapiwa, tapiwa_enrolment):
    data = layout.latest_version.as_layout()
    for el in data["elements"]:
        if el["id"] == "title":
            el["color"] = "#ff0000"
    v2, _ = layout_service.save_version(layout=layout, data=data)
    doc = issuing_service.issue_certificate(template=layout_template, learner=tapiwa,
                                            issued_on=date(2026, 3, 1))
    assert "#ff0000" not in doc.rendered_svg, "BR-CRT-014: the template is pinned to v1"
    assert doc.rendered_design["layout_version"] == 1

    from apps.certificates.serializers import CertificateTemplateSerializer

    info = CertificateTemplateSerializer(layout_template).data["layout"]
    assert info["version"] == 1 and info["latest_version"] == 2


def test_issuing_from_a_layout_freezes_real_artwork(layout_template, tapiwa, tapiwa_enrolment):
    doc = issuing_service.issue_certificate(template=layout_template, learner=tapiwa,
                                            issued_on=date(2026, 3, 1))
    texts = _texts(doc.rendered_svg)
    assert "Tapiwa Ncube" in texts and "CERTIFICATE OF MERIT" in texts
    assert "SAMPLE" not in texts
    assert doc.serial in texts
    assert _decode_qr(doc.rendered_svg).endswith(f"/verify/{doc.verification_token}")
    assert len(doc.artwork_sha256) == 64
    assert doc.rendered_design["width_mm"] == 297 and doc.rendered_design["layout"] == "Merit layout"


def test_a_real_name_that_cannot_fit_refuses_to_issue(layout, tapiwa, tapiwa_enrolment):
    data = layout.latest_version.as_layout()
    for el in data["elements"]:
        if el["id"] == "recipient":
            el["w"], el["min_size_pt"] = 60, el["size_pt"]
    v2, _ = layout_service.save_version(layout=layout, data=data)
    template = CertificateTemplate.objects.create(name="Tight", audience="learner", body="",
                                                  layout_version=v2, status="approved")
    tapiwa.first_name = "Nokuthula Tendai Chiedza"
    tapiwa.save()
    before = IssuedDocument.objects.count()
    with pytest.raises(CertificateError) as exc:
        issuing_service.issue_certificate(template=template, learner=tapiwa)
    assert exc.value.code == "layout_problem"
    assert IssuedDocument.objects.count() == before


def test_a_template_cannot_use_a_version_with_problems_or_both_kinds(layout):
    data = layout.latest_version.as_layout()
    data["elements"][0]["x"] = 1  # the school name, essential, into the margin
    v2, _ = layout_service.save_version(layout=layout, data=data)
    with pytest.raises(CertificateError) as exc:
        issuing_service.save_certificate_template(name="Bad", audience="learner", body="",
                                                  layout_version=v2)
    assert exc.value.code == "layout_has_problems"
    with pytest.raises(CertificateError) as exc:
        issuing_service.save_certificate_template(name="Both", audience="learner", body="",
                                                  design="merit", layout_version=layout.versions.get(number=1))
    assert exc.value.code == "design_or_layout"


def test_a_layout_in_use_cannot_be_deleted(layout, layout_template):
    with pytest.raises(CertificateError) as exc:
        layout_service.delete_layout(layout=layout)
    assert exc.value.code == "layout_in_use"
    spare = layout_service.create_layout(name="Spare", start="blank-landscape")
    layout_service.delete_layout(layout=spare)
    assert not CertificateLayout.objects.filter(name="Spare").exists()
    assert not CertificateLayoutVersion.objects.filter(layout_id=spare.pk).exists()


def test_an_archived_layout_cannot_be_edited_or_newly_chosen(layout):
    layout_service.set_archived(layout=layout, archived=True)
    with pytest.raises(CertificateError) as exc:
        layout_service.save_version(layout=layout, data=layout.latest_version.as_layout())
    assert exc.value.code == "layout_archived"
    with pytest.raises(CertificateError) as exc:
        issuing_service.save_certificate_template(name="Arch", audience="learner", body="",
                                                  layout_version=layout.latest_version)
    assert exc.value.code == "layout_archived"


# ------------------------------------------------------------ API


def test_editor_flow_through_the_api(admin_client):
    created = admin_client.post("/api/v1/certificates/layouts/",
                                {"name": "API layout", "start": "frame-portrait"}, format="json")
    assert created.status_code == 201, created.content
    lid = created.data["id"]
    latest = created.data["latest"]
    assert latest["number"] == 1 and latest["page"] == "a4-portrait"

    options = admin_client.get("/api/v1/certificates/layouts/editor-options/")
    assert options.status_code == 200 and "recipient_name" in options.data["fields"]

    body = {k: latest[k] for k in ("page", "background", "primary", "accent", "elements")}
    preview = admin_client.post("/api/v1/certificates/layouts/preview/", {**body, "stress": True},
                                format="json")
    assert preview.status_code == 200
    assert preview.data["svg"].startswith("<svg") and preview.data["width_mm"] == 210
    assert "SAMPLE · NOT VALID" in preview.data["svg"]

    bad = admin_client.post("/api/v1/certificates/layouts/preview/",
                            {**body, "elements": [{"id": "x", "type": "script"}]}, format="json")
    assert bad.status_code == 400 and bad.data["error"]["details"]["element"] == "x"

    body["elements"][0]["y"] += 3
    saved = admin_client.post(f"/api/v1/certificates/layouts/{lid}/save/", {**body, "note": "Moved logo"},
                              format="json")
    assert saved.status_code == 201 and saved.data["version"]["number"] == 2
    again = admin_client.post(f"/api/v1/certificates/layouts/{lid}/save/", body, format="json")
    assert again.status_code == 200 and again.data["created"] is False

    versions = admin_client.get(f"/api/v1/certificates/layouts/{lid}/versions/")
    assert [v["number"] for v in versions.data] == [2, 1]
    v1 = admin_client.get(f"/api/v1/certificates/layouts/{lid}/versions/1/")
    assert v1.status_code == 200 and v1.data["elements"]

    restored = admin_client.post(f"/api/v1/certificates/layouts/{lid}/restore/", {"number": 1},
                                 format="json")
    assert restored.status_code == 201 and restored.data["number"] == 3

    dup = admin_client.post(f"/api/v1/certificates/layouts/{lid}/duplicate/", {"name": "API copy"},
                            format="json")
    assert dup.status_code == 201

    renamed = admin_client.patch(f"/api/v1/certificates/layouts/{lid}/", {"name": "API copy"},
                                 format="json")
    assert renamed.status_code == 409
    assert admin_client.delete(f"/api/v1/certificates/layouts/{dup.data['id']}/").status_code == 204


def test_layouts_need_the_template_grant(teacher_client):
    assert teacher_client.get("/api/v1/certificates/layouts/").status_code == 403
    assert teacher_client.post("/api/v1/certificates/layouts/preview/", {}, format="json").status_code == 403
