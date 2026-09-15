"use client";

import { useQuery } from "@tanstack/react-query";
import { Building2, BriefcaseBusiness, UserCheck, UserMinus } from "lucide-react";

import { PageHeader } from "@/components/layout/page-header";
import { StatCard } from "@/components/shared/stat-card";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { OnboardStaffDialog } from "@/features/staff/onboard-staff-dialog";
import { StaffTable } from "@/features/staff/staff-table";
import { useAuth } from "@/providers/auth-provider";
import { staffService } from "@/services/staff";

export default function StaffPage() {
  const { can } = useAuth();

  const summary = useQuery({
    queryKey: ["staff", "summary"],
    queryFn: staffService.summary,
  });

  return (
    <>
      <PageHeader
        title="Staff"
        description="Employees, their departments, designations and system roles."
        crumbs={[{ label: "Staff" }]}
        actions={can("staff.profile", "add") ? <OnboardStaffDialog /> : null}
      />

      <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {summary.isLoading || !summary.data ? (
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
              label="Total staff"
              value={summary.data.total.toLocaleString()}
              icon={BriefcaseBusiness}
            />
            <StatCard
              label="Serving"
              value={summary.data.active.toLocaleString()}
              icon={UserCheck}
              tone="success"
            />
            <StatCard
              label="Left"
              value={summary.data.inactive.toLocaleString()}
              icon={UserMinus}
            />
            <StatCard
              label="Departments"
              value={summary.data.departments.toLocaleString()}
              icon={Building2}
            />
          </>
        )}
      </div>

      <Card>
        <CardContent className="pt-6">
          <StaffTable />
        </CardContent>
      </Card>
    </>
  );
}
