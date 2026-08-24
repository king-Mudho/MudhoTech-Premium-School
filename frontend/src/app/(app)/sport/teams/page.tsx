"use client";

/**
 * Sports, teams and squads.
 *
 * ★ A team fee lands on the learner's fee invoice. MKS collected it through
 * `Teammember.php` — `Studentfee.php` copy-pasted, 24 of 27 method names shared,
 * with `addstudentfee()` unguarded in both.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, LogOut, Plus, Receipt } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import { settingsService } from "@/services/settings";
import { sportService } from "@/services/sport";
import { TEAM_GENDERS } from "@/types/sport";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function SportTeamsPage() {
  const queryClient = useQueryClient();

  const [teamFilter, setTeamFilter] = useState("all");

  const [sportCode, setSportCode] = useState("");
  const [sportName, setSportName] = useState("");

  const [newSport, setNewSport] = useState("");
  const [teamName, setTeamName] = useState("");
  const [ageGroup, setAgeGroup] = useState("");
  const [gender, setGender] = useState("any");
  const [yearId, setYearId] = useState("");
  const [fee, setFee] = useState("");
  const [maxPlayers, setMaxPlayers] = useState("0");

  const [joinLearner, setJoinLearner] = useState("");
  const [joinTeam, setJoinTeam] = useState("");
  const [position, setPosition] = useState("");

  const [chargeTerm, setChargeTerm] = useState("");

  const sports = useQuery({
    queryKey: ["sport", "sports"],
    queryFn: () => sportService.listSports({ page_size: 100 }),
  });

  const teams = useQuery({
    queryKey: ["sport", "teams"],
    queryFn: () => sportService.listTeams({ page_size: 100 }),
  });

  const summary = useQuery({
    queryKey: ["sport", "summary"],
    queryFn: () => sportService.summary(),
  });

  const learners = useQuery({
    queryKey: ["learners", "for-sport"],
    queryFn: () => learnersService.list({ page_size: 200 }),
  });

  const years = useQuery({
    queryKey: ["settings", "academic-years"],
    queryFn: () => settingsService.listAcademicYears({ page_size: 50 }),
  });

  const terms = useQuery({
    queryKey: ["settings", "terms"],
    queryFn: () => settingsService.listTerms({ page_size: 50 }),
  });

  const membershipFilters = {
    team: teamFilter === "all" ? undefined : teamFilter,
    current: "true",
    page_size: 100,
  };

  const memberships = useQuery({
    queryKey: ["sport", "memberships", membershipFilters],
    queryFn: () => sportService.listMemberships(membershipFilters),
  });

  const createSport = useMutation({
    mutationFn: () =>
      sportService.createSport({ code: sportCode, name: sportName }),
    onSuccess: (sport) => {
      toast.success(`${sport.name} added.`);
      setSportCode("");
      setSportName("");
      void queryClient.invalidateQueries({ queryKey: ["sport"] });
    },
    onError: (error) => toast.error(message(error, "Could not add that sport.")),
  });

  const createTeam = useMutation({
    mutationFn: () =>
      sportService.createTeam({
        sport: Number(newSport),
        name: teamName,
        age_group: ageGroup || undefined,
        gender,
        academic_year: Number(yearId),
        fee: fee || "0",
        max_players: Number(maxPlayers) || 0,
      }),
    onSuccess: (team) => {
      toast.success(`${team.label} added.`);
      setTeamName("");
      setFee("");
      void queryClient.invalidateQueries({ queryKey: ["sport"] });
    },
    onError: (error) => toast.error(message(error, "Could not add that team.")),
  });

  const join = useMutation({
    mutationFn: () =>
      sportService.joinTeam({
        learner: Number(joinLearner),
        team: Number(joinTeam),
        position: position || undefined,
      }),
    onSuccess: (membership) => {
      toast.success(
        `${membership.learner_name} joined ${membership.team_label} at $${membership.fee}.`
      );
      setJoinLearner("");
      setPosition("");
      void queryClient.invalidateQueries({ queryKey: ["sport"] });
    },
    onError: (error) => toast.error(message(error, "Could not add that player.")),
  });

  const leave = useMutation({
    mutationFn: (id: number) => sportService.leaveTeam(id),
    onSuccess: (membership) => {
      toast.success(`Left the squad on ${membership.left_on}.`);
      void queryClient.invalidateQueries({ queryKey: ["sport"] });
    },
    onError: (error) => toast.error(message(error, "Could not record that.")),
  });

  const charge = useMutation({
    mutationFn: (id: number) =>
      sportService.charge(id, { term: Number(chargeTerm) }),
    onSuccess: (result) => {
      toast.success(`$${result.amount} added to ${result.invoice_number}.`);
      void queryClient.invalidateQueries({ queryKey: ["sport"] });
    },
    onError: (error) => toast.error(message(error, "Could not charge that fee.")),
  });

  const summaryRows = summary.data?.rows ?? [];
  const memberRows = memberships.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Sports & Teams"
        description="A squad size is counted, and a team fee lands on the learner's fee invoice."
        crumbs={[{ label: "Sport" }, { label: "Teams" }]}
      />

      <Card className="mb-6">
        <CardHeader className="flex-row items-center justify-between space-y-0">
          <CardTitle className="text-base">Teams</CardTitle>
          <Button variant="outline" size="sm" asChild>
            <a href={sportService.summaryCsvUrl()}>
              <Download className="size-4" aria-hidden /> Export CSV
            </a>
          </Button>
        </CardHeader>
        <CardContent>
          {summary.isLoading ? (
            <TableSkeleton rows={5} columns={6} />
          ) : summary.isError ? (
            <ErrorState
              message="Could not load teams."
              onRetry={() => summary.refetch()}
            />
          ) : summaryRows.length === 0 ? (
            <EmptyState
              title="No teams"
              description="Add a sport, then a team to play it."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Sport</TableHead>
                    <TableHead>Team</TableHead>
                    <TableHead className="w-28">Age group</TableHead>
                    <TableHead className="w-20">For</TableHead>
                    <TableHead className="w-36">Coach</TableHead>
                    <TableHead className="w-24 text-end">Players</TableHead>
                    <TableHead className="w-28 text-end">Fee</TableHead>
                    <TableHead className="text-end">Fee total</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {summaryRows.map((row) => (
                    <TableRow key={row.team}>
                      <TableCell className="text-muted-foreground">
                        {row.sport}
                      </TableCell>
                      <TableCell className="font-medium">{row.name}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.age_group || "—"}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.gender}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.coach || "—"}
                      </TableCell>
                      <TableCell className="text-end">
                        {row.is_full ? (
                          <Badge variant="outline" className="tabular-figures">
                            {row.players}/{row.max_players}
                          </Badge>
                        ) : (
                          <span className="tabular-figures font-medium">
                            {row.players}
                            {row.max_players ? `/${row.max_players}` : ""}
                          </span>
                        )}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.fee} />
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.fee_total} />
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={5}>Total</TableCell>
                    <TableCell className="text-end tabular-figures">
                      {summary.data?.total_players}
                    </TableCell>
                    <TableCell />
                    <TableCell className="text-end">
                      <MoneyDisplay amount={summary.data?.total_fee} />
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardContent className="space-y-4 pt-6">
            <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-2">
                <Label htmlFor="st-team">Squad</Label>
                <Select value={teamFilter} onValueChange={setTeamFilter}>
                  <SelectTrigger id="st-team" className="w-56">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All squads</SelectItem>
                    {teams.data?.results.map((team) => (
                      <SelectItem key={team.id} value={String(team.id)}>
                        {team.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <PermissionGate module="sport.membership" action="approve">
                <div className="space-y-2">
                  <Label htmlFor="st-term">Charge for term</Label>
                  <Select value={chargeTerm} onValueChange={setChargeTerm}>
                    <SelectTrigger id="st-term" className="w-44">
                      <SelectValue placeholder="Choose a term" />
                    </SelectTrigger>
                    <SelectContent>
                      {terms.data?.results.map((term) => (
                        <SelectItem key={term.id} value={String(term.id)}>
                          {term.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </PermissionGate>
            </div>

            {memberships.isLoading ? (
              <TableSkeleton rows={6} columns={5} />
            ) : memberships.isError ? (
              <ErrorState
                message="Could not load squad members."
                onRetry={() => memberships.refetch()}
              />
            ) : memberRows.length === 0 ? (
              <EmptyState
                title="No players"
                description="Nobody is in this squad yet."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Player</TableHead>
                      <TableHead className="w-44">Team</TableHead>
                      <TableHead className="w-28">Position</TableHead>
                      <TableHead className="w-28 text-end">Fee</TableHead>
                      <TableHead className="w-32">Charged</TableHead>
                      <TableHead className="w-24" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {memberRows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell>
                          {row.learner_name}
                          <span className="ms-2 text-xs text-muted-foreground tabular-figures">
                            {row.admission_no}
                          </span>
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.team_label}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.position || "—"}
                        </TableCell>
                        <TableCell className="text-end">
                          <MoneyDisplay amount={row.fee} />
                        </TableCell>
                        <TableCell className="text-xs text-muted-foreground">
                          {row.charges.length > 0
                            ? row.charges.map((c) => c.term_name).join(", ")
                            : "—"}
                        </TableCell>
                        <TableCell>
                          <div className="flex gap-1">
                            <PermissionGate
                              module="sport.membership"
                              action="approve"
                            >
                              <Button
                                variant="ghost"
                                size="icon"
                                aria-label={`Charge ${row.learner_name}'s team fee`}
                                disabled={chargeTerm === "" || charge.isPending}
                                onClick={() => charge.mutate(row.id)}
                              >
                                <Receipt className="size-4" aria-hidden />
                              </Button>
                            </PermissionGate>
                            <PermissionGate
                              module="sport.membership"
                              action="change"
                            >
                              <Button
                                variant="ghost"
                                size="icon"
                                aria-label={`Remove ${row.learner_name} from the squad`}
                                onClick={() => leave.mutate(row.id)}
                                disabled={leave.isPending}
                              >
                                <LogOut className="size-4" aria-hidden />
                              </Button>
                            </PermissionGate>
                          </div>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="space-y-6">
          <PermissionGate
            module="sport.membership"
            action="add"
            fallback={
              <Card>
                <CardContent className="pt-6 text-sm text-muted-foreground">
                  You can view squads but not pick them.
                </CardContent>
              </Card>
            }
          >
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Add a player</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="st-learner">Learner</Label>
                  <Select value={joinLearner} onValueChange={setJoinLearner}>
                    <SelectTrigger id="st-learner">
                      <SelectValue placeholder="Choose a learner" />
                    </SelectTrigger>
                    <SelectContent>
                      {learners.data?.results.map((learner) => (
                        <SelectItem key={learner.id} value={String(learner.id)}>
                          {learner.admission_no} — {learner.first_name}{" "}
                          {learner.last_name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="st-jteam">Team</Label>
                  <Select value={joinTeam} onValueChange={setJoinTeam}>
                    <SelectTrigger id="st-jteam">
                      <SelectValue placeholder="Choose a team" />
                    </SelectTrigger>
                    <SelectContent>
                      {teams.data?.results
                        .filter((team) => team.is_active)
                        .map((team) => (
                          <SelectItem
                            key={team.id}
                            value={String(team.id)}
                            disabled={
                              team.max_players > 0 &&
                              team.player_count >= team.max_players
                            }
                          >
                            {team.label} · ${team.fee}
                            {team.max_players
                              ? ` · ${team.player_count}/${team.max_players}`
                              : ""}
                          </SelectItem>
                        ))}
                    </SelectContent>
                  </Select>
                  <p className="text-xs text-muted-foreground">
                    A full squad or the wrong team for the learner is refused by
                    the backend.
                  </p>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="st-pos">Position</Label>
                  <Input
                    id="st-pos"
                    value={position}
                    onChange={(event) => setPosition(event.target.value)}
                    placeholder="Optional"
                  />
                </div>
                <Button
                  className="w-full"
                  onClick={() => join.mutate()}
                  disabled={
                    joinLearner === "" || joinTeam === "" || join.isPending
                  }
                >
                  Add to squad
                </Button>
              </CardContent>
            </Card>
          </PermissionGate>

          <PermissionGate module="sport.team" action="add">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Add a team</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="st-nsport">Sport</Label>
                  <Select value={newSport} onValueChange={setNewSport}>
                    <SelectTrigger id="st-nsport">
                      <SelectValue placeholder="Choose a sport" />
                    </SelectTrigger>
                    <SelectContent>
                      {sports.data?.results.map((sport) => (
                        <SelectItem key={sport.id} value={String(sport.id)}>
                          {sport.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="st-tname">Team name</Label>
                  <Input
                    id="st-tname"
                    value={teamName}
                    onChange={(event) => setTeamName(event.target.value)}
                    placeholder="Under-16 Boys"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-2">
                    <Label htmlFor="st-age">Age group</Label>
                    <Input
                      id="st-age"
                      value={ageGroup}
                      onChange={(event) => setAgeGroup(event.target.value)}
                      placeholder="Under 16"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="st-gender">For</Label>
                    <Select value={gender} onValueChange={setGender}>
                      <SelectTrigger id="st-gender">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {TEAM_GENDERS.map((option) => (
                          <SelectItem key={option.value} value={option.value}>
                            {option.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="st-fee">Fee</Label>
                    <Input
                      id="st-fee"
                      inputMode="decimal"
                      value={fee}
                      onChange={(event) => setFee(event.target.value)}
                      placeholder="0.00"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="st-max">Squad limit</Label>
                    <Input
                      id="st-max"
                      type="number"
                      min={0}
                      value={maxPlayers}
                      onChange={(event) => setMaxPlayers(event.target.value)}
                    />
                  </div>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="st-year">Academic year</Label>
                  <Select value={yearId} onValueChange={setYearId}>
                    <SelectTrigger id="st-year">
                      <SelectValue placeholder="Choose a year" />
                    </SelectTrigger>
                    <SelectContent>
                      {years.data?.results.map((year) => (
                        <SelectItem key={year.id} value={String(year.id)}>
                          {year.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <Button
                  className="w-full"
                  variant="outline"
                  onClick={() => createTeam.mutate()}
                  disabled={
                    newSport === "" ||
                    teamName.trim() === "" ||
                    yearId === "" ||
                    createTeam.isPending
                  }
                >
                  <Plus className="size-4" aria-hidden /> Add team
                </Button>
              </CardContent>
            </Card>
          </PermissionGate>

          <PermissionGate module="sport.sport" action="add">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Add a sport</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-2">
                    <Label htmlFor="st-scode">Code</Label>
                    <Input
                      id="st-scode"
                      value={sportCode}
                      onChange={(event) => setSportCode(event.target.value)}
                      placeholder="SOC"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="st-sname">Name</Label>
                    <Input
                      id="st-sname"
                      value={sportName}
                      onChange={(event) => setSportName(event.target.value)}
                      placeholder="Soccer"
                    />
                  </div>
                </div>
                <Button
                  className="w-full"
                  variant="outline"
                  onClick={() => createSport.mutate()}
                  disabled={
                    sportCode.trim() === "" ||
                    sportName.trim() === "" ||
                    createSport.isPending
                  }
                >
                  <Plus className="size-4" aria-hidden /> Add sport
                </Button>
              </CardContent>
            </Card>
          </PermissionGate>
        </div>
      </div>
    </>
  );
}
