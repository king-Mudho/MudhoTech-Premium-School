import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  BoarderRoll,
  Hostel,
  HostelSummary,
  LearnerHistory,
  OccupancyReport,
  Room,
  RoomAllocation,
  RoomType,
} from "@/types/dormitory";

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

export const dormitoryService = {
  listHostels: (params?: ListParams) =>
    api.get<Paginated<Hostel>>("/dormitory/hostels/", { params }),
  createHostel: (payload: Partial<Hostel>) =>
    api.post<Hostel>("/dormitory/hostels/", payload),
  updateHostel: (id: number, payload: Partial<Hostel>) =>
    api.patch<Hostel>(`/dormitory/hostels/${id}/`, payload),

  listRoomTypes: (params?: ListParams) =>
    api.get<Paginated<RoomType>>("/dormitory/room-types/", { params }),
  createRoomType: (payload: Partial<RoomType>) =>
    api.post<RoomType>("/dormitory/room-types/", payload),

  listRooms: (params?: ListParams) =>
    api.get<Paginated<Room>>("/dormitory/rooms/", { params }),
  createRoom: (payload: {
    hostel: number;
    room_type: number;
    room_no: string;
    bed_count: number;
    boarding_fee?: string;
    description?: string;
  }) => api.post<Room>("/dormitory/rooms/", payload),
  updateRoom: (id: number, payload: Partial<Room>) =>
    api.patch<Room>(`/dormitory/rooms/${id}/`, payload),

  listAllocations: (params?: ListParams) =>
    api.get<Paginated<RoomAllocation>>("/dormitory/allocations/", { params }),
  /** Checks the beds, the intake and the hostel's type before accepting. */
  allocate: (payload: {
    learner: number;
    room: number;
    academic_year: number;
    allocated_on?: string;
    note?: string;
  }) => api.post<RoomAllocation>("/dormitory/allocations/", payload),
  /** Writes `vacated_on`; `allocated_on` is untouched. */
  vacate: (id: number, payload: { vacated_on?: string; reason?: string } = {}) =>
    api.post<RoomAllocation>(`/dormitory/allocations/${id}/vacate/`, payload),
  /** Gives up the old bed and takes the new one in one transaction. */
  transfer: (payload: {
    learner: number;
    to_room: number;
    moved_on?: string;
    reason?: string;
    note?: string;
  }) => api.post<RoomAllocation>("/dormitory/allocations/transfer/", payload),

  /** Permissioned, and narrowed by `mine` for a class teacher. */
  roll: (params?: ListParams) =>
    api.get<BoarderRoll>("/dormitory/roll/", { params }),
  rollCsvUrl: (params?: ListParams) => csvUrl("/dormitory/roll/", params),

  occupancy: (params?: ListParams) =>
    api.get<OccupancyReport>("/dormitory/occupancy/", { params }),
  occupancyCsvUrl: (params?: ListParams) => csvUrl("/dormitory/occupancy/", params),

  summary: (params?: ListParams) =>
    api.get<HostelSummary>("/dormitory/summary/", { params }),
  summaryCsvUrl: (params?: ListParams) => csvUrl("/dormitory/summary/", params),

  history: (learner: number) =>
    api.get<LearnerHistory>("/dormitory/history/", { params: { learner } }),
};
