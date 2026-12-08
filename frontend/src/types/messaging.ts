/**
 * Messages — the notice board, and sending mail/SMS.
 *
 * ★ An audience is a set of typed segments. Legacy carried three `varchar(10)`
 * columns holding `'Yes'`/`'No'` — `visible_student`, `visible_staff`,
 * `visible_parent` — read back as `'Yes'` in two queries and `'yes'` in a
 * third, in the same model file.
 */

export type AudienceKind =
  | "all_staff"
  | "staff_role"
  | "all_learners"
  | "class_learners"
  | "all_guardians"
  | "class_guardians";

export const AUDIENCE_KINDS: {
  value: AudienceKind;
  label: string;
  needs: "role" | "class_section" | null;
}[] = [
  { value: "all_staff", label: "All staff", needs: null },
  { value: "staff_role", label: "Staff in a role", needs: "role" },
  { value: "all_learners", label: "All learners", needs: null },
  { value: "class_learners", label: "Learners in a class", needs: "class_section" },
  { value: "all_guardians", label: "All guardians", needs: null },
  { value: "class_guardians", label: "Guardians of a class", needs: "class_section" },
];

export interface AudienceSegmentInput {
  kind: AudienceKind;
  role?: number | null;
  class_section?: number | null;
}

export interface AudienceSegment {
  id: number;
  kind: AudienceKind;
  kind_display: string;
  role: number | null;
  role_name: string | null;
  class_section: number | null;
  class_section_name: string | null;
}

export interface Announcement {
  id: number;
  title: string;
  body: string;
  notice_date: string;
  publish_from: string;
  publish_until: string | null;
  is_active: boolean;
  /** Derived from the publish window — legacy stored a date and never read it. */
  is_published: boolean;
  is_read?: boolean;
  audience: AudienceSegment[];
  posted_by_name: string | null;
  created_at: string;
  /** BR-MSG-010: the poster, or whoever runs the board, may manage it. */
  can_manage: boolean;
}

export interface Readership {
  announcement: number;
  title: string;
  audience: number;
  with_logins: number;
  read: number;
  unread: number;
  read_pct: number;
}

export type Channel = "email" | "sms" | "in_app";

export type CampaignStatus =
  | "draft"
  | "queued"
  | "sending"
  | "sent"
  | "failed"
  | "cancelled";

export interface Campaign {
  id: number;
  title: string;
  body: string;
  send_email: boolean;
  send_sms: boolean;
  send_in_app: boolean;
  channels: Channel[];
  status: CampaignStatus;
  status_display: string;
  source: "manual" | "automatic";
  event: string;
  queued_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  error: string;
  audience: AudienceSegment[];
  created_by_name: string | null;
  created_at: string;
  is_editable: boolean;
}

export interface ChannelCount {
  reachable: number;
  no_address: number;
}

/** ★ What a send would cost, before it is paid for. */
export interface CampaignPreview {
  campaign: number;
  people: number;
  by_kind: Record<string, number>;
  by_channel: Record<string, ChannelCount>;
}

export type DeliveryStatus = "pending" | "sent" | "failed" | "skipped";

export interface CampaignRecipient {
  id: number;
  campaign: number;
  channel: Channel;
  channel_display: string;
  kind: string;
  kind_display: string;
  name: string;
  address: string;
  status: DeliveryStatus;
  status_display: string;
  error: string;
  sent_at: string | null;
  read_at: string | null;
}

export interface DeliveryReport {
  campaign: number;
  title: string;
  status: CampaignStatus;
  queued_at: string | null;
  completed_at: string | null;
  total: number;
  sent: number;
  failed: number;
  skipped: number;
  by_channel: Record<string, Record<string, number>>;
}

export interface InboxItem {
  id: number;
  campaign: number;
  title: string;
  body: string;
  sent_at: string | null;
  read_at: string | null;
  is_read: boolean;
}

export interface UnreadCount {
  announcements: number;
  messages: number;
  total: number;
}

export type SmsProvider = "disabled" | "console" | "twilio" | "http";

export const SMS_PROVIDERS: { value: SmsProvider; label: string; hint: string }[] = [
  { value: "disabled", label: "Off", hint: "No SMS is sent." },
  { value: "console", label: "Log only", hint: "Written to the log. For testing." },
  {
    value: "twilio",
    label: "Twilio",
    hint: "Needs TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN in the environment.",
  },
  {
    value: "http",
    label: "HTTP gateway",
    hint: "Needs SMS_HTTP_URL, and SMS_HTTP_API_KEY if the gateway wants one.",
  },
];

/**
 * ★ There is no credential field here.
 *
 * Legacy stored the SMTP password and every gateway API token in the database
 * and rendered the password back into the settings form. Credentials come from
 * the environment and never cross the API.
 */
export interface ChannelSettings {
  id: number;
  email_enabled: boolean;
  email_from_name: string;
  email_configured: boolean;
  sms_enabled: boolean;
  sms_provider: SmsProvider;
  sms_provider_display: string;
  sms_sender_id: string;
  daily_sms_cap: number;
}

export interface NotificationRule {
  id: number;
  event: string;
  event_display: string;
  send_email: boolean;
  send_sms: boolean;
  send_in_app: boolean;
  is_active: boolean;
  channels: Channel[];
}
