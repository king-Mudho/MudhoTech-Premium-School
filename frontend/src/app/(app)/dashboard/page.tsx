"use client";

import { useQuery } from "@tanstack/react-query";
import { CalendarDays, ShieldCheck, Building2 } from "lucide-react";

import { PageHeader } from "@/components/layout/page-header";
import { ErrorState, LoadingState } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/providers/auth-provider";
import { settingsService } from "@/services/settings";

export default function DashboardPage() {
  const { user } = useAuth();

  const context = useQuery({
    queryKey: ["settings", "current-context"],
    queryFn: settingsService.currentContext,
  });

  const school = useQuery({
    queryKey: ["settings", "school"],
    queryFn: settingsService.getSchool,
  });

  const moduleCount = Object.keys(user?.permissions ?? {}).length;

  return (
    <>
      <PageHeader
        title={`Welcome, ${user?.first_name || user?.username}`}
        description="Foundation is in place. Business modules arrive one at a time."
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Academic context</CardTitle>
            <CalendarDays className="size-4 text-muted-foreground" aria-hidden />
          </CardHeader>
          <CardContent>
            {context.isLoading ? (
              <LoadingState label="Loading…" className="py-2" />
            ) : context.isError ? (
              <ErrorState
                message="Could not load the academic context."
                onRetry={() => context.refetch()}
              />
            ) : context.data?.academic_year ? (
              <div className="space-y-1">
                <p className="text-2xl font-semibold">
                  {context.data.academic_year.name}
                </p>
                <p className="text-sm text-muted-foreground">
                  {context.data.academic_term
                    ? `${context.data.academic_term.name} · ${context.data.academic_term.start_date} → ${context.data.academic_term.end_date}`
                    : "No current term set"}
                </p>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">
                No academic year configured yet.
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Your access</CardTitle>
            <ShieldCheck className="size-4 text-muted-foreground" aria-hidden />
          </CardHeader>
          <CardContent className="space-y-2">
            <p className="text-2xl font-semibold">{moduleCount}</p>
            <p className="text-sm text-muted-foreground">
              modules granted to your role
            </p>
            <div className="flex flex-wrap gap-1.5 pt-1">
              {user?.roles.map((role) => (
                <Badge key={role.id} variant="secondary">
                  {role.name}
                </Badge>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">School</CardTitle>
            <Building2 className="size-4 text-muted-foreground" aria-hidden />
          </CardHeader>
          <CardContent>
            {school.isLoading ? (
              <LoadingState label="Loading…" className="py-2" />
            ) : school.isError ? (
              <p className="text-sm text-muted-foreground">
                You do not have access to the school profile.
              </p>
            ) : (
              <div className="space-y-1">
                <p className="text-lg font-semibold">{school.data?.name}</p>
                <p className="text-sm text-muted-foreground">
                  Base currency: {school.data?.base_currency_code ?? "not set"}
                </p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
