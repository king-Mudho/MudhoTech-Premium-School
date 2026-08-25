"use client";

/**
 * Complaints.
 *
 * ★ Legacy's `complaint` had **no status column at all**, so nothing could say
 * whether a complaint had been dealt with — only a single
 * `action_taken varchar(200)` that each edit overwrote. And no due date, so
 * nothing could be late.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check, Plus } from "lucide-react";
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
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/services/client";
import { helpdeskService } from "@/services/helpdesk";
import { ENQUIRY_SOURCES } from "@/types/helpdesk";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function ComplaintsPage() {
  const queryClient = useQueryClient();

  const [openOnly, setOpenOnly] = useState("true");
  const [name, setName] = useState("");
  const [contact, setContact] = useState("");
  const [typeId, setTypeId] = useState("");
  const [source, setSource] = useState("walk_in");
  const [dueOn, setDueOn] = useState("");
  const [description, setDescription] = useState("");
  const [resolution, setResolution] = useState("");

  const types = useQuery({
    queryKey: ["helpdesk", "complaint-types"],
    queryFn: () =>
      helpdeskService.listComplaintTypes({ is_active: true, page_size: 100 }),
  });

  const filters = {
    open: openOnly === "all" ? undefined : openOnly,
    page_size: 50,
  };

  const complaints = useQuery({
    queryKey: ["helpdesk", "complaints", filters],
    queryFn: () => helpdeskService.listComplaints(filters),
  });

  const log = useMutation({
    mutationFn: () =>
      helpdeskService.logComplaint({
        name,
        complaint_type: Number(typeId),
        description,
        contact: contact || undefined,
        source,
        due_on: dueOn || undefined,
      }),
    onSuccess: (complaint) => {
      toast.success(`${complaint.reference} logged.`);
      setName("");
      setContact("");
      setDescription("");
      void queryClient.invalidateQueries({ queryKey: ["helpdesk"] });
    },
    onError: (error) => toast.error(message(error, "Could not log that complaint.")),
  });

  const resolve = useMutation({
    mutationFn: (id: number) =>
      helpdeskService.resolveComplaint(id, {
        resolution: resolution || "Resolved without a stated resolution",
      }),
    onSuccess: (complaint) => {
      toast.success(`${complaint.reference} resolved.`);
      setResolution("");
      void queryClient.invalidateQueries({ queryKey: ["helpdesk"] });
    },
    onError: (error) => toast.error(message(error, "Could not resolve that.")),
  });

  const rows = complaints.data?.results ?? [];
  const overdue = rows.filter((row) => row.is_overdue);

  return (
    <>
      <PageHeader
        title="Complaints"
        description="Every complaint has a state, an owner and a date it is due by."
        crumbs={[{ label: "Help Desk" }, { label: "Complaints" }]}
      />

      {overdue.length > 0 ? (
        <Card className="mb-6 border-amber-500/40">
          <CardContent className="flex items-center gap-3 pt-6 text-sm">
            <AlertTriangle className="size-4 text-amber-500" aria-hidden />
            <span>
              <span className="font-medium">{overdue.length}</span>{" "}
              {overdue.length === 1 ? "complaint is" : "complaints are"} past
              their due date.
            </span>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardContent className="space-y-4 pt-6">
            <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-2">
                <Label htmlFor="cp-open">Show</Label>
                <Select value={openOnly} onValueChange={setOpenOnly}>
                  <SelectTrigger id="cp-open" className="w-44">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="true">Still open</SelectItem>
                    <SelectItem value="false">Closed</SelectItem>
                    <SelectItem value="all">All</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            {complaints.isLoading ? (
              <TableSkeleton rows={8} columns={6} />
            ) : complaints.isError ? (
              <ErrorState
                message="Could not load complaints."
                onRetry={() => complaints.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="No complaints"
                description="Nothing matches this filter."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-28">Reference</TableHead>
                      <TableHead>Complainant</TableHead>
                      <TableHead className="w-44">Type</TableHead>
                      <TableHead className="w-32">Status</TableHead>
                      <TableHead className="w-28">Due</TableHead>
                      <TableHead className="w-12" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell className="tabular-figures font-medium">
                          {row.reference}
                        </TableCell>
                        <TableCell>
                          {row.name}
                          {row.notes.length > 0 ? (
                            <span className="ms-2 text-xs text-muted-foreground">
                              ({row.notes.length} note
                              {row.notes.length === 1 ? "" : "s"})
                            </span>
                          ) : null}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.complaint_type_name}
                        </TableCell>
                        <TableCell>
                          <Badge variant="outline">{row.status_display}</Badge>
                        </TableCell>
                        <TableCell>
                          {row.is_overdue ? (
                            <Badge variant="destructive" className="tabular-figures">
                              {row.due_on}
                            </Badge>
                          ) : (
                            <span className="tabular-figures text-muted-foreground">
                              {row.due_on ?? "—"}
                            </span>
                          )}
                        </TableCell>
                        <TableCell>
                          {row.is_open ? (
                            <PermissionGate
                              module="helpdesk.complaint"
                              action="change"
                            >
                              <Button
                                variant="ghost"
                                size="icon"
                                aria-label={`Resolve ${row.reference}`}
                                onClick={() => resolve.mutate(row.id)}
                                disabled={resolve.isPending}
                              >
                                <Check className="size-4" aria-hidden />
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

            <PermissionGate module="helpdesk.complaint" action="change">
              <div className="space-y-2">
                <Label htmlFor="cp-res">Resolution, used when resolving</Label>
                <Input
                  id="cp-res"
                  value={resolution}
                  onChange={(event) => setResolution(event.target.value)}
                  placeholder="How the complaint was resolved"
                />
              </div>
            </PermissionGate>
          </CardContent>
        </Card>

        <PermissionGate
          module="helpdesk.complaint"
          action="add"
          fallback={
            <Card>
              <CardContent className="pt-6 text-sm text-muted-foreground">
                You can view complaints but not log one.
              </CardContent>
            </Card>
          }
        >
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Log a complaint</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="cp-name">Complainant</Label>
                <Input
                  id="cp-name"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="cp-contact">Contact</Label>
                <Input
                  id="cp-contact"
                  value={contact}
                  onChange={(event) => setContact(event.target.value)}
                  placeholder="+263 77 123 4567"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="cp-type">Type</Label>
                <Select value={typeId} onValueChange={setTypeId}>
                  <SelectTrigger id="cp-type">
                    <SelectValue placeholder="Choose a type" />
                  </SelectTrigger>
                  <SelectContent>
                    {types.data?.results.map((item) => (
                      <SelectItem key={item.id} value={String(item.id)}>
                        {item.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="cp-source">Source</Label>
                <Select value={source} onValueChange={setSource}>
                  <SelectTrigger id="cp-source">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {ENQUIRY_SOURCES.map((option) => (
                      <SelectItem key={option.value} value={option.value}>
                        {option.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="cp-due">Due by</Label>
                <Input
                  id="cp-due"
                  type="date"
                  value={dueOn}
                  onChange={(event) => setDueOn(event.target.value)}
                />
                <p className="text-xs text-muted-foreground">
                  Legacy had no due date, so nothing could be late.
                </p>
              </div>
              <div className="space-y-2">
                <Label htmlFor="cp-desc">What happened</Label>
                <Textarea
                  id="cp-desc"
                  rows={3}
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                />
              </div>
              <Button
                className="w-full"
                onClick={() => log.mutate()}
                disabled={
                  name.trim() === "" ||
                  typeId === "" ||
                  description.trim() === "" ||
                  log.isPending
                }
              >
                <Plus className="size-4" aria-hidden /> Log complaint
              </Button>
            </CardContent>
          </Card>
        </PermissionGate>
      </div>
    </>
  );
}
