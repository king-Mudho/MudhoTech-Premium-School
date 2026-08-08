"use client";

import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/providers/auth-provider";

export default function ProfilePage() {
  const { user } = useAuth();
  if (!user) return null;

  const grouped = Object.entries(user.permissions).reduce<Record<string, string[]>>(
    (acc, [code, actions]) => {
      const [group] = code.split(".");
      acc[group] = acc[group] ?? [];
      acc[group].push(`${code} (${actions.join("/")})`);
      return acc;
    },
    {}
  );

  const details: Array<[string, string]> = [
    ["Username", user.username],
    ["Full name", user.full_name],
    ["Email", user.email ?? "—"],
    ["Phone", user.phone || "—"],
    ["Account type", user.user_type],
  ];

  return (
    <>
      <PageHeader
        title="My profile"
        crumbs={[{ label: "Account" }, { label: "Profile" }]}
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Details</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="space-y-3">
              {details.map(([label, value]) => (
                <div key={label} className="flex justify-between gap-4 text-sm">
                  <dt className="text-muted-foreground">{label}</dt>
                  <dd className="font-medium">{value}</dd>
                </div>
              ))}
              <div className="flex justify-between gap-4 text-sm">
                <dt className="text-muted-foreground">Roles</dt>
                <dd className="flex flex-wrap justify-end gap-1.5">
                  {user.roles.length ? (
                    user.roles.map((r) => (
                      <Badge key={r.id} variant="secondary">
                        {r.name}
                      </Badge>
                    ))
                  ) : (
                    <span className="font-medium">None</span>
                  )}
                </dd>
              </div>
            </dl>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Effective permissions</CardTitle>
          </CardHeader>
          <CardContent>
            {Object.keys(grouped).length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No permissions granted.
              </p>
            ) : (
              <div className="max-h-96 space-y-3 overflow-y-auto pe-2">
                {Object.entries(grouped)
                  .sort(([a], [b]) => a.localeCompare(b))
                  .map(([group, codes]) => (
                    <div key={group}>
                      <p className="text-sm font-medium capitalize">{group}</p>
                      <ul className="mt-1 space-y-0.5 ps-3 text-xs text-muted-foreground">
                        {codes.sort().map((code) => (
                          <li key={code}>{code}</li>
                        ))}
                      </ul>
                    </div>
                  ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
