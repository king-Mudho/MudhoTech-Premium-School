import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  CatalogueDesign,
  CertificateLayout,
  CertificateTemplate,
  DocumentArtwork,
  DocumentVerification,
  ExpiringCards,
  IdCardTemplate,
  IssueBatchResult,
  IssueRegister,
  IssuedDocument,
  LayoutData,
  LayoutEditorOptions,
  LayoutPreview,
  LayoutVersion,
  LayoutVersionSummary,
  LearnerDocuments,
  Signatory,
  TemplateEvent,
} from "@/types/certificates";

export type ReviewStep = "submit" | "withdraw" | "approve" | "return" | "retire" | "reinstate";

type ListParams = Record<string, string | number | boolean | undefined | null>;

/** `export=csv`, not `format=csv` — DRF reserves `format`. */
function csvUrl(path: string, params?: ListParams) {
  const url = new URL(`${API_BASE_URL}${path}`);
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== null && value !== "") {
      url.searchParams.set(key, String(value));
    }
  }
  url.searchParams.set("export", "csv");
  return url.toString();
}

export const certificatesService = {
  designMetadata: () => api.get<Record<"learner" | "staff", Record<string, string>>>("/certificates/designs/metadata/"),
  idCardMetadata: () => api.get<Record<string, string>>("/certificates/id-card-designs/metadata/"),
  listDesigns: (params?: ListParams) =>
    api.get<Paginated<CertificateTemplate>>("/certificates/designs/", { params }),
  /** Placeholders are validated against the registry for the audience. */
  createDesign: (payload: Record<string, unknown>) =>
    api.post<CertificateTemplate>("/certificates/designs/", payload),
  updateDesign: (id: number, payload: Record<string, unknown>) =>
    api.patch<CertificateTemplate>(`/certificates/designs/${id}/`, payload),

  listIdCardDesigns: (params?: ListParams) =>
    api.get<Paginated<IdCardTemplate>>("/certificates/id-card-designs/", { params }),
  createIdCardDesign: (payload: Record<string, unknown>) =>
    api.post<IdCardTemplate>("/certificates/id-card-designs/", payload),
  updateIdCardDesign: (id: number, payload: Record<string, unknown>) =>
    api.patch<IdCardTemplate>(`/certificates/id-card-designs/${id}/`, payload),

  /**
   * Review steps for a design. `kind` picks certificate or ID-card designs.
   * submit/withdraw/retire/reinstate need change; approve/return need approve.
   */
  reviewStep: <T extends CertificateTemplate | IdCardTemplate>(
    kind: "designs" | "id-card-designs",
    id: number,
    step: ReviewStep,
    note = ""
  ) => api.post<T>(`/certificates/${kind}/${id}/${step}/`, { note }),
  designHistory: (kind: "designs" | "id-card-designs", id: number) =>
    api.get<TemplateEvent[]>(`/certificates/${kind}/${id}/history/`),

  listIssued: (params?: ListParams) =>
    api.get<Paginated<IssuedDocument>>("/certificates/issued/", { params }),
  getIssued: (id: number) => api.get<IssuedDocument>(`/certificates/issued/${id}/`),

  /** A POST behind a permission — legacy's was a GET taking ids off the URL. */
  issueCertificate: (payload: {
    template: number;
    learner?: number | null;
    staff?: number | null;
    issued_on?: string;
    note?: string;
    /** Same key on a retry returns the document already issued. */
    request_key?: string;
  }) => api.post<IssuedDocument>("/certificates/issued/certificate/", payload),
  issueIdCard: (payload: {
    template: number;
    learner?: number | null;
    staff?: number | null;
    issued_on?: string;
    note?: string;
    request_key?: string;
  }) => api.post<IssuedDocument>("/certificates/issued/id-card/", payload),
  issueBatch: (
    payload: { template: number; learners: number[]; issued_on?: string },
    kind: "certificate" | "id_card" = "certificate"
  ) =>
    api.post<IssueBatchResult>(
      `/certificates/issued/batch/?kind=${kind}`,
      payload
    ),
  /** Renders the wording without issuing anything. */
  preview: (payload: {
    template: number;
    learner?: number | null;
    staff?: number | null;
  }) => api.post<{ body: string; svg?: string; warnings?: string[]; notes?: string[] }>("/certificates/issued/preview/", payload),
  /** An ID card for one cardholder, marked SAMPLE, with anything the issuer should know. Issues nothing. */
  previewCard: (payload: { template: number; learner?: number | null; staff?: number | null }) =>
    api.post<{ body: string; front?: string; back?: string; width_mm?: number; height_mm?: number; notes?: string[] }>(
      "/certificates/issued/preview-card/",
      payload
    ),
  /** Finished artwork frozen at issue (404 for plain-layout documents). */
  artwork: (id: number) => api.get<DocumentArtwork>(`/certificates/issued/${id}/artwork/`),
  /** The design pack, each as a SAMPLE rendering. */
  catalogue: (kind: "certificate" | "id_card") =>
    api.get<CatalogueDesign[]>("/certificates/catalogue/", { params: { kind } }),
  /** Public check behind the QR code. */
  verify: (token: string) =>
    api.get<DocumentVerification>(`/certificates/verify/${encodeURIComponent(token)}/`),
  /** An `approve` action — it withdraws something already handed over. */
  revoke: (id: number, payload: { reason: string; revoked_on?: string }) =>
    api.post<IssuedDocument>(`/certificates/issued/${id}/revoke/`, payload),

  register: (params?: ListParams) =>
    api.get<IssueRegister>("/certificates/register/", { params }),
  registerCsvUrl: (params?: ListParams) => csvUrl("/certificates/register/", params),

  expiring: (params?: ListParams) =>
    api.get<ExpiringCards>("/certificates/expiring/", { params }),
  expiringCsvUrl: (params?: ListParams) => csvUrl("/certificates/expiring/", params),

  /* ---------------------------------------------------------- template editor */
  listLayouts: (params?: ListParams) =>
    api.get<Paginated<CertificateLayout>>("/certificates/layouts/", { params }),
  getLayout: (id: number) => api.get<CertificateLayout>(`/certificates/layouts/${id}/`),
  /** `start`: "design:<key>", "frame-landscape", "frame-portrait", "blank-landscape" or "blank-portrait". */
  createLayout: (payload: { name: string; description?: string; start: string }) =>
    api.post<CertificateLayout>("/certificates/layouts/", payload),
  renameLayout: (id: number, payload: { name?: string; description?: string }) =>
    api.patch<CertificateLayout>(`/certificates/layouts/${id}/`, payload),
  deleteLayout: (id: number) => api.delete<void>(`/certificates/layouts/${id}/`),
  layoutOptions: () => api.get<LayoutEditorOptions>("/certificates/layouts/editor-options/"),
  /** Draws unsaved work with sample values; nothing is stored. */
  previewLayout: (payload: LayoutData & { stress?: boolean; title?: string; wording?: string }) =>
    api.post<LayoutPreview>("/certificates/layouts/preview/", payload),
  /** Every save is a new version; an unchanged save returns the latest with `created: false`. */
  saveLayout: (id: number, payload: LayoutData & { note?: string }) =>
    api.post<{ created: boolean; version: LayoutVersion }>(`/certificates/layouts/${id}/save/`, payload),
  layoutVersions: (id: number) =>
    api.get<LayoutVersionSummary[]>(`/certificates/layouts/${id}/versions/`),
  layoutVersion: (id: number, number: number) =>
    api.get<LayoutVersion>(`/certificates/layouts/${id}/versions/${number}/`),
  restoreLayoutVersion: (id: number, number: number) =>
    api.post<LayoutVersion>(`/certificates/layouts/${id}/restore/`, { number }),
  duplicateLayout: (id: number, name: string) =>
    api.post<CertificateLayout>(`/certificates/layouts/${id}/duplicate/`, { name }),
  archiveLayout: (id: number, archived: boolean) =>
    api.post<CertificateLayout>(`/certificates/layouts/${id}/${archived ? "archive" : "unarchive"}/`, {}),

  listSignatories: (params?: ListParams) =>
    api.get<Signatory[]>("/certificates/signatories/", { params }),
  /** Multipart: name, title, signature (PNG or JPEG file). */
  createSignatory: (form: FormData) => api.post<Signatory>("/certificates/signatories/", form),
  /** Multipart; any of name, title, is_active, signature. */
  updateSignatory: (id: number, form: FormData) =>
    api.patch<Signatory>(`/certificates/signatories/${id}/`, form),
  deleteSignatory: (id: number) => api.delete<void>(`/certificates/signatories/${id}/`),

  learnerDocuments: (learner: number) =>
    api.get<LearnerDocuments>("/certificates/learner/", { params: { learner } }),
};
