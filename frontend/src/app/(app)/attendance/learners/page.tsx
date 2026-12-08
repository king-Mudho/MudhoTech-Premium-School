"use client";

import { PageHeader } from "@/components/layout/page-header";
import { AttendanceRegister } from "@/features/attendance/register";

export default function LearnerAttendancePage() {
  return (
    <>
      <PageHeader
        title="Take the register"
        description="Tap a status for each learner. Saving again updates the day’s marks — it never duplicates them."
        crumbs={[{ label: "Attendance" }, { label: "Learners" }]}
      />
      <AttendanceRegister />
    </>
  );
}
