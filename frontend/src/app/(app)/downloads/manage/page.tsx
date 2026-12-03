"use client";

/**
 * Sharing a file, and withdrawing one.
 *
 * ★ Who may see a file is chosen explicitly — everyone signed in, named roles,
 * or named class-sections. Legacy offered a single checkbox that posted the
 * string `Yes` into a `varchar(10)` which the model then compared against
 * `yes`; it matched only because MySQL's default collation is
 * case-insensitive.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Download as DownloadIcon, Plus, Upload } from "lucide-react";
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
import { academicsService } from "@/services/academics";
import { ApiError, api } from "@/services/client";
import { downloadsService } from "@/services/downloads";
import type { Paginated, RoleSummary } from "@/types/api";
import {
  ALLOWED_EXTENSIONS,
  MAX_UPLOAD_BYTES,
  VISIBILITIES,
  formatBytes,
  type Visibility,
} from "@/types/downloads";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function ManageDownloadsPage() {
  const queryClient = useQueryClient();

  const [title, setTitle] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [visibility, setVisibility] = useState<Visibility>("roles");
  const [roleIds, setRoleIds] = useState<number[]>([]);
  const [sectionIds, setSectionIds] = useState<number[]>([]);
  const [note, setNote] = useState("");
  const [availableFrom, setAvailableFrom] = useState("");
  const [availableUntil, setAvailableUntil] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [fileInputVersion, setFileInputVersion] = useState(0);
  const [newCategory, setNewCategory] = useState("");

  const categories = useQuery({
    queryKey: ["downloads", "categories"],
    queryFn: () => downloadsService.listCategories({ page_size: 100 }),
  });

  const roles = useQuery({
    queryKey: ["auth", "roles"],
    queryFn: () =>
      api.get<Paginated<RoleSummary>>("/auth/roles/", {
        params: { page_size: 100 },
      }),
  });

  const sections = useQuery({
    queryKey: ["academics", "class-sections", { active: true }],
    queryFn: () =>
      academicsService.listClassSections({ is_active: true, page_size: 200 }),
  });

  const files = useQuery({
    queryKey: ["downloads", "files", "manage"],
    queryFn: () => downloadsService.listFiles({ page_size: 100 }),
  });

  const share = useMutation({
    mutationFn: () => {
      if (!file) throw new ApiError(400, null, "Choose a file first.");
      return downloadsService.share({
        title,
        category: Number(categoryId),
        file,
        visibility,
        roles: visibility === "roles" ? roleIds : [],
        classSections: visibility === "classes" ? sectionIds : [],
        note: note || undefined,
        availableFrom: availableFrom || undefined,
        availableUntil: availableUntil || undefined,
      });
    },
    onSuccess: (shared) => {
      toast.success(`${shared.title} shared.`);
      setTitle("");
      setNote("");
      setFile(null);
      setFileInputVersion((version) => version + 1);
      setRoleIds([]);
      setSectionIds([]);
      void queryClient.invalidateQueries({ queryKey: ["downloads"] });
    },
    onError: (error) => toast.error(message(error, "Could not share that file.")),
  });

  const withdraw = useMutation({
    mutationFn: (id: number) => downloadsService.withdraw(id),
    onSuccess: (withdrawn) => {
      toast.success(`${withdrawn.title} withdrawn.`);
      void queryClient.invalidateQueries({ queryKey: ["downloads"] });
    },
    onError: (error) => toast.error(message(error, "Could not withdraw that.")),
  });

  const addCategory = useMutation({
    mutationFn: () =>
      downloadsService.createCategory({
        name: newCategory,
        sequence: (categories.data?.count ?? 0) + 1,
      }),
    onSuccess: (category) => {
      toast.success(`${category.name} added.`);
      setNewCategory("");
      void queryClient.invalidateQueries({ queryKey: ["downloads", "categories"] });
    },
    onError: (error) => toast.error(message(error, "Could not add that category.")),
  });

  const oversized = file !== null && file.size > MAX_UPLOAD_BYTES;
  const canShare =
    title.trim() !== "" &&
    categoryId !== "" &&
    file !== null &&
    !oversized &&
    (visibility !== "roles" || roleIds.length > 0) &&
    (visibility !== "classes" || sectionIds.length > 0);

  function toggle(list: number[], id: number, set: (next: number[]) => void) {
    set(list.includes(id) ? list.filter((item) => item !== id) : [...list, id]);
  }

  const rows = files.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Manage Downloads"
        description="Share a file, and choose exactly who may take it."
        crumbs={[{ label: "Download Center" }, { label: "Manage" }]}
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_24rem]">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Shared files</CardTitle>
          </CardHeader>
          <CardContent>
            {files.isLoading ? (
              <TableSkeleton rows={8} columns={5} />
            ) : files.isError ? (
              <ErrorState
                message="Could not load the file list."
                onRetry={() => files.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="Nothing shared yet"
                description="Upload a file to start the download centre."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>File</TableHead>
                      <TableHead className="w-52">Shared with</TableHead>
                      <TableHead className="w-20 text-end">Fetches</TableHead>
                      <TableHead className="w-24">Status</TableHead>
                      <TableHead className="w-28" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell>
                          <div className="font-medium">{row.title}</div>
                          <p className="text-xs text-muted-foreground">
                            {row.category_name} · {row.original_name} ·{" "}
                            {formatBytes(row.size_bytes)}
                          </p>
                        </TableCell>
                        <TableCell className="text-xs text-muted-foreground">
                          {row.visibility === "everyone"
                            ? "Everyone signed in"
                            : row.visibility === "roles"
                              ? row.shared_with_roles.join(", ") || "—"
                              : row.shared_with_class_sections.join(", ") || "—"}
                        </TableCell>
                        <TableCell className="text-end tabular-figures">
                          {row.download_count}
                        </TableCell>
                        <TableCell>
                          <Badge
                            variant={row.is_available ? "outline" : "secondary"}
                          >
                            {row.is_available
                              ? "Offered"
                              : row.is_active
                                ? "Out of date range"
                                : "Withdrawn"}
                          </Badge>
                        </TableCell>
                        <TableCell>
                          <div className="flex gap-1">
                            <Button variant="ghost" size="sm" asChild>
                              <a href={downloadsService.fetchUrl(row.id)}>
                                <DownloadIcon className="size-4" aria-hidden />
                                <span className="sr-only">Get {row.title}</span>
                              </a>
                            </Button>
                            {row.is_active ? (
                              <PermissionGate
                                module="downloads.content"
                                action="change"
                              >
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  disabled={withdraw.isPending}
                                  onClick={() => withdraw.mutate(row.id)}
                                >
                                  <Ban className="size-4" aria-hidden />
                                  <span className="sr-only">
                                    Withdraw {row.title}
                                  </span>
                                </Button>
                              </PermissionGate>
                            ) : null}
                          </div>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="space-y-6">
          <PermissionGate module="downloads.content" action="add">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Share a file</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="dl-title">Title</Label>
                  <Input
                    id="dl-title"
                    value={title}
                    onChange={(event) => setTitle(event.target.value)}
                  />
                </div>

                <div className="space-y-2">
                  <Label htmlFor="dl-cat">Category</Label>
                  <Select value={categoryId} onValueChange={setCategoryId}>
                    <SelectTrigger id="dl-cat">
                      <SelectValue placeholder="Choose one" />
                    </SelectTrigger>
                    <SelectContent>
                      {(categories.data?.results ?? []).map((category) => (
                        <SelectItem key={category.id} value={String(category.id)}>
                          {category.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>

                <div className="space-y-2">
                  <Label htmlFor="dl-file">File</Label>
                  <Input
                    key={fileInputVersion}
                    id="dl-file"
                    type="file"
                    accept={ALLOWED_EXTENSIONS.map((e) => `.${e}`).join(",")}
                    onChange={(event) =>
                      setFile(event.target.files?.[0] ?? null)
                    }
                  />
                  <p className="text-xs text-muted-foreground">
                    Up to {formatBytes(MAX_UPLOAD_BYTES)}. The server checks the
                    extension, not what the browser claims the file is.
                  </p>
                  {oversized ? (
                    <p className="text-xs text-destructive">
                      That file is {formatBytes(file.size)} — too large.
                    </p>
                  ) : null}
                </div>

                <fieldset className="space-y-2">
                  <legend className="text-sm font-medium">Shared with</legend>
                  <Select
                    value={visibility}
                    onValueChange={(value) => setVisibility(value as Visibility)}
                  >
                    <SelectTrigger>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {VISIBILITIES.map((option) => (
                        <SelectItem key={option.value} value={option.value}>
                          {option.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <p className="text-xs text-muted-foreground">
                    {VISIBILITIES.find((v) => v.value === visibility)?.hint}
                  </p>
                </fieldset>

                {visibility === "roles" ? (
                  <div className="max-h-48 space-y-2 overflow-y-auto rounded-md border p-3">
                    {(roles.data?.results ?? []).map((role) => (
                      <label
                        key={role.id}
                        className="flex items-center gap-2 text-sm"
                      >
                        <Checkbox
                          checked={roleIds.includes(role.id)}
                          onCheckedChange={() =>
                            toggle(roleIds, role.id, setRoleIds)
                          }
                        />
                        {role.name}
                      </label>
                    ))}
                  </div>
                ) : null}

                {visibility === "classes" ? (
                  <div className="max-h-48 space-y-2 overflow-y-auto rounded-md border p-3">
                    {(sections.data?.results ?? []).map((section) => (
                      <label
                        key={section.id}
                        className="flex items-center gap-2 text-sm"
                      >
                        <Checkbox
                          checked={sectionIds.includes(section.id)}
                          onCheckedChange={() =>
                            toggle(sectionIds, section.id, setSectionIds)
                          }
                        />
                        {section.label}
                      </label>
                    ))}
                  </div>
                ) : null}

                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-2">
                    <Label htmlFor="dl-from">Offer from</Label>
                    <Input
                      id="dl-from"
                      type="date"
                      value={availableFrom}
                      onChange={(event) => setAvailableFrom(event.target.value)}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="dl-until">Offer until</Label>
                    <Input
                      id="dl-until"
                      type="date"
                      value={availableUntil}
                      onChange={(event) => setAvailableUntil(event.target.value)}
                    />
                  </div>
                </div>

                <div className="space-y-2">
                  <Label htmlFor="dl-note">Note</Label>
                  <Textarea
                    id="dl-note"
                    rows={2}
                    value={note}
                    onChange={(event) => setNote(event.target.value)}
                  />
                </div>

                <Button
                  className="w-full"
                  disabled={!canShare || share.isPending}
                  onClick={() => share.mutate()}
                >
                  <Upload className="size-4" aria-hidden /> Share
                </Button>
              </CardContent>
            </Card>
          </PermissionGate>

          <PermissionGate module="downloads.content" action="add">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Categories</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <ul className="space-y-1 text-sm">
                  {(categories.data?.results ?? []).map((category) => (
                    <li
                      key={category.id}
                      className="flex items-center justify-between"
                    >
                      <span>{category.name}</span>
                      <span className="tabular-figures text-muted-foreground">
                        {category.download_count}
                      </span>
                    </li>
                  ))}
                </ul>
                <div className="flex gap-2">
                  <Input
                    aria-label="New category"
                    placeholder="New category"
                    value={newCategory}
                    onChange={(event) => setNewCategory(event.target.value)}
                  />
                  <Button
                    variant="outline"
                    disabled={!newCategory.trim() || addCategory.isPending}
                    onClick={() => addCategory.mutate()}
                  >
                    <Plus className="size-4" aria-hidden />
                    <span className="sr-only">Add category</span>
                  </Button>
                </div>
              </CardContent>
            </Card>
          </PermissionGate>
        </div>
      </div>
    </>
  );
}
