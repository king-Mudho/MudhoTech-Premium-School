"use client";

import { useQuery } from "@tanstack/react-query";

import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent } from "@/components/ui/card";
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

      {summary.data ? (
        <div className="mb-6 grid gap-3 sm:grid-cols-4">
          {[
            ["Total", summary.data.total],
            ["Serving", summary.data.active],
            ["Left", summary.data.inactive],
            ["Departments", summary.data.departments],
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
          <StaffTable />
        </CardContent>
      </Card>
    </>
  );
}
