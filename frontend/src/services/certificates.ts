import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  CatalogueDesign,
  CertificateTemplate,
  DocumentArtwork,
  DocumentVerification,
  ExpiringCards,
  IdCardTemplate,
  IssueBatchResult,
  IssueRegister,
  IssuedDocument,
  LearnerDocuments,
} from "@/types/certificates";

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
  }) => api.post<{ body: string; svg?: string; warnings?: string[] }>("/certificates/issued/preview/", payload),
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

  learnerDocuments: (learner: number) =>
    api.get<LearnerDocuments>("/certificates/learner/", { params: { learner } }),
};
