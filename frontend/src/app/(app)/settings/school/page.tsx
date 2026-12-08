"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { PageHeader } from "@/components/layout/page-header";
import { ErrorState, LoadingState } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SchoolLogoCard } from "@/features/settings/school-logo-card";
import { useAuth } from "@/providers/auth-provider";
import { ApiError } from "@/services/client";
import { settingsService } from "@/services/settings";

const schema = z.object({
  name: z.string().min(1, "School name is required"),
  short_name: z.string().optional(),
  email: z.string().email("Enter a valid email").or(z.literal("")),
  phone: z.string().optional(),
  address: z.string().optional(),
  website: z.string().url("Enter a valid URL").or(z.literal("")),
  motto: z.string().max(200, "Keep the motto under 200 characters").optional(),
});

type FormValues = z.infer<typeof schema>;

export default function SchoolSettingsPage() {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canEdit = can("administration.school", "change");

  const school = useQuery({
    queryKey: ["settings", "school"],
    queryFn: settingsService.getSchool,
  });

  const form = useForm<FormValues>({ resolver: zodResolver(schema) });
  const { reset, register, handleSubmit, setError, formState } = form;

  useEffect(() => {
    if (school.data) {
      reset({
        name: school.data.name,
        short_name: school.data.short_name ?? "",
        email: school.data.email ?? "",
        phone: school.data.phone ?? "",
        address: school.data.address ?? "",
        website: school.data.website ?? "",
        motto: school.data.motto ?? "",
      });
    }
  }, [school.data, reset]);

  const save = useMutation({
    mutationFn: (values: FormValues) => settingsService.updateSchool(values),
    onSuccess: () => {
      toast.success("School profile updated.");
      queryClient.invalidateQueries({ queryKey: ["settings", "school"] });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.isValidation && error.details) {
        for (const [field, messages] of Object.entries(error.details)) {
          setError(field as keyof FormValues, { message: messages[0] });
        }
        return;
      }
      toast.error(
        error instanceof ApiError ? error.message : "Could not save changes."
      );
    },
  });

  if (school.isLoading) return <LoadingState label="Loading school profile…" />;
  if (school.isError) {
    return (
      <ErrorState
        message="Could not load the school profile."
        onRetry={() => school.refetch()}
      />
    );
  }

  const fields: Array<[keyof FormValues, string, string?]> = [
    ["name", "School name"],
    ["short_name", "Short name"],
    ["email", "Email", "email"],
    ["phone", "Phone", "tel"],
    ["website", "Website", "url"],
    ["address", "Address"],
    ["motto", "Motto"],
  ];

  return (
    <>
      <PageHeader
        title="School Profile"
        description="Core details used across documents, receipts and reports."
        crumbs={[{ label: "Settings" }, { label: "School Profile" }]}
      />

      <div className="space-y-4">
      <SchoolLogoCard canEdit={canEdit} />
      <Card className="max-w-2xl">
        <CardContent className="pt-6">
          <form
            onSubmit={handleSubmit((values) => save.mutate(values))}
            noValidate
            className="space-y-4"
          >
            {fields.map(([field, label, type]) => (
              <div key={field} className="space-y-2">
                <Label htmlFor={field}>{label}</Label>
                <Input
                  id={field}
                  type={type ?? "text"}
                  disabled={!canEdit}
                  aria-invalid={!!formState.errors[field]}
                  {...register(field)}
                />
                {formState.errors[field] ? (
                  <p className="text-sm text-destructive">
                    {formState.errors[field]?.message}
                  </p>
                ) : null}
              </div>
            ))}

            <div className="space-y-2">
              <Label>Base currency</Label>
              <Input
                value={school.data?.base_currency_code ?? "Not set"}
                readOnly
                disabled
              />
              <p className="text-xs text-muted-foreground">
                Managed under Settings → Currencies.
              </p>
            </div>

            {canEdit ? (
              <Button type="submit" disabled={save.isPending}>
                {save.isPending ? "Saving…" : "Save changes"}
              </Button>
            ) : (
              <p className="text-sm text-muted-foreground">
                You have read-only access to these settings.
              </p>
            )}
          </form>
        </CardContent>
      </Card>
      </div>
    </>
  );
}
