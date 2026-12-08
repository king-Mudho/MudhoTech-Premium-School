"""
Print designs for certificates and ID cards.

The SVG files next to this module come from the School Certificate Design
Standards Pack (12 certificate designs, 4 ID-card designs with a front and a
back). They are **trusted, versioned application assets**, never user uploads:
`render.py` fills their placeholders with escaped values and refuses to load a
file that contains scripts, embedded objects or external references.

A design is referred to by a stable key (`DESIGN_KEYS`). Issued documents store
the fully rendered SVG, so later changes to these files cannot restyle a
document that has already been handed over.
"""

from dataclasses import dataclass
from pathlib import Path

ASSET_DIR = Path(__file__).resolve().parent

#: Bump when an asset file changes, so issued documents record which artwork
#: revision they were rendered from.
ARTWORK_REVISION = "pack-2026.1"


@dataclass(frozen=True)
class CertificateDesign:
    key: str
    title: str
    style: str
    primary: str
    accent: str
    #: Default wording when a template has no body of its own. Each category
    #: has distinct wording, as the design standards ask.
    default_wording: str
    width_mm: float = 297
    height_mm: float = 210

    @property
    def path(self) -> Path:
        return ASSET_DIR / "certificates" / f"{self.key}.svg"


@dataclass(frozen=True)
class IdCardDesign:
    key: str
    title: str
    audience: str  # "learner" or "staff", matching certificates.Audience
    primary: str
    accent: str
    width_mm: float = 85.6
    height_mm: float = 53.98

    @property
    def front_path(self) -> Path:
        return ASSET_DIR / "id_cards" / f"{self.key}-front.svg"

    @property
    def back_path(self) -> Path:
        return ASSET_DIR / "id_cards" / f"{self.key}-back.svg"


CERTIFICATE_DESIGNS = {
    d.key: d
    for d in (
        CertificateDesign("academic-excellence", "Academic Excellence", "classic", "#14283e", "#b38b42",
                          "in recognition of outstanding academic achievement and dedication to learning."),
        CertificateDesign("graduation", "Graduation", "ornate", "#173e36", "#b89148",
                          "having successfully completed the prescribed course of study at this school."),
        CertificateDesign("merit", "Certificate of Merit", "modern", "#243b70", "#527db7",
                          "for commendable effort, conduct and contribution to school life."),
        CertificateDesign("sports", "Sports Achievement", "dynamic", "#123e55", "#da692f",
                          "in recognition of excellence, commitment and sportsmanship in school sport."),
        CertificateDesign("leadership", "Leadership Award", "classic", "#38264c", "#b89758",
                          "for responsible leadership and service to fellow learners and the school."),
        CertificateDesign("participation", "Certificate of Participation", "modern", "#23665c", "#d6a34e",
                          "for active participation and the effort shown throughout the activity."),
        CertificateDesign("attendance", "Outstanding Attendance", "minimal", "#285065", "#aabf9e",
                          "for exemplary attendance and punctuality throughout the period."),
        CertificateDesign("completion", "Certificate of Completion", "minimal", "#283448", "#b48a60",
                          "for satisfactorily completing the programme of study."),
        CertificateDesign("staff-recognition", "Staff Recognition", "ornate", "#592c3f", "#bc9555",
                          "in grateful recognition of dedicated service to the school community."),
        CertificateDesign("community-service", "Community Service", "dynamic", "#275448", "#d0a656",
                          "for generous service and positive contribution to the wider community."),
        CertificateDesign("arts-culture", "Arts & Culture Award", "modern", "#493b76", "#c47d65",
                          "in recognition of creativity and achievement in the arts and culture."),
        CertificateDesign("innovation", "Innovation & Technology", "dynamic", "#172e49", "#37a3a3",
                          "for inventive thinking and achievement in innovation and technology."),
    )
}

ID_CARD_DESIGNS = {
    d.key: d
    for d in (
        IdCardDesign("student-navy", "Student — navy and gold", "learner", "#163453", "#C39A4B"),
        IdCardDesign("student-emerald", "Student — emerald and gold", "learner", "#13564D", "#C39A4B"),
        IdCardDesign("staff-plum", "Staff — plum and gold", "staff", "#513766", "#C39A4B"),
        IdCardDesign("staff-slate", "Staff — slate and teal", "staff", "#263D50", "#37A3A3"),
    )
}

CERTIFICATE_DESIGN_CHOICES = [(k, d.title) for k, d in CERTIFICATE_DESIGNS.items()]
ID_CARD_DESIGN_CHOICES = [(k, d.title) for k, d in ID_CARD_DESIGNS.items()]
