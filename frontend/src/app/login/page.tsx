"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import Image from "next/image";
import { Suspense, useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { Loader2 } from "lucide-react";
import { z } from "zod";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/client";
import { useAuth } from "@/providers/auth-provider";
import { safeReturnPath } from "@/lib/safe-return-path.mjs";

const schema = z.object({
  username: z.string().min(1, "Enter your username"),
  password: z.string().min(1, "Enter your password"),
});

type FormValues = z.infer<typeof schema>;

function LoginForm() {
  const { login, user, isLoading } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next") ? safeReturnPath(params.get("next")) : "/portal";
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  useEffect(() => {
    if (!isLoading && user) router.replace(next);
  }, [user, isLoading, next, router]);

  async function onSubmit(values: FormValues) {
    setFormError(null);
    try {
      await login(values.username, values.password);
      router.replace(next);
    } catch (error) {
      if (error instanceof ApiError) {
        // Field-level errors come back as structured data, not HTML.
        if (error.isValidation && error.details) {
          for (const [field, messages] of Object.entries(error.details)) {
            if (field === "username" || field === "password") {
              setError(field, { message: messages[0] });
            }
          }
          if (!error.details.username && !error.details.password) {
            setFormError(error.message);
          }
          return;
        }
        setFormError(error.message);
        return;
      }
      setFormError("Could not reach the server. Check your connection.");
    }
  }

  return (
    <div className="relative grid min-h-dvh place-items-center overflow-hidden px-4 py-10">
      {/* Ambient brand wash */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(60rem_40rem_at_50%_-10%,color-mix(in_oklch,var(--primary)_14%,transparent),transparent)]"
      />
      <div className="w-full max-w-[26rem]">
        <div className="mb-7 flex flex-col items-center gap-3 text-center">
          <Image src="/mudhotech-logo.png" alt="MudhoTech Solutions" width={144} height={144} className="rounded-xl" priority />
          <div className="space-y-1">
            <h1 className="font-heading text-xl font-semibold tracking-tight">
              MudhoTech Premium School
            </h1>
            <p className="text-sm text-muted-foreground">
              Sign in to your account
            </p>
          </div>
        </div>

        <div className="rounded-2xl border border-border bg-card p-6 shadow-lg sm:p-7">
          <form
            method="post"
            onSubmit={handleSubmit(onSubmit)}
            noValidate
            className="space-y-4"
          >
            {formError ? (
              <Alert variant="destructive">
                <AlertDescription>{formError}</AlertDescription>
              </Alert>
            ) : null}

          <div className="space-y-2">
            <Label htmlFor="username">Username</Label>
            <Input
              id="username"
              autoComplete="username"
              autoFocus
              aria-invalid={!!errors.username}
              aria-describedby={errors.username ? "username-error" : undefined}
              {...register("username")}
            />
            {errors.username ? (
              <p id="username-error" className="text-sm text-destructive">
                {errors.username.message}
              </p>
            ) : null}
          </div>

          <div className="space-y-2">
            <Label htmlFor="password">Password</Label>
            <Input
              id="password"
              type="password"
              autoComplete="current-password"
              aria-invalid={!!errors.password}
              aria-describedby={errors.password ? "password-error" : undefined}
              {...register("password")}
            />
            {errors.password ? (
              <p id="password-error" className="text-sm text-destructive">
                {errors.password.message}
              </p>
            ) : null}
          </div>

            <Button
              type="submit"
              className="mt-1 h-9 w-full"
              disabled={isSubmitting}
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="size-4 animate-spin" aria-hidden /> Signing
                  in…
                </>
              ) : (
                "Sign in"
              )}
            </Button>
          </form>
        </div>

        <p className="mt-5 text-center text-sm text-muted-foreground">
          <Link
            href="/forgot-password"
            className="font-medium text-foreground/70 underline-offset-4 transition-colors hover:text-primary hover:underline"
          >
            Forgot your password?
          </Link>
        </p>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}
