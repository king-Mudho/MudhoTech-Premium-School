import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  Announcement,
  AudienceSegmentInput,
  Campaign,
  CampaignPreview,
  CampaignRecipient,
  ChannelSettings,
  DeliveryReport,
  InboxItem,
  NotificationRule,
  Readership,
  UnreadCount,
} from "@/types/messaging";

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

export const messagingService = {
  // ------------------------------------------------------------- the board
  listAnnouncements: (params?: ListParams) =>
    api.get<Paginated<Announcement>>("/messages/announcements/", { params }),
  postAnnouncement: (payload: {
    title: string;
    body: string;
    segments: AudienceSegmentInput[];
    notice_date?: string;
    publish_from?: string;
    publish_until?: string | null;
  }) => api.post<Announcement>("/messages/announcements/", payload),
  /** Idempotent — legacy inserted another row on every click. */
  markAnnouncementRead: (id: number) =>
    api.post<{ announcement: number; is_read: boolean }>(
      `/messages/announcements/${id}/read/`
    ),
  withdrawAnnouncement: (id: number) =>
    api.post<Announcement>(`/messages/announcements/${id}/withdraw/`),
  readership: (id: number) =>
    api.get<Readership>(`/messages/announcements/${id}/readership/`),

  // ---------------------------------------------------------- the campaign
  listCampaigns: (params?: ListParams) =>
    api.get<Paginated<Campaign>>("/messages/campaigns/", { params }),
  getCampaign: (id: number) => api.get<Campaign>(`/messages/campaigns/${id}/`),
  composeCampaign: (payload: {
    title: string;
    body: string;
    segments: AudienceSegmentInput[];
    send_email?: boolean;
    send_sms?: boolean;
    send_in_app?: boolean;
  }) => api.post<Campaign>("/messages/campaigns/", payload),
  updateCampaign: (id: number, payload: Partial<Campaign>) =>
    api.patch<Campaign>(`/messages/campaigns/${id}/`, payload),

  /** ★ What the send would do, before it does it. */
  preview: (id: number) =>
    api.get<CampaignPreview>(`/messages/campaigns/${id}/preview/`),
  /** ★ The act. Needs `approve` — legacy checked nothing here at all. */
  send: (id: number) => api.post<Campaign>(`/messages/campaigns/${id}/send/`),
  cancel: (id: number) => api.post<Campaign>(`/messages/campaigns/${id}/cancel/`),

  report: (id: number) =>
    api.get<DeliveryReport>(`/messages/campaigns/${id}/report/`),
  reportCsvUrl: (id: number) => csvUrl(`/messages/campaigns/${id}/report/`),
  recipients: (id: number, params?: ListParams) =>
    api.get<Paginated<CampaignRecipient>>(
      `/messages/campaigns/${id}/recipients/`,
      { params }
    ),

  // -------------------------------------------------------------- the inbox
  inbox: (params?: ListParams) =>
    api.get<InboxItem[]>("/messages/inbox/", { params }),
  markInboxRead: (id: number) =>
    api.post<{ id: number; is_read: boolean }>(`/messages/inbox/${id}/read/`),
  unread: () => api.get<UnreadCount>("/messages/unread/"),

  // ------------------------------------------------------------- the setup
  channels: () => api.get<ChannelSettings>("/messages/channels/"),
  updateChannels: (payload: Partial<ChannelSettings>) =>
    api.patch<ChannelSettings>("/messages/channels/", payload),
  listRules: () => api.get<Paginated<NotificationRule>>("/messages/rules/"),
  updateRule: (id: number, payload: Partial<NotificationRule>) =>
    api.patch<NotificationRule>(`/messages/rules/${id}/`, payload),
};
