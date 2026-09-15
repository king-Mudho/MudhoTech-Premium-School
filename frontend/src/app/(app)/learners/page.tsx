"use client";

import { useQuery } from "@tanstack/react-query";
import { GraduationCap, UserCheck, UserMinus, Users } from "lucide-react";

import { PageHeader } from "@/components/layout/page-header";
import { StatCard } from "@/components/shared/stat-card";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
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

  const s = summary.data;

  return (
    <>
      <PageHeader
        title="Learners"
        description="Every learner on roll, with their current class placement."
        crumbs={[{ label: "Learners" }]}
        actions={can("learners.learner", "add") ? <AdmitLearnerDialog /> : null}
      />

      <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {summary.isLoading || !s ? (
          Array.from({ length: 4 }).map((_, i) => (
            <Card key={i}>
              <CardContent className="space-y-3 pt-5">
                <Skeleton className="h-4 w-24" />
                <Skeleton className="h-7 w-14" />
              </CardContent>
            </Card>
          ))
        ) : (
          <>
            <StatCard
              label="Total learners"
              value={s.total.toLocaleString()}
              icon={Users}
            />
            <StatCard
              label="Active"
              value={s.active.toLocaleString()}
              icon={UserCheck}
              tone="success"
            />
            <StatCard
              label="Withdrawn"
              value={s.inactive.toLocaleString()}
              icon={UserMinus}
              tone={s.inactive > 0 ? "warning" : "default"}
            />
            <StatCard
              label="Guardians"
              value={s.guardians.toLocaleString()}
              icon={GraduationCap}
              hint="One record per person, however many learners they have."
            />
          </>
        )}
      </div>

      <Card>
        <CardContent className="pt-6">
          <LearnerTable />
        </CardContent>
      </Card>
    </>
  );
}
