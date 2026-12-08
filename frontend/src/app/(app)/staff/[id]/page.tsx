"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { useAuth } from "@/providers/auth-provider";
import { api, ApiError } from "@/services/client";
import { staffService } from "@/services/staff";
import type { Paginated, RoleSummary } from "@/types/api";

export default function StaffDetailPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params.id);
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canEdit = can("staff.profile", "change");
  // BR-STF-007: granting roles is account administration, not the staff grant.
  const canGrantRoles = can("administration.user", "change");

  const staff = useQuery({
    queryKey: ["staff", "detail", id],
    queryFn: () => staffService.get(id),
    enabled: Number.isFinite(id),
  });

  const roles = useQuery({
    queryKey: ["auth", "roles"],
    queryFn: () =>
      api.get<Paginated<RoleSummary>>("/auth/roles/", { params: { page_size: 100 } }),
    enabled: canGrantRoles,
  });

  const setRoles = useMutation({
    mutationFn: (codes: string[]) => staffService.setRoles(id, codes),
    onSuccess: () => {
      toast.success("Roles updated.");
      queryClient.invalidateQueries({ queryKey: ["staff"] });
    },
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : "Could not update roles."),
  });

  const setActive = useMutation({
    mutationFn: (active: boolean) => staffService.setActive(id, active),
    onSuccess: (updated) => {
      toast.success(updated.is_active ? "Staff reinstated." : "Staff marked as left.");
      queryClient.invalidateQueries({ queryKey: ["staff"] });
    },
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : "Could not update."),
  });

  if (staff.isLoading) return <LoadingState label="Loading staff member…" />;
  if (staff.isError) {
    return (
      <ErrorState
        message="Could not load this staff member."
        onRetry={() => staff.refetch()}
      />
    );
  }

  const data = staff.data!;
  const currentCodes = data.roles.map((r) => r.code);

  const details: Array<[string, string]> = [
    ["Employee ID", data.employee_id],
    ["Department", data.department_name ?? "—"],
    ["Designation", data.designation_name ?? "—"],
    ["Contract", data.contract_type],
    ["Joined", data.joined_on],
    ["Left", data.left_on ?? "—"],
    ["Phone", data.contact_no || "—"],
    ["Email", data.email ?? "—"],
    ["Portal login", data.username],
  ];

  return (
    <>
      <PageHeader
        title={data.full_name}
        description={data.employee_id}
        crumbs={[{ label: "Staff", href: "/staff" }, { label: data.full_name }]}
        actions={
          canEdit ? (
            <Button
              variant={data.is_active ? "outline" : "default"}
              disabled={setActive.isPending}
              onClick={() => {
                const next = !data.is_active;
                if (
                  !next &&
                  !window.confirm(
                    `Mark ${data.full_name} as left? Their login will be disabled.`
                  )
                ) {
                  return;
                }
                setActive.mutate(next);
              }}
            >
              {data.is_active ? "Mark as left" : "Reinstate"}
            </Button>
          ) : null
        }
      />

      {!data.is_active ? (
        <div className="mb-6 rounded-md border border-destructive/40 bg-destructive/5 px-4 py-3 text-sm">
          Left on {data.left_on}. The portal login is disabled.
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Details</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="space-y-3">
              {details.map(([label, value]) => (
                <div key={label} className="flex justify-between gap-4 text-sm">
                  <dt className="text-muted-foreground">{label}</dt>
                  <dd className="font-medium capitalize">{value}</dd>
                </div>
              ))}
            </dl>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Roles</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {data.roles.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No roles assigned — this person cannot do anything in the system yet.
              </p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {data.roles.map((role) => (
                  <Badge key={role.id} variant="secondary">
                    {role.name}
                  </Badge>
                ))}
              </div>
            )}

            {canGrantRoles && roles.data ? (
              <div className="space-y-2 border-t pt-3">
                <p className="text-sm font-medium">Assign roles</p>
                <div className="grid grid-cols-2 gap-2">
                  {roles.data.results.map((role) => (
                    <label
                      key={role.id}
                      className="flex items-center gap-2 rounded-md border p-2 text-sm"
                    >
                      <Checkbox
                        checked={currentCodes.includes(role.code)}
                        disabled={setRoles.isPending}
                        onCheckedChange={(checked) => {
                          const next =
                            checked === true
                              ? [...currentCodes, role.code]
                              : currentCodes.filter((c) => c !== role.code);
                          setRoles.mutate(next);
                        }}
                      />
                      {role.name}
                    </label>
                  ))}
                </div>
                <p className="text-xs text-muted-foreground">
                  All assigned roles apply together.
                </p>
              </div>
            ) : null}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Documents</CardTitle>
          </CardHeader>
          <CardContent>
            {data.documents.length === 0 ? (
              <EmptyState
                title="No documents"
                description="CVs, joining letters and qualifications are stored here."
              />
            ) : (
              <ul className="space-y-2 text-sm">
                {data.documents.map((doc) => (
                  <li key={doc.id} className="flex items-center justify-between">
                    <span className="font-medium">{doc.title}</span>
                    <Badge variant="outline">{doc.document_type}</Badge>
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
