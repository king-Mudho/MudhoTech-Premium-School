"use client";

/**
 * Health records — the clinical detail.
 *
 * ★ Behind `medical.record`, which a class teacher does not hold, and **every
 * read is logged**. In MKS this sat behind the Academics `class` code, creating
 * a record happened inside a `can_view`-gated `index()`, and `edit()` had no
 * check at all.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Eye } from "lucide-react";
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
import { learnersService } from "@/services/learners";
import { medicalService } from "@/services/medical";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function HealthRecordsPage() {
  const queryClient = useQueryClient();

  const [learnerId, setLearnerId] = useState("");

  const [newLearner, setNewLearner] = useState("");
  const [condition, setCondition] = useState("");
  const [recordedOn, setRecordedOn] = useState("");
  const [practitionerId, setPractitionerId] = useState("");
  const [symptoms, setSymptoms] = useState("");
  const [treatment, setTreatment] = useState("");
  const [followUpOn, setFollowUpOn] = useState("");

  const learners = useQuery({
    queryKey: ["learners", "for-medical"],
    queryFn: () => learnersService.list({ page_size: 200 }),
  });

  const practitioners = useQuery({
    queryKey: ["medical", "practitioners"],
    queryFn: () => medicalService.listPractitioners({ page_size: 100 }),
  });

  const history = useQuery({
    queryKey: ["medical", "history", learnerId],
    queryFn: () => medicalService.history(Number(learnerId)),
    enabled: learnerId !== "",
  });

  const followUps = useQuery({
    queryKey: ["medical", "follow-ups"],
    queryFn: () => medicalService.followUps(),
  });

  const record = useMutation({
    mutationFn: () =>
      medicalService.recordConsultation({
        learner: Number(newLearner),
        condition,
        recorded_on: recordedOn || undefined,
        practitioner: practitionerId ? Number(practitionerId) : null,
        symptoms: symptoms || undefined,
        treatment: treatment || undefined,
        follow_up_on: followUpOn || undefined,
      }),
    onSuccess: () => {
      toast.success("Consultation recorded.");
      setCondition("");
      setSymptoms("");
      setTreatment("");
      setFollowUpOn("");
      void queryClient.invalidateQueries({ queryKey: ["medical"] });
    },
    onError: (error) => toast.error(message(error, "Could not record that.")),
  });

  const rows = history.data?.rows ?? [];
  const dueRows = followUps.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Health Records"
        description="Clinical detail. Every read of a record is written to the access log."
        crumbs={[{ label: "Medical" }, { label: "Health Records" }]}
      />

      <Card className="mb-6 border-amber-500/40">
        <CardContent className="flex items-center gap-3 pt-6 text-sm">
          <Eye className="size-4 text-amber-500" aria-hidden />
          <span>
            Opening a learner&rsquo;s history records who you are and when, on the
            access log.
          </span>
        </CardContent>
      </Card>

      {dueRows.length > 0 ? (
        <Card className="mb-6">
          <CardHeader>
            <CardTitle className="text-base">
              Follow-ups due ({dueRows.length})
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Admission no</TableHead>
                    <TableHead>Learner</TableHead>
                    <TableHead className="w-48">Condition</TableHead>
                    <TableHead className="w-28">Due</TableHead>
                    <TableHead className="w-28 text-end">Overdue</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {dueRows.map((row) => (
                    <TableRow key={row.record}>
                      <TableCell className="tabular-figures font-medium">
                        {row.admission_no}
                      </TableCell>
                      <TableCell>{row.name}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.condition}
                      </TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {row.follow_up_on}
                      </TableCell>
                      <TableCell className="text-end">
                        <Badge variant="outline" className="tabular-figures">
                          {row.days_overdue}d
                        </Badge>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
            <div className="mt-3">
              <Button variant="outline" size="sm" asChild>
                <a href={medicalService.followUpsCsvUrl()}>
                  <Download className="size-4" aria-hidden /> Export CSV
                </a>
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardContent className="space-y-4 pt-6">
            <div className="space-y-2">
              <Label htmlFor="mr-learner">Learner</Label>
              <Select value={learnerId} onValueChange={setLearnerId}>
                <SelectTrigger id="mr-learner" className="w-72">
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

            {learnerId === "" ? (
              <EmptyState
                title="Choose a learner"
                description="A health record belongs to one learner."
              />
            ) : history.isLoading ? (
              <TableSkeleton rows={5} columns={5} />
            ) : history.isError ? (
              <ErrorState
                message="Could not load that history."
                onRetry={() => history.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="No records"
                description="Nothing has been recorded for this learner."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-28">Date</TableHead>
                      <TableHead className="w-44">Condition</TableHead>
                      <TableHead>Treatment</TableHead>
                      <TableHead className="w-40">Practitioner</TableHead>
                      <TableHead className="w-28">Follow up</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow key={row.record}>
                        <TableCell className="tabular-figures">
                          {row.recorded_on}
                        </TableCell>
                        <TableCell>
                          {row.condition}
                          {row.duration ? (
                            <span className="mt-1 block text-xs text-muted-foreground">
                              {row.duration}
                            </span>
                          ) : null}
                        </TableCell>
                        <TableCell className="text-sm text-muted-foreground">
                          {row.treatment || row.symptoms || "—"}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.practitioner || "—"}
                        </TableCell>
                        <TableCell className="tabular-figures text-muted-foreground">
                          {row.follow_up_on ?? "—"}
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
          module="medical.record"
          action="add"
          fallback={
            <Card>
              <CardContent className="pt-6 text-sm text-muted-foreground">
                You can read health records but not write one.
              </CardContent>
            </Card>
          }
        >
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Record a consultation</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="mr-nl">Learner</Label>
                <Select value={newLearner} onValueChange={setNewLearner}>
                  <SelectTrigger id="mr-nl">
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
                <Label htmlFor="mr-condition">Condition</Label>
                <Input
                  id="mr-condition"
                  value={condition}
                  onChange={(event) => setCondition(event.target.value)}
                  placeholder="Asthma review"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="mr-date">Date</Label>
                <Input
                  id="mr-date"
                  type="date"
                  value={recordedOn}
                  onChange={(event) => setRecordedOn(event.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="mr-doc">Practitioner</Label>
                <Select value={practitionerId} onValueChange={setPractitionerId}>
                  <SelectTrigger id="mr-doc">
                    <SelectValue placeholder="Optional" />
                  </SelectTrigger>
                  <SelectContent>
                    {practitioners.data?.results.map((doctor) => (
                      <SelectItem key={doctor.id} value={String(doctor.id)}>
                        {doctor.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="mr-symptoms">Symptoms</Label>
                <Textarea
                  id="mr-symptoms"
                  rows={2}
                  value={symptoms}
                  onChange={(event) => setSymptoms(event.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="mr-treatment">Treatment</Label>
                <Textarea
                  id="mr-treatment"
                  rows={2}
                  value={treatment}
                  onChange={(event) => setTreatment(event.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="mr-follow">Follow up on</Label>
                <Input
                  id="mr-follow"
                  type="date"
                  value={followUpOn}
                  onChange={(event) => setFollowUpOn(event.target.value)}
                />
              </div>
              <Button
                className="w-full"
                onClick={() => record.mutate()}
                disabled={
                  newLearner === "" || condition.trim() === "" || record.isPending
                }
              >
                Record
              </Button>
            </CardContent>
          </Card>
        </PermissionGate>
      </div>
    </>
  );
}
