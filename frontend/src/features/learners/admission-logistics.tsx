"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";
import { MoneyDisplay } from "@/components/shared/money";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/providers/auth-provider";
import { ApiError } from "@/services/client";
import { dormitoryService } from "@/services/dormitory";
import { transportService } from "@/services/transport";

export function AdmissionLogistics({ learner, year, boarding, transport }: { learner: number; year: number; boarding: boolean; transport: boolean }) {
  const { can } = useAuth();
  const client = useQueryClient();
  const [room, setRoom] = useState("");
  const [route, setRoute] = useState("");
  const [pickup, setPickup] = useState("");
  const roomAllowed = boarding && can("dormitory.allocation", "view") && can("dormitory.allocation", "add") && can("dormitory.room", "view");
  const routeAllowed = transport && can("transport.allocation", "view") && can("transport.allocation", "add") && can("transport.route", "view");
  const rooms = useQuery({ queryKey: ["dormitory", "admission-rooms"], queryFn: () => dormitoryService.listRooms({ is_active: true, page_size: 100 }), enabled: roomAllowed });
  const routes = useQuery({ queryKey: ["transport", "admission-routes"], queryFn: () => transportService.listRoutes({ is_active: true, page_size: 100 }), enabled: routeAllowed });
  const currentRoom = useQuery({ queryKey: ["dormitory", "admission-current", learner], queryFn: () => dormitoryService.listAllocations({ learner, current: true }), enabled: roomAllowed });
  const currentRoute = useQuery({ queryKey: ["transport", "admission-current", learner], queryFn: () => transportService.listAllocations({ learner, current: true }), enabled: routeAllowed });
  const fail = (error: unknown) => toast.error(error instanceof ApiError ? error.message : "Allocation failed.");
  const allocateRoom = useMutation({ mutationFn: () => dormitoryService.allocate({ learner, academic_year: year, room: Number(room) }), onSuccess: () => { toast.success("Boarding room allocated."); void client.invalidateQueries({ queryKey: ["dormitory"] }); }, onError: fail });
  const allocateRoute = useMutation({ mutationFn: () => transportService.allocate({ learner, academic_year: year, route: Number(route), pickup_point: pickup }), onSuccess: () => { toast.success("Transport route allocated; charging is separate."); void client.invalidateQueries({ queryKey: ["transport"] }); }, onError: fail });
  if (!roomAllowed && !routeAllowed) return null;
  const chosenRoom = rooms.data?.results.find((item) => String(item.id) === room);
  const chosenRoute = routes.data?.results.find((item) => String(item.id) === route);
  return <div className="space-y-3 border-t pt-3">
    {roomAllowed ? <div className="space-y-2"><p className="font-semibold">Boarding allocation</p>
      {currentRoom.isError || rooms.isError ? <p>Could not load boarding information.</p> : currentRoom.isLoading ? <p>Loading boarding information…</p> : currentRoom.data?.results.length ? <p>Current room: {currentRoom.data.results[0].hostel_name} · {currentRoom.data.results[0].room_no}</p> : <>
        <Label htmlFor={`room-${learner}-${year}`}>Room</Label><select id={`room-${learner}-${year}`} className="flex h-9 w-full rounded-md border border-input bg-background px-3 text-sm" value={room} onChange={(e) => setRoom(e.target.value)}><option value="">Select a room</option>{rooms.data?.results.filter((item) => item.is_active && item.beds_free > 0).map((item) => <option key={item.id} value={item.id}>{item.label} · {item.beds_free} available</option>)}</select>
        {chosenRoom ? <p>Boarding fee (school base currency): <MoneyDisplay amount={chosenRoom.boarding_fee} currency="" />. Billing is separate.</p> : null}
        <Button size="sm" disabled={!room || allocateRoom.isPending} onClick={() => allocateRoom.mutate()}>Allocate room</Button>
      </>}</div> : null}
    {routeAllowed ? <div className="space-y-2"><p className="font-semibold">Transport allocation</p>
      {currentRoute.isError || routes.isError ? <p>Could not load transport information.</p> : currentRoute.isLoading ? <p>Loading transport information…</p> : currentRoute.data?.results.length ? <p>Current route: {currentRoute.data.results[0].route_title}</p> : <>
        <Label htmlFor={`route-${learner}-${year}`}>Route</Label><select id={`route-${learner}-${year}`} className="flex h-9 w-full rounded-md border border-input bg-background px-3 text-sm" value={route} onChange={(e) => setRoute(e.target.value)}><option value="">Select a route</option>{routes.data?.results.filter((item) => item.is_active).map((item) => <option key={item.id} value={item.id}>{item.code} · {item.title}</option>)}</select>
        {chosenRoute ? <p>Route fare (school base currency): <MoneyDisplay amount={chosenRoute.fare} currency="" />. Charging is separate.</p> : null}
        <Label htmlFor={`pickup-${learner}-${year}`}>Pickup point</Label><Input id={`pickup-${learner}-${year}`} value={pickup} onChange={(e) => setPickup(e.target.value)} />
        <Button size="sm" disabled={!route || allocateRoute.isPending} onClick={() => allocateRoute.mutate()}>Allocate route</Button>
      </>}</div> : null}
  </div>;
}
