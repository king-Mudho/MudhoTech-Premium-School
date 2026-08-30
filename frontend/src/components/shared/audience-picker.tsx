"use client";

/**
 * Choosing who a message is for.
 *
 * ★ An audience is a list of typed segments. Legacy offered three checkboxes —
 * student, staff, parent — that wrote `'Yes'` into `varchar(10)` columns, plus
 * a role list that applied to staff only. "Grade 4 only", or "the guardians of
 * Grade 4", could not be expressed at all.
 */

import { useQuery } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { academicsService } from "@/services/academics";
import { api } from "@/services/client";
import type { Paginated, RoleSummary } from "@/types/api";
import {
  AUDIENCE_KINDS,
  type AudienceKind,
  type AudienceSegmentInput,
} from "@/types/messaging";

export function describeSegment(
  segment: AudienceSegmentInput,
  roles: RoleSummary[],
  sections: { id: number; label: string }[]
) {
  const kind = AUDIENCE_KINDS.find((k) => k.value === segment.kind);
  if (!kind) return segment.kind;
  if (kind.needs === "role") {
    const role = roles.find((r) => r.id === segment.role);
    return `${kind.label}: ${role?.name ?? "?"}`;
  }
  if (kind.needs === "class_section") {
    const section = sections.find((s) => s.id === segment.class_section);
    return `${kind.label}: ${section?.label ?? "?"}`;
  }
  return kind.label;
}

export function AudiencePicker({
  segments,
  onChange,
  disabled = false,
}: {
  segments: AudienceSegmentInput[];
  onChange: (next: AudienceSegmentInput[]) => void;
  disabled?: boolean;
}) {
  const [kind, setKind] = useState<AudienceKind>("all_staff");
  const [roleId, setRoleId] = useState("");
  const [sectionId, setSectionId] = useState("");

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

  const roleList = roles.data?.results ?? [];
  const sectionList = sections.data?.results ?? [];
  const needs = AUDIENCE_KINDS.find((k) => k.value === kind)?.needs ?? null;

  const canAdd =
    (needs === null) ||
    (needs === "role" && roleId !== "") ||
    (needs === "class_section" && sectionId !== "");

  function add() {
    const segment: AudienceSegmentInput = { kind };
    if (needs === "role") segment.role = Number(roleId);
    if (needs === "class_section") segment.class_section = Number(sectionId);

    // The same clause twice reaches nobody extra.
    const already = segments.some(
      (s) =>
        s.kind === segment.kind &&
        (s.role ?? null) === (segment.role ?? null) &&
        (s.class_section ?? null) === (segment.class_section ?? null)
    );
    if (!already) onChange([...segments, segment]);
  }

  return (
    <div className="space-y-3">
      <Label>Who this is for</Label>

      {segments.length > 0 ? (
        <ul className="flex flex-wrap gap-2">
          {segments.map((segment, index) => (
            <li key={index}>
              <Badge variant="secondary" className="gap-1">
                {describeSegment(segment, roleList, sectionList)}
                {disabled ? null : (
                  <button
                    type="button"
                    aria-label={`Remove ${describeSegment(segment, roleList, sectionList)}`}
                    onClick={() =>
                      onChange(segments.filter((_, i) => i !== index))
                    }
                  >
                    <X className="size-3" aria-hidden />
                  </button>
                )}
              </Badge>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-muted-foreground">
          Nobody yet. A message with no audience is not accepted.
        </p>
      )}

      {disabled ? null : (
        <div className="flex flex-wrap items-end gap-2">
          <Select
            value={kind}
            onValueChange={(value) => {
              setKind(value as AudienceKind);
              setRoleId("");
              setSectionId("");
            }}
          >
            <SelectTrigger className="w-52" aria-label="Audience type">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {AUDIENCE_KINDS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          {needs === "role" ? (
            <Select value={roleId} onValueChange={setRoleId}>
              <SelectTrigger className="w-44" aria-label="Role">
                <SelectValue placeholder="Which role" />
              </SelectTrigger>
              <SelectContent>
                {roleList.map((role) => (
                  <SelectItem key={role.id} value={String(role.id)}>
                    {role.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : null}

          {needs === "class_section" ? (
            <Select value={sectionId} onValueChange={setSectionId}>
              <SelectTrigger className="w-44" aria-label="Class">
                <SelectValue placeholder="Which class" />
              </SelectTrigger>
              <SelectContent>
                {sectionList.map((section) => (
                  <SelectItem key={section.id} value={String(section.id)}>
                    {section.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : null}

          <Button type="button" variant="outline" disabled={!canAdd} onClick={add}>
            <Plus className="size-4" aria-hidden /> Add
          </Button>
        </div>
      )}
    </div>
  );
}
