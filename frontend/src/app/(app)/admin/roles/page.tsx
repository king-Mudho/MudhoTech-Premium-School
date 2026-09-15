"use client";

/**
 * Roles & Permissions.
 *
 * ★ MKS had 47 controllers sharing a single permission code, `Staff_model`
 * loaded only a user's first role, and three shipped roles (Teacher,
 * Accountant, Librarian) sat on zero permission rows in the live database — so
 * what a role could do was both wrong and unknowable from any screen.
 *
 * This screen shows every role and the exact per-module actions it resolves to,
 * the same map the API enforces on every request. It is read-only: roles are
 * seeded by `seed_foundation` and changing a live permission set is a
 * deliberate, audited act performed against the API, not a list-screen toggle.
 */

import { useQuery } from "@tanstack/react-query";
import { Check, Minus, ShieldCheck } from "lucide-react";
import { useMemo, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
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
import { administrationService } from "@/services/administration";
import type { RolePermission } from "@/types/administration";

const ACTIONS = ["view", "add", "change", "delete", "approve"] as const;
type Action = (typeof ACTIONS)[number];

function held(perm: RolePermission, action: Action): boolean {
  switch (action) {
    case "view":
      return perm.can_view;
    case "add":
      return perm.can_add;
    case "change":
      return perm.can_change;
    case "delete":
      return perm.can_delete;
    case "approve":
      return perm.can_approve;
  }
}

export default function RolesPage() {
  const roles = useQuery({
    queryKey: ["administration", "roles"],
    queryFn: () => administrationService.listRoles({ page_size: 100 }),
  });

  const [openId, setOpenId] = useState<number | null>(null);

  const rows = useMemo(
    () =>
      [...(roles.data?.results ?? [])].sort((a, b) =>
        a.name.localeCompare(b.name)
      ),
    [roles.data]
  );

  return (
    <>
      <PageHeader
        title="Roles & Permissions"
        description="Every role and the exact actions it grants per module — the same map the API enforces on each request."
        crumbs={[{ label: "Administration" }, { label: "Roles & Permissions" }]}
      />

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Roles</CardTitle>
        </CardHeader>
        <CardContent>
          {roles.isLoading ? (
            <TableSkeleton rows={6} columns={4} />
          ) : roles.isError ? (
            <ErrorState
              message="Could not load roles."
              onRetry={() => roles.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No roles"
              description="Run seed_foundation to install the permission catalogue and its roles."
            />
          ) : (
            <div className="space-y-3">
              {rows.map((role) => {
                const open = openId === role.id;
                const granted = role.permissions.filter(
                  (p) =>
                    p.can_view ||
                    p.can_add ||
                    p.can_change ||
                    p.can_delete ||
                    p.can_approve
                );
                return (
                  <div key={role.id} className="rounded-md border">
                    <div className="flex flex-wrap items-center justify-between gap-3 p-4">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-medium">{role.name}</span>
                          <code className="rounded bg-muted px-1.5 py-0.5 text-xs">
                            {role.code}
                          </code>
                          {role.is_superuser_role ? (
                            <Badge className="gap-1">
                              <ShieldCheck className="size-3" aria-hidden />
                              All access
                            </Badge>
                          ) : null}
                          {role.is_system ? (
                            <Badge variant="secondary">System</Badge>
                          ) : null}
                          {!role.is_active ? (
                            <Badge variant="outline">Inactive</Badge>
                          ) : null}
                        </div>
                        {role.description ? (
                          <p className="mt-1 text-sm text-muted-foreground">
                            {role.description}
                          </p>
                        ) : null}
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="text-sm text-muted-foreground">
                          {role.is_superuser_role
                            ? "Every module"
                            : `${granted.length} module${
                                granted.length === 1 ? "" : "s"
                              }`}
                        </span>
                        {!role.is_superuser_role && granted.length > 0 ? (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => setOpenId(open ? null : role.id)}
                            aria-expanded={open}
                          >
                            {open ? "Hide" : "Show"} permissions
                          </Button>
                        ) : null}
                      </div>
                    </div>

                    {open && !role.is_superuser_role ? (
                      <div className="overflow-x-auto border-t">
                        <Table>
                          <TableHeader>
                            <TableRow>
                              <TableHead>Module</TableHead>
                              {ACTIONS.map((action) => (
                                <TableHead
                                  key={action}
                                  className="w-20 text-center capitalize"
                                >
                                  {action}
                                </TableHead>
                              ))}
                            </TableRow>
                          </TableHeader>
                          <TableBody>
                            {[...granted]
                              .sort((a, b) =>
                                a.module_code.localeCompare(b.module_code)
                              )
                              .map((perm) => (
                                <TableRow key={perm.id}>
                                  <TableCell className="font-mono text-xs">
                                    {perm.module_code}
                                  </TableCell>
                                  {ACTIONS.map((action) => (
                                    <TableCell
                                      key={action}
                                      className="text-center"
                                    >
                                      {held(perm, action) ? (
                                        <Check
                                          className="mx-auto size-4 text-primary"
                                          aria-label="granted"
                                        />
                                      ) : (
                                        <Minus
                                          className="mx-auto size-3 text-muted-foreground/40"
                                          aria-label="not granted"
                                        />
                                      )}
                                    </TableCell>
                                  ))}
                                </TableRow>
                              ))}
                          </TableBody>
                        </Table>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          )}

          <p className="mt-4 text-sm text-muted-foreground">
            Roles are installed by <code>seed_foundation</code> and every screen
            declares the module code the API itself checks, so what the menu
            shows and what a request is allowed to do cannot drift apart.
          </p>
        </CardContent>
      </Card>
    </>
  );
}
