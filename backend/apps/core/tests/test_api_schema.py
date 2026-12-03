"""Important API request types must remain distinct in generated clients."""
from drf_spectacular.generators import SchemaGenerator


def test_attendance_and_examination_mark_entries_have_distinct_schemas():
    components = SchemaGenerator().get_schema(request=None, public=True)["components"]["schemas"]
    attendance = components["AttendanceMarkEntryRequest"]["properties"]
    examination = components["ExaminationMarkEntryRequest"]["properties"]
    assert "attendance_type" in attendance and "marks_obtained" not in attendance
    assert "marks_obtained" in examination and "attendance_type" not in examination


def test_computed_fields_have_their_actual_response_types():
    components = SchemaGenerator().get_schema(request=None, public=True)["components"]["schemas"]
    assert components["CurrentUser"]["properties"]["permissions"]["type"] == "object"
    assert components["Homework"]["properties"]["evaluated_count"]["type"] == "integer"
    assert components["Application"]["properties"]["events"]["type"] == "array"
    assert components["StaffDetail"]["properties"]["roles"]["type"] == "array"
    assert set(components["AdmissionConsentKindEnum"]["enum"]) == {
        "enrolment", "rules", "privacy", "medical", "media", "trip",
    }
    assert set(components["HomeworkEvaluationStatusEnum"]["enum"]) == {
        "complete", "incomplete", "not_submitted", "excused",
    }


def test_paynow_operations_have_distinct_ids_and_documented_responses():
    schema = SchemaGenerator().get_schema(request=None, public=True)
    paths = schema["paths"]
    assert paths["/api/v1/billing/paynow/checkout/"]["get"]["operationId"] == "guardian_paynow_attempt_list"
    assert paths["/api/v1/billing/paynow/checkout/{reference}/"]["get"]["operationId"] == "guardian_paynow_attempt_retrieve"
    callback = paths["/api/v1/billing/paynow/callback/"]["post"]
    assert "application/x-www-form-urlencoded" in callback["requestBody"]["content"]
    page = schema["components"]["schemas"]["PaynowReviewPage"]["properties"]
    assert page["results"]["type"] == "array" and "count" in page


def test_learner_schema_introspection_does_not_query_academic_years(monkeypatch):
    from apps.learners.views import LearnerViewSet
    from apps.schoolsettings.models import AcademicYear

    def unexpected_query(*args, **kwargs):
        raise AssertionError("Schema introspection must not query school data")

    monkeypatch.setattr(AcademicYear.objects, "filter", unexpected_query)
    view = LearnerViewSet()
    view.swagger_fake_view = True
    assert view.get_queryset().model.__name__ == "Learner"
