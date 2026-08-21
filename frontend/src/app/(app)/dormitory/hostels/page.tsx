"use client";

/**
 * Hostels and rooms — one screen, behind one permission.
 *
 * ★ MKS had four copies of this: `admin/Hostel.php` with its four
 * `hasPrivilege` calls, and `user/`, `parent/` copies with those calls deleted.
 * `user/Hostel.php` extended bare `CI_Controller`, so it required no login at
 * all and still exposed create, edit and delete.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Download, Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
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
import { HOSTEL_TYPES } from "@/types/dormitory";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function HostelsPage() {
  const queryClient = useQueryClient();

  const [hostelFilter, setHostelFilter] = useState("all");

  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [hostelType, setHostelType] = useState("mixed");
  const [intake, setIntake] = useState("0");

  const [roomHostel, setRoomHostel] = useState("");
  const [roomType, setRoomType] = useState("");
  const [roomNo, setRoomNo] = useState("");
  const [bedCount, setBedCount] = useState("2");
  const [boardingFee, setBoardingFee] = useState("");

  const hostels = useQuery({
    queryKey: ["dormitory", "hostels"],
    queryFn: () => dormitoryService.listHostels({ page_size: 100 }),
  });

  const roomTypes = useQuery({
    queryKey: ["dormitory", "room-types"],
    queryFn: () => dormitoryService.listRoomTypes({ page_size: 100 }),
  });

  const summary = useQuery({
    queryKey: ["dormitory", "summary"],
    queryFn: () => dormitoryService.summary(),
  });

  const roomFilters = {
    hostel: hostelFilter === "all" ? undefined : hostelFilter,
    page_size: 200,
  };

  const rooms = useQuery({
    queryKey: ["dormitory", "rooms", roomFilters],
    queryFn: () => dormitoryService.listRooms(roomFilters),
  });

  const createHostel = useMutation({
    mutationFn: () =>
      dormitoryService.createHostel({
        code,
        name,
        hostel_type: hostelType as "mixed" | "girls" | "boys",
        intake: Number(intake) || 0,
      }),
    onSuccess: (hostel) => {
      toast.success(`${hostel.name} added.`);
      setCode("");
      setName("");
      void queryClient.invalidateQueries({ queryKey: ["dormitory"] });
    },
    onError: (error) => toast.error(message(error, "Could not add that hostel.")),
  });

  const createRoom = useMutation({
    mutationFn: () =>
      dormitoryService.createRoom({
        hostel: Number(roomHostel),
        room_type: Number(roomType),
        room_no: roomNo,
        bed_count: Number(bedCount),
        boarding_fee: boardingFee || "0",
      }),
    onSuccess: (room) => {
      toast.success(`${room.label} added.`);
      setRoomNo("");
      void queryClient.invalidateQueries({ queryKey: ["dormitory"] });
    },
    onError: (error) => toast.error(message(error, "Could not add that room.")),
  });

  const overIntake = (summary.data?.rows ?? []).filter((row) => row.over_intake);
  const roomRows = rooms.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Hostels & Rooms"
        description="Beds and intake are real limits here — legacy captured both and read neither."
        crumbs={[{ label: "Dormitory" }, { label: "Hostels & Rooms" }]}
      />

      {overIntake.length > 0 ? (
        <Card className="mb-6 border-amber-500/40">
          <CardContent className="flex items-center gap-3 pt-6 text-sm">
            <AlertTriangle className="size-4 text-amber-500" aria-hidden />
            <span>
              <span className="font-medium">{overIntake.length}</span>{" "}
              {overIntake.length === 1 ? "house is" : "houses are"} over intake:{" "}
              {overIntake.map((row) => row.name).join(", ")}.
            </span>
          </CardContent>
        </Card>
      ) : null}

      <Card className="mb-6">
        <CardHeader className="flex-row items-center justify-between space-y-0">
          <CardTitle className="text-base">Houses</CardTitle>
          <Button variant="outline" size="sm" asChild>
            <a href={dormitoryService.summaryCsvUrl()}>
              <Download className="size-4" aria-hidden /> Export CSV
            </a>
          </Button>
        </CardHeader>
        <CardContent>
          {summary.isLoading ? (
            <TableSkeleton rows={4} columns={6} />
          ) : summary.isError ? (
            <ErrorState
              message="Could not load the house summary."
              onRetry={() => summary.refetch()}
            />
          ) : (summary.data?.rows.length ?? 0) === 0 ? (
            <EmptyState
              title="No hostels"
              description="Add a house, then rooms to put beds in."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-20">Code</TableHead>
                    <TableHead>House</TableHead>
                    <TableHead className="w-24">Takes</TableHead>
                    <TableHead className="w-20 text-end">Rooms</TableHead>
                    <TableHead className="w-20 text-end">Beds</TableHead>
                    <TableHead className="w-20 text-end">Taken</TableHead>
                    <TableHead className="w-20 text-end">Free</TableHead>
                    <TableHead className="w-24 text-end">Intake</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {summary.data?.rows.map((row) => (
                    <TableRow key={row.hostel}>
                      <TableCell className="tabular-figures font-medium">
                        {row.code}
                      </TableCell>
                      <TableCell>{row.name}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.hostel_type}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {row.rooms}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {row.beds}
                      </TableCell>
                      <TableCell className="text-end tabular-figures font-medium">
                        {row.taken}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {row.free}
                      </TableCell>
                      <TableCell className="text-end">
                        {row.over_intake ? (
                          <Badge variant="outline" className="tabular-figures">
                            {row.intake}
                          </Badge>
                        ) : (
                          <span className="tabular-figures text-muted-foreground">
                            {row.intake || "—"}
                          </span>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardContent className="space-y-4 pt-6">
            <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-2">
                <Label htmlFor="ho-filter">Hostel</Label>
                <Select value={hostelFilter} onValueChange={setHostelFilter}>
                  <SelectTrigger id="ho-filter" className="w-56">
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
              <Button variant="outline" asChild>
                <a href={dormitoryService.occupancyCsvUrl(roomFilters)}>
                  <Download className="size-4" aria-hidden /> Occupancy CSV
                </a>
              </Button>
            </div>

            {rooms.isLoading ? (
              <TableSkeleton rows={8} columns={6} />
            ) : rooms.isError ? (
              <ErrorState
                message="Could not load rooms."
                onRetry={() => rooms.refetch()}
              />
            ) : roomRows.length === 0 ? (
              <EmptyState title="No rooms" description="Nothing matches this filter." />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Hostel</TableHead>
                      <TableHead className="w-24">Room</TableHead>
                      <TableHead className="w-32">Type</TableHead>
                      <TableHead className="w-20 text-end">Beds</TableHead>
                      <TableHead className="w-20 text-end">Free</TableHead>
                      <TableHead className="text-end">Boarding fee</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {roomRows.map((room) => (
                      <TableRow key={room.id}>
                        <TableCell>{room.hostel_name}</TableCell>
                        <TableCell className="tabular-figures font-medium">
                          {room.room_no}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {room.room_type_name}
                        </TableCell>
                        <TableCell className="text-end tabular-figures">
                          {room.bed_count}
                        </TableCell>
                        <TableCell className="text-end">
                          {room.beds_free === 0 ? (
                            <Badge variant="outline">Full</Badge>
                          ) : (
                            <span className="tabular-figures font-medium">
                              {room.beds_free}
                            </span>
                          )}
                        </TableCell>
                        <TableCell className="text-end">
                          <MoneyDisplay amount={room.boarding_fee} />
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
          module="dormitory.hostel"
          action="add"
          fallback={
            <Card>
              <CardContent className="pt-6 text-sm text-muted-foreground">
                You can view hostels but not change them.
              </CardContent>
            </Card>
          }
        >
          <div className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Add a house</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="ho-code">Code</Label>
                  <Input
                    id="ho-code"
                    value={code}
                    onChange={(event) => setCode(event.target.value)}
                    placeholder="GH"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="ho-name">Name</Label>
                  <Input
                    id="ho-name"
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                    placeholder="Nyasha House"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="ho-type">Takes</Label>
                  <Select value={hostelType} onValueChange={setHostelType}>
                    <SelectTrigger id="ho-type">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {HOSTEL_TYPES.map((option) => (
                        <SelectItem key={option.value} value={option.value}>
                          {option.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <p className="text-xs text-muted-foreground">
                    An allocation is checked against this. Legacy stored it and
                    compared it to nothing.
                  </p>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="ho-intake">Intake</Label>
                  <Input
                    id="ho-intake"
                    type="number"
                    min={0}
                    value={intake}
                    onChange={(event) => setIntake(event.target.value)}
                  />
                </div>
                <Button
                  className="w-full"
                  variant="outline"
                  onClick={() => createHostel.mutate()}
                  disabled={
                    code.trim() === "" || name.trim() === "" || createHostel.isPending
                  }
                >
                  <Plus className="size-4" aria-hidden /> Add house
                </Button>
              </CardContent>
            </Card>

            <PermissionGate module="dormitory.room" action="add">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Add a room</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-2">
                    <Label htmlFor="ro-hostel">House</Label>
                    <Select value={roomHostel} onValueChange={setRoomHostel}>
                      <SelectTrigger id="ro-hostel">
                        <SelectValue placeholder="Choose a house" />
                      </SelectTrigger>
                      <SelectContent>
                        {hostels.data?.results.map((hostel) => (
                          <SelectItem key={hostel.id} value={String(hostel.id)}>
                            {hostel.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="ro-type">Room type</Label>
                    <Select value={roomType} onValueChange={setRoomType}>
                      <SelectTrigger id="ro-type">
                        <SelectValue placeholder="Choose a type" />
                      </SelectTrigger>
                      <SelectContent>
                        {roomTypes.data?.results.map((type) => (
                          <SelectItem key={type.id} value={String(type.id)}>
                            {type.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-2">
                      <Label htmlFor="ro-no">Room no</Label>
                      <Input
                        id="ro-no"
                        value={roomNo}
                        onChange={(event) => setRoomNo(event.target.value)}
                        placeholder="G1"
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="ro-beds">Beds</Label>
                      <Input
                        id="ro-beds"
                        type="number"
                        min={1}
                        value={bedCount}
                        onChange={(event) => setBedCount(event.target.value)}
                      />
                    </div>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="ro-fee">Boarding fee</Label>
                    <Input
                      id="ro-fee"
                      inputMode="decimal"
                      value={boardingFee}
                      onChange={(event) => setBoardingFee(event.target.value)}
                      placeholder="0.00"
                    />
                    <p className="text-xs text-muted-foreground">
                      Reaches the occupancy report as expected boarding revenue.
                    </p>
                  </div>
                  <Button
                    className="w-full"
                    onClick={() => createRoom.mutate()}
                    disabled={
                      roomHostel === "" ||
                      roomType === "" ||
                      roomNo.trim() === "" ||
                      createRoom.isPending
                    }
                  >
                    <Plus className="size-4" aria-hidden /> Add room
                  </Button>
                </CardContent>
              </Card>
            </PermissionGate>
          </div>
        </PermissionGate>
      </div>
    </>
  );
}
