"use client";

/**
 * Pages on the public site.
 *
 * ★ Publishing here actually means something. Legacy's public reader —
 * `Cms_page_model::getBySlug()` — never filtered on `publish`, so a draft was
 * served to anyone who knew or guessed its slug.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, EyeOff, Home, Plus } from "lucide-react";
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
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/services/client";
import { websiteService } from "@/services/website";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

function slugify(value: string) {
  return value
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9\s-]/g, "")
    .replace(/\s+/g, "-")
    .replace(/-+/g, "-");
}

export default function WebsitePagesPage() {
  const queryClient = useQueryClient();

  const [title, setTitle] = useState("");
  const [slug, setSlug] = useState("");
  const [body, setBody] = useState("");

  const pages = useQuery({
    queryKey: ["website", "pages"],
    queryFn: () => websiteService.listPages({ page_size: 100 }),
  });

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["website"] });
  }

  const create = useMutation({
    mutationFn: () =>
      websiteService.createPage({
        title,
        slug: slug || slugify(title),
        body,
      }),
    onSuccess: (page) => {
      toast.success(`"${page.title}" created as a draft.`);
      setTitle("");
      setSlug("");
      setBody("");
      refresh();
    },
    onError: (error) => toast.error(message(error, "Could not create that page.")),
  });

  const publish = useMutation({
    mutationFn: ({ id, live }: { id: number; live: boolean }) =>
      live ? websiteService.unpublishPage(id) : websiteService.publishPage(id),
    onSuccess: (page) => {
      toast.success(
        page.is_live ? `"${page.title}" is now public.` : `"${page.title}" taken down.`
      );
      refresh();
    },
    onError: (error) => toast.error(message(error, "Could not change that.")),
  });

  const setHome = useMutation({
    mutationFn: (id: number) => websiteService.setHomePage(id),
    onSuccess: () => {
      toast.success("Home page set.");
      refresh();
    },
    onError: (error) => toast.error(message(error, "Could not set that.")),
  });

  const rows = pages.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Website Pages"
        description="What the public can read, and what is still a draft."
        crumbs={[{ label: "Website" }, { label: "Pages" }]}
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardContent className="pt-6">
            {pages.isLoading ? (
              <TableSkeleton rows={6} columns={4} />
            ) : pages.isError ? (
              <ErrorState
                message="Could not load pages."
                onRetry={() => pages.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="No pages yet"
                description="Create one, then publish it when it is ready."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Page</TableHead>
                      <TableHead className="w-32">Status</TableHead>
                      <TableHead className="w-32">Live from</TableHead>
                      <TableHead className="w-40" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell>
                          <div className="font-medium">
                            {row.title}
                            {row.is_home ? (
                              <Badge variant="secondary" className="ms-2">
                                Home
                              </Badge>
                            ) : null}
                          </div>
                          <p className="text-xs text-muted-foreground">
                            /{row.slug}
                          </p>
                        </TableCell>
                        <TableCell>
                          <Badge
                            variant={row.is_live ? "default" : "outline"}
                          >
                            {row.is_live ? "Public" : row.state_display}
                          </Badge>
                        </TableCell>
                        <TableCell className="tabular-figures text-xs text-muted-foreground">
                          {row.publish_from}
                          {row.publish_until ? (
                            <div>until {row.publish_until}</div>
                          ) : null}
                        </TableCell>
                        <TableCell>
                          <PermissionGate module="website.page" action="approve">
                            <div className="flex gap-1">
                              <Button
                                variant="ghost"
                                size="sm"
                                disabled={publish.isPending}
                                onClick={() =>
                                  publish.mutate({
                                    id: row.id,
                                    live: row.state === "published",
                                  })
                                }
                              >
                                {row.state === "published" ? (
                                  <EyeOff className="size-4" aria-hidden />
                                ) : (
                                  <Eye className="size-4" aria-hidden />
                                )}
                                <span className="sr-only">
                                  {row.state === "published"
                                    ? "Take down"
                                    : "Publish"}
                                </span>
                              </Button>
                              {row.is_home ? null : (
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  disabled={setHome.isPending}
                                  onClick={() => setHome.mutate(row.id)}
                                >
                                  <Home className="size-4" aria-hidden />
                                  <span className="sr-only">
                                    Make {row.title} the home page
                                  </span>
                                </Button>
                              )}
                            </div>
                          </PermissionGate>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
            <p className="mt-2 text-xs text-muted-foreground">
              A draft is never served to the public, and exactly one page can be
              the home page.
            </p>
          </CardContent>
        </Card>

        <PermissionGate module="website.page" action="add">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">New page</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="wp-title">Title</Label>
                <Input
                  id="wp-title"
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="wp-slug">Address</Label>
                <Input
                  id="wp-slug"
                  placeholder={slugify(title) || "about-us"}
                  value={slug}
                  onChange={(event) => setSlug(event.target.value)}
                />
                <p className="text-xs text-muted-foreground">
                  Must be unique — one address, one page.
                </p>
              </div>
              <div className="space-y-2">
                <Label htmlFor="wp-body">Content</Label>
                <Textarea
                  id="wp-body"
                  rows={8}
                  value={body}
                  onChange={(event) => setBody(event.target.value)}
                />
              </div>
              <Button
                className="w-full"
                disabled={title.trim() === "" || create.isPending}
                onClick={() => create.mutate()}
              >
                <Plus className="size-4" aria-hidden /> Create as draft
              </Button>
            </CardContent>
          </Card>
        </PermissionGate>
      </div>
    </>
  );
}
