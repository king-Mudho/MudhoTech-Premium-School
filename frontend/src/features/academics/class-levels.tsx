"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import {
  EmptyState,
  ErrorState,
  TableSkeleton,
} from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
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
import { useAuth } from "@/providers/auth-provider";
import { academicsService } from "@/services/academics";
import { ApiError } from "@/services/client";

const schema = z.object({
  name: z.string().min(1, "Name is required"),
  sequence: z.coerce.number().int().min(0, "Must be 0 or more"),
});

type FormValues = z.infer<typeof schema>;

export function ClassLevelsPanel() {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const [open, setOpen] = useState(false);
  const [selectedSections, setSelectedSections] = useState<number[]>([]);

  const levels = useQuery({
    queryKey: ["academics", "class-levels"],
    queryFn: () => academicsService.listClassLevels({ page_size: 100 }),
  });

  const sections = useQuery({
    queryKey: ["academics", "sections"],
    queryFn: () => academicsService.listSections({ page_size: 100 }),
  });

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { name: "", sequence: 0 },
  });

  const create = useMutation({
    mutationFn: (values: FormValues) =>
      academicsService.createClassLevel({
        ...values,
        section_ids: selectedSections,
      }),
    onSuccess: (level) => {
      toast.success(`${level.name} created.`);
      queryClient.invalidateQueries({ queryKey: ["academics"] });
      setOpen(false);
      setSelectedSections([]);
      form.reset({ name: "", sequence: 0 });
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        if (error.isValidation && error.details) {
          for (const [field, messages] of Object.entries(error.details)) {
            if (field === "name" || field === "sequence") {
              form.setError(field, { message: messages[0] });
            } else {
              toast.error(messages[0]);
            }
          }
          return;
        }
        toast.error(error.message);
        return;
      }
      toast.error("Could not create the class level.");
    },
  });

  const remove = useMutation({
    mutationFn: (id: number) => academicsService.deleteClassLevel(id),
    onSuccess: () => {
      toast.success("Class level removed.");
      queryClient.invalidateQueries({ queryKey: ["academics"] });
    },
    onError: (error) => {
      // 409 when allocations or a class teacher still reference it.
      toast.error(
        error instanceof ApiError ? error.message : "Could not remove it."
      );
    },
  });

  const canAdd = can("academics.class_level", "add");
  const canDelete = can("academics.class_level", "delete");

  function toggleSection(id: number, checked: boolean) {
    setSelectedSections((prev) =>
      checked ? [...prev, id] : prev.filter((s) => s !== id)
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">
          A class level must have at least one section.
        </p>
        {canAdd ? (
          <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger asChild>
              <Button size="sm">
                <Plus className="size-4" aria-hidden /> Add class level
              </Button>
            </DialogTrigger>
            <DialogContent>
              <form
                onSubmit={form.handleSubmit((values) => {
                  if (selectedSections.length === 0) {
                    toast.error("Select at least one section.");
                    return;
                  }
                  create.mutate(values);
                })}
                noValidate
              >
                <DialogHeader>
                  <DialogTitle>New class level</DialogTitle>
                  <DialogDescription>
                    Sections are created together with the class level.
                  </DialogDescription>
                </DialogHeader>

                <div className="space-y-4 py-4">
                  <div className="space-y-2">
                    <Label htmlFor="cl-name">Name</Label>
                    <Input
                      id="cl-name"
                      placeholder="Grade 4"
                      {...form.register("name")}
                    />
                    {form.formState.errors.name ? (
                      <p className="text-sm text-destructive">
                        {form.formState.errors.name.message}
                      </p>
                    ) : null}
                  </div>

                  <div className="space-y-2">
                    <Label htmlFor="cl-sequence">Order</Label>
                    <Input
                      id="cl-sequence"
                      type="number"
                      min={0}
                      {...form.register("sequence")}
                    />
                    <p className="text-xs text-muted-foreground">
                      Controls sort order, so Grade 2 comes before Grade 10.
                    </p>
                  </div>

                  <div className="space-y-2">
                    <Label>Sections</Label>
                    {sections.isLoading ? (
                      <p className="text-sm text-muted-foreground">Loading…</p>
                    ) : (sections.data?.results.length ?? 0) === 0 ? (
                      <p className="text-sm text-muted-foreground">
                        Create a section first.
                      </p>
                    ) : (
                      <div className="grid grid-cols-3 gap-2">
                        {sections.data?.results.map((section) => (
                          <label
                            key={section.id}
                            className="flex items-center gap-2 rounded-md border p-2 text-sm"
                          >
                            <Checkbox
                              checked={selectedSections.includes(section.id)}
                              onCheckedChange={(checked) =>
                                toggleSection(section.id, checked === true)
                              }
                            />
                            {section.name}
                          </label>
                        ))}
                      </div>
                    )}
                  </div>
                </div>

                <DialogFooter>
                  <Button type="submit" disabled={create.isPending}>
                    {create.isPending ? "Creating…" : "Create"}
                  </Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
        ) : null}
      </div>

      {levels.isLoading ? (
        <TableSkeleton rows={4} columns={4} />
      ) : levels.isError ? (
        <ErrorState
          message="Could not load class levels."
          onRetry={() => levels.refetch()}
        />
      ) : (levels.data?.results.length ?? 0) === 0 ? (
        <EmptyState
          title="No class levels yet"
          description="Add your first class level to begin building the academic structure."
        />
      ) : (
        <div className="overflow-x-auto rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-20">Order</TableHead>
                <TableHead>Class level</TableHead>
                <TableHead>Sections</TableHead>
                <TableHead className="w-20 text-end">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {levels.data?.results.map((level) => (
                <TableRow key={level.id}>
                  <TableCell className="tabular-figures">{level.sequence}</TableCell>
                  <TableCell className="font-medium">{level.name}</TableCell>
                  <TableCell>
                    <div className="flex flex-wrap gap-1.5">
                      {level.class_sections.map((cs) => (
                        <Badge key={cs.id} variant="secondary">
                          {cs.section_name}
                        </Badge>
                      ))}
                    </div>
                  </TableCell>
                  <TableCell className="text-end">
                    {canDelete ? (
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label={`Delete ${level.name}`}
                        disabled={remove.isPending}
                        onClick={() => {
                          if (
                            window.confirm(
                              `Delete ${level.name}? This cannot be undone.`
                            )
                          ) {
                            remove.mutate(level.id);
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
