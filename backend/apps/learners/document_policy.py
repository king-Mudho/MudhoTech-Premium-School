"""School-configured admission document requirements; no default policy."""
import json

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from rest_framework.exceptions import APIException

from apps.learners.models import AdmissionDocument


class AdmissionPolicyUnavailable(APIException):
    status_code = 503
    default_code = "admission_policy_unavailable"
    default_detail = "Admission document requirements are unavailable or misconfigured. Contact an administrator."


def configured_rules():
    try:
        rules = json.loads(settings.ADMISSION_DOCUMENT_RULES)
    except (TypeError, ValueError) as exc:
        raise AdmissionPolicyUnavailable() from exc
    if not isinstance(rules, list) or len(rules) > 100:
        raise AdmissionPolicyUnavailable()
    valid_types = {value for value, _ in AdmissionDocument._meta.get_field("document_type").choices}
    normalised, seen = [], set()
    for rule in rules:
        if not isinstance(rule, dict) or set(rule) - {"document_type", "school_level", "admission_type", "required_at", "verification_required"}:
            raise AdmissionPolicyUnavailable()
        document_type = rule.get("document_type")
        level = rule.get("school_level", "all")
        admission_type = rule.get("admission_type", "all")
        required_at = rule.get("required_at")
        verified = rule.get("verification_required", False)
        if (not isinstance(document_type, str) or document_type not in valid_types
                or level not in ("all", "primary", "secondary")
                or admission_type not in ("all", "new", "transfer", "returning")
                or required_at not in ("submission", "approval") or not isinstance(verified, bool)):
            raise AdmissionPolicyUnavailable()
        key = (document_type, level, admission_type, required_at)
        if key in seen:
            raise AdmissionPolicyUnavailable()
        seen.add(key)
        normalised.append({"document_type": document_type, "school_level": level,
                           "admission_type": admission_type, "required_at": required_at,
                           "verification_required": verified})
    return normalised


def requirements_for(application):
    rules = [rule for rule in configured_rules() if rule["school_level"] in ("all", application.school_level)
             and rule["admission_type"] in ("all", application.admission_type)]
    if not rules:
        return []
    documents = list(application.admission_documents.all())
    labels = dict(AdmissionDocument._meta.get_field("document_type").choices)
    result = []
    for rule in rules:
        matching = []
        for document in documents:
            if document.document_type != rule["document_type"] or not document.file:
                continue
            try:
                if document.file.storage.exists(document.file.name):
                    matching.append(document)
            except (OSError, ValueError, SuspiciousFileOperation) as exc:
                raise AdmissionPolicyUnavailable() from exc
        met = any(document.verified_at for document in matching) if rule["verification_required"] else bool(matching)
        result.append({**rule, "label": labels[rule["document_type"]], "met": met})
    return result
