"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, Trash2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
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
import { useAuth } from "@/providers/auth-provider";
import { academicsService } from "@/services/academics";
import { ApiError } from "@/services/client";
import type { SubjectType } from "@/types/academics";

const schema = z.object({
  name: z.string().min(1, "Name is required"),
  code: z.string().optional(),
  subject_type: z.enum(["theory", "practical"]),
});

type FormValues = z.infer<typeof schema>;

export function SubjectsPanel() {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");

  const subjects = useQuery({
    queryKey: ["academics", "subjects", search],
    queryFn: () =>
      academicsService.listSubjects({ page_size: 100, search: search || undefined }),
  });

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { name: "", code: "", subject_type: "theory" },
  });

  const create = useMutation({
    mutationFn: (values: FormValues) => academicsService.createSubject(values),
    onSuccess: (subject) => {
      toast.success(`${subject.name} added.`);
      queryClient.invalidateQueries({ queryKey: ["academics"] });
      setOpen(false);
      form.reset({ name: "", code: "", subject_type: "theory" });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.isValidation && error.details) {
        for (const [field, messages] of Object.entries(error.details)) {
          if (field === "name" || field === "code") {
            form.setError(field, { message: messages[0] });
          } else {
            toast.error(messages[0]);
          }
        }
        return;
      }
      toast.error(
        error instanceof ApiError ? error.message : "Could not add the subject."
      );
    },
  });

  const remove = useMutation({
    mutationFn: (id: number) => academicsService.deleteSubject(id),
    onSuccess: () => {
      toast.success("Subject removed.");
      queryClient.invalidateQueries({ queryKey: ["academics"] });
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not remove it."
      );
    },
  });

  const canAdd = can("academics.subject", "add");
  const canDelete = can("academics.subject", "delete");

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative">
          <Search
            className="pointer-events-none absolute start-2.5 top-2.5 size-4 text-muted-foreground"
            aria-hidden
          />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search subjects"
            aria-label="Search subjects"
            className="w-64 ps-8"
          />
        </div>

        {canAdd ? (
          <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger asChild>
              <Button size="sm">
                <Plus className="size-4" aria-hidden /> Add subject
              </Button>
            </DialogTrigger>
            <DialogContent>
              <form
                onSubmit={form.handleSubmit((values) => create.mutate(values))}
                noValidate
              >
                <DialogHeader>
                  <DialogTitle>New subject</DialogTitle>
                </DialogHeader>
                <div className="space-y-4 py-4">
                  <div className="space-y-2">
                    <Label htmlFor="sub-name">Name</Label>
                    <Input id="sub-name" {...form.register("name")} />
                    {form.formState.errors.name ? (
                      <p className="text-sm text-destructive">
                        {form.formState.errors.name.message}
                      </p>
                    ) : null}
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="sub-code">Code (optional)</Label>
                    <Input id="sub-code" placeholder="MATHS" {...form.register("code")} />
                    {form.formState.errors.code ? (
                      <p className="text-sm text-destructive">
                        {form.formState.errors.code.message}
                      </p>
                    ) : null}
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="sub-type">Type</Label>
                    <Select
                      defaultValue="theory"
                      onValueChange={(v) =>
                        form.setValue("subject_type", v as SubjectType)
                      }
                    >
                      <SelectTrigger id="sub-type">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="theory">Theory</SelectItem>
                        <SelectItem value="practical">Practical</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                </div>
                <DialogFooter>
                  <Button type="submit" disabled={create.isPending}>
                    {create.isPending ? "Adding…" : "Add subject"}
                  </Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
        ) : null}
      </div>

      {subjects.isLoading ? (
        <TableSkeleton rows={5} columns={4} />
      ) : subjects.isError ? (
        <ErrorState
          message="Could not load subjects."
          onRetry={() => subjects.refetch()}
        />
      ) : (subjects.data?.results.length ?? 0) === 0 ? (
        <EmptyState
          title={search ? "No subjects match that search" : "No subjects yet"}
          description={
            search ? "Try a different term." : "Add the subjects your school teaches."
          }
        />
      ) : (
        <div className="overflow-x-auto rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Subject</TableHead>
                <TableHead className="w-32">Code</TableHead>
                <TableHead className="w-32">Type</TableHead>
                <TableHead className="w-20 text-end">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {subjects.data?.results.map((subject) => (
                <TableRow key={subject.id}>
                  <TableCell className="font-medium">{subject.name}</TableCell>
                  <TableCell className="tabular-figures text-muted-foreground">
                    {subject.code || "—"}
                  </TableCell>
                  <TableCell>
                    <Badge
                      variant={
                        subject.subject_type === "practical" ? "default" : "secondary"
                      }
                    >
                      {subject.subject_type}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-end">
                    {canDelete ? (
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label={`Delete ${subject.name}`}
                        disabled={remove.isPending}
                        onClick={() => {
                          if (window.confirm(`Delete ${subject.name}?`)) {
                            remove.mutate(subject.id);
                          }
                        }}
                      >
                        <Trash2 className="size-4 text-destructive" aria-hidden />
                      </Button>
                    ) : null}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}
