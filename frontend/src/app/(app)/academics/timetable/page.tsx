"use client";

import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { TimetablePanel } from "@/features/academics/timetable";

export default function TimetablePage() {
  return (
    <>
      <PageHeader
        title="Timetable"
        description="Weekly schedule per class. Teacher, class and room clashes are rejected when a slot is saved."
        crumbs={[{ label: "Academics" }, { label: "Timetable" }]}
      />
      <Card>
        <CardContent className="pt-6">
          <TimetablePanel />
        </CardContent>
      </Card>
    </>
  );
}
