/**
 * Certificates and ID cards.
 *
 * ★ `IssuedDocument` is the record legacy did not have: it held templates only,
 * and nothing anywhere recorded that a document had been produced.
 */

export type Audience = "learner" | "staff";
export type DocumentKind = "certificate" | "id_card";

export interface CertificateTemplate {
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
}

export interface IdCardTemplate {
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
  skipped: { learner: string; code: string; reason: string }[];
}

export const AUDIENCES: { value: Audience; label: string }[] = [
  { value: "learner", label: "Learners" },
  { value: "staff", label: "Staff" },
];

export const DOCUMENT_KINDS: { value: DocumentKind; label: string }[] = [
  { value: "certificate", label: "Certificate" },
  { value: "id_card", label: "ID card" },
];
