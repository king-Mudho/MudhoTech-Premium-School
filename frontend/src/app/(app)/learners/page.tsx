"use client";

import { useQuery } from "@tanstack/react-query";

import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { AdmitLearnerDialog } from "@/features/learners/admit-learner-dialog";
import { LearnerTable } from "@/features/learners/learner-table";
import { useAuth } from "@/providers/auth-provider";
import { learnersService } from "@/services/learners";

export default function LearnersPage() {
  const { can } = useAuth();

  const summary = useQuery({
    queryKey: ["learners", "summary"],
    queryFn: learnersService.summary,
  });

  return (
    <>
      <PageHeader
        title="Learners"
        description="Every learner on roll, with their current class placement."
        crumbs={[{ label: "Learners" }]}
        actions={can("learners.learner", "add") ? <AdmitLearnerDialog /> : null}
      />

      {summary.data ? (
        <div className="mb-6 grid gap-3 sm:grid-cols-4">
          {[
            ["Total", summary.data.total],
            ["Active", summary.data.active],
            ["Withdrawn", summary.data.inactive],
            ["Guardians", summary.data.guardians],
          ].map(([label, value]) => (
            <Card key={String(label)}>
              <CardContent className="pt-6">
                <p className="text-2xl font-semibold tabular-figures">{value}</p>
                <p className="text-sm text-muted-foreground">{label}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : null}

      <Card>
        <CardContent className="pt-6">
          <LearnerTable />
        </CardContent>
      </Card>
    </>
  );
}
