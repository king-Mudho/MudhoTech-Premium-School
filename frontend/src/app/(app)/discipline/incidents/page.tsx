"use client";

/**
 * Incidents — logging one, dealing with it, closing it.
 *
 * ★ MKS's controller was the best-guarded in the codebase — 12 checks across 14
 * methods, every one naming its own code. But the codes did not exist in the
 * database, so all 12 denied everyone, and the module opened only through a
 * Super-Admin short-circuit comparing the role's *name*.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check, Plus, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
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
import { disciplineService } from "@/services/discipline";
import { learnersService } from "@/services/learners";
import { settingsService } from "@/services/settings";
import { ESCALATED, SEVERITIES, type Severity } from "@/types/discipline";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

function severityVariant(severity: Severity) {
  if (severity === "critical") return "destructive" as const;
  return "outline" as const;
}

export default function IncidentsPage() {
  const queryClient = useQueryClient();

  const [openOnly, setOpenOnly] = useState("true");
  const [mineOnly, setMineOnly] = useState(false);

  const [learnerId, setLearnerId] = useState("");
  const [typeId, setTypeId] = useState("");
  const [yearId, setYearId] = useState("");
  const [severity, setSeverity] = useState("");
  const [occurredOn, setOccurredOn] = useState("");
  const [location, setLocation] = useState("");
  const [description, setDescription] = useState("");

  const [outcome, setOutcome] = useState("");

  const learners = useQuery({
    queryKey: ["learners", "for-discipline"],
    queryFn: () => learnersService.list({ page_size: 200 }),
  });

  const types = useQuery({
    queryKey: ["discipline", "types"],
    queryFn: () => disciplineService.listTypes({ is_active: true, page_size: 100 }),
  });

  const years = useQuery({
    queryKey: ["settings", "academic-years"],
    queryFn: () => settingsService.listAcademicYears({ page_size: 50 }),
  });

  const filters = {
    open: openOnly === "all" ? undefined : openOnly,
    mine: mineOnly ? "true" : undefined,
    page_size: 50,
  };

  const incidents = useQuery({
    queryKey: ["discipline", "incidents", filters],
    queryFn: () => disciplineService.listIncidents(filters),
  });

  const followUps = useQuery({
    queryKey: ["discipline", "follow-ups"],
    queryFn: () => disciplineService.followUps(),
  });

  const log = useMutation({
    mutationFn: () =>
      disciplineService.logIncident({
        learner: Number(learnerId),
        incident_type: Number(typeId),
        academic_year: Number(yearId),
        description,
        occurred_on: occurredOn || undefined,
        severity: severity || undefined,
        location: location || undefined,
      }),
    onSuccess: (incident) => {
      toast.success(`${incident.reference} logged.`);
      setDescription("");
      setLocation("");
      setSeverity("");
      void queryClient.invalidateQueries({ queryKey: ["discipline"] });
    },
    onError: (error) => toast.error(message(error, "Could not log that incident.")),
  });

  const resolve = useMutation({
    mutationFn: (id: number) => disciplineService.resolve(id, { outcome }),
    onSuccess: (incident) => {
      toast.success(`${incident.reference} resolved.`);
      setOutcome("");
      void queryClient.invalidateQueries({ queryKey: ["discipline"] });
    },
    onError: (error) => toast.error(message(error, "Could not resolve that.")),
  });

  const withdraw = useMutation({
    mutationFn: (id: number) =>
      disciplineService.withdraw(id, {
        reason: outcome || "Withdrawn without a stated reason",
      }),
    onSuccess: (incident) => {
      toast.success(`${incident.reference} withdrawn.`);
      setOutcome("");
      void queryClient.invalidateQueries({ queryKey: ["discipline"] });
    },
    onError: (error) => toast.error(message(error, "Could not withdraw that.")),
  });

  const rows = incidents.data?.results ?? [];
  const dueRows = followUps.data?.rows ?? [];
  const needsOutcome = ESCALATED.includes(severity as Severity);

  return (
    <>
      <PageHeader
        title="Incidents"
        description="Every incident has a severity, so what needs attention can be found."
        crumbs={[{ label: "Discipline" }, { label: "Incidents" }]}
      />

      {dueRows.length > 0 ? (
        <Card className="mb-6 border-amber-500/40">
          <CardContent className="flex items-center gap-3 pt-6 text-sm">
            <AlertTriangle className="size-4 text-amber-500" aria-hidden />
            <span>
              <span className="font-medium">{dueRows.length}</span> serious or
              critical{" "}
              {dueRows.length === 1 ? "incident is" : "incidents are"} still open
              — the oldest for {dueRows[0].days_open} days.
            </span>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardContent className="space-y-4 pt-6">
            <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-2">
                <Label htmlFor="in-open">Show</Label>
                <Select value={openOnly} onValueChange={setOpenOnly}>
                  <SelectTrigger id="in-open" className="w-44">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="true">Still open</SelectItem>
                    <SelectItem value="false">Closed</SelectItem>
                    <SelectItem value="all">All</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <label className="flex h-9 items-center gap-2 text-sm">
                <Checkbox
                  checked={mineOnly}
                  onCheckedChange={(checked) => setMineOnly(checked === true)}
                />
                Only my classes
              </label>
            </div>

            {incidents.isLoading ? (
              <TableSkeleton rows={8} columns={6} />
            ) : incidents.isError ? (
              <ErrorState
                message="Could not load incidents."
                onRetry={() => incidents.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="No incidents"
                description="Nothing matches this filter."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-28">Reference</TableHead>
                      <TableHead>Learner</TableHead>
                      <TableHead className="w-40">Type</TableHead>
                      <TableHead className="w-28">Severity</TableHead>
                      <TableHead className="w-28">Occurred</TableHead>
                      <TableHead className="w-32">Status</TableHead>
                      <TableHead className="w-24" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell className="tabular-figures font-medium">
                          {row.reference}
                        </TableCell>
                        <TableCell>
                          {row.learner_name}
                          <span className="ms-2 text-xs text-muted-foreground tabular-figures">
                            {row.admission_no}
                          </span>
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.type_label}
                        </TableCell>
                        <TableCell>
                          <Badge variant={severityVariant(row.severity)}>
                            {row.severity_display}
                          </Badge>
                        </TableCell>
                        <TableCell className="tabular-figures text-muted-foreground">
                          {row.occurred_on}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.status_display}
                          {row.actions.length > 0 ? (
                            <span className="ms-2 text-xs">
                              ({row.actions.length} action
                              {row.actions.length === 1 ? "" : "s"})
                            </span>
                          ) : null}
                        </TableCell>
                        <TableCell>
                          {row.is_open ? (
                            <PermissionGate
                              module="discipline.incident"
                              action="approve"
                            >
                              <div className="flex gap-1">
                                <Button
                                  variant="ghost"
                                  size="icon"
                                  aria-label={`Resolve ${row.reference}`}
                                  onClick={() => resolve.mutate(row.id)}
                                  disabled={resolve.isPending}
                                >
                                  <Check className="size-4" aria-hidden />
                                </Button>
                                <Button
                                  variant="ghost"
                                  size="icon"
                                  aria-label={`Withdraw ${row.reference}`}
                                  onClick={() => withdraw.mutate(row.id)}
                                  disabled={withdraw.isPending}
                                >
                                  <X className="size-4" aria-hidden />
                                </Button>
                              </div>
                            </PermissionGate>
                          ) : null}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}

            <PermissionGate module="discipline.incident" action="approve">
              <div className="space-y-2">
                <Label htmlFor="in-outcome">
                  Outcome / reason, used when resolving or withdrawing
                </Label>
                <Input
                  id="in-outcome"
                  value={outcome}
                  onChange={(event) => setOutcome(event.target.value)}
                  placeholder="How it ended, or why the report is being withdrawn"
                />
                <p className="text-xs text-muted-foreground">
                  A serious or critical incident cannot be resolved without one.
                </p>
              </div>
            </PermissionGate>
          </CardContent>
        </Card>

        <PermissionGate
          module="discipline.incident"
          action="add"
          fallback={
            <Card>
              <CardContent className="pt-6 text-sm text-muted-foreground">
                You can view incidents but not log one.
              </CardContent>
            </Card>
          }
        >
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Log an incident</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="in-learner">Learner</Label>
                <Select value={learnerId} onValueChange={setLearnerId}>
                  <SelectTrigger id="in-learner">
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
                <Label htmlFor="in-type">Type</Label>
                <Select value={typeId} onValueChange={setTypeId}>
                  <SelectTrigger id="in-type">
                    <SelectValue placeholder="Choose a type" />
                  </SelectTrigger>
                  <SelectContent>
                    {types.data?.results.map((type) => (
                      <SelectItem key={type.id} value={String(type.id)}>
                        {type.label} · {type.default_severity_display}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="in-severity">Severity</Label>
                <Select value={severity} onValueChange={setSeverity}>
                  <SelectTrigger id="in-severity">
                    <SelectValue placeholder="Default for the type" />
                  </SelectTrigger>
                  <SelectContent>
                    {SEVERITIES.map((option) => (
                      <SelectItem key={option.value} value={option.value}>
                        {option.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                {needsOutcome ? (
                  <p className="flex items-center gap-1 text-xs text-amber-600">
                    <AlertTriangle className="size-3" aria-hidden />
                    This will need an outcome before it can be closed.
                  </p>
                ) : null}
              </div>
              <div className="space-y-2">
                <Label htmlFor="in-year">Academic year</Label>
                <Select value={yearId} onValueChange={setYearId}>
                  <SelectTrigger id="in-year">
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
                <Label htmlFor="in-date">Occurred on</Label>
                <Input
                  id="in-date"
                  type="date"
                  value={occurredOn}
                  onChange={(event) => setOccurredOn(event.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="in-location">Location</Label>
                <Input
                  id="in-location"
                  value={location}
                  onChange={(event) => setLocation(event.target.value)}
                  placeholder="Optional"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="in-desc">What happened</Label>
                <Textarea
                  id="in-desc"
                  rows={3}
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                />
              </div>
              <Button
                className="w-full"
                onClick={() => log.mutate()}
                disabled={
                  learnerId === "" ||
                  typeId === "" ||
                  yearId === "" ||
                  description.trim() === "" ||
                  log.isPending
                }
              >
                <Plus className="size-4" aria-hidden /> Log incident
              </Button>
            </CardContent>
          </Card>
        </PermissionGate>
      </div>
    </>
  );
}
