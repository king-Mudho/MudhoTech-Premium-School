"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { authService } from "@/services/auth";
import { ApiError } from "@/services/client";
import { useAuth } from "@/providers/auth-provider";

const schema = z
  .object({
    current_password: z.string().min(1, "Enter your current password"),
    new_password: z.string().min(10, "Use at least 10 characters"),
    confirm_password: z.string().min(1, "Confirm your new password"),
  })
  .refine((v) => v.new_password === v.confirm_password, {
    path: ["confirm_password"],
    message: "Passwords do not match",
  });

type FormValues = z.infer<typeof schema>;

export default function ChangePasswordPage() {
  const { refresh, user } = useAuth();
  const router = useRouter();
  const { register, handleSubmit, reset, setError, formState } = useForm<FormValues>({
    resolver: zodResolver(schema),
  });

  const change = useMutation({
    mutationFn: (values: FormValues) =>
      authService.changePassword(values.current_password, values.new_password),
    onSuccess: async () => {
      await refresh();
      toast.success("Password changed.");
      reset();
      if (user?.must_change_password) router.replace("/portal");
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        if (error.code === "invalid_credentials") {
          setError("current_password", { message: error.message });
          return;
        }
        // Django's password validators come back as structured field errors.
        if (error.isValidation && error.details?.new_password) {
          setError("new_password", { message: error.details.new_password[0] });
          return;
        }
        toast.error(error.message);
        return;
      }
      toast.error("Could not change your password.");
    },
  });

  const fields: Array<[keyof FormValues, string, string]> = [
    ["current_password", "Current password", "current-password"],
    ["new_password", "New password", "new-password"],
    ["confirm_password", "Confirm new password", "new-password"],
  ];

  return (
    <>
      <PageHeader
        title="Change password"
        crumbs={[{ label: "Account" }, { label: "Password" }]}
      />

      <Card className="max-w-md">
        <CardContent className="pt-6">
          <form
            method="post"
            onSubmit={handleSubmit((values) => change.mutate(values))}
            noValidate
            className="space-y-4"
          >
            {fields.map(([field, label, autoComplete]) => (
              <div key={field} className="space-y-2">
                <Label htmlFor={field}>{label}</Label>
                <Input
                  id={field}
                  type="password"
                  autoComplete={autoComplete}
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

            <Button type="submit" disabled={change.isPending}>
              {change.isPending ? "Updating…" : "Update password"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </>
  );
}
