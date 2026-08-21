"use client";

/**
 * Medical alerts — the safety-critical layer.
 *
 * ★ This page is behind `medical.alert`, which a class teacher holds. It shows
 * what to watch for and what to do about it. The consultation history is a
 * different page behind a different permission, and reading one is logged.
 *
 * MKS gated the whole undifferentiated record on the Academics `class` code, so
 * a teacher either saw everything or nothing.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Download, ShieldAlert } from "lucide-react";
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
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import { medicalService } from "@/services/medical";
import { ALERT_KINDS, ALERT_SEVERITIES, STAFF_VISIBLE } from "@/types/medical";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function MedicalAlertsPage() {
  const queryClient = useQueryClient();

  const [mineOnly, setMineOnly] = useState(false);

  const [learnerId, setLearnerId] = useState("");
  const [kind, setKind] = useState("allergy");
  const [allergyId, setAllergyId] = useState("");
  const [summary, setSummary] = useState("");
  const [severity, setSeverity] = useState("moderate");
  const [actionRequired, setActionRequired] = useState("");
  const [medicationLocation, setMedicationLocation] = useState("");

  const filters = { mine: mineOnly ? "true" : undefined };

  const alerts = useQuery({
    queryKey: ["medical", "staff-alerts", filters],
    queryFn: () => medicalService.staffAlerts(filters),
  });

  const learners = useQuery({
    queryKey: ["learners", "for-medical"],
    queryFn: () => learnersService.list({ page_size: 200 }),
  });

  const allergies = useQuery({
    queryKey: ["medical", "allergies"],
    queryFn: () => medicalService.listAllergies({ page_size: 100 }),
  });

  const raise = useMutation({
    mutationFn: () =>
      medicalService.raiseAlert({
        learner: Number(learnerId),
        kind,
        summary,
        severity,
        allergy_type: kind === "allergy" ? Number(allergyId) : null,
        action_required: actionRequired || undefined,
        medication_location: medicationLocation || undefined,
      }),
    onSuccess: (alert) => {
      toast.success(`Alert raised for ${alert.learner_name}.`);
      setSummary("");
      setActionRequired("");
      setMedicationLocation("");
      void queryClient.invalidateQueries({ queryKey: ["medical"] });
    },
    onError: (error) => toast.error(message(error, "Could not raise that alert.")),
  });

  const rows = alerts.data?.rows ?? [];
  const critical = rows.filter((row) => row.severity === "life_threatening");
  const needsAction = STAFF_VISIBLE.includes(
    severity as (typeof STAFF_VISIBLE)[number]
  );

  return (
    <>
      <PageHeader
        title="Medical Alerts"
        description="What staff need to act on — and what to do. The clinical record is separate."
        crumbs={[{ label: "Medical" }, { label: "Alerts" }]}
      />

      {critical.length > 0 ? (
        <Card className="mb-6 border-red-500/50">
          <CardContent className="flex items-center gap-3 pt-6 text-sm">
            <ShieldAlert className="size-4 text-red-500" aria-hidden />
            <span>
              <span className="font-medium">{critical.length}</span>{" "}
              {critical.length === 1 ? "learner has" : "learners have"} a
              life-threatening alert. Make sure cover staff are briefed.
            </span>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardContent className="space-y-4 pt-6">
            <div className="flex flex-wrap items-end gap-3">
              <label className="flex h-9 items-center gap-2 text-sm">
                <Checkbox
                  checked={mineOnly}
                  onCheckedChange={(checked) => setMineOnly(checked === true)}
                />
                Only my classes
              </label>
              <Button variant="outline" asChild>
                <a href={medicalService.staffAlertsCsvUrl(filters)}>
                  <Download className="size-4" aria-hidden /> Export CSV
                </a>
              </Button>
            </div>

            <p className="text-xs text-muted-foreground">
              Severe and life-threatening alerts only. Lower-severity notes stay
              with the clinical record.
            </p>

            {alerts.isLoading ? (
              <TableSkeleton rows={6} columns={4} />
            ) : alerts.isError ? (
              <ErrorState
                message="Could not load medical alerts."
                onRetry={() => alerts.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="No alerts"
                description={
                  mineOnly
                    ? "None of the learners in your classes has a standing alert."
                    : "No learner has a severe or life-threatening alert."
                }
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-32">Admission no</TableHead>
                      <TableHead className="w-44">Learner</TableHead>
                      <TableHead className="w-36">Alert</TableHead>
                      <TableHead>What to do</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow key={row.alert}>
                        <TableCell className="tabular-figures font-medium">
                          {row.admission_no}
                        </TableCell>
                        <TableCell>{row.name}</TableCell>
                        <TableCell>
                          <div className="flex flex-col gap-1">
                            <span>{row.summary}</span>
                            <Badge
                              variant={
                                row.severity === "life_threatening"
                                  ? "destructive"
                                  : "outline"
                              }
                              className="w-fit"
                            >
                              {row.severity_display}
                            </Badge>
                          </div>
                        </TableCell>
                        <TableCell className="text-sm">
                          {row.action_required}
                          {row.medication_location ? (
                            <span className="mt-1 block text-xs text-muted-foreground">
                              Kept: {row.medication_location}
                            </span>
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
          module="medical.alert"
          action="add"
          fallback={
            <Card>
              <CardContent className="pt-6 text-sm text-muted-foreground">
                You are shown alerts so you can act on them. Raising or
                withdrawing one is the school nurse&rsquo;s job.
              </CardContent>
            </Card>
          }
        >
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Raise an alert</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="ma-learner">Learner</Label>
                <Select value={learnerId} onValueChange={setLearnerId}>
                  <SelectTrigger id="ma-learner">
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
                <Label htmlFor="ma-kind">Kind</Label>
                <Select value={kind} onValueChange={setKind}>
                  <SelectTrigger id="ma-kind">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {ALERT_KINDS.map((option) => (
                      <SelectItem key={option.value} value={option.value}>
                        {option.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              {kind === "allergy" ? (
                <div className="space-y-2">
                  <Label htmlFor="ma-allergy">Allergy</Label>
                  <Select value={allergyId} onValueChange={setAllergyId}>
                    <SelectTrigger id="ma-allergy">
                      <SelectValue placeholder="From the register" />
                    </SelectTrigger>
                    <SelectContent>
                      {allergies.data?.results.map((allergy) => (
                        <SelectItem key={allergy.id} value={String(allergy.id)}>
                          {allergy.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <p className="text-xs text-muted-foreground">
                    From the register, not typed — so &ldquo;peanut&rdquo; and
                    &ldquo;peanuts&rdquo; are the same allergy.
                  </p>
                </div>
              ) : null}
              <div className="space-y-2">
                <Label htmlFor="ma-summary">Summary</Label>
                <Input
                  id="ma-summary"
                  value={summary}
                  onChange={(event) => setSummary(event.target.value)}
                  placeholder="One line staff can read at a glance"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="ma-severity">Severity</Label>
                <Select value={severity} onValueChange={setSeverity}>
                  <SelectTrigger id="ma-severity">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {ALERT_SEVERITIES.map((option) => (
                      <SelectItem key={option.value} value={option.value}>
                        {option.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="ma-action">
                  What to do{needsAction ? " (required)" : ""}
                </Label>
                <Input
                  id="ma-action"
                  value={actionRequired}
                  onChange={(event) => setActionRequired(event.target.value)}
                  placeholder="Administer adrenaline pen, then call 994"
                />
                {needsAction ? (
                  <p className="flex items-center gap-1 text-xs text-amber-600">
                    <AlertTriangle className="size-3" aria-hidden />
                    An alert nobody can act on is not an alert.
                  </p>
                ) : null}
              </div>
              <div className="space-y-2">
                <Label htmlFor="ma-med">Medication kept</Label>
                <Input
                  id="ma-med"
                  value={medicationLocation}
                  onChange={(event) => setMedicationLocation(event.target.value)}
                  placeholder="Optional"
                />
              </div>
              <Button
                className="w-full"
                onClick={() => raise.mutate()}
                disabled={
                  learnerId === "" ||
                  summary.trim() === "" ||
                  (kind === "allergy" && allergyId === "") ||
                  raise.isPending
                }
              >
                Raise alert
              </Button>
            </CardContent>
          </Card>
        </PermissionGate>
      </div>
    </>
  );
}
