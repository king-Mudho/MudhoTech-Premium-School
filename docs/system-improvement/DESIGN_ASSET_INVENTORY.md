# Design asset inventory

Pack location: `School Certificate Design Standards Pack/` (untracked in git).

| Group | Assets | Format | Integrated | Notes |
|---|---|---|---|---|
| Certificates | 12 designs: academic-excellence, graduation, merit, sports, leadership, participation, attendance, completion, staff-recognition, community-service, arts-culture, innovation | SVG template + sample SVG, PNG previews, print-ready PDFs | **Yes**: `backend/apps/certificates/designs/certificates/` | A4 landscape, viewBox 1122x794. Placeholders filled; the sample line is replaced by serial + verify URL; a QR is added bottom-left at 132,630, size 78 (about 20.6 mm). |
| ID cards | 4 designs x front/back: student-navy, student-emerald, staff-plum, staff-slate | SVG template, PNG previews, PDFs, A4 sheets | **Yes**: `.../designs/id_cards/` | CR80, viewBox 856x539. The placeholder QR rect is replaced by a real QR; the photo is clipped into the photo box. |
| Report cards | 4 layouts: primary-term, primary-annual, secondary-term, secondary-annual | SVG template + sample | **Yes (redrawn)** | Colours and wording used by the dynamic renderer `apps/examinations/reportcards/render.py` (ADR-007); the pack's sample values are never used. |
| Catalogues | Certificate-Catalogue.pdf, school-ids/Catalogue.pdf, report-cards/Catalogue.pdf, Design-Overview.jpg | PDF/JPG | Reference only | |

Fictional names, marks, signatures and placeholder QR codes from the samples are **not**
used anywhere in records. The catalogue endpoint renders samples with "Sample Recipient"
and a SAMPLE marking.

Template editor: the 12 certificate designs are also available as editable starting points
(their ornaments as backgrounds, their text as movable elements). See ADR-010.
