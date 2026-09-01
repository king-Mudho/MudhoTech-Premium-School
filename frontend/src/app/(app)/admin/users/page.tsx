"use client";

/**
 * User accounts.
 *
 * ★ MKS had no such screen. Accounts appeared as a side effect of admitting a
 * learner or hiring staff, and `Staff_model::checkLogin()` loaded **only the
 * first** of a user's roles — so Teacher, Accountant and Librarian sat on zero
 * permission rows in the live database and could not work at all.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Lock, Plus, UserCheck, UserX } from "lucide-react";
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
import { administrationService } from "@/services/administration";
import { ApiError, api } from "@/services/client";
import type { Paginated, RoleSummary } from "@/types/api";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function UsersPage() {
  const queryClient = useQueryClient();

  const [search, setSearch] = useState("");
  const [showing, setShowing] = useState("active");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [password, setPassword] = useState("");
  const [newRoles, setNewRoles] = useState<number[]>([]);
  const [editing, setEditing] = useState<number | null>(null);
  const [editRoles, setEditRoles] = useState<number[]>([]);

  const roles = useQuery({
    queryKey: ["auth", "roles"],
    queryFn: () =>
      api.get<Paginated<RoleSummary>>("/auth/roles/", {
        params: { page_size: 100 },
      }),
  });

  const filters = {
    search: search || undefined,
    is_active: showing === "all" ? undefined : showing === "active",
    page_size: 50,
  };

  const users = useQuery({
    queryKey: ["administration", "users", filters],
    queryFn: () => administrationService.listUsers(filters),
  });

  const summary = useQuery({
    queryKey: ["administration", "summary"],
    queryFn: () => administrationService.summary(),
  });

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["administration"] });
  }

  const create = useMutation({
    mutationFn: () =>
      administrationService.createUser({
        username,
        email: email || undefined,
        first_name: firstName,
        last_name: lastName,
        roles: newRoles,
        password: password || undefined,
      }),
    onSuccess: (user) => {
      toast.success(`${user.username} created.`);
      setUsername("");
      setEmail("");
      setFirstName("");
      setLastName("");
      setPassword("");
      setNewRoles([]);
      refresh();
    },
    onError: (error) => toast.error(message(error, "Could not create that user.")),
  });

  const saveRoles = useMutation({
    mutationFn: (id: number) => administrationService.setRoles(id, editRoles),
    onSuccess: () => {
      toast.success("Roles updated.");
      setEditing(null);
      refresh();
    },
    onError: (error) => toast.error(message(error, "Could not change those roles.")),
  });

  const act = useMutation({
    mutationFn: ({ id, what }: { id: number; what: string }) => {
      if (what === "deactivate") return administrationService.deactivate(id);
      if (what === "activate") return administrationService.activate(id);
      return administrationService.unlock(id);
    },
    onSuccess: () => {
      toast.success("Done.");
      refresh();
    },
    onError: (error) => toast.error(message(error, "Could not do that.")),
  });

  const resetPassword = useMutation({
    mutationFn: ({ id, value }: { id: number; value: string }) =>
      administrationService.resetPassword(id, value),
    onSuccess: () => toast.success("Password reset."),
    onError: (error) => toast.error(message(error, "Could not reset it.")),
  });

  const rows = users.data?.results ?? [];
  const roleList = roles.data?.results ?? [];

  function toggle(list: number[], id: number, set: (next: number[]) => void) {
    set(list.includes(id) ? list.filter((r) => r !== id) : [...list, id]);
  }

  return (
    <>
      <PageHeader
        title="User Accounts"
        description="Who can sign in, and what they may do."
        crumbs={[{ label: "Administration" }, { label: "Users" }]}
      />

      {summary.data ? (
        <Card className="mb-6">
          <CardContent className="flex flex-wrap gap-6 pt-6 text-sm">
            <span>
              <strong className="tabular-figures">{summary.data.active}</strong>{" "}
              active
            </span>
            <span className="text-muted-foreground">
              <strong className="tabular-figures">{summary.data.inactive}</strong>{" "}
              inactive
            </span>
            {summary.data.locked > 0 ? (
              <span>
                <strong className="tabular-figures">{summary.data.locked}</strong>{" "}
                locked
              </span>
            ) : null}
            {summary.data.without_roles > 0 ? (
              <span className="text-amber-600">
                <strong className="tabular-figures">
                  {summary.data.without_roles}
                </strong>{" "}
                with no role — they can sign in and do nothing
              </span>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardContent className="space-y-4 pt-6">
            <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-2">
                <Label htmlFor="us-search">Search</Label>
                <Input
                  id="us-search"
                  className="w-56"
                  placeholder="Name, username or email"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="us-showing">Show</Label>
                <Select value={showing} onValueChange={setShowing}>
                  <SelectTrigger id="us-showing" className="w-40">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="active">Active</SelectItem>
                    <SelectItem value="inactive">Inactive</SelectItem>
                    <SelectItem value="all">All</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            {users.isLoading ? (
              <TableSkeleton rows={8} columns={4} />
            ) : users.isError ? (
              <ErrorState
                message="Could not load users."
                onRetry={() => users.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState title="No users" description="Nothing matches." />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>User</TableHead>
                      <TableHead className="w-56">Roles</TableHead>
                      <TableHead className="w-36">Last signed in</TableHead>
                      <TableHead className="w-40" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell>
                          <div className="font-medium">
                            {row.full_name || row.username}
                            {row.is_active ? null : (
                              <Badge variant="secondary" className="ms-2">
                                Inactive
                              </Badge>
                            )}
                            {row.is_locked ? (
                              <Badge variant="destructive" className="ms-2">
                                Locked
                              </Badge>
                            ) : null}
                          </div>
                          <p className="text-xs text-muted-foreground">
                            {row.username}
                            {row.email ? ` · ${row.email}` : null}
                          </p>
                        </TableCell>
                        <TableCell>
                          {editing === row.id ? (
                            <div className="space-y-2">
                              <div className="max-h-40 space-y-1 overflow-y-auto rounded-md border p-2">
                                {roleList.map((role) => (
                                  <label
                                    key={role.id}
                                    className="flex items-center gap-2 text-xs"
                                  >
                                    <Checkbox
                                      checked={editRoles.includes(role.id)}
                                      onCheckedChange={() =>
                                        toggle(editRoles, role.id, setEditRoles)
                                      }
                                    />
                                    {role.name}
                                  </label>
                                ))}
                              </div>
                              <div className="flex gap-1">
                                <Button
                                  size="sm"
                                  disabled={saveRoles.isPending}
                                  onClick={() => saveRoles.mutate(row.id)}
                                >
                                  Save
                                </Button>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  onClick={() => setEditing(null)}
                                >
                                  Cancel
                                </Button>
                              </div>
                            </div>
                          ) : row.has_no_roles ? (
                            <span className="text-xs text-amber-600">
                              No role — can sign in and do nothing
                            </span>
                          ) : (
                            <span className="text-xs text-muted-foreground">
                              {row.role_names.join(", ")}
                            </span>
                          )}
                        </TableCell>
                        <TableCell className="text-xs tabular-figures text-muted-foreground">
                          {row.last_login?.slice(0, 10) ?? "Never"}
                          {row.last_login_ip ? (
                            <div>{row.last_login_ip}</div>
                          ) : null}
                        </TableCell>
                        <TableCell>
                          <div className="flex flex-wrap gap-1">
                            <PermissionGate
                              module="administration.user"
                              action="change"
                            >
                              {editing === row.id ? null : (
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() => {
                                    setEditing(row.id);
                                    setEditRoles(row.roles.map((r) => r.id));
                                  }}
                                >
                                  Roles
                                </Button>
                              )}
                              {row.is_locked ? (
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() =>
                                    act.mutate({ id: row.id, what: "unlock" })
                                  }
                                >
                                  <Lock className="size-4" aria-hidden />
                                  <span className="sr-only">Unlock</span>
                                </Button>
                              ) : null}
                            </PermissionGate>
                            <PermissionGate
                              module="administration.user"
                              action="approve"
                            >
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => {
                                  const value = window.prompt(
                                    `New password for ${row.username}`
                                  );
                                  if (value)
                                    resetPassword.mutate({ id: row.id, value });
                                }}
                              >
                                <KeyRound className="size-4" aria-hidden />
                                <span className="sr-only">Reset password</span>
                              </Button>
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() =>
                                  act.mutate({
                                    id: row.id,
                                    what: row.is_active
                                      ? "deactivate"
                                      : "activate",
                                  })
                                }
                              >
                                {row.is_active ? (
                                  <UserX className="size-4" aria-hidden />
                                ) : (
                                  <UserCheck className="size-4" aria-hidden />
                                )}
                                <span className="sr-only">
                                  {row.is_active ? "Deactivate" : "Activate"}
                                </span>
                              </Button>
                            </PermissionGate>
                          </div>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
            <p className="text-xs text-muted-foreground">
              A user is deactivated, never deleted — their name is on payments,
              journal entries and marks, and those must keep making sense.
            </p>
          </CardContent>
        </Card>

        <PermissionGate module="administration.user" action="add">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Add a user</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="nu-username">Username</Label>
                <Input
                  id="nu-username"
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-2">
                  <Label htmlFor="nu-first">First name</Label>
                  <Input
                    id="nu-first"
                    value={firstName}
                    onChange={(event) => setFirstName(event.target.value)}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="nu-last">Last name</Label>
                  <Input
                    id="nu-last"
                    value={lastName}
                    onChange={(event) => setLastName(event.target.value)}
                  />
                </div>
              </div>
              <div className="space-y-2">
                <Label htmlFor="nu-email">Email</Label>
                <Input
                  id="nu-email"
                  type="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="nu-password">Password</Label>
                <Input
                  id="nu-password"
                  type="password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
                <p className="text-xs text-muted-foreground">
                  Leave blank and the account cannot be signed into until a reset
                  is issued — better than inventing one and emailing it.
                </p>
              </div>

              <fieldset className="space-y-2">
                <legend className="text-sm font-medium">Roles</legend>
                <div className="max-h-40 space-y-1 overflow-y-auto rounded-md border p-2">
                  {roleList.map((role) => (
                    <label
                      key={role.id}
                      className="flex items-center gap-2 text-sm"
                    >
                      <Checkbox
                        checked={newRoles.includes(role.id)}
                        onCheckedChange={() =>
                          toggle(newRoles, role.id, setNewRoles)
                        }
                      />
                      {role.name}
                    </label>
                  ))}
                </div>
                <p className="text-xs text-muted-foreground">
                  Every role you tick applies. A user with no role can sign in
                  and do nothing.
                </p>
              </fieldset>

              <Button
                className="w-full"
                disabled={username.trim() === "" || create.isPending}
                onClick={() => create.mutate()}
              >
                <Plus className="size-4" aria-hidden /> Create
              </Button>
            </CardContent>
          </Card>
        </PermissionGate>
      </div>
    </>
  );
}
