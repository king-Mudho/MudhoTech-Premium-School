import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  ChargeTeamResult,
  Sport,
  SportCharge,
  SportHistory,
  Team,
  TeamMembership,
  TeamSheet,
  TeamSummary,
  UnchargedPlayers,
} from "@/types/sport";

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

export const sportService = {
  listSports: (params?: ListParams) =>
    api.get<Paginated<Sport>>("/sport/sports/", { params }),
  createSport: (payload: Partial<Sport>) =>
    api.post<Sport>("/sport/sports/", payload),

  listTeams: (params?: ListParams) =>
    api.get<Paginated<Team>>("/sport/teams/", { params }),
  createTeam: (payload: Record<string, unknown>) =>
    api.post<Team>("/sport/teams/", payload),
  updateTeam: (id: number, payload: Partial<Team>) =>
    api.patch<Team>(`/sport/teams/${id}/`, payload),

  listMemberships: (params?: ListParams) =>
    api.get<Paginated<TeamMembership>>("/sport/memberships/", { params }),
  /** The fee is copied from the team unless one was agreed for this player. */
  joinTeam: (payload: {
    learner: number;
    team: number;
    joined_on?: string;
    position?: string;
    fee?: string;
    note?: string;
  }) => api.post<TeamMembership>("/sport/memberships/", payload),
  /** Writes `left_on`; `joined_on` is untouched. */
  leaveTeam: (id: number, payload: { left_on?: string; reason?: string } = {}) =>
    api.post<TeamMembership>(`/sport/memberships/${id}/leave/`, payload),
  transferTeam: (payload: {
    learner: number;
    to_team: number;
    moved_on?: string;
    reason?: string;
    position?: string;
  }) => api.post<TeamMembership>("/sport/memberships/transfer/", payload),

  /** An `approve` action — it raises money onto a fee invoice and posts it. */
  charge: (id: number, payload: { term: number; amount?: string }) =>
    api.post<SportCharge>(`/sport/memberships/${id}/charge/`, payload),
  chargeTeam: (payload: { team: number; term: number }) =>
    api.post<ChargeTeamResult>("/sport/memberships/charge-team/", payload),

  teamSheet: (params?: ListParams) =>
    api.get<TeamSheet>("/sport/team-sheet/", { params }),
  teamSheetCsvUrl: (params?: ListParams) => csvUrl("/sport/team-sheet/", params),

  summary: (params?: ListParams) =>
    api.get<TeamSummary>("/sport/summary/", { params }),
  summaryCsvUrl: (params?: ListParams) => csvUrl("/sport/summary/", params),

  uncharged: (term: number) =>
    api.get<UnchargedPlayers>("/sport/uncharged/", { params: { term } }),
  unchargedCsvUrl: (term: number) => csvUrl("/sport/uncharged/", { term }),

  history: (learner: number) =>
    api.get<SportHistory>("/sport/history/", { params: { learner } }),
};
