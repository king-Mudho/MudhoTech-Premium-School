"use client";

/**
 * The visitor book.
 *
 * ★ Real timestamps. Legacy stored `in_time` and `out_time` as `varchar(20)`,
 * so nothing could compute how long a visitor stayed, sort by arrival, or
 * answer "who is still in the building?" — the one question a visitor book
 * exists to answer.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, LogIn, LogOut } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
import { ApiError } from "@/services/client";
import { helpdeskService } from "@/services/helpdesk";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function VisitorsPage() {
  const queryClient = useQueryClient();

  const [onSiteOnly, setOnSiteOnly] = useState("true");
  const [name, setName] = useState("");
  const [purposeId, setPurposeId] = useState("");
  const [visiting, setVisiting] = useState("");
  const [contact, setContact] = useState("");
  const [idProof, setIdProof] = useState("");
  const [people, setPeople] = useState("1");

  const purposes = useQuery({
    queryKey: ["helpdesk", "visit-purposes"],
    queryFn: () =>
      helpdeskService.listVisitPurposes({ is_active: true, page_size: 100 }),
  });

  const filters = {
    on_site: onSiteOnly === "all" ? undefined : onSiteOnly,
    page_size: 50,
  };

  const visitors = useQuery({
    queryKey: ["helpdesk", "visitors", filters],
    queryFn: () => helpdeskService.listVisitors(filters),
  });

  const signIn = useMutation({
    mutationFn: () =>
      helpdeskService.signIn({
        name,
        purpose: Number(purposeId),
        visiting: visiting || undefined,
        contact: contact || undefined,
        id_proof: idProof || undefined,
        number_of_people: Number(people) || 1,
      }),
    onSuccess: (visit) => {
      toast.success(`${visit.name} signed in.`);
      setName("");
      setVisiting("");
      setContact("");
      setIdProof("");
      void queryClient.invalidateQueries({ queryKey: ["helpdesk"] });
    },
    onError: (error) => toast.error(message(error, "Could not sign them in.")),
  });

  const signOut = useMutation({
    mutationFn: (id: number) => helpdeskService.signOut(id),
    onSuccess: (visit) => {
      toast.success(`${visit.name} signed out after ${visit.minutes_on_site} min.`);
      void queryClient.invalidateQueries({ queryKey: ["helpdesk"] });
    },
    onError: (error) => toast.error(message(error, "Could not sign them out.")),
  });

  const rows = visitors.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Visitor Book"
        description="Signed in and out at real times, so a stay can be measured."
        crumbs={[{ label: "Help Desk" }, { label: "Visitor Book" }]}
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardContent className="space-y-4 pt-6">
            <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-2">
                <Label htmlFor="vb-filter">Show</Label>
                <Select value={onSiteOnly} onValueChange={setOnSiteOnly}>
                  <SelectTrigger id="vb-filter" className="w-44">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="true">On site now</SelectItem>
                    <SelectItem value="false">Signed out</SelectItem>
                    <SelectItem value="all">All</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <Button variant="outline" asChild>
                <a href={helpdeskService.onSiteCsvUrl()}>
                  <Download className="size-4" aria-hidden /> Export on site
                </a>
              </Button>
            </div>

            {visitors.isLoading ? (
              <TableSkeleton rows={8} columns={6} />
            ) : visitors.isError ? (
              <ErrorState
                message="Could not load the visitor book."
                onRetry={() => visitors.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="No visitors"
                description="Nothing matches this filter."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Visitor</TableHead>
                      <TableHead className="w-36">Purpose</TableHead>
                      <TableHead className="w-36">Visiting</TableHead>
                      <TableHead className="w-44">Signed in</TableHead>
                      <TableHead className="w-28 text-end">Stay</TableHead>
                      <TableHead className="w-12" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell>
                          {row.name}
                          {row.number_of_people > 1 ? (
                            <span className="ms-2 text-xs text-muted-foreground">
                              +{row.number_of_people - 1}
                            </span>
                          ) : null}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.purpose_name}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.visiting || "—"}
                        </TableCell>
                        <TableCell className="tabular-figures text-muted-foreground">
                          {new Date(row.signed_in_at).toLocaleString()}
                        </TableCell>
                        <TableCell className="text-end">
                          {row.is_on_site ? (
                            <Badge variant="outline">on site</Badge>
                          ) : (
                            <span className="tabular-figures text-muted-foreground">
                              {row.minutes_on_site} min
                            </span>
                          )}
                        </TableCell>
                        <TableCell>
                          {row.is_on_site ? (
                            <PermissionGate
                              module="helpdesk.visitor"
                              action="change"
                            >
                              <Button
                                variant="ghost"
                                size="icon"
                                aria-label={`Sign ${row.name} out`}
                                onClick={() => signOut.mutate(row.id)}
                                disabled={signOut.isPending}
                              >
                                <LogOut className="size-4" aria-hidden />
                              </Button>
                            </PermissionGate>
                          ) : null}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>

        <PermissionGate
          module="helpdesk.visitor"
          action="add"
          fallback={
            <Card>
              <CardContent className="pt-6 text-sm text-muted-foreground">
                You can view the visitor book but not sign anyone in.
              </CardContent>
            </Card>
          }
        >
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Sign a visitor in</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="vb-name">Name</Label>
                <Input
                  id="vb-name"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="vb-purpose">Purpose</Label>
                <Select value={purposeId} onValueChange={setPurposeId}>
                  <SelectTrigger id="vb-purpose">
                    <SelectValue placeholder="Choose a purpose" />
                  </SelectTrigger>
                  <SelectContent>
                    {purposes.data?.results.map((item) => (
                      <SelectItem key={item.id} value={String(item.id)}>
                        {item.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="vb-visiting">Visiting</Label>
                <Input
                  id="vb-visiting"
                  value={visiting}
                  onChange={(event) => setVisiting(event.target.value)}
                  placeholder="Who or what they came to see"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="vb-contact">Contact</Label>
                <Input
                  id="vb-contact"
                  value={contact}
                  onChange={(event) => setContact(event.target.value)}
                  placeholder="+263 77 123 4567"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-2">
                  <Label htmlFor="vb-id">ID shown</Label>
                  <Input
                    id="vb-id"
                    value={idProof}
                    onChange={(event) => setIdProof(event.target.value)}
                    placeholder="Optional"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="vb-people">People</Label>
                  <Input
                    id="vb-people"
                    type="number"
                    min={1}
                    value={people}
                    onChange={(event) => setPeople(event.target.value)}
                  />
                </div>
              </div>
              <Button
                className="w-full"
                onClick={() => signIn.mutate()}
                disabled={name.trim() === "" || purposeId === "" || signIn.isPending}
              >
                <LogIn className="size-4" aria-hidden /> Sign in
              </Button>
              <p className="text-xs text-muted-foreground">
                The time is recorded automatically, so the stay can be measured.
              </p>
            </CardContent>
          </Card>
        </PermissionGate>
      </div>
    </>
  );
}
