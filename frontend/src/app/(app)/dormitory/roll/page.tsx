"use client";

/**
 * The boarder roll.
 *
 * ★ In MKS this was one of only two methods in `admin/Hostelroom.php` with no
 * permission check at all, and it listed every boarder's name, admission
 * number, mobile number and guardian's phone number. The class-teacher
 * narrowing beside it was commented out.
 *
 * Here the page needs `dormitory.report`, and "Only my classes" is that
 * narrowing — restored, and applied by the backend.
 */

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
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
import { dormitoryService } from "@/services/dormitory";

export default function BoarderRollPage() {
  const [hostelId, setHostelId] = useState("all");
  const [asOf, setAsOf] = useState("");
  const [mineOnly, setMineOnly] = useState(false);

  const hostels = useQuery({
    queryKey: ["dormitory", "hostels"],
    queryFn: () => dormitoryService.listHostels({ page_size: 100 }),
  });

  const filters = {
    hostel: hostelId === "all" ? undefined : hostelId,
    as_of: asOf || undefined,
    mine: mineOnly ? "true" : undefined,
  };

  const roll = useQuery({
    queryKey: ["dormitory", "roll", filters],
    queryFn: () => dormitoryService.roll(filters),
  });

  const rows = roll.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Boarder Roll"
        description="Who is in a bed right now, derived from the allocation dates."
        crumbs={[{ label: "Dormitory" }, { label: "Boarder Roll" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="br-hostel">Hostel</Label>
              <Select value={hostelId} onValueChange={setHostelId}>
                <SelectTrigger id="br-hostel" className="w-56">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All hostels</SelectItem>
                  {hostels.data?.results.map((hostel) => (
                    <SelectItem key={hostel.id} value={String(hostel.id)}>
                      {hostel.name} ({hostel.hostel_type_display})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="br-asof">As at</Label>
              <Input
                id="br-asof"
                type="date"
                value={asOf}
                onChange={(event) => setAsOf(event.target.value)}
              />
            </div>
            <label className="flex h-9 items-center gap-2 text-sm">
              <Checkbox
                checked={mineOnly}
                onCheckedChange={(checked) => setMineOnly(checked === true)}
              />
              Only my classes
            </label>
            <Button variant="outline" asChild>
              <a href={dormitoryService.rollCsvUrl(filters)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {roll.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : roll.isError ? (
            <ErrorState
              message="Could not load the boarder roll."
              onRetry={() => roll.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No boarders"
              description={
                mineOnly
                  ? "None of the learners in your classes are boarding."
                  : "Nobody is in a bed for this filter."
              }
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Admission no</TableHead>
                    <TableHead>Learner</TableHead>
                    <TableHead className="w-40">Hostel</TableHead>
                    <TableHead className="w-24">Room</TableHead>
                    <TableHead className="w-32">Since</TableHead>
                    <TableHead className="text-end">Boarding fee</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.allocation}>
                      <TableCell className="tabular-figures font-medium">
                        {row.admission_no}
                      </TableCell>
                      <TableCell>
                        {row.name}
                        <Badge variant="outline" className="ms-2">
                          {row.gender}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.hostel}
                      </TableCell>
                      <TableCell className="tabular-figures">{row.room_no}</TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {row.allocated_on}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.boarding_fee} />
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={6}>
                      {roll.data?.total_boarders} boarder
                      {roll.data?.total_boarders === 1 ? "" : "s"}
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>
    </>
  );
}
