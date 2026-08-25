"use client";

/**
 * Certificate and ID-card designs.
 *
 * ★ MKS gated designing on `design_certificate` — a code whose two checks were
 * **commented out**, so it was never created and those paths ran with no gate.
 *
 * ★ Placeholders are validated: legacy accepted any `[token]` and printed
 * unknown ones literally onto the document handed to the recipient.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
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
import { Textarea } from "@/components/ui/textarea";
import { certificatesService } from "@/services/certificates";
import { ApiError } from "@/services/client";
import { AUDIENCES, type Audience } from "@/types/certificates";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function DesignsPage() {
  const queryClient = useQueryClient();

  const [name, setName] = useState("");
  const [audience, setAudience] = useState<Audience>("learner");
  const [body, setBody] = useState("");

  const [cardName, setCardName] = useState("");
  const [cardTitle, setCardTitle] = useState("");
  const [cardAudience, setCardAudience] = useState<Audience>("learner");
  const [validMonths, setValidMonths] = useState("12");
  const [fields, setFields] = useState<string[]>(["name", "admission_no"]);

  const designs = useQuery({
    queryKey: ["certificates", "designs"],
    queryFn: () => certificatesService.listDesigns({ page_size: 100 }),
  });

  const cardDesigns = useQuery({
    queryKey: ["certificates", "id-card-designs"],
    queryFn: () => certificatesService.listIdCardDesigns({ page_size: 100 }),
  });

  const createDesign = useMutation({
    mutationFn: () =>
      certificatesService.createDesign({ name, audience, body }),
    onSuccess: (design) => {
      toast.success(`${design.name} added.`);
      setName("");
      setBody("");
      void queryClient.invalidateQueries({ queryKey: ["certificates"] });
    },
    onError: (error) => toast.error(message(error, "Could not save that design.")),
  });

  const createCard = useMutation({
    mutationFn: () =>
      certificatesService.createIdCardDesign({
        name: cardName,
        title: cardTitle,
        audience: cardAudience,
        visible_fields: fields,
        valid_months: Number(validMonths) || 12,
      }),
    onSuccess: (design) => {
      toast.success(`${design.name} added.`);
      setCardName("");
      setCardTitle("");
      void queryClient.invalidateQueries({ queryKey: ["certificates"] });
    },
    onError: (error) => toast.error(message(error, "Could not save that design.")),
  });

  const rows = designs.data?.results ?? [];
  const cardRows = cardDesigns.data?.results ?? [];
  const tokens = rows[0]?.available_tokens ?? {};
  const availableFields = cardRows[0]?.available_fields ?? {};

  function toggleField(key: string) {
    setFields((current) =>
      current.includes(key)
        ? current.filter((f) => f !== key)
        : [...current, key]
    );
  }

  return (
    <>
      <PageHeader
        title="Designs"
        description="Placeholders are checked against what the system can actually fill."
        crumbs={[{ label: "Certificates" }, { label: "Designs" }]}
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Certificate designs</CardTitle>
            </CardHeader>
            <CardContent>
              {designs.isLoading ? (
                <TableSkeleton rows={5} columns={4} />
              ) : designs.isError ? (
                <ErrorState
                  message="Could not load designs."
                  onRetry={() => designs.refetch()}
                />
              ) : rows.length === 0 ? (
                <EmptyState
                  title="No designs"
                  description="Add one to start issuing certificates."
                />
              ) : (
                <div className="overflow-x-auto rounded-md border">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Name</TableHead>
                        <TableHead className="w-28">For</TableHead>
                        <TableHead className="w-24 text-end">Issued</TableHead>
                        <TableHead className="w-24">Status</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {rows.map((row) => (
                        <TableRow key={row.id}>
                          <TableCell className="font-medium">{row.name}</TableCell>
                          <TableCell className="text-muted-foreground">
                            {row.audience_display}
                          </TableCell>
                          <TableCell className="text-end tabular-figures">
                            {row.issue_count}
                          </TableCell>
                          <TableCell>
                            {row.is_active ? (
                              <Badge variant="outline">Active</Badge>
                            ) : (
                              <Badge variant="secondary">Retired</Badge>
                            )}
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
              <CardTitle className="text-base">ID card designs</CardTitle>
            </CardHeader>
            <CardContent>
              {cardRows.length === 0 ? (
                <EmptyState
                  title="No ID card designs"
                  description="Add one to start issuing cards."
                />
              ) : (
                <div className="overflow-x-auto rounded-md border">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Name</TableHead>
                        <TableHead className="w-28">For</TableHead>
                        <TableHead>Prints</TableHead>
                        <TableHead className="w-24 text-end">Valid</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {cardRows.map((row) => (
                        <TableRow key={row.id}>
                          <TableCell className="font-medium">{row.name}</TableCell>
                          <TableCell className="text-muted-foreground">
                            {row.audience_display}
                          </TableCell>
                          <TableCell className="text-xs text-muted-foreground">
                            {row.visible_fields.join(", ") || "—"}
                          </TableCell>
                          <TableCell className="text-end tabular-figures text-muted-foreground">
                            {row.valid_months}m
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        <PermissionGate
          module="certificates.template"
          action="add"
          fallback={
            <Card>
              <CardContent className="pt-6 text-sm text-muted-foreground">
                You can view designs but not change them.
              </CardContent>
            </Card>
          }
        >
          <div className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Add a certificate design</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="dg-name">Name</Label>
                  <Input
                    id="dg-name"
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                    placeholder="Transfer Certificate"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="dg-aud">For</Label>
                  <Select
                    value={audience}
                    onValueChange={(value) => setAudience(value as Audience)}
                  >
                    <SelectTrigger id="dg-aud">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {AUDIENCES.map((option) => (
                        <SelectItem key={option.value} value={option.value}>
                          {option.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="dg-body">Wording</Label>
                  <Textarea
                    id="dg-body"
                    rows={5}
                    value={body}
                    onChange={(event) => setBody(event.target.value)}
                    placeholder="This is to certify that [name]…"
                  />
                  {Object.keys(tokens).length > 0 ? (
                    <p className="text-xs text-muted-foreground">
                      Available placeholders:{" "}
                      {Object.keys(tokens)
                        .map((t) => `[${t}]`)
                        .join(" ")}
                    </p>
                  ) : null}
                </div>
                <Button
                  className="w-full"
                  onClick={() => createDesign.mutate()}
                  disabled={
                    name.trim() === "" || body.trim() === "" || createDesign.isPending
                  }
                >
                  <Plus className="size-4" aria-hidden /> Add design
                </Button>
              </CardContent>
            </Card>

            <PermissionGate module="certificates.id_card_template" action="add">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Add an ID card design</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-2">
                    <Label htmlFor="cd-name">Name</Label>
                    <Input
                      id="cd-name"
                      value={cardName}
                      onChange={(event) => setCardName(event.target.value)}
                      placeholder="Learner ID Card"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="cd-title">Card title</Label>
                    <Input
                      id="cd-title"
                      value={cardTitle}
                      onChange={(event) => setCardTitle(event.target.value)}
                      placeholder="Student Identity Card"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="cd-aud">For</Label>
                    <Select
                      value={cardAudience}
                      onValueChange={(value) => setCardAudience(value as Audience)}
                    >
                      <SelectTrigger id="cd-aud">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {AUDIENCES.map((option) => (
                          <SelectItem key={option.value} value={option.value}>
                            {option.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-2">
                    <Label>Print on the card</Label>
                    <div className="space-y-1.5">
                      {Object.entries(availableFields).map(([key, label]) => (
                        <label
                          key={key}
                          className="flex items-center gap-2 text-sm"
                        >
                          <Checkbox
                            checked={fields.includes(key)}
                            onCheckedChange={() => toggleField(key)}
                          />
                          {label}
                        </label>
                      ))}
                    </div>
                    <p className="text-xs text-muted-foreground">
                      A set, not nine boolean columns — adding a field needs no
                      migration.
                    </p>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="cd-valid">Valid for (months)</Label>
                    <Input
                      id="cd-valid"
                      type="number"
                      min={1}
                      value={validMonths}
                      onChange={(event) => setValidMonths(event.target.value)}
                    />
                  </div>
                  <Button
                    className="w-full"
                    variant="outline"
                    onClick={() => createCard.mutate()}
                    disabled={cardName.trim() === "" || createCard.isPending}
                  >
                    <Plus className="size-4" aria-hidden /> Add ID card design
                  </Button>
                </CardContent>
              </Card>
            </PermissionGate>
          </div>
        </PermissionGate>
      </div>
    </>
  );
}
