"use client";

/**
 * The reports hub.
 *
 * ★ This list comes from the server, which builds it by resolving each report's
 * route and filtering to what the caller may actually open. Legacy's sidebar
 * hardcoded seven links into a Fixed Assets Reports submenu whose controller
 * defined four methods — three were plain 404s, and the four that existed
 * rendered the balance sheet view with no data behind it. Nothing in that
 * codebase could notice.
 */

import { useQuery } from "@tanstack/react-query";
import { ArrowRight, FileBarChart } from "lucide-react";
import Link from "next/link";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { reportingService } from "@/services/reporting";

/**
 * Where a report opens in this app, when it has its own screen.
 *
 * ★ Only routes that exist. A key missing from this map renders as a plain
 * card rather than a link — the point of the whole module is that a menu entry
 * never points at a page that is not there. Legacy's Fixed Assets Reports
 * submenu had three links to methods its controller did not define.
 */
const SCREENS: Record<string, string> = {
  cash_flow: "/reports/cash-flow",
  statement_pack: "/reports/statements",
  asset_listings: "/reports/asset-listings",
  asset_impairments: "/reports/impairments",
  trial_balance: "/finance/trial-balance",
  cash_book: "/finance/cash-book",
  asset_register: "/fixed-assets/register",
  depreciation_schedule: "/fixed-assets/depreciation",
  outstanding_fees: "/billing/outstanding",
};

export default function ReportsHubPage() {
  const catalogue = useQuery({
    queryKey: ["reporting", "catalogue"],
    queryFn: () => reportingService.catalogue(),
  });

  const groups = catalogue.data ?? [];

  return (
    <>
      <PageHeader
        title="Reports"
        description="Every report you have access to, in one place."
        crumbs={[{ label: "Reports" }]}
      />

      {catalogue.isLoading ? (
        <TableSkeleton rows={6} columns={2} />
      ) : catalogue.isError ? (
        <ErrorState
          message="Could not load the report catalogue."
          onRetry={() => catalogue.refetch()}
        />
      ) : groups.length === 0 ? (
        <EmptyState
          title="No reports available"
          description="You do not have access to any reports yet."
        />
      ) : (
        <div className="space-y-6">
          {groups.map((group) => (
            <Card key={group.key}>
              <CardHeader>
                <CardTitle className="text-base">{group.name}</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {group.reports.map((report) => {
                    const screen = SCREENS[report.key];
                    const body = (
                      <div className="flex h-full flex-col rounded-md border p-4 transition-colors hover:bg-accent">
                        <div className="flex items-start justify-between gap-2">
                          <h3 className="flex items-center gap-2 font-medium">
                            <FileBarChart
                              className="size-4 shrink-0 text-muted-foreground"
                              aria-hidden
                            />
                            {report.name}
                          </h3>
                          {screen ? (
                            <ArrowRight
                              className="size-4 shrink-0 text-muted-foreground"
                              aria-hidden
                            />
                          ) : null}
                        </div>
                        <p className="mt-2 flex-1 text-sm text-muted-foreground">
                          {report.description}
                        </p>
                        <div className="mt-3 flex flex-wrap gap-1">
                          {report.exportable ? (
                            <Badge variant="outline">CSV</Badge>
                          ) : null}
                          {report.parameters.map((parameter) => (
                            <Badge key={parameter} variant="secondary">
                              {parameter.replace(/_/g, " ")}
                            </Badge>
                          ))}
                        </div>
                      </div>
                    );

                    return (
                      <li key={report.key}>
                        {screen ? (
                          <Link href={screen} className="block h-full">
                            {body}
                          </Link>
                        ) : (
                          body
                        )}
                      </li>
                    );
                  })}
                </ul>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}
