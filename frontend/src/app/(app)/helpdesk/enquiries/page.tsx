"use client";

/**
 * Admission enquiries.
 *
 * ★ An enquiry now has a state, an owner as a key, and a history of notes.
 * Legacy had `status varchar(100)` free text, `assigned varchar(100)`, and one
 * description column that each edit overwrote.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Download, Plus } from "lucide-react";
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

export default function EnquiriesPage() {
  const queryClient = useQueryClient();

  const [openOnly, setOpenOnly] = useState("true");
  const [name, setName] = useState("");
  const [contact, setContact] = useState("");
  const [source, setSource] = useState("walk_in");
  const [referenceId, setReferenceId] = useState("");
  const [children, setChildren] = useState("1");
  const [followUpOn, setFollowUpOn] = useState("");
  const [description, setDescription] = useState("");
  const [outcome, setOutcome] = useState("");

  const references = useQuery({
    queryKey: ["helpdesk", "references"],
    queryFn: () => helpdeskService.listReferences({ is_active: true, page_size: 100 }),
  });

  const summary = useQuery({
    queryKey: ["helpdesk", "enquiry-summary"],
    queryFn: () => helpdeskService.enquirySummary(),
  });

  const filters = {
    open: openOnly === "all" ? undefined : openOnly,
    page_size: 50,
  };

  const enquiries = useQuery({
    queryKey: ["helpdesk", "enquiries", filters],
    queryFn: () => helpdeskService.listEnquiries(filters),
  });

  const log = useMutation({
    mutationFn: () =>
      helpdeskService.logEnquiry({
        name,
        contact: contact || undefined,
        source,
        reference_source: referenceId ? Number(referenceId) : null,
        number_of_children: Number(children) || 1,
        follow_up_on: followUpOn || undefined,
        description: description || undefined,
      }),
    onSuccess: (enquiry) => {
      toast.success(`${enquiry.reference} logged.`);
      setName("");
      setContact("");
      setDescription("");
      void queryClient.invalidateQueries({ queryKey: ["helpdesk"] });
    },
    onError: (error) => toast.error(message(error, "Could not log that enquiry.")),
  });

  const close = useMutation({
    mutationFn: (id: number) =>
      helpdeskService.closeEnquiry(id, {
        outcome: outcome || "Closed without a stated outcome",
      }),
    onSuccess: (enquiry) => {
      toast.success(`${enquiry.reference} closed.`);
      setOutcome("");
      void queryClient.invalidateQueries({ queryKey: ["helpdesk"] });
    },
    onError: (error) => toast.error(message(error, "Could not close that.")),
  });

  const rows = enquiries.data?.results ?? [];
  const summaryRows = summary.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Admission Enquiries"
        description="Where enquiries come from, and how many become admissions."
        crumbs={[{ label: "Help Desk" }, { label: "Enquiries" }]}
      />

      {summaryRows.length > 0 ? (
        <Card className="mb-6">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <CardTitle className="text-base">
              By source · {summary.data?.conversion_pct}% converted overall
            </CardTitle>
            <Button variant="outline" size="sm" asChild>
              <a href={helpdeskService.enquirySummaryCsvUrl()}>
                <Download className="size-4" aria-hidden /> Export
              </a>
            </Button>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead>Source</TableHead>
                    <TableHead className="w-24 text-end">Total</TableHead>
                    <TableHead className="w-24 text-end">Open</TableHead>
                    <TableHead className="w-24 text-end">Admitted</TableHead>
                    <TableHead className="w-28 text-end">Conversion</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {summaryRows.map((row) => (
                    <TableRow key={row.source}>
                      <TableCell>{row.source_display}</TableCell>
                      <TableCell className="text-end tabular-figures">
                        {row.total}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {row.open}
                      </TableCell>
                      <TableCell className="text-end tabular-figures font-medium">
                        {row.admitted}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {row.conversion_pct}%
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardContent className="space-y-4 pt-6">
            <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-2">
                <Label htmlFor="eq-open">Show</Label>
                <Select value={openOnly} onValueChange={setOpenOnly}>
                  <SelectTrigger id="eq-open" className="w-44">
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

            {enquiries.isLoading ? (
              <TableSkeleton rows={8} columns={6} />
            ) : enquiries.isError ? (
              <ErrorState
                message="Could not load enquiries."
                onRetry={() => enquiries.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="No enquiries"
                description="Nothing matches this filter."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-28">Reference</TableHead>
                      <TableHead>Name</TableHead>
                      <TableHead className="w-28">Source</TableHead>
                      <TableHead className="w-32">Class</TableHead>
                      <TableHead className="w-32">Status</TableHead>
                      <TableHead className="w-28">Follow up</TableHead>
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
                          {row.source_display}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.class_level_name ?? "—"}
                        </TableCell>
                        <TableCell>
                          <Badge variant="outline">{row.status_display}</Badge>
                        </TableCell>
                        <TableCell className="tabular-figures text-muted-foreground">
                          {row.follow_up_on ?? "—"}
                        </TableCell>
                        <TableCell>
                          {row.is_open ? (
                            <PermissionGate
                              module="helpdesk.enquiry"
                              action="change"
                            >
                              <Button
                                variant="ghost"
                                size="icon"
                                aria-label={`Close ${row.reference}`}
                                onClick={() => close.mutate(row.id)}
                                disabled={close.isPending}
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

            <PermissionGate module="helpdesk.enquiry" action="change">
              <div className="space-y-2">
                <Label htmlFor="eq-outcome">Outcome, used when closing</Label>
                <Input
                  id="eq-outcome"
                  value={outcome}
                  onChange={(event) => setOutcome(event.target.value)}
                  placeholder="How the enquiry ended"
                />
              </div>
            </PermissionGate>
          </CardContent>
        </Card>

        <PermissionGate
          module="helpdesk.enquiry"
          action="add"
          fallback={
            <Card>
              <CardContent className="pt-6 text-sm text-muted-foreground">
                You can view enquiries but not log one.
              </CardContent>
            </Card>
          }
        >
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Log an enquiry</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="eq-name">Name</Label>
                <Input
                  id="eq-name"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="Who is asking"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="eq-contact">Contact</Label>
                <Input
                  id="eq-contact"
                  value={contact}
                  onChange={(event) => setContact(event.target.value)}
                  placeholder="+263 77 123 4567"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="eq-source">Source</Label>
                <Select value={source} onValueChange={setSource}>
                  <SelectTrigger id="eq-source">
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
                <Label htmlFor="eq-ref">How they heard</Label>
                <Select value={referenceId} onValueChange={setReferenceId}>
                  <SelectTrigger id="eq-ref">
                    <SelectValue placeholder="Optional" />
                  </SelectTrigger>
                  <SelectContent>
                    {references.data?.results.map((item) => (
                      <SelectItem key={item.id} value={String(item.id)}>
                        {item.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-2">
                  <Label htmlFor="eq-children">Children</Label>
                  <Input
                    id="eq-children"
                    type="number"
                    min={1}
                    value={children}
                    onChange={(event) => setChildren(event.target.value)}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="eq-follow">Follow up</Label>
                  <Input
                    id="eq-follow"
                    type="date"
                    value={followUpOn}
                    onChange={(event) => setFollowUpOn(event.target.value)}
                  />
                </div>
              </div>
              <div className="space-y-2">
                <Label htmlFor="eq-desc">Notes</Label>
                <Textarea
                  id="eq-desc"
                  rows={3}
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                />
                <p className="text-xs text-muted-foreground">
                  A follow-up date is optional — legacy required one and stored
                  a zero date when there was none.
                </p>
              </div>
              <Button
                className="w-full"
                onClick={() => log.mutate()}
                disabled={name.trim() === "" || log.isPending}
              >
                <Plus className="size-4" aria-hidden /> Log enquiry
              </Button>
            </CardContent>
          </Card>
        </PermissionGate>
      </div>
    </>
  );
}
