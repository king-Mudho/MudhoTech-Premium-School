import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  ActivityNote,
  CallSummary,
  Complaint,
  Enquiry,
  EnquirySummary,
  LookupItem,
  OnSite,
  OpenTickets,
  PhoneCall,
  PostalItem,
  PostalRegister,
  VisitorLog,
} from "@/types/helpdesk";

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

export const helpdeskService = {
  listReferences: (params?: ListParams) =>
    api.get<Paginated<LookupItem>>("/helpdesk/references/", { params }),
  listVisitPurposes: (params?: ListParams) =>
    api.get<Paginated<LookupItem>>("/helpdesk/visit-purposes/", { params }),
  listComplaintTypes: (params?: ListParams) =>
    api.get<Paginated<LookupItem>>("/helpdesk/complaint-types/", { params }),

  listEnquiries: (params?: ListParams) =>
    api.get<Paginated<Enquiry>>("/helpdesk/enquiries/", { params }),
  logEnquiry: (payload: Record<string, unknown>) =>
    api.post<Enquiry>("/helpdesk/enquiries/", payload),
  assignEnquiry: (id: number, payload: { staff: number }) =>
    api.post<Enquiry>(`/helpdesk/enquiries/${id}/assign/`, payload),
  /** Accumulates — it does not overwrite the previous note. */
  addEnquiryNote: (
    id: number,
    payload: { note: string; noted_on?: string; noted_by?: number | null }
  ) => api.post<ActivityNote>(`/helpdesk/enquiries/${id}/notes/`, payload),
  closeEnquiry: (
    id: number,
    payload: {
      outcome: string;
      closed_on?: string;
      admitted_learner?: number | null;
    }
  ) => api.post<Enquiry>(`/helpdesk/enquiries/${id}/close/`, payload),

  listComplaints: (params?: ListParams) =>
    api.get<Paginated<Complaint>>("/helpdesk/complaints/", { params }),
  logComplaint: (payload: Record<string, unknown>) =>
    api.post<Complaint>("/helpdesk/complaints/", payload),
  assignComplaint: (id: number, payload: { staff: number }) =>
    api.post<Complaint>(`/helpdesk/complaints/${id}/assign/`, payload),
  addComplaintNote: (
    id: number,
    payload: { note: string; noted_on?: string; noted_by?: number | null }
  ) => api.post<ActivityNote>(`/helpdesk/complaints/${id}/notes/`, payload),
  resolveComplaint: (
    id: number,
    payload: { resolution: string; resolved_on?: string }
  ) => api.post<Complaint>(`/helpdesk/complaints/${id}/resolve/`, payload),

  listVisitors: (params?: ListParams) =>
    api.get<Paginated<VisitorLog>>("/helpdesk/visitors/", { params }),
  signIn: (payload: Record<string, unknown>) =>
    api.post<VisitorLog>("/helpdesk/visitors/", payload),
  signOut: (id: number, payload: { signed_out_at?: string } = {}) =>
    api.post<VisitorLog>(`/helpdesk/visitors/${id}/sign-out/`, payload),

  listCalls: (params?: ListParams) =>
    api.get<Paginated<PhoneCall>>("/helpdesk/calls/", { params }),
  logCall: (payload: Record<string, unknown>) =>
    api.post<PhoneCall>("/helpdesk/calls/", payload),

  listPostal: (params?: ListParams) =>
    api.get<Paginated<PostalItem>>("/helpdesk/postal/", { params }),
  logPostal: (payload: Record<string, unknown>) =>
    api.post<PostalItem>("/helpdesk/postal/", payload),

  /** ★ Who is in the building — legacy could not answer this. */
  onSite: (params?: ListParams) =>
    api.get<OnSite>("/helpdesk/on-site/", { params }),
  onSiteCsvUrl: (params?: ListParams) => csvUrl("/helpdesk/on-site/", params),

  openTickets: (params?: ListParams) =>
    api.get<OpenTickets>("/helpdesk/open-tickets/", { params }),
  openTicketsCsvUrl: (params?: ListParams) =>
    csvUrl("/helpdesk/open-tickets/", params),

  enquirySummary: (params?: ListParams) =>
    api.get<EnquirySummary>("/helpdesk/enquiry-summary/", { params }),
  enquirySummaryCsvUrl: (params?: ListParams) =>
    csvUrl("/helpdesk/enquiry-summary/", params),

  callSummary: (params?: ListParams) =>
    api.get<CallSummary>("/helpdesk/call-summary/", { params }),
  callSummaryCsvUrl: (params?: ListParams) =>
    csvUrl("/helpdesk/call-summary/", params),

  postalRegister: (params?: ListParams) =>
    api.get<PostalRegister>("/helpdesk/postal-register/", { params }),
  postalRegisterCsvUrl: (params?: ListParams) =>
    csvUrl("/helpdesk/postal-register/", params),
};
