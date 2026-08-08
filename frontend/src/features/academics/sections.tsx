"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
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

export function SectionsPanel() {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const [name, setName] = useState("");

  const sections = useQuery({
    queryKey: ["academics", "sections"],
    queryFn: () => academicsService.listSections({ page_size: 100 }),
  });

  const create = useMutation({
    mutationFn: () => academicsService.createSection({ name: name.trim() }),
    onSuccess: () => {
      toast.success("Section added.");
      setName("");
      queryClient.invalidateQueries({ queryKey: ["academics"] });
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError
          ? error.fieldError("name") ?? error.message
          : "Could not add the section."
      );
    },
  });

  const remove = useMutation({
    mutationFn: (id: number) => academicsService.deleteSection(id),
    onSuccess: () => {
      toast.success("Section removed.");
      queryClient.invalidateQueries({ queryKey: ["academics"] });
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not remove it."
      );
    },
  });

  const canAdd = can("academics.section", "add");
  const canDelete = can("academics.section", "delete");

  return (
    <div className="space-y-4">
      {canAdd ? (
        <form
          className="flex items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (name.trim()) create.mutate();
          }}
        >
          <div className="space-y-2">
            <Label htmlFor="section-name">New section</Label>
            <Input
              id="section-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="A"
              className="w-48"
            />
          </div>
          <Button type="submit" disabled={!name.trim() || create.isPending}>
            <Plus className="size-4" aria-hidden /> Add
          </Button>
        </form>
      ) : null}

      {sections.isLoading ? (
        <TableSkeleton rows={3} columns={2} />
      ) : sections.isError ? (
        <ErrorState
          message="Could not load sections."
          onRetry={() => sections.refetch()}
        />
      ) : (sections.data?.results.length ?? 0) === 0 ? (
        <EmptyState
          title="No sections yet"
          description="Sections are the streams within a class level, e.g. A and B."
        />
      ) : (
        <div className="overflow-x-auto rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Section</TableHead>
                <TableHead className="w-20 text-end">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {sections.data?.results.map((section) => (
                <TableRow key={section.id}>
                  <TableCell className="font-medium">{section.name}</TableCell>
                  <TableCell className="text-end">
                    {canDelete ? (
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label={`Delete section ${section.name}`}
                        disabled={remove.isPending}
                        onClick={() => {
                          if (window.confirm(`Delete section ${section.name}?`)) {
                            remove.mutate(section.id);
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
