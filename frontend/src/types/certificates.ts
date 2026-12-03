/**
 * Certificates and ID cards.
 *
 * ★ `IssuedDocument` is the record legacy did not have: it held templates only,
 * and nothing anywhere recorded that a document had been produced.
 */

export type Audience = "learner" | "staff";
export type DocumentKind = "certificate" | "id_card";

export type TemplateStatus = "draft" | "in_review" | "approved";

export type TemplateEventAction =
  | "created" | "changed" | "submitted" | "withdrawn" | "approved" | "returned"
  | "retired" | "reinstated" | "upgraded";

export interface TemplateEvent {
  id: number;
  action: TemplateEventAction;
  action_display: string;
  /** The design's status after this step. */
  status: TemplateStatus;
  status_display: string;
  note: string;
  /** For "changed": which fields changed. */
  fields: string[];
  actor: number | null;
  actor_name: string;
  created_at: string;
}

/** Review state shared by certificate and ID-card designs (BR-CRT-020..023). */
export interface ReviewFields {
  status: TemplateStatus;
  status_display: string;
  last_event: TemplateEvent | null;
}

export interface CertificateTemplate extends ReviewFields {
  id: number;
  name: string;
  audience: Audience;
  audience_display: string;
  /** Wording with `[token]` placeholders, validated against the registry. */
  body: string;
  left_header: string;
  center_header: string;
  right_header: string;
  left_footer: string;
  center_footer: string;
  right_footer: string;
  background_image: string | null;
  /** Millimetres, named as such — legacy had unitless ints. */
  header_height_mm: number;
  content_height_mm: number;
  footer_height_mm: number;
  content_width_mm: number;
  include_photo: boolean;
  photo_height_mm: number;
  is_active: boolean;
  issue_count: number;
  /** What this template may use, so the designer is not guessing. */
  available_tokens: Record<string, string>;
  /** Key of a design-pack print design; empty keeps the plain layout. */
  design: string;
  /** Heading printed on the design; empty uses the design's own title. */
  design_title: string;
  /** An editor layout version this template is pinned to (exclusive with `design`). */
  layout_version: number | null;
  layout: {
    id: number;
    name: string;
    version: number;
    latest_version_id: number;
    latest_version: number;
    page: LayoutPage;
  } | null;
}

export interface IdCardTemplate extends ReviewFields {
  id: number;
  name: string;
  audience: Audience;
  audience_display: string;
  title: string;
  /** A set — legacy froze this into nine `enable_*` boolean columns. */
  visible_fields: string[];
  background_image: string | null;
  signature_image: string | null;
  header_colour: string;
  /** Legacy had no notion of expiry at all. */
  valid_months: number;
  is_active: boolean;
  issue_count: number;
  available_fields: Record<string, string>;
  /** An ID-card layout version from the template editor (exclusive with `design`). */
  layout_version: number | null;
  layout: {
    id: number;
    name: string;
    version: number;
    latest_version_id: number;
    latest_version: number;
    page: LayoutPage;
  } | null;
  /** Key of a design-pack card design; empty keeps the plain layout. */
  design: string;
}

export interface IssuedDocument {
  id: number;
  serial: string;
  kind: DocumentKind;
  kind_display: string;
  learner: number | null;
  staff: number | null;
  recipient_name: string;
  admission_no: string | null;
  certificate_template: number | null;
  id_card_template: number | null;
  template_name: string;
  issued_on: string;
  issued_by: number | null;
  issued_by_name: string | null;
  /** Frozen at issue — a later template edit cannot restate it. */
  rendered_body: string;
  rendered_design: {
    header_colour?: string;
    template_name?: string;
    center_header?: string;
    center_footer?: string;
    design?: string;
    design_title?: string;
    artwork_revision?: string;
  };
  valid_until: string | null;
  revoked_on: string | null;
  revoked_reason: string;
  note: string;
  /** Derived from the dates — there is no flag. */
  is_valid: boolean;
  /** Opaque code behind the printed QR; checked at /verify/<token>. */
  verification_token: string | null;
  /** True when finished print artwork was frozen at issue. */
  has_artwork: boolean;
  artwork_sha256: string;
  /** Returned only by the issue calls: anything the issuer should check. Not stored. */
  notes?: string[];
}

/** Finished print artwork, frozen at issue. SVG, shown only through `<img>`. */
export interface DocumentArtwork {
  front: string;
  back: string;
  width_mm: number;
  height_mm: number;
  sha256: string;
}

export interface CatalogueDesign {
  key: string;
  title: string;
  primary: string;
  accent: string;
  width_mm: number;
  height_mm: number;
  /** A SAMPLE rendering, never a real person's details. */
  front: string;
  back?: string;
  style?: string;
  default_wording?: string;
  audience?: Audience;
}

export type VerificationStatus = "valid" | "revoked" | "expired";

/** What the public check reveals: no names beyond initials. */
export interface DocumentVerification {
  status: VerificationStatus;
  kind: DocumentKind;
  title: string;
  serial: string;
  issued_on: string;
  valid_until: string | null;
  revoked_on: string | null;
  holder_initials: string;
  school: string;
}

export interface IssueRegisterRow {
  document: number;
  serial: string;
  kind: DocumentKind;
  kind_display: string;
  recipient: string;
  admission_no: string;
  template: string;
  issued_on: string;
  issued_by: string;
  valid_until: string | null;
  is_valid: boolean;
  revoked_on: string | null;
}

export interface IssueRegister {
  date_from: string | null;
  date_to: string | null;
  rows: IssueRegisterRow[];
  total: number;
}

export interface ExpiringCardRow {
  document: number;
  serial: string;
  recipient: string;
  admission_no: string;
  template: string;
  valid_until: string;
  days_left: number;
  has_lapsed: boolean;
}

export interface ExpiringCards {
  as_of: string;
  within_days: number;
  rows: ExpiringCardRow[];
  total: number;
}

export interface LearnerDocumentRow {
  document: number;
  serial: string;
  kind: DocumentKind;
  kind_display: string;
  template: string;
  issued_on: string;
  valid_until: string | null;
  is_valid: boolean;
  revoked_on: string | null;
  revoked_reason: string;
}

export interface LearnerDocuments {
  learner: { id: number; name: string };
  rows: LearnerDocumentRow[];
}

export interface IssueBatchResult {
  issued: number;
  serials: string[];
  /** Ids of the documents issued, in the same order as `serials`. */
  documents: number[];
  skipped: { learner: string; code: string; reason: string }[];
  /** Issued, but worth a look: a missing photo, an empty field. */
  warnings: { learner: string; serial: string; notes: string[] }[];
}

export const AUDIENCES: { value: Audience; label: string }[] = [
  { value: "learner", label: "Learners" },
  { value: "staff", label: "Staff" },
];

export const DOCUMENT_KINDS: { value: DocumentKind; label: string }[] = [
  { value: "certificate", label: "Certificate" },
  { value: "id_card", label: "ID card" },
];


/* ------------------------------------------------------------------ editor layouts */

export type LayoutPage = "a4-landscape" | "a4-portrait" | "card-landscape" | "card-portrait";

/** A certificate layout has one A4 side; an ID-card layout a CR80 front and back. */
export type LayoutKind = "certificate" | "id_card";

export type LayoutSide = "front" | "back";
export type LayoutElementType = "text" | "image" | "qr" | "line" | "rect";

interface LayoutElementBase {
  id: string;
  type: LayoutElementType;
  name: string;
  /** Millimetres from the page's top-left corner. */
  x: number;
  y: number;
  w: number;
  h: number;
  locked: boolean;
  /** Must stay inside the safe area. */
  essential: boolean;
}

export interface TextElement extends LayoutElementBase {
  type: "text";
  /** Plain text with `{{field}}` placeholders. */
  text: string;
  font: "serif" | "sans";
  size_pt: number;
  min_size_pt: number;
  bold: boolean;
  italic: boolean;
  align: "left" | "center" | "right";
  valign: "top" | "middle" | "bottom";
  color: string;
  uppercase: boolean;
  letter_spacing_pt: number;
  line_height: number;
}

export interface ImageElement extends LayoutElementBase {
  type: "image";
  /** "photo" (the cardholder's photo) exists only on ID cards. */
  source: "school_logo" | "signature" | "photo";
  /** Required when source is "signature". */
  signatory?: number | null;
}

export interface QrElement extends LayoutElementBase {
  type: "qr";
  color: string;
}

export interface LineElement extends LayoutElementBase {
  type: "line";
  color: string;
  stroke_mm: number;
}

export interface RectElement extends LayoutElementBase {
  type: "rect";
  fill: string;
  stroke: string;
  stroke_mm: number;
  radius_mm: number;
}

export type LayoutElement = TextElement | ImageElement | QrElement | LineElement | RectElement;

export interface LayoutData {
  page: LayoutPage;
  /** "none", "frame" or "design:<pack key>". */
  background: string;
  primary: string;
  accent: string;
  elements: LayoutElement[];
  /** ID cards only; "" for certificates. */
  back_background: string;
  /** ID cards only; empty for certificates. */
  back_elements: LayoutElement[];
}

export interface LayoutVersion extends LayoutData {
  id: number;
  number: number;
  note: string;
  engine_revision: string;
  created_by_name: string;
  created_at: string;
  template_count: number;
}

export type LayoutVersionSummary = Pick<
  LayoutVersion,
  "id" | "number" | "page" | "note" | "created_by_name" | "created_at" | "template_count"
>;

export interface CertificateLayout {
  id: number;
  name: string;
  description: string;
  kind: LayoutKind;
  is_archived: boolean;
  latest: LayoutVersion | null;
  version_count: number;
  template_count: number;
  created_at: string;
  updated_at: string;
}

export interface LayoutFinding {
  code: string;
  message: string;
  element: string | null;
  severity: "error" | "warning";
  side: LayoutSide;
}

export interface LayoutPreview {
  svg: string;
  /** ID cards only: the back of the card. */
  back_svg: string;
  findings: LayoutFinding[];
  /** Font size actually used per text element, in pt. */
  fitted: Record<string, number>;
  width_mm: number;
  height_mm: number;
}

export interface LayoutEditorOptions {
  pages: {
    key: LayoutPage;
    label: string;
    width_mm: number;
    height_mm: number;
    kind: LayoutKind;
    safe_margin_mm: number;
    min_qr_mm: number;
  }[];
  fields: Record<string, string>;
  /** What an ID-card layout may print: no private details exist here. */
  card_fields: Record<string, string>;
  designs: { key: string; title: string; primary: string; accent: string }[];
  card_designs: { key: string; title: string; primary: string; accent: string; audience: Audience }[];
  safe_margin_mm: number;
  min_qr_mm: number;
  max_elements: number;
  has_logo: boolean;
  /** Active signatories a signature element can use. */
  signatories: { id: number; name: string; title: string }[];
}

export interface Signatory {
  id: number;
  name: string;
  title: string;
  /** PNG data URI of the cleaned signature. */
  signature: string;
  width_px: number;
  height_px: number;
  is_active: boolean;
  layout_count: number;
  created_at: string;
  updated_at: string;
}
