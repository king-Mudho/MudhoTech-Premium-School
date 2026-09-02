/**
 * The public website.
 *
 * ★ `state` is the single flag that decides visibility. Legacy carried both
 * `publish int(10)` and `is_active varchar(10)` — one read, one dead — and the
 * public reader consulted neither.
 */

export type PublishState = "draft" | "published" | "archived";

export const PUBLISH_STATES: { value: PublishState; label: string }[] = [
  { value: "draft", label: "Draft" },
  { value: "published", label: "Published" },
  { value: "archived", label: "Archived" },
];

export interface Page {
  id: number;
  title: string;
  slug: string;
  body: string;
  is_home: boolean;
  show_sidebar: boolean;
  meta_title: string;
  meta_description: string;
  state: PublishState;
  state_display: string;
  publish_from: string;
  publish_until: string | null;
  /** Derived: published AND inside its window. */
  is_live: boolean;
  created_at: string;
}

export type PostKind = "news" | "event" | "gallery";

export const POST_KINDS: { value: PostKind; label: string }[] = [
  { value: "news", label: "News" },
  { value: "event", label: "Event" },
  { value: "gallery", label: "Gallery album" },
];

export interface PostImage {
  id: number;
  post: number;
  image: string;
  caption: string;
  sequence: number;
}

export interface Post {
  id: number;
  kind: PostKind;
  title: string;
  slug: string;
  summary: string;
  body: string;
  feature_image: string | null;
  event_starts_on: string | null;
  event_ends_on: string | null;
  location: string;
  is_featured: boolean;
  state: PublishState;
  state_display: string;
  publish_from: string;
  publish_until: string | null;
  is_live: boolean;
  images: PostImage[];
  created_at: string;
}

export interface MenuItem {
  id: number;
  label: string;
  page: number | null;
  page_title: string | null;
  external_url: string;
  parent: number | null;
  sequence: number;
  opens_in_new_tab: boolean;
  is_active: boolean;
}

export type ContactStatus = "new" | "accepted" | "spam";
export type ContactKind = "enquiry" | "complaint";

export interface ContactMessage {
  id: number;
  kind: ContactKind;
  kind_display: string;
  name: string;
  email: string;
  phone: string;
  subject: string;
  message: string;
  status: ContactStatus;
  status_display: string;
  ip_address: string | null;
  handled_by: number | null;
  handled_by_name: string | null;
  handled_at: string | null;
  /** What it became, once a member of staff accepted it. */
  enquiry: number | null;
  complaint: number | null;
  created_at: string;
}

export interface WebsiteSettings {
  id: number;
  /** Whether the public site answers at all. */
  is_live: boolean;
  site_name: string;
  tagline: string;
  logo: string | null;
  contact_email: string;
  contact_phone: string;
  address: string;
  facebook_url: string;
  twitter_url: string;
  instagram_url: string;
  youtube_url: string;
  footer_text: string;
  /** Submissions per hour from one address before the form stops accepting. */
  contact_rate_limit_per_hour: number;
}
