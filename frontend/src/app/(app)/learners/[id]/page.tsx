"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import Link from "next/link";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { EnrolLearnerDialog } from "@/features/learners/enrol-learner-dialog";
import { AdmissionApplications } from "@/features/learners/admission-applications";
import { EditLearnerDetails } from "@/features/learners/edit-learner-details";
import { LinkGuardianDialog } from "@/features/learners/link-guardian-dialog";
import { ProvisionPortalLogin } from "@/features/learners/provision-portal-login";
import { useAuth } from "@/providers/auth-provider";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";

export default function LearnerDetailPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params.id);
  const queryClient = useQueryClient();
  const { can } = useAuth();

  const learner = useQuery({
    queryKey: ["learners", "detail", id],
    queryFn: () => learnersService.get(id),
    enabled: Number.isFinite(id),
  });

  const siblings = useQuery({
    queryKey: ["learners", "siblings", id],
    queryFn: () => learnersService.siblings(id),
    enabled: Number.isFinite(id),
  });

  const setActive = useMutation({
    mutationFn: (is_active: boolean) => learnersService.setActive(id, is_active),
    onSuccess: (updated) => {
      toast.success(
        updated.is_active ? "Learner reinstated." : "Learner withdrawn."
      );
      queryClient.invalidateQueries({ queryKey: ["learners"] });
    },
    onError: (error) => {
      toast.error(error instanceof ApiError ? error.message : "Could not update.");
    },
  });

  if (learner.isLoading) return <LoadingState label="Loading learner…" />;
  if (learner.isError) {
    return (
      <ErrorState
        message="Could not load this learner."
        onRetry={() => learner.refetch()}
      />
    );
  }

  const data = learner.data!;
  const canEnrol = can("learners.enrolment", "add");
  const canLinkGuardian = can("learners.guardian", "add");

  const details: Array<[string, string]> = [
    ["Admission no.", data.admission_no],
    ["Date of birth", data.date_of_birth ?? "—"],
    ["Gender", data.gender],
    ["Nationality", data.nationality || "—"],
    ["Country of birth", data.country_of_birth || "—"],
    ["Place of birth", data.place_of_birth || "—"],
    ["Home language", data.home_language || "—"],
    ["Other languages", data.other_languages || "—"],
    ["Residential address", data.current_address || "—"],
    ["Previous school", data.previous_school || "—"],
    ["Admitted on", data.admitted_on],
    ["Phone", data.phone || "—"],
    ["Email", data.email || "—"],
    ["Blood group", data.blood_group || "—"],
    ["Portal login", data.username ?? "None"],
  ];

  return (
    <>
      <PageHeader
        title={data.full_name}
        description={data.admission_no}
        crumbs={[{ label: "Learners", href: "/learners" }, { label: data.full_name }]}
        actions={
          can("learners.learner", "change") ? (
            <Button
              variant={data.is_active ? "outline" : "default"}
              disabled={setActive.isPending}
              onClick={() => {
                const next = !data.is_active;
                if (
                  !next &&
                  !window.confirm(`Withdraw ${data.full_name}? Their login will be disabled.`)
                ) {
                  return;
                }
                setActive.mutate(next);
              }}
            >
              {data.is_active ? "Withdraw" : "Reinstate"}
            </Button>
          ) : null
        }
      />

      {!data.is_active ? (
        <div className="mb-6 rounded-md border border-destructive/40 bg-destructive/5 px-4 py-3 text-sm">
          Withdrawn on {data.deactivated_on}. The portal login is disabled.
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <AdmissionApplications learner={data} />
        <Card>
          <CardHeader>
            <CardTitle>Details</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="space-y-3">
              {details.map(([label, value]) => (
                <div key={label} className="flex justify-between gap-4 text-sm">
                  <dt className="text-muted-foreground">{label}</dt>
                  <dd className="font-medium">{value}</dd>
                </div>
              ))}
            </dl>
            {can("learners.learner", "change") ? <div className="mt-4"><EditLearnerDetails learner={data} /></div> : null}
            {data.is_active && !data.username && can("learners.learner", "change") && can("administration.user", "approve") ? <div className="mt-4"><ProvisionPortalLogin kind="learners" id={id} name={data.full_name} /></div> : null}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <CardTitle>Guardians</CardTitle>
            {canLinkGuardian && data.is_active ? (
              <LinkGuardianDialog learnerId={id} />
            ) : null}
          </CardHeader>
          <CardContent>
            {data.guardian_links.length === 0 ? (
              <EmptyState
                title="No guardians linked"
                description="Link a guardian so the school has a contact of record."
              />
            ) : (
              <ul className="space-y-3">
                {data.guardian_links.map((link) => (
                  <li key={link.id} className="flex items-center justify-between text-sm">
                    <div>
                      <p className="font-medium">{link.guardian_name}</p>
                      <p className="capitalize text-muted-foreground">
                        {link.relationship}
                        {link.guardian_phone ? ` · ${link.guardian_phone}` : ""}
                      </p>
                      <p className="text-xs text-muted-foreground">Portal login: {link.guardian_username ?? "Not created"}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">{link.is_primary ? <Badge>Primary</Badge> : null}{!link.guardian_username && can("learners.guardian", "change") && can("administration.user", "approve") ? <ProvisionPortalLogin kind="guardians" id={link.guardian} name={link.guardian_name} /> : null}</div>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <CardTitle>Enrolment history</CardTitle>
            {canEnrol && data.is_active ? (
              <EnrolLearnerDialog learnerId={id} />
            ) : null}
          </CardHeader>
          <CardContent>
            {data.enrolments.length === 0 ? (
              <EmptyState
                title="Not enrolled yet"
                description="Enrol this learner into a class for the current academic year."
              />
            ) : (
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Year</TableHead>
                      <TableHead>Class</TableHead>
                      <TableHead className="w-24">Roll no.</TableHead>
                      <TableHead className="w-36">Enrolled on</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.enrolments.map((enrolment) => (
                      <TableRow key={enrolment.id}>
                        <TableCell className="font-medium tabular-figures">
                          {enrolment.academic_year_name}
                        </TableCell>
                        <TableCell>{enrolment.class_section_label}</TableCell>
                        <TableCell className="tabular-figures">
                          {enrolment.roll_no || "—"}
                        </TableCell>
                        <TableCell className="tabular-figures text-muted-foreground">
                          {enrolment.enrolled_on}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Siblings</CardTitle>
          </CardHeader>
          <CardContent>
            {siblings.isLoading ? (
              <LoadingState label="Loading…" className="py-4" />
            ) : (siblings.data?.length ?? 0) === 0 ? (
              <p className="text-sm text-muted-foreground">
                No siblings on roll. Siblings are learners who share a guardian.
              </p>
            ) : (
              <ul className="space-y-2 text-sm">
                {siblings.data?.map((sibling) => (
                  <li key={sibling.id}>
                    <Link
                      href={`/learners/${sibling.id}`}
                      className="font-medium underline-offset-4 hover:underline"
                    >
                      {sibling.full_name}
                    </Link>
                    <span className="text-muted-foreground">
                      {" "}
                      · {sibling.admission_no}
                      {sibling.current_class ? ` · ${sibling.current_class}` : ""}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
