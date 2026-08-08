"use client";

import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { AttendanceRegister } from "@/features/attendance/register";

export default function LearnerAttendancePage() {
  return (
    <>
      <PageHeader
        title="Learner Attendance"
        description="Take the daily register. Saving again corrects the existing marks rather than adding duplicates."
        crumbs={[{ label: "Attendance" }, { label: "Learners" }]}
      />
      <Card>
        <CardContent className="pt-6">
          <AttendanceRegister />
        </CardContent>
      </Card>
    </>
  );
}
