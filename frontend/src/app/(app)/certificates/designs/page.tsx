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
import { ArrowUpCircle, PencilRuler, Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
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
import { DesignPicker } from "@/features/certificates/design-picker";
import { DesignReview } from "@/features/certificates/design-review";
import { useAuth } from "@/providers/auth-provider";
import { certificatesService } from "@/services/certificates";
import { ApiError } from "@/services/client";
import { AUDIENCES, type Audience, type CertificateTemplate, type IdCardTemplate } from "@/types/certificates";

function designLabel(key: string) {
  return key.split("-").map((part) => part[0].toUpperCase() + part.slice(1)).join(" ");
}

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function DesignsPage() {
  const queryClient = useQueryClient();
  const { can } = useAuth();

  const [name, setName] = useState("");
  const [layoutVersion, setLayoutVersion] = useState("");
  const [audience, setAudience] = useState<Audience>("learner");
  const [body, setBody] = useState("");
  const [certificateHeader, setCertificateHeader] = useState("");
  const [certificateFooter, setCertificateFooter] = useState("");
  const [design, setDesign] = useState("");
  const [designTitle, setDesignTitle] = useState("");
  const [defaultWording, setDefaultWording] = useState("");
  const [defaultTitle, setDefaultTitle] = useState("");
  const [cardDesign, setCardDesign] = useState("");
  const [cardLayoutVersion, setCardLayoutVersion] = useState("");

  const [cardName, setCardName] = useState("");
  const [cardTitle, setCardTitle] = useState("");
  const [cardAudience, setCardAudience] = useState<Audience>("learner");
  const [validMonths, setValidMonths] = useState("12");
  const [cardColour, setCardColour] = useState("#0466c1");
  const [fields, setFields] = useState<string[]>(["name", "admission_no"]);

  const designs = useQuery({
    queryKey: ["certificates", "designs"],
    queryFn: () => certificatesService.listDesigns({ page_size: 100 }),
  });

  const cardDesigns = useQuery({
    queryKey: ["certificates", "id-card-designs"],
    queryFn: () => certificatesService.listIdCardDesigns({ page_size: 100 }),
  });

  const layouts = useQuery({
    queryKey: ["certificates", "layouts", false, "certificate"],
    queryFn: () => certificatesService.listLayouts({ page_size: 100, is_archived: false, kind: "certificate" }),
  });
  const cardLayouts = useQuery({
    queryKey: ["certificates", "layouts", false, "id_card"],
    queryFn: () => certificatesService.listLayouts({ page_size: 100, is_archived: false, kind: "id_card" }),
  });

  const moveToLatest = useMutation({
    mutationFn: ({ id, version, card }: { id: number; version: number; card?: boolean }): Promise<CertificateTemplate | IdCardTemplate> =>
      card
        ? certificatesService.updateIdCardDesign(id, { layout_version: version })
        : certificatesService.updateDesign(id, { layout_version: version }),
    onSuccess: (design) => {
      toast.success(`${design.name} now uses version ${design.layout?.version}. It needs approving again before it issues.`);
      void queryClient.invalidateQueries({ queryKey: ["certificates"] });
    },
    onError: (error) => toast.error(message(error, "Could not move that template to the newer version.")),
  });

  const designMetadata = useQuery({ queryKey: ["certificates", "design-metadata"], queryFn: certificatesService.designMetadata });
  const cardMetadata = useQuery({ queryKey: ["certificates", "card-metadata"], queryFn: certificatesService.idCardMetadata });

  const createDesign = useMutation({
    mutationFn: () =>
      certificatesService.createDesign({
        name, audience, body, center_header: certificateHeader, center_footer: certificateFooter,
        design: layoutVersion ? "" : design,
        design_title: design || layoutVersion ? designTitle : "",
        layout_version: layoutVersion ? Number(layoutVersion) : null,
      }),
    onSuccess: (design) => {
      toast.success(`${design.name} added as a draft. Submit it for review before issuing.`);
      setName("");
      setBody("");
      setCertificateHeader("");
      setCertificateFooter("");
      setDesign("");
      setLayoutVersion("");
      setDesignTitle("");
      setDefaultTitle("");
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
        visible_fields: cardLayoutVersion ? [] : fields,
        header_colour: cardColour,
        valid_months: Number(validMonths),
        design: cardLayoutVersion ? "" : cardDesign,
        layout_version: cardLayoutVersion ? Number(cardLayoutVersion) : null,
      }),
    onSuccess: (design) => {
      toast.success(`${design.name} added as a draft. Submit it for review before issuing.`);
      setCardName("");
      setCardTitle("");
      setCardDesign("");
      setCardLayoutVersion("");
      void queryClient.invalidateQueries({ queryKey: ["certificates"] });
    },
    onError: (error) => toast.error(message(error, "Could not save that design.")),
  });

  const rows = designs.data?.results ?? [];
  const cardRows = cardDesigns.data?.results ?? [];
  const tokens = designMetadata.data?.[audience] ?? {};
  const availableFields = cardMetadata.data ?? {};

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
                        <TableHead className="w-36">Review</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {rows.map((row) => (
                        <TableRow key={row.id}>
                          <TableCell className="font-medium">
                            {row.name}
                            {row.design ? <span className="ms-2 text-xs font-normal text-muted-foreground">· {designLabel(row.design)} design</span> : null}
                            {row.layout ? (
                              <span className="ms-2 text-xs font-normal text-muted-foreground">
                                · <Link className="hover:underline" href={`/certificates/layouts/${row.layout.id}`}>{row.layout.name}</Link> v{row.layout.version}
                                {row.layout.latest_version > row.layout.version && can("certificates.template", "change") ? (
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    className="ms-1 h-6 px-1.5 text-xs"
                                    disabled={moveToLatest.isPending}
                                    onClick={() => moveToLatest.mutate({ id: row.id, version: row.layout!.latest_version_id })}
                                    title="Documents already issued keep their artwork"
                                  >
                                    <ArrowUpCircle className="size-3.5" aria-hidden /> Use v{row.layout.latest_version}
                                  </Button>
                                ) : null}
                              </span>
                            ) : null}
                          </TableCell>
                          <TableCell className="text-muted-foreground">
                            {row.audience_display}
                          </TableCell>
                          <TableCell className="text-end tabular-figures">
                            {row.issue_count}
                          </TableCell>
                          <TableCell>
                            <DesignReview design={row} kind="designs" module="certificates.template" />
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
              {cardDesigns.isLoading ? (
                <TableSkeleton rows={3} columns={4} />
              ) : cardDesigns.isError ? (
                <ErrorState message="Could not load ID card designs." onRetry={() => cardDesigns.refetch()} />
              ) : cardRows.length === 0 ? (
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
                        <TableHead className="w-36">Review</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {cardRows.map((row) => (
                        <TableRow key={row.id}>
                          <TableCell className="font-medium">
                            {row.name}
                            {row.design ? <span className="ms-2 text-xs font-normal text-muted-foreground">· {designLabel(row.design)} design</span> : null}
                            {row.layout ? (
                              <span className="ms-2 text-xs font-normal text-muted-foreground">
                                · <Link className="hover:underline" href={`/certificates/layouts/${row.layout.id}`}>{row.layout.name}</Link> v{row.layout.version}
                                {row.layout.latest_version > row.layout.version && can("certificates.id_card_template", "change") ? (
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    className="ms-1 h-6 px-1.5 text-xs"
                                    disabled={moveToLatest.isPending}
                                    onClick={() => moveToLatest.mutate({ id: row.id, version: row.layout!.latest_version_id, card: true })}
                                    title="Cards already issued keep their artwork"
                                  >
                                    <ArrowUpCircle className="size-3.5" aria-hidden /> Use v{row.layout.latest_version}
                                  </Button>
                                ) : null}
                              </span>
                            ) : null}
                          </TableCell>
                          <TableCell className="text-muted-foreground">
                            {row.audience_display}
                          </TableCell>
                          <TableCell className="text-xs text-muted-foreground">
                            {row.layout ? "As laid out" : row.visible_fields.join(", ") || "—"}
                          </TableCell>
                          <TableCell className="text-end tabular-figures text-muted-foreground">
                            {row.valid_months}m
                          </TableCell>
                          <TableCell>
                            <DesignReview design={row} kind="id-card-designs" module="certificates.id_card_template" />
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

        <div className="space-y-6">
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
                  <Label htmlFor="dg-layout">Layout from the template editor</Label>
                  <Select value={layoutVersion || "none"} onValueChange={(value) => {
                    const v = value === "none" ? "" : value;
                    setLayoutVersion(v);
                    if (v) setDesign("");
                  }}>
                    <SelectTrigger id="dg-layout">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="none">None: use a pack design or the plain layout</SelectItem>
                      {(layouts.data?.results ?? []).filter((l) => l.latest).map((l) => (
                        <SelectItem key={l.id} value={String(l.latest!.id)}>
                          {l.name} (version {l.latest!.number})
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <p className="text-xs text-muted-foreground">
                    <Link href="/certificates/layouts" className="inline-flex items-center gap-1 text-primary hover:underline">
                      <PencilRuler className="size-3" aria-hidden /> Open the template editor
                    </Link>
                  </p>
                </div>
                {!layoutVersion ? (
                <div className="space-y-2">
                  <Label>Print design</Label>
                  <DesignPicker
                    kind="certificate"
                    idPrefix="dg-design"
                    value={design}
                    onChange={(key, picked) => {
                      setDesign(key);
                      setDefaultWording(picked?.default_wording ?? "");
                      // Follow the design's own title unless one was typed in.
                      if (!designTitle || designTitle === defaultTitle) setDesignTitle(picked?.title ?? "");
                      setDefaultTitle(picked?.title ?? "");
                    }}
                  />
                </div>
                ) : null}
                {design || layoutVersion ? (
                  <div className="space-y-2">
                    <Label htmlFor="dg-design-title">Title printed on the certificate</Label>
                    <Input id="dg-design-title" maxLength={60} value={designTitle} onChange={(event) => setDesignTitle(event.target.value)} />
                  </div>
                ) : null}
                <div className="space-y-2">
                  <Label htmlFor="dg-body">Wording{design || layoutVersion ? " (optional)" : ""}</Label>
                  <Textarea
                    id="dg-body"
                    rows={5}
                    value={body}
                    onChange={(event) => setBody(event.target.value)}
                    placeholder={design ? defaultWording : "This is to certify that [name]…"}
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
                {layoutVersion ? (
                  <p className="text-xs text-muted-foreground">The layout decides where the recipient&apos;s name, the title, this wording, the school details, the date, the serial and the verification code print. The title defaults to the template&apos;s name.</p>
                ) : design ? (
                  <p className="text-xs text-muted-foreground">The recipient&apos;s name, the school name and motto, the award date, a serial and a verification QR code are added when issued. Leave the wording empty to use the design&apos;s own.</p>
                ) : <>
                <div className="space-y-2"><Label htmlFor="dg-header">Heading (optional)</Label><Input id="dg-header" maxLength={150} value={certificateHeader} onChange={(event) => setCertificateHeader(event.target.value)} placeholder="School or programme name" /></div>
                <div className="space-y-2"><Label htmlFor="dg-footer">Footer (optional)</Label><Input id="dg-footer" maxLength={150} value={certificateFooter} onChange={(event) => setCertificateFooter(event.target.value)} placeholder="Presented by the school" /></div>
                <div className="border-2 border-[#0466c1] bg-white p-2 text-center text-slate-900" aria-label="Certificate layout preview">
                  <div className="border border-slate-300 px-3 py-5">
                    {certificateHeader ? <p className="mb-2 break-words text-xs font-semibold">{certificateHeader}</p> : null}
                    <p className="text-[10px] font-bold uppercase tracking-widest text-[#0466c1]">Certificate</p>
                    <p className="mt-2 font-semibold">{name || "Certificate title"}</p>
                    <p className="mt-4 whitespace-pre-wrap break-words text-xs leading-relaxed">{body || "Certificate wording will appear here."}</p>
                    {certificateFooter ? <p className="mt-4 break-words text-xs">{certificateFooter}</p> : null}
                  </div>
                </div>
                <p className="text-xs text-muted-foreground">Placeholders in the wording are filled with the recipient&apos;s details when issued. Heading and footer are printed as entered.</p>
                </>}
                <Button
                  className="w-full"
                  onClick={() => createDesign.mutate()}
                  disabled={
                    name.trim() === "" || (!design && !layoutVersion && body.trim() === "") || createDesign.isPending
                  }
                >
                  <Plus className="size-4" aria-hidden /> Add design
                </Button>
              </CardContent>
            </Card>

        </PermissionGate>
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
                      onValueChange={(value) => { setCardAudience(value as Audience); setCardDesign(""); setFields(value === "staff" ? ["name", "employee_id"] : ["name", "admission_no"]); }}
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
                    <Label htmlFor="cd-layout">Layout from the template editor</Label>
                    <Select
                      value={cardLayoutVersion || "none"}
                      onValueChange={(value) => {
                        const v = value === "none" ? "" : value;
                        setCardLayoutVersion(v);
                        if (v) setCardDesign("");
                      }}
                    >
                      <SelectTrigger id="cd-layout">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="none">None: use a pack design or the plain card</SelectItem>
                        {(cardLayouts.data?.results ?? []).filter((l) => l.latest).map((l) => (
                          <SelectItem key={l.id} value={String(l.latest!.id)}>
                            {l.name} (version {l.latest!.number})
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    {cardLayoutVersion ? (
                      <p className="text-xs text-muted-foreground">The layout decides what prints on the front and back. It can print only the card fields offered in the editor; home address, birth date, medical and guardian details are never available.</p>
                    ) : null}
                  </div>
                  {cardLayoutVersion ? null : <>
                  <div className="space-y-2">
                    <Label>Print design</Label>
                    <DesignPicker kind="id_card" idPrefix="cd-design" audience={cardAudience} value={cardDesign} onChange={(key) => setCardDesign(key)} />
                    {cardDesign ? (
                      <p className="text-xs text-muted-foreground">Prints the photo, name, class or role, card number, expiry and a verification QR code. Home address, birth date, medical and guardian details are never printed on a designed card.</p>
                    ) : null}
                  </div>
                  {cardDesign ? null : <>
                  <div className="space-y-2">
                    <Label htmlFor="cd-colour">Header colour</Label>
                    <Input id="cd-colour" type="color" value={cardColour} onChange={(event) => setCardColour(event.target.value)} className="h-10 w-20 p-1" />
                  </div>
                  <div className="overflow-hidden rounded-lg border bg-white text-slate-900" aria-label="ID card layout preview">
                    <div className="px-3 py-2 text-sm font-semibold text-white" style={{ backgroundColor: cardColour }}>{cardTitle || "Identity card"}</div>
                    <div className="space-y-1 p-3 text-xs">
                      {fields.map((field) => <p key={field}>{availableFields[field] ?? field}: <span className="text-slate-500">Example</span></p>)}
                      <div className="mt-2 flex flex-wrap justify-between gap-1 border-t pt-1 text-[9px] text-slate-500"><span>Issued: YYYY-MM-DD</span><span>Valid until: YYYY-MM-DD</span><span>Serial</span></div>
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground">Check the print preview when using many fields or long values; the card is sized for 85.6 × 53.98 mm.</p>
                  </>}
                  </>}
                  {cardLayoutVersion ? null : (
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
                      Select the information to include on the card.
                    </p>
                  </div>
                  )}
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
                    disabled={cardName.trim() === "" || !Number.isInteger(Number(validMonths)) || Number(validMonths) < 1 || Number(validMonths) > 32767 || createCard.isPending}
                  >
                    <Plus className="size-4" aria-hidden /> Add ID card design
                  </Button>
                </CardContent>
              </Card>
            </PermissionGate>
        </div>
      </div>
    </>
  );
}
