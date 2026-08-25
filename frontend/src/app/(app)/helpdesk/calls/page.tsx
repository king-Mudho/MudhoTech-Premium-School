"use client";

/**
 * The call log and the postal register.
 *
 * ★ `duration_minutes` is a real number. Legacy had
 * `general_calls.call_dureation varchar(50)` — misspelled, *and* stored as
 * text, so call time could not be totalled or averaged.
 *
 * ★ `posted_on` is a real date. Legacy had `dispatch_receive.date varchar(20)`,
 * sitting beside a real `created_at timestamp`.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Plus } from "lucide-react";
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
import { CALL_DIRECTIONS, POSTAL_DIRECTIONS } from "@/types/helpdesk";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function CallsAndPostPage() {
  const queryClient = useQueryClient();

  const [callName, setCallName] = useState("");
  const [callContact, setCallContact] = useState("");
  const [callDirection, setCallDirection] = useState("incoming");
  const [calledOn, setCalledOn] = useState("");
  const [duration, setDuration] = useState("0");
  const [callNotes, setCallNotes] = useState("");

  const [postRef, setPostRef] = useState("");
  const [postDirection, setPostDirection] = useState("dispatch");
  const [postFrom, setPostFrom] = useState("");
  const [postTo, setPostTo] = useState("");
  const [postedOn, setPostedOn] = useState("");

  const calls = useQuery({
    queryKey: ["helpdesk", "calls"],
    queryFn: () => helpdeskService.listCalls({ page_size: 50 }),
  });

  const callSummary = useQuery({
    queryKey: ["helpdesk", "call-summary"],
    queryFn: () => helpdeskService.callSummary(),
  });

  const postal = useQuery({
    queryKey: ["helpdesk", "postal-register"],
    queryFn: () => helpdeskService.postalRegister(),
  });

  const logCall = useMutation({
    mutationFn: () =>
      helpdeskService.logCall({
        name: callName,
        contact: callContact || undefined,
        direction: callDirection,
        called_on: calledOn || new Date().toISOString().slice(0, 10),
        duration_minutes: Number(duration) || 0,
        description: callNotes || undefined,
      }),
    onSuccess: () => {
      toast.success("Call logged.");
      setCallName("");
      setCallContact("");
      setCallNotes("");
      setDuration("0");
      void queryClient.invalidateQueries({ queryKey: ["helpdesk"] });
    },
    onError: (error) => toast.error(message(error, "Could not log that call.")),
  });

  const logPost = useMutation({
    mutationFn: () =>
      helpdeskService.logPostal({
        reference_no: postRef || undefined,
        direction: postDirection,
        from_title: postFrom || undefined,
        to_title: postTo || undefined,
        posted_on: postedOn || new Date().toISOString().slice(0, 10),
      }),
    onSuccess: () => {
      toast.success("Item logged.");
      setPostRef("");
      setPostFrom("");
      setPostTo("");
      void queryClient.invalidateQueries({ queryKey: ["helpdesk"] });
    },
    onError: (error) => toast.error(message(error, "Could not log that item.")),
  });

  const callRows = calls.data?.results ?? [];
  const postRows = postal.data?.rows ?? [];
  const summaryRows = callSummary.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Calls & Post"
        description="Call time is a real number, and a postal date is a real date."
        crumbs={[{ label: "Help Desk" }, { label: "Calls & Post" }]}
      />

      {summaryRows.length > 0 ? (
        <Card className="mb-6">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <CardTitle className="text-base">
              Call summary · {callSummary.data?.total_minutes} minutes across{" "}
              {callSummary.data?.total_calls} calls
            </CardTitle>
            <Button variant="outline" size="sm" asChild>
              <a href={helpdeskService.callSummaryCsvUrl()}>
                <Download className="size-4" aria-hidden /> Export
              </a>
            </Button>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead>Direction</TableHead>
                    <TableHead className="w-24 text-end">Calls</TableHead>
                    <TableHead className="w-32 text-end">Total minutes</TableHead>
                    <TableHead className="w-32 text-end">Average</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {summaryRows.map((row) => (
                    <TableRow key={row.direction}>
                      <TableCell>{row.direction_display}</TableCell>
                      <TableCell className="text-end tabular-figures">
                        {row.calls}
                      </TableCell>
                      <TableCell className="text-end tabular-figures font-medium">
                        {row.total_minutes}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {row.average_minutes}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Call log</CardTitle>
            </CardHeader>
            <CardContent>
              {calls.isLoading ? (
                <TableSkeleton rows={5} columns={4} />
              ) : calls.isError ? (
                <ErrorState
                  message="Could not load the call log."
                  onRetry={() => calls.refetch()}
                />
              ) : callRows.length === 0 ? (
                <EmptyState title="No calls" description="Nothing logged yet." />
              ) : (
                <div className="overflow-x-auto rounded-md border">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Caller</TableHead>
                        <TableHead className="w-28">Direction</TableHead>
                        <TableHead className="w-28">Date</TableHead>
                        <TableHead className="w-24 text-end">Minutes</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {callRows.map((row) => (
                        <TableRow key={row.id}>
                          <TableCell>{row.name}</TableCell>
                          <TableCell className="text-muted-foreground">
                            {row.direction_display}
                          </TableCell>
                          <TableCell className="tabular-figures text-muted-foreground">
                            {row.called_on}
                          </TableCell>
                          <TableCell className="text-end tabular-figures">
                            {row.duration_minutes}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              )}
            </CardContent>
          </Card>

          <PermissionGate module="helpdesk.call_log" action="add">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Log a call</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="cl-name">Caller</Label>
                  <Input
                    id="cl-name"
                    value={callName}
                    onChange={(event) => setCallName(event.target.value)}
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-2">
                    <Label htmlFor="cl-dir">Direction</Label>
                    <Select value={callDirection} onValueChange={setCallDirection}>
                      <SelectTrigger id="cl-dir">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {CALL_DIRECTIONS.map((option) => (
                          <SelectItem key={option.value} value={option.value}>
                            {option.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="cl-mins">Minutes</Label>
                    <Input
                      id="cl-mins"
                      type="number"
                      min={0}
                      value={duration}
                      onChange={(event) => setDuration(event.target.value)}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="cl-contact">Contact</Label>
                    <Input
                      id="cl-contact"
                      value={callContact}
                      onChange={(event) => setCallContact(event.target.value)}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="cl-date">Date</Label>
                    <Input
                      id="cl-date"
                      type="date"
                      value={calledOn}
                      onChange={(event) => setCalledOn(event.target.value)}
                    />
                  </div>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="cl-notes">Notes</Label>
                  <Textarea
                    id="cl-notes"
                    rows={2}
                    value={callNotes}
                    onChange={(event) => setCallNotes(event.target.value)}
                  />
                </div>
                <Button
                  className="w-full"
                  onClick={() => logCall.mutate()}
                  disabled={callName.trim() === "" || logCall.isPending}
                >
                  <Plus className="size-4" aria-hidden /> Log call
                </Button>
              </CardContent>
            </Card>
          </PermissionGate>
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader className="flex-row items-center justify-between space-y-0">
              <CardTitle className="text-base">Postal register</CardTitle>
              <Button variant="outline" size="sm" asChild>
                <a href={helpdeskService.postalRegisterCsvUrl()}>
                  <Download className="size-4" aria-hidden /> Export
                </a>
              </Button>
            </CardHeader>
            <CardContent>
              {postal.isLoading ? (
                <TableSkeleton rows={5} columns={4} />
              ) : postal.isError ? (
                <ErrorState
                  message="Could not load the postal register."
                  onRetry={() => postal.refetch()}
                />
              ) : postRows.length === 0 ? (
                <EmptyState title="No post" description="Nothing logged yet." />
              ) : (
                <div className="overflow-x-auto rounded-md border">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead className="w-28">Reference</TableHead>
                        <TableHead className="w-28">Direction</TableHead>
                        <TableHead>From / To</TableHead>
                        <TableHead className="w-28">Date</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {postRows.map((row) => (
                        <TableRow key={row.item}>
                          <TableCell className="tabular-figures font-medium">
                            {row.reference_no || "—"}
                          </TableCell>
                          <TableCell>
                            <Badge variant="outline">{row.direction_display}</Badge>
                          </TableCell>
                          <TableCell className="text-muted-foreground">
                            {row.direction === "dispatch"
                              ? row.to_title
                              : row.from_title}
                          </TableCell>
                          <TableCell className="tabular-figures text-muted-foreground">
                            {row.posted_on}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              )}
            </CardContent>
          </Card>

          <PermissionGate module="helpdesk.postal" action="add">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Log an item</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-2">
                    <Label htmlFor="po-ref">Reference</Label>
                    <Input
                      id="po-ref"
                      value={postRef}
                      onChange={(event) => setPostRef(event.target.value)}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="po-dir">Direction</Label>
                    <Select value={postDirection} onValueChange={setPostDirection}>
                      <SelectTrigger id="po-dir">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {POSTAL_DIRECTIONS.map((option) => (
                          <SelectItem key={option.value} value={option.value}>
                            {option.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="po-from">From</Label>
                  <Input
                    id="po-from"
                    value={postFrom}
                    onChange={(event) => setPostFrom(event.target.value)}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="po-to">To</Label>
                  <Input
                    id="po-to"
                    value={postTo}
                    onChange={(event) => setPostTo(event.target.value)}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="po-date">Date</Label>
                  <Input
                    id="po-date"
                    type="date"
                    value={postedOn}
                    onChange={(event) => setPostedOn(event.target.value)}
                  />
                </div>
                <Button
                  className="w-full"
                  variant="outline"
                  onClick={() => logPost.mutate()}
                  disabled={logPost.isPending}
                >
                  <Plus className="size-4" aria-hidden /> Log item
                </Button>
              </CardContent>
            </Card>
          </PermissionGate>
        </div>
      </div>
    </>
  );
}
