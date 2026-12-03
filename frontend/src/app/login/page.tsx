"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import Image from "next/image";
import { Suspense, useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { Eye, EyeOff, Loader2 } from "lucide-react";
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
  const [showPassword, setShowPassword] = useState(false);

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
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,43%)_1fr]">
      {/* ------------------------------------------------ brand panel */}
      <aside className="relative hidden overflow-hidden bg-[#0b2344] px-14 py-12 text-white lg:flex lg:flex-col">
        <div aria-hidden className="pointer-events-none absolute -right-40 -top-56 size-[38rem] rounded-full border-[80px] border-white/[0.06]" />
        <div className="relative flex items-center gap-3">
          <Image src="/mudhotech-logo.png" alt="" width={44} height={44} className="rounded-xl bg-white" priority />
          <div className="leading-tight">
            <p className="font-semibold">MudhoTech</p>
            <p className="text-sm text-white/60">Premium School</p>
          </div>
        </div>
        <div className="relative my-auto max-w-md">
          <h2 className="text-4xl font-semibold leading-tight tracking-tight">Everything your school runs on, in one place.</h2>
          <p className="mt-4 text-white/70">Registers, fees, results and messages for staff, parents and learners.</p>
          <ul className="mt-7 space-y-3 text-sm">
            {["Take the register in under a minute", "Parents see homework and results the same day", "Every action checked against your role"].map((line) => (
              <li key={line} className="flex items-center gap-3">
                <span aria-hidden className="size-2 rounded-full bg-sky-300" />
                {line}
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs text-white/50">© {new Date().getFullYear()} MudhoTech Solutions</p>
      </aside>

      {/* ------------------------------------------------ form */}
      <main className="grid place-items-center bg-muted/40 px-4 py-10 sm:px-8">
        <div className="w-full max-w-[24rem]">
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <Image src="/mudhotech-logo.png" alt="" width={44} height={44} className="rounded-xl" priority />
            <div className="leading-tight">
              <p className="font-semibold">MudhoTech</p>
              <p className="text-sm text-muted-foreground">Premium School</p>
            </div>
          </div>

          <h1 className="text-[28px] font-semibold tracking-tight">Welcome back</h1>
          <p className="mt-2 text-sm text-muted-foreground">Sign in with the username your school gave you.</p>

          <form method="post" onSubmit={handleSubmit(onSubmit)} noValidate className="mt-7 space-y-4">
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
                placeholder="e.g. tmoyo or LADM00045"
                className="h-11 bg-card"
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
              <div className="flex items-center justify-between gap-3">
                <Label htmlFor="password">Password</Label>
                <Link href="/forgot-password" className="text-sm font-medium text-primary underline-offset-4 hover:underline">
                  Forgot password?
                </Link>
              </div>
              <div className="relative">
                <Input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  className="h-11 bg-card pe-11"
                  aria-invalid={!!errors.password}
                  aria-describedby={errors.password ? "password-error" : undefined}
                  {...register("password")}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
                  className="absolute inset-y-0 end-0 grid w-11 place-items-center rounded-e-md text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {showPassword ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
                </button>
              </div>
              {errors.password ? (
                <p id="password-error" className="text-sm text-destructive">
                  {errors.password.message}
                </p>
              ) : null}
            </div>

            <Button type="submit" className="mt-2 h-11 w-full" disabled={isSubmitting}>
              {isSubmitting ? (
                <>
                  <Loader2 className="size-4 animate-spin" aria-hidden /> Signing in…
                </>
              ) : (
                "Sign in"
              )}
            </Button>
          </form>

          <p className="mt-5 rounded-xl bg-primary/10 px-4 py-3 text-sm text-foreground/80">
            Parent or learner? Your login is printed on the admission letter. Ask the school office if you can’t find it.
          </p>
        </div>
      </main>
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
