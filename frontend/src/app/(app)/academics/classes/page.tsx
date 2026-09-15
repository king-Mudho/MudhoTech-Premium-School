"use client";

import { useQuery } from "@tanstack/react-query";
import { Layers, LayoutGrid, Rows3 } from "lucide-react";

import { PageHeader } from "@/components/layout/page-header";
import { StatCard } from "@/components/shared/stat-card";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ClassLevelsPanel } from "@/features/academics/class-levels";
import { SectionsPanel } from "@/features/academics/sections";
import { academicsService } from "@/services/academics";

export default function ClassesPage() {
  const summary = useQuery({
    queryKey: ["academics", "summary"],
    queryFn: academicsService.summary,
  });

  return (
    <>
      <PageHeader
        title="Class Levels & Sections"
        description="The structure learners are enrolled into. Class levels hold sections; together they form a teachable class."
        crumbs={[{ label: "Academics" }, { label: "Class Levels" }]}
      />

      {summary.data ? (
        <div className="mb-6 grid gap-3 sm:grid-cols-3">
          <StatCard
            label="Class levels"
            value={summary.data.class_levels.toLocaleString()}
            icon={Layers}
          />
          <StatCard
            label="Sections"
            value={summary.data.sections.toLocaleString()}
            icon={Rows3}
          />
          <StatCard
            label="Classes (level × section)"
            value={summary.data.class_sections.toLocaleString()}
            icon={LayoutGrid}
            tone="primary"
          />
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>Class levels</CardTitle>
          </CardHeader>
          <CardContent>
            <ClassLevelsPanel />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Sections</CardTitle>
          </CardHeader>
          <CardContent>
            <SectionsPanel />
          </CardContent>
        </Card>
      </div>
    </>
  );
}
