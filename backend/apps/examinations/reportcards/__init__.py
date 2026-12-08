"""
Report-card layouts from the School Certificate Design Standards Pack.

The pack's four A4-portrait report cards (primary term, primary annual,
secondary term, secondary annual) are fixed illustrations: their subject rows,
scores, comments and metrics are sample values that must never be published.
So rather than fill those SVGs, `render.py` draws the same layout (header band,
identity panel, results table, summary tiles, comments, signatures, footer) from
a validated snapshot, with as many subject rows as the learner has, paginated
with a repeated table header.

Only the colours and the wording of each layout come from the pack.
"""

from dataclasses import dataclass

#: Bump when the drawn layout changes, so a published report records which
#: revision drew it.
LAYOUT_REVISION = "pack-2026.1"


@dataclass(frozen=True)
class ReportLayout:
    key: str
    level: str  # "primary" or "secondary"
    kind: str  # "term" or "annual"
    heading: str
    primary: str
    accent: str
    #: Primary reports carry learning habits; secondary reports carry academic guidance.
    notes_heading: str


REPORT_LAYOUTS = {
    layout.key: layout
    for layout in (
        ReportLayout("primary-term", "primary", "term", "Primary School  /  Term Report Card",
                     "#13564D", "#D4AA60", "Learning habits"),
        ReportLayout("primary-annual", "primary", "annual", "Primary School  /  Annual Progress Report",
                     "#24466B", "#D6A754", "Learning habits"),
        ReportLayout("secondary-term", "secondary", "term", "Secondary School  /  Term Report Card",
                     "#263D50", "#57A8AC", "Academic guidance"),
        ReportLayout("secondary-annual", "secondary", "annual", "Secondary School  /  Annual Progress Report",
                     "#513766", "#CFAF76", "Academic guidance"),
    )
}

LEVEL_CHOICES = [("primary", "Primary"), ("secondary", "Secondary")]


def layout_for(level: str, kind: str) -> ReportLayout:
    return REPORT_LAYOUTS[f"{level}-{kind}"]
