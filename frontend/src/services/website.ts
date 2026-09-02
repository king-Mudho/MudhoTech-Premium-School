import { api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  ContactMessage,
  MenuItem,
  Page,
  Post,
  WebsiteSettings,
} from "@/types/website";

type ListParams = Record<string, string | number | boolean | undefined | null>;

export const websiteService = {
  listPages: (params?: ListParams) =>
    api.get<Paginated<Page>>("/website/pages/", { params }),
  createPage: (payload: Partial<Page>) => api.post<Page>("/website/pages/", payload),
  updatePage: (id: number, payload: Partial<Page>) =>
    api.patch<Page>(`/website/pages/${id}/`, payload),
  /** ★ Publishing is its own act, and the public reader honours it. */
  publishPage: (id: number) => api.post<Page>(`/website/pages/${id}/publish/`),
  unpublishPage: (id: number) => api.post<Page>(`/website/pages/${id}/unpublish/`),
  setHomePage: (id: number) => api.post<Page>(`/website/pages/${id}/set-home/`),

  listPosts: (params?: ListParams) =>
    api.get<Paginated<Post>>("/website/posts/", { params }),
  createPost: (payload: Partial<Post>) => api.post<Post>("/website/posts/", payload),
  updatePost: (id: number, payload: Partial<Post>) =>
    api.patch<Post>(`/website/posts/${id}/`, payload),
  publishPost: (id: number) => api.post<Post>(`/website/posts/${id}/publish/`),
  unpublishPost: (id: number) => api.post<Post>(`/website/posts/${id}/unpublish/`),

  listMenuItems: (params?: ListParams) =>
    api.get<Paginated<MenuItem>>("/website/menu-items/", { params }),
  createMenuItem: (payload: Partial<MenuItem>) =>
    api.post<MenuItem>("/website/menu-items/", payload),
  updateMenuItem: (id: number, payload: Partial<MenuItem>) =>
    api.patch<MenuItem>(`/website/menu-items/${id}/`, payload),
  deleteMenuItem: (id: number) => api.delete<void>(`/website/menu-items/${id}/`),

  listMessages: (params?: ListParams) =>
    api.get<Paginated<ContactMessage>>("/website/contact-messages/", { params }),
  /** ★ The only path from the public site into a Front Office register. */
  acceptMessage: (id: number) =>
    api.post<ContactMessage>(`/website/contact-messages/${id}/accept/`),
  markSpam: (id: number) =>
    api.post<ContactMessage>(`/website/contact-messages/${id}/spam/`),

  settings: () => api.get<WebsiteSettings>("/website/settings/"),
  updateSettings: (payload: Partial<WebsiteSettings>) =>
    api.patch<WebsiteSettings>("/website/settings/", payload),
};
