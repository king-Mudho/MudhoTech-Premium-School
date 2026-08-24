"use client";

/**
 * The team sheet.
 *
 * ★ MKS's equivalent lived in `Teammember::sport_search()`, behind the Billing
 * `collect_fees` code — one of 17 permission checks across the sport module,
 * every one of which named another module's code. `sport` and `teams` were
 * never checked by anything.
 */

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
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
import { sportService } from "@/services/sport";

export default function TeamSheetPage() {
  const [sportId, setSportId] = useState("all");
  const [teamId, setTeamId] = useState("all");
  const [asOf, setAsOf] = useState("");
  const [mineOnly, setMineOnly] = useState(false);

  const sports = useQuery({
    queryKey: ["sport", "sports"],
    queryFn: () => sportService.listSports({ page_size: 100 }),
  });

  const teams = useQuery({
    queryKey: ["sport", "teams", sportId],
    queryFn: () =>
      sportService.listTeams({
        sport: sportId === "all" ? undefined : sportId,
        page_size: 100,
      }),
  });

  const filters = {
    sport: sportId === "all" ? undefined : sportId,
    team: teamId === "all" ? undefined : teamId,
    as_of: asOf || undefined,
    mine: mineOnly ? "true" : undefined,
  };

  const sheet = useQuery({
    queryKey: ["sport", "team-sheet", filters],
    queryFn: () => sportService.teamSheet(filters),
  });

  const rows = sheet.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Team Sheet"
        description="Who is in a squad right now, derived from the membership dates."
        crumbs={[{ label: "Sport" }, { label: "Team Sheet" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="ts-sport">Sport</Label>
              <Select
                value={sportId}
                onValueChange={(value) => {
                  setSportId(value);
                  setTeamId("all");
                }}
              >
                <SelectTrigger id="ts-sport" className="w-48">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All sports</SelectItem>
                  {sports.data?.results.map((sport) => (
                    <SelectItem key={sport.id} value={String(sport.id)}>
                      {sport.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="ts-team">Team</Label>
              <Select value={teamId} onValueChange={setTeamId}>
                <SelectTrigger id="ts-team" className="w-56">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All teams</SelectItem>
                  {teams.data?.results.map((team) => (
                    <SelectItem key={team.id} value={String(team.id)}>
                      {team.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="ts-asof">As at</Label>
              <Input
                id="ts-asof"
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
              <a href={sportService.teamSheetCsvUrl(filters)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {sheet.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : sheet.isError ? (
            <ErrorState
              message="Could not load the team sheet."
              onRetry={() => sheet.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No players"
              description={
                mineOnly
                  ? "None of the learners in your classes is in a squad."
                  : "Nobody is in a squad for this filter."
              }
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Admission no</TableHead>
                    <TableHead>Learner</TableHead>
                    <TableHead className="w-32">Sport</TableHead>
                    <TableHead className="w-40">Team</TableHead>
                    <TableHead className="w-32">Position</TableHead>
                    <TableHead className="w-36">Coach</TableHead>
                    <TableHead className="text-end">Fee</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.membership}>
                      <TableCell className="tabular-figures font-medium">
                        {row.admission_no}
                      </TableCell>
                      <TableCell>{row.name}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.sport}
                      </TableCell>
                      <TableCell>{row.team}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.position || "—"}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.coach || "—"}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.fee} />
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={6}>
                      {sheet.data?.total_players} player
                      {sheet.data?.total_players === 1 ? "" : "s"}
                    </TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={sheet.data?.total_fee} />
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
