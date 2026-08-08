"use client";

import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { SubjectsPanel } from "@/features/academics/subjects";

export default function SubjectsPage() {
  return (
    <>
      <PageHeader
        title="Subjects"
        description="The subjects your school teaches. Allocation to classes and teachers happens per academic year."
        crumbs={[{ label: "Academics" }, { label: "Subjects" }]}
      />
      <Card>
        <CardContent className="pt-6">
          <SubjectsPanel />
        </CardContent>
      </Card>
    </>
  );
}
