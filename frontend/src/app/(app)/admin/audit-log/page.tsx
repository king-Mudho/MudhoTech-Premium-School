"use client";

/**
 * The security log.
 *
 * ★ Legacy's `userlog` recorded **only successful logins**, so a run of failed
 * attempts against an account left no trace — the one thing a login log exists
 * to show. The screen that displayed it, `admin/Userlog.php`, had **no
 * permission check across its two methods** while showing every user's email,
 * IP address and user agent. And nothing anywhere recorded who was given what.
 */

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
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
import { administrationService } from "@/services/administration";

function when(value: string) {
  return value.slice(0, 16).replace("T", " ");
}

export default function AuditLogPage() {
  const [outcome, setOutcome] = useState("all");
  const [threshold, setThreshold] = useState("3");

  const logins = useQuery({
    queryKey: ["administration", "login-events", outcome],
    queryFn: () =>
      administrationService.listLoginEvents({
        outcome: outcome === "all" ? undefined : outcome,
        page_size: 50,
      }),
  });

  const failed = useQuery({
    queryKey: ["administration", "failed-attempts", threshold],
    queryFn: () =>
      administrationService.failedAttempts(Number(threshold) || 3),
  });

  const audit = useQuery({
    queryKey: ["administration", "audit-events"],
    queryFn: () => administrationService.listAuditEvents({ page_size: 50 }),
  });

  const loginRows = logins.data?.results ?? [];
  const auditRows = audit.data?.results ?? [];
  const failedRows = failed.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Audit Log"
        description="Who signed in, who could not, and who was given what."
        crumbs={[{ label: "Administration" }, { label: "Audit Log" }]}
      />

      {failedRows.length > 0 ? (
        <Card className="mb-6 border-amber-500/50">
          <CardHeader className="flex-row items-center gap-2 space-y-0">
            <AlertTriangle className="size-5 text-amber-600" aria-hidden />
            <CardTitle className="text-base">
              {failedRows.length} username
              {failedRows.length === 1 ? "" : "s"} with repeated failed sign-ins
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-1 text-sm">
              {failedRows.map((row) => (
                <li key={row.username} className="flex flex-wrap gap-2">
                  <span className="font-medium">{row.username}</span>
                  <span className="text-muted-foreground">
                    {row.failures} failures, last {when(row.last_at)}
                  </span>
                  {row.known_user ? (
                    <Badge variant="destructive">Real account</Badge>
                  ) : (
                    <Badge variant="outline">No such account</Badge>
                  )}
                </li>
              ))}
            </ul>
            <div className="mt-3 flex items-end gap-2">
              <div className="space-y-2">
                <Label htmlFor="al-threshold">At least</Label>
                <Input
                  id="al-threshold"
                  className="w-24"
                  inputMode="numeric"
                  value={threshold}
                  onChange={(event) => setThreshold(event.target.value)}
                />
              </div>
              <p className="pb-2 text-xs text-muted-foreground">
                failures. This question could not be asked of the old system,
                which recorded only the sign-ins that worked.
              </p>
            </div>
          </CardContent>
        </Card>
      ) : null}

      <div className="space-y-6">
        <Card>
          <CardHeader className="flex-row items-end justify-between space-y-0">
            <CardTitle className="text-base">Sign-in attempts</CardTitle>
            <div className="space-y-2">
              <Label htmlFor="al-outcome">Outcome</Label>
              <Select value={outcome} onValueChange={setOutcome}>
                <SelectTrigger id="al-outcome" className="w-48">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All</SelectItem>
                  <SelectItem value="success">Signed in</SelectItem>
                  <SelectItem value="bad_credentials">Wrong password</SelectItem>
                  <SelectItem value="locked">Locked out</SelectItem>
                  <SelectItem value="inactive">Not active</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </CardHeader>
          <CardContent>
            {logins.isLoading ? (
              <TableSkeleton rows={8} columns={4} />
            ) : logins.isError ? (
              <ErrorState
                message="Could not load sign-in attempts."
                onRetry={() => logins.refetch()}
              />
            ) : loginRows.length === 0 ? (
              <EmptyState
                title="Nothing recorded"
                description="No sign-in attempt matches this filter."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-40">When</TableHead>
                      <TableHead>Username</TableHead>
                      <TableHead className="w-36">Outcome</TableHead>
                      <TableHead className="w-32">From</TableHead>
                      <TableHead>Browser</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {loginRows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell className="tabular-figures text-muted-foreground">
                          {when(row.occurred_at)}
                        </TableCell>
                        <TableCell className="font-medium">
                          {row.username}
                          {row.user === null ? (
                            <Badge variant="outline" className="ms-2">
                              No such account
                            </Badge>
                          ) : null}
                        </TableCell>
                        <TableCell>
                          <Badge
                            variant={row.succeeded ? "default" : "destructive"}
                          >
                            {row.outcome_display}
                          </Badge>
                        </TableCell>
                        <TableCell className="tabular-figures text-muted-foreground">
                          {row.ip_address ?? "—"}
                        </TableCell>
                        <TableCell className="max-w-xs truncate text-xs text-muted-foreground">
                          {row.user_agent || "—"}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Who was given what</CardTitle>
          </CardHeader>
          <CardContent>
            {audit.isLoading ? (
              <TableSkeleton rows={6} columns={3} />
            ) : audit.isError ? (
              <ErrorState
                message="Could not load the audit log."
                onRetry={() => audit.refetch()}
              />
            ) : auditRows.length === 0 ? (
              <EmptyState
                title="Nothing yet"
                description="Changes to accounts and roles appear here."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-40">When</TableHead>
                      <TableHead className="w-44">Action</TableHead>
                      <TableHead>What happened</TableHead>
                      <TableHead className="w-40">By</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {auditRows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell className="tabular-figures text-muted-foreground">
                          {when(row.occurred_at)}
                        </TableCell>
                        <TableCell>
                          <Badge variant="secondary">{row.action_display}</Badge>
                        </TableCell>
                        <TableCell>{row.summary}</TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.actor_label || "—"}
                          {row.ip_address ? (
                            <div className="text-xs tabular-figures">
                              {row.ip_address}
                            </div>
                          ) : null}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
            <p className="mt-2 text-xs text-muted-foreground">
              This log records changes to who can do what. What each person did
              with those rights is on the records themselves — a payment knows
              who took it, a journal entry knows who posted it.
            </p>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
