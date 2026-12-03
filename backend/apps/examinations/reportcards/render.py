"""
Draws a report card as one or more A4-portrait SVG pages.

Input is a *snapshot*: a plain, JSON-safe dict of already-computed values
(see `report_card_service.build_snapshot`). Nothing here reads the database,
so a published report re-renders identically from its frozen snapshot.

Geometry follows the pack's templates (viewBox 794 x 1123, i.e. 96 dpi A4):
a 145-unit header band with a 6-unit accent rule, a 710-unit content column
from x=42, 34-unit table rows, 65-unit summary tiles, signatures above a
62-unit footer band.
"""

from dataclasses import dataclass, field

from apps.certificates.designs.render import esc, fit_font_size, text_width
from apps.examinations.reportcards import ReportLayout

W, H = 794, 1123
LEFT, RIGHT = 42, 752
INK = "#14283e"
PANEL = "#F0F4F6"
TILE = "#E8F0F2"
MUTED = "#5B6B7A"
FONT = "'DejaVu Sans', Verdana, 'Segoe UI', sans-serif"

HEADER_H = 151  # band + accent rule
FOOTER_Y = 1061
ROW_H = 34
#: Lowest y content may reach on a page; signatures need the space below it on the last.
FLOW_LIMIT = 1040
SIGNATURE_TOP = 975

STATES = ("sample", "draft", "published")


@dataclass
class Rendered:
    pages: list[str]
    warnings: list[str] = field(default_factory=list)


def _text(x, y, value, *, size=12, weight=400, fill=INK, anchor="start", italic=False):
    style = ' font-style="italic"' if italic else ""
    return (
        f'<text x="{x:g}" y="{y:g}" font-family="{FONT}" font-size="{size:g}" '
        f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{style}>{esc(value)}</text>'
    )


def _rect(x, y, w, h, fill, rx=0):
    return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx:g}" fill="{fill}"/>'


def _wrap(text: str, size: float, width: float) -> list[str]:
    """Word wrap that also breaks a single over-long word, so nothing overflows."""
    lines: list[str] = []
    for paragraph in (text or "").splitlines() or [""]:
        current = ""
        for word in paragraph.split():
            while text_width(word, size) > width:
                cut = len(word)
                while cut > 1 and text_width(word[:cut], size) > width:
                    cut -= 1
                if current:
                    lines.append(current)
                    current = ""
                lines.append(word[:cut])
                word = word[cut:]
            candidate = f"{current} {word}".strip()
            if current and text_width(candidate, size) > width:
                lines.append(current)
                current = word
            else:
                current = candidate
        lines.append(current)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _column_rights(count: int) -> list[float]:
    """Right edges of the numeric columns; the pack's own positions for four."""
    if count == 4:
        return [380, 480, 570, 735]
    first, last = 330, 735
    if count == 1:
        return [last]
    step = (last - first) / (count - 1)
    return [first + i * step for i in range(count)]


class _Pages:
    def __init__(self, layout: ReportLayout, snapshot: dict, state: str):
        self.layout = layout
        self.snap = snapshot
        self.state = state
        self.pages: list[list[str]] = []
        self.y = 0.0
        self.warnings: list[str] = []
        self.in_table = False

    # ------------------------------------------------------------ page chrome

    def new_page(self):
        L, s = self.layout, self.snap
        parts = [_rect(0, 0, W, H, "#FFFFFF"), _rect(0, 0, W, 145, L.primary), _rect(0, 145, W, 6, L.accent)]
        school = s["school"]["name"]
        size = fit_font_size(school, base=25, minimum=15, max_width=600, bold=True)
        parts.append(_text(LEFT, 42, school, size=size, weight=700, fill="#FFFFFF"))
        parts.append(_text(LEFT, 82, L.heading, size=24, weight=700, fill="#FFFFFF"))
        sub = f"Academic year {s['academic_year']}   •   {s['period']}"
        if self.pages:
            sub += "   •   continued"
        parts.append(_text(LEFT, 116, sub, size=14, fill="#FFFFFF"))
        mark = {"sample": "SAMPLE", "draft": "DRAFT"}.get(self.state)
        if mark:
            parts.append(_text(RIGHT, 42, mark, size=15, weight=700, fill="#FFFFFF", anchor="end"))
        self.pages.append(parts)
        self.y = HEADER_H + 21
        if len(self.pages) == 1:
            self._identity()
        elif self.in_table:
            self._table_header()

    def ensure(self, height: float):
        if self.y + height > FLOW_LIMIT:
            self.new_page()

    def add(self, *fragments: str):
        self.pages[-1].extend(fragments)

    # ------------------------------------------------------------ blocks

    def _identity(self):
        L, s = self.layout, self.snap
        top = self.y
        self.add(_rect(LEFT, top, 710, 86, PANEL, rx=8))
        learner = s["learner"]
        self.add(_text(58, top + 23, "LEARNER", size=10, weight=700, fill=L.primary))
        size = fit_font_size(learner["name"], base=20, minimum=12, max_width=320, bold=True)
        if size < 20:
            self.warnings.append("learner_name_shrunk")
        self.add(_text(58, top + 47, learner["name"], size=size, weight=700, fill=L.primary))
        self.add(_text(58, top + 68, f"Admission: {learner['admission_no']}", size=12))
        self.add(_text(395, top + 23, "CLASS / FORM", size=10, weight=700, fill=L.primary))
        klass = s["class_section"] or "—"
        self.add(_text(395, top + 47, klass, size=fit_font_size(klass, base=18, minimum=11, max_width=340, bold=True),
                       weight=700, fill=L.primary))
        teacher = s.get("class_teacher") or "Not assigned"
        self.add(_text(395, top + 68, f"Class teacher: {teacher}", size=fit_font_size(
            f"Class teacher: {teacher}", base=12, minimum=9, max_width=340)))
        self.y = top + 86 + 34

    def _table_header(self):
        L, cols = self.layout, self.snap["columns"]
        self.add(_rect(LEFT, self.y, 710, ROW_H, L.primary, rx=4))
        self.add(_text(56, self.y + 21, "Subject", size=11, weight=700, fill="#FFFFFF"))
        for right, label in zip(_column_rights(len(cols)), cols):
            self.add(_text(right, self.y + 21, label, size=11, weight=700, fill="#FFFFFF", anchor="end"))
        self.y += ROW_H

    def results(self):
        L, s = self.layout, self.snap
        self.ensure(38 + ROW_H * 2)
        self.add(_text(LEFT, self.y + 20, "Academic achievement", size=19, weight=700, fill=L.primary))
        if s.get("results_label"):
            self.add(_text(RIGHT, self.y + 20, s["results_label"], size=11, fill=L.primary, anchor="end"))
        self.y += 38
        self.in_table = True
        self._table_header()
        rights = _column_rights(len(s["columns"]))
        subject_width = rights[0] - 70 - 56
        rows = s["rows"]
        if not rows:
            self.ensure(ROW_H)
            self.add(_rect(LEFT, self.y, 710, ROW_H, PANEL))
            self.add(_text(56, self.y + 22, "No results have been recorded.", size=12, fill=MUTED, italic=True))
            self.y += ROW_H
        for index, row in enumerate(rows):
            name = row["subject"]
            size = fit_font_size(name, base=13, minimum=10, max_width=subject_width)
            lines = [name] if text_width(name, size) <= subject_width else _wrap(name, 10, subject_width)
            height = ROW_H if len(lines) == 1 else 14 * len(lines) + 12
            if self.y + height > FLOW_LIMIT:
                self.new_page()
            fill = PANEL if index % 2 == 0 else "#FFFFFF"
            self.add(_rect(LEFT, self.y, 710, height, fill))
            if len(lines) == 1:
                self.add(_text(56, self.y + 22, name, size=size))
            else:
                for i, line in enumerate(lines):
                    self.add(_text(56, self.y + 19 + i * 14, line, size=10))
            baseline = self.y + (22 if len(lines) == 1 else height / 2 + 5)
            cells = row["cells"]
            for col, (right, value) in enumerate(zip(rights, cells)):
                last = col == len(cells) - 1
                flag = value in ("Absent", "Not recorded", "Pending")
                self.add(_text(right, baseline, value, size=12 if flag else 13,
                               weight=700 if last and not flag else 400,
                               fill=MUTED if flag else L.primary, anchor="end", italic=flag))
            self.y += height
        self.in_table = False
        if s.get("legend"):
            lines = _wrap(s["legend"], 10, 710)
            self.ensure(10 + 14 * len(lines))
            for i, line in enumerate(lines):
                self.add(_text(LEFT, self.y + 16 + i * 14, line, size=10, fill=MUTED))
            self.y += 6 + 14 * len(lines)
        self.y += 17

    def tiles(self):
        L, s = self.layout, self.snap
        self.ensure(65 + 29)
        overall = s.get("overall") or {}
        attendance = s.get("attendance")
        pct = overall.get("percentage")
        grade = overall.get("grade")
        desc = overall.get("grade_description") or ""
        tiles = [
            ("OVERALL SCORE", f"{pct}%" if pct is not None else "No marks"),
            ("ATTENDANCE", f"{attendance['present']} / {attendance['counted']}" if attendance else "Not recorded"),
            ("OVERALL GRADE", f"{grade} · {desc}" if grade and desc else (grade or "—")),
        ]
        for i, (label, value) in enumerate(tiles):
            x = LEFT + i * 245
            self.add(_rect(x, self.y, 220, 65, TILE, rx=7))
            self.add(_text(x + 14, self.y + 20, label, size=10, weight=700, fill=L.primary))
            size = fit_font_size(value, base=24, minimum=12, max_width=192, bold=True)
            self.add(_text(x + 14, self.y + 46, value, size=size, weight=700, fill=L.primary))
        self.y += 65 + 29

    def section(self, heading: str, body: str, *, big=False, placeholder="Not yet written."):
        L = self.layout
        empty = not (body or "").strip()
        if empty and self.state == "published":
            return
        lines = _wrap(body, 12, 710) if not empty else [placeholder]
        head_h = 25 if big else 21
        # Keep a heading with at least its first line.
        self.ensure(head_h + 18)
        self.add(_text(LEFT, self.y, heading, size=17 if big else 14, weight=700, fill=L.primary))
        self.y += head_h
        for line in lines:
            self.ensure(18)
            self.add(_text(LEFT, self.y, line, size=12, fill=MUTED if empty else INK, italic=empty))
            self.y += 18
        self.y += 12

    def finish(self, *, footer_main: str, footer_sub: str):
        L = self.layout
        if self.y > SIGNATURE_TOP:
            self.new_page()
        for x, width, label in ((LEFT, 220, "Class teacher"), (310, 220, "Headteacher"), (578, 174, "Date")):
            self.add(f'<line x1="{x}" y1="1005" x2="{x + width}" y2="1005" stroke="{L.primary}" stroke-width="1"/>')
            self.add(_text(x, 1025, label, size=11))
        total = len(self.pages)
        out = []
        for number, parts in enumerate(self.pages, start=1):
            parts = list(parts)
            parts.append(_rect(0, FOOTER_Y, W, H - FOOTER_Y, L.primary))
            parts.append(_text(LEFT, 1084, footer_main, size=12, weight=700, fill="#FFFFFF"))
            parts.append(_text(LEFT, 1105, footer_sub, size=11, fill="#FFFFFF"))
            parts.append(_text(RIGHT, 1105, f"Page {number} of {total}", size=11, fill="#FFFFFF", anchor="end"))
            out.append(
                f'<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" '
                f'viewBox="0 0 {W} {H}" role="img" aria-label="Report card, page {number} of {total}">'
                + "".join(parts) + "</svg>"
            )
        return out


def render_report(layout: ReportLayout, snapshot: dict, *, state: str, footer_note: str = "") -> Rendered:
    """
    Draw every page of one report card.

    `state` is "sample" (catalogue), "draft" (not yet published; marked DRAFT
    and showing gaps) or "published" (official; empty optional sections are
    left out). `footer_note` is the second footer line.
    """
    if state not in STATES:
        raise ValueError(f"Unknown report state {state!r}")
    pages = _Pages(layout, snapshot, state)
    pages.new_page()
    pages.results()
    pages.tiles()
    pages.section(layout.notes_heading, snapshot.get("notes", ""), big=True)
    pages.section("Class teacher comment", snapshot.get("class_teacher_comment", ""))
    pages.section("Headteacher comment", snapshot.get("headteacher_comment", ""))
    if snapshot.get("next_term_begins"):
        pages.ensure(24)
        pages.add(_text(LEFT, pages.y + 4, f"Next term begins: {snapshot['next_term_begins']}", size=12,
                        weight=700, fill=layout.primary))
        pages.y += 28
    main = {
        "sample": "SAMPLE / NOT AN OFFICIAL SCHOOL RECORD",
        "draft": "DRAFT / NOT AN OFFICIAL SCHOOL RECORD",
        "published": "OFFICIAL SCHOOL RECORD",
    }[state]
    svgs = pages.finish(footer_main=main, footer_sub=footer_note)
    return Rendered(pages=svgs, warnings=pages.warnings)
