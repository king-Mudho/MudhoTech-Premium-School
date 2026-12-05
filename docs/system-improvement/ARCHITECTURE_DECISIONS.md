# Architecture decisions

## ADR-001: Pack SVGs are trusted, versioned application assets
The 12 certificate and 4 ID-card designs (front and back) are copied from the pack's
`*.template.svg` files into `backend/apps/certificates/designs/`. `render.py` loads them
through `load_asset`. That function refuses scripts, `foreignObject`, embedded objects,
images, event handlers, `href`, external `url()`, `@import`, entities and DOCTYPEs. Values
are XML-escaped. `ARTWORK_REVISION` records which revision each document was drawn from.

## ADR-002: Store finished SVG, not a PDF
Issued documents store the final SVG (`rendered_svg`, `rendered_svg_back`) plus its SHA-256.
There is no Cairo or other PDF engine on the server (see BLOCKERS B-01), so printing
happens in the browser at true size through named `@page` rules: A4 landscape for
certificates, and A4 portrait sheets of 8 CR80 cards with cut marks. Backs are mirrored
for long-edge duplex printing.

## ADR-003: Artwork is displayed only through `<img>`
The frontend shows SVG as `data:` URIs in `<img>` tags, never inlined, so even tampered
markup cannot run scripts or load resources.

## ADR-004: Privacy rule applies to designed cards only
Designed cards drop private fields (BR-CRT-011). The plain layout keeps its existing,
school-configured behaviour. Changing that is a requirement decision for the school, not
a silent test change.

## ADR-005: Verification tokens
`secrets.token_urlsafe(12)` gives 16 URL-safe characters, unique and indexed. A migration
added the column as non-unique, backfilled each existing row with its own token, then
made it unique, because a callable default runs only once during `AddField`. The endpoint
is AllowAny, sends no auth, uses the scoped throttle `document_verify` at 30/min, and
returns `Cache-Control: no-store`.

## ADR-006: Verify URL from `PUBLIC_SITE_URL`
QR codes encode `<PUBLIC_SITE_URL>/verify/<token>`. The default is `http://localhost:3000`.
It **must** be set to the real public address before any real issuing; see BLOCKERS B-03.

## ADR-007: Report cards are drawn, not filled from the pack's SVGs
The pack's four report cards hold sample subject rows, marks and comments that must never
be published, and their tables have a fixed number of rows. So
`apps/examinations/reportcards/render.py` redraws the same layout (header band, identity
panel, results table, summary tiles, comments, signatures, footer) from a validated
snapshot, taking only each layout's colours and wording from the pack. Any number of
subjects paginates with a repeated table header. All text is escaped and wrapped. Drafts
are drawn live and marked DRAFT; published reports return their frozen pages
(`LAYOUT_REVISION` records which revision drew them).

## ADR-008: Who may do what with report cards
Module `examinations.report_card`: `add` prepares drafts, `change` edits notes and
comments, `approve` publishes and starts corrections. Users without exam-approve rights
see only the classes they are class teacher of. Teachers, who hold view only, can see and
print their class's reports but not edit them (open question B-10).

## ADR-009: The template editor previews with the issuing renderer
The editor canvas shows the server's own SVG of the unsaved layout (debounced POST to
`/certificates/layouts/preview/`), with interactive frames laid over it. Text fitting,
wrapping, the safe-area and overlap checks therefore come from the same code that draws
issued certificates (`layouts/render.py`), in a millimetre viewBox, so preview and print
cannot drift. The cost is a short delay before the drawing follows a drag; the frames
move immediately. Text measurement is the conservative estimate already used by the pack
renderer; the printed check (B-02) remains the final word.

## ADR-010: Pack designs become editable starting points, not templates to fill
Starting a layout from a pack design converts that design's text positions into
editable elements (`starter_from_design`) and uses the design's ornaments, with all of
its text removed, as the background. The 12 designs share one text arrangement, so the
elements line up with their rules, medals and signature lines.

## ADR-011: Signatures live in the database; the logo is set only through a checked upload
A signature image is something to forge with, so it is not put at a public media URL.
`Signatory.signature_png` holds the cleaned PNG in the database, the API returns it only
to users with `certificates.signatory` view rights, and it otherwise leaves the server only
inside rendered artwork. The school logo is already public (it prints on every document),
so it stays a media file, but `logo` is read-only on the profile serializer and can only be
written by `POST /settings/school/logo/`, which checks and re-encodes it. The new
`certificates.signatory` module was added to existing databases by a data migration
(`certificates.0006`) that copies each role's `certificates.template` rights, rather than
re-running the seed, so customised roles are left alone.

## ADR-012: Design review is a status beside `is_active`, not instead of it
Designs gain `status` (draft, in review, approved) while `is_active` keeps meaning
"not retired". Keeping the two apart lets a retired design keep the approval it had,
keeps every existing filter and test on `is_active` valid, and lets the Issue page ask
for `is_active=true&status=approved`. Each step is a `TemplateEvent` (never edited).
Separation of duties is computed from the history: anyone who created, changed or
submitted the design since its last approval cannot approve it. Existing designs were
marked approved by migration `certificates.0008` so nothing a school already issues from
stopped working, and roles holding full rights on the two design modules received
`approve` (customised roles were left alone). See open decision B-11.

## ADR-013: ID cards reuse the layout engine with a back side, not a second editor
A layout gains a `kind` (certificate or id_card), and each version gains
`back_background` and `back_elements`. Card pages (CR80, both orientations) carry their
own safe margin and minimum code size, so the same validator, renderer, preview and
version history serve both kinds. The editor shows one side at a time; ids, the element
limit, the code and the photo are counted across both sides, as the server does.
`IdCardTemplate.layout_version` pins a version exactly as certificate templates do
(PROTECT), and is exclusive with a pack `design`. Card fields are a separate, smaller
registry with no private details, so the safest default is structural rather than a
filter applied at issue (issuing still strips private fields as a second line). Print
sheets lay landscape cards 2 × 4 and portrait cards 3 × 3 on A4; a batch with both
orientations gets separate sheets. See open decision B-12.

## ADR-014: The on-screen theme takes the Educlass palette; printed documents keep the logo blue
2026-12-04. The school chose the look of the "Educlass – Education Management Dashboard"
UI kit (Envato, by illiyinstudio). The kit itself was not downloaded (no subscription), so
the colours were sampled from its public preview images and only the theme tokens in
`frontend/src/app/globals.css` changed: soft-blue page `#e7f1ff`, white cards and a white
navigation panel, navy text `#063852`, amber accent `#ffb700`, borders `#e0ecfc`, radius
0.75rem. Buttons and links use `#1f66d6` rather than the sampled `#2374ee`, because white
text on the sampled blue is 4.4:1, below WCAG AA; `#2374ee` remains for focus rings, the
active-navigation marker and the first chart colour. No kit artwork is used. Printed
receipts, report cards and certificates keep the logo blue `#0466c1`. Dark mode is
unchanged. Type sizes and spacing were not changed, since they cannot be read reliably
from a preview image.

## ADR-015: Charts are drawn in plain SVG with validated colour roles, not a chart library

2026-12-04. The dashboard and analytics pages needed line, area, bar, stacked and segmented
charts. They are drawn by small SVG components in `frontend/src/components/charts/`
instead of adding a chart library, so they follow the theme tokens, render the
same in light and dark mode, and add no dependency. Every chart has a hover and
keyboard readout and a "Show as table" view, so no value depends on colour or on
hovering.

Colours are theme variables (`--viz-1` to `--viz-4` for categories, `--viz-ord-1`
to `--viz-ord-4` for ordered parts such as score bands), checked with a palette
validator: the categorical order passes colour-blind separation for adjacent
series in both modes and for any pair among the first three; the ordinal ramp is
one hue, light to dark. Four light-mode slots are below 3:1 against white, which
the table view and legends make up for. A fifth category is never given a new
colour: it folds into "Other".

Analytics gains a breakdown endpoint, `/analytics/breakdown/`, giving one measure
for the whole school, by grade, or for the classes of one grade, with the make-up
of the whole (BR-BI-006 to BR-BI-008).
