"use client";

/**
 * Putting a learner in a bed, and moving or releasing them.
 *
 * ★ MKS had no allocation record at all — `students.hostel_room_id int(11)
 * NOT NULL`, one integer on the learner, overwritten on every move. Nothing
 * could say who was in a room last term.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRightLeft, LogOut } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ApiError } from "@/services/client";
import { dormitoryService } from "@/services/dormitory";
import { learnersService } from "@/services/learners";
import { settingsService } from "@/services/settings";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function AllocationsPage() {
  const queryClient = useQueryClient();

  const [current, setCurrent] = useState("true");
  const [hostelId, setHostelId] = useState("all");

  const [learnerId, setLearnerId] = useState("");
  const [roomId, setRoomId] = useState("");
  const [yearId, setYearId] = useState("");
  const [allocatedOn, setAllocatedOn] = useState("");

  const [transferLearner, setTransferLearner] = useState("");
  const [transferRoom, setTransferRoom] = useState("");

  const hostels = useQuery({
    queryKey: ["dormitory", "hostels"],
    queryFn: () => dormitoryService.listHostels({ page_size: 100 }),
  });

  const rooms = useQuery({
    queryKey: ["dormitory", "rooms"],
    queryFn: () => dormitoryService.listRooms({ is_active: true, page_size: 200 }),
  });

  const learners = useQuery({
    queryKey: ["learners", "for-dormitory"],
    queryFn: () => learnersService.list({ page_size: 200 }),
  });

  const years = useQuery({
    queryKey: ["settings", "academic-years"],
    queryFn: () => settingsService.listAcademicYears({ page_size: 50 }),
  });

  const filters = {
    current: current === "all" ? undefined : current,
    hostel: hostelId === "all" ? undefined : hostelId,
    page_size: 50,
  };

  const allocations = useQuery({
    queryKey: ["dormitory", "allocations", filters],
    queryFn: () => dormitoryService.listAllocations(filters),
  });

  const allocate = useMutation({
    mutationFn: () =>
      dormitoryService.allocate({
        learner: Number(learnerId),
        room: Number(roomId),
        academic_year: Number(yearId),
        allocated_on: allocatedOn || undefined,
      }),
    onSuccess: (allocation) => {
      toast.success(
        `${allocation.learner_name} is in ${allocation.hostel_name} room ${allocation.room_no}.`
      );
      setLearnerId("");
      setRoomId("");
      void queryClient.invalidateQueries({ queryKey: ["dormitory"] });
    },
    onError: (error) => toast.error(message(error, "Could not allocate that bed.")),
  });

  const transfer = useMutation({
    mutationFn: () =>
      dormitoryService.transfer({
        learner: Number(transferLearner),
        to_room: Number(transferRoom),
      }),
    onSuccess: (allocation) => {
      toast.success(`Moved to room ${allocation.room_no}.`);
      setTransferLearner("");
      setTransferRoom("");
      void queryClient.invalidateQueries({ queryKey: ["dormitory"] });
    },
    onError: (error) => toast.error(message(error, "Could not move that learner.")),
  });

  const vacate = useMutation({
    mutationFn: (id: number) => dormitoryService.vacate(id),
    onSuccess: (allocation) => {
      toast.success(`Bed released on ${allocation.vacated_on}.`);
      void queryClient.invalidateQueries({ queryKey: ["dormitory"] });
    },
    onError: (error) => toast.error(message(error, "Could not release that bed.")),
  });

  const rows = allocations.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Room Allocations"
        description="A learner in a bed between two dates — with the history a single column could never keep."
        crumbs={[{ label: "Dormitory" }, { label: "Allocations" }]}
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardContent className="space-y-4 pt-6">
            <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-2">
                <Label htmlFor="al-current">Show</Label>
                <Select value={current} onValueChange={setCurrent}>
                  <SelectTrigger id="al-current" className="w-44">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="true">In a bed now</SelectItem>
                    <SelectItem value="false">Released</SelectItem>
                    <SelectItem value="all">All</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="al-hostel">Hostel</Label>
                <Select value={hostelId} onValueChange={setHostelId}>
                  <SelectTrigger id="al-hostel" className="w-56">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All hostels</SelectItem>
                    {hostels.data?.results.map((hostel) => (
                      <SelectItem key={hostel.id} value={String(hostel.id)}>
                        {hostel.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>

            {allocations.isLoading ? (
              <TableSkeleton rows={8} columns={5} />
            ) : allocations.isError ? (
              <ErrorState
                message="Could not load allocations."
                onRetry={() => allocations.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="No allocations"
                description="Nothing matches this filter."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Learner</TableHead>
                      <TableHead className="w-40">Hostel</TableHead>
                      <TableHead className="w-20">Room</TableHead>
                      <TableHead className="w-28">Since</TableHead>
                      <TableHead className="w-28">Released</TableHead>
                      <TableHead className="w-12" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell>
                          {row.learner_name}
                          <span className="ms-2 text-xs text-muted-foreground tabular-figures">
                            {row.admission_no}
                          </span>
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.hostel_name}
                        </TableCell>
                        <TableCell className="tabular-figures">{row.room_no}</TableCell>
                        <TableCell className="tabular-figures text-muted-foreground">
                          {row.allocated_on}
                        </TableCell>
                        <TableCell>
                          {row.is_current ? (
                            <Badge variant="outline">In a bed</Badge>
                          ) : (
                            <span className="tabular-figures text-muted-foreground">
                              {row.vacated_on}
                            </span>
                          )}
                        </TableCell>
                        <TableCell>
                          {row.is_current ? (
                            <PermissionGate
                              module="dormitory.allocation"
                              action="change"
                            >
                              <Button
                                variant="ghost"
                                size="icon"
                                aria-label={`Release ${row.learner_name}'s bed`}
                                onClick={() => vacate.mutate(row.id)}
                                disabled={vacate.isPending}
                              >
                                <LogOut className="size-4" aria-hidden />
                              </Button>
                            </PermissionGate>
                          ) : null}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>

        <PermissionGate
          module="dormitory.allocation"
          action="add"
          fallback={
            <Card>
              <CardContent className="pt-6 text-sm text-muted-foreground">
                You can view allocations but not change them.
              </CardContent>
            </Card>
          }
        >
          <div className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Allocate a bed</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="al-learner">Learner</Label>
                  <Select value={learnerId} onValueChange={setLearnerId}>
                    <SelectTrigger id="al-learner">
                      <SelectValue placeholder="Choose a learner" />
                    </SelectTrigger>
                    <SelectContent>
                      {learners.data?.results.map((learner) => (
                        <SelectItem key={learner.id} value={String(learner.id)}>
                          {learner.admission_no} — {learner.first_name}{" "}
                          {learner.last_name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="al-room">Room</Label>
                  <Select value={roomId} onValueChange={setRoomId}>
                    <SelectTrigger id="al-room">
                      <SelectValue placeholder="Choose a room" />
                    </SelectTrigger>
                    <SelectContent>
                      {rooms.data?.results.map((room) => (
                        <SelectItem
                          key={room.id}
                          value={String(room.id)}
                          disabled={room.beds_free === 0}
                        >
                          {room.label} · {room.beds_free} of {room.bed_count} free
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <p className="text-xs text-muted-foreground">
                    A full room, a full house, or the wrong hostel type is refused
                    by the backend.
                  </p>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="al-year">Academic year</Label>
                  <Select value={yearId} onValueChange={setYearId}>
                    <SelectTrigger id="al-year">
                      <SelectValue placeholder="Choose a year" />
                    </SelectTrigger>
                    <SelectContent>
                      {years.data?.results.map((year) => (
                        <SelectItem key={year.id} value={String(year.id)}>
                          {year.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="al-date">From</Label>
                  <Input
                    id="al-date"
                    type="date"
                    value={allocatedOn}
                    onChange={(event) => setAllocatedOn(event.target.value)}
                  />
                </div>
                <Button
                  className="w-full"
                  onClick={() => allocate.mutate()}
                  disabled={
                    learnerId === "" ||
                    roomId === "" ||
                    yearId === "" ||
                    allocate.isPending
                  }
                >
                  Allocate
                </Button>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Move a learner</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="al-tlearner">Learner</Label>
                  <Select
                    value={transferLearner}
                    onValueChange={setTransferLearner}
                  >
                    <SelectTrigger id="al-tlearner">
                      <SelectValue placeholder="Choose a boarder" />
                    </SelectTrigger>
                    <SelectContent>
                      {rows
                        .filter((row) => row.is_current)
                        .map((row) => (
                          <SelectItem key={row.id} value={String(row.learner)}>
                            {row.learner_name} · {row.hostel_name} {row.room_no}
                          </SelectItem>
                        ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="al-troom">To room</Label>
                  <Select value={transferRoom} onValueChange={setTransferRoom}>
                    <SelectTrigger id="al-troom">
                      <SelectValue placeholder="Choose a room" />
                    </SelectTrigger>
                    <SelectContent>
                      {rooms.data?.results.map((room) => (
                        <SelectItem
                          key={room.id}
                          value={String(room.id)}
                          disabled={room.beds_free === 0}
                        >
                          {room.label} · {room.beds_free} free
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <p className="text-xs text-muted-foreground">
                    The old bed is released and the new one taken together, so the
                    old stay is kept.
                  </p>
                </div>
                <Button
                  className="w-full"
                  variant="outline"
                  onClick={() => transfer.mutate()}
                  disabled={
                    transferLearner === "" ||
                    transferRoom === "" ||
                    transfer.isPending
                  }
                >
                  <ArrowRightLeft className="size-4" aria-hidden /> Move
                </Button>
              </CardContent>
            </Card>
          </div>
        </PermissionGate>
      </div>
    </>
  );
}
