"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Loader2 } from "lucide-react";
import { z } from "zod";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { authService } from "@/services/auth";

const requestSchema = z.object({
  username_or_email: z.string().min(1, "Enter your username or email"),
});
const confirmSchema = z.object({
  token: z.string().min(1, "Paste the token from your email"),
  new_password: z.string().min(10, "Use at least 10 characters"),
});

export default function ForgotPasswordPage() {
  const [sent, setSent] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setErrorMessage] = useState<string | null>(null);

  const requestForm = useForm<z.infer<typeof requestSchema>>({
    resolver: zodResolver(requestSchema),
  });
  const confirmForm = useForm<z.infer<typeof confirmSchema>>({
    resolver: zodResolver(confirmSchema),
  });

  return (
    <div className="grid min-h-dvh place-items-center px-4 py-10">
      <div className="w-full max-w-sm space-y-6">
        <div className="text-center">
          <h1 className="text-xl font-semibold tracking-tight">Reset your password</h1>
          <p className="text-sm text-muted-foreground">
            We&apos;ll email you a single-use token.
          </p>
        </div>

        {error ? (
          <Alert variant="destructive">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        ) : null}

        {done ? (
          <Alert>
            <AlertDescription>
              Password updated. You can now{" "}
              <Link href="/login" className="underline underline-offset-4">
                sign in
              </Link>
              .
            </AlertDescription>
          </Alert>
        ) : (
          <>
            {!sent ? (
              <form
                className="space-y-4"
                onSubmit={requestForm.handleSubmit(async (values) => {
                  setErrorMessage(null);
                  try {
                    await authService.requestPasswordReset(values.username_or_email);
                    setSent(true);
                  } catch {
                    setErrorMessage("Could not reach the server. Try again.");
                  }
                })}
              >
                <div className="space-y-2">
                  <Label htmlFor="identifier">Username or email</Label>
                  <Input id="identifier" autoFocus {...requestForm.register("username_or_email")} />
                  {requestForm.formState.errors.username_or_email ? (
                    <p className="text-sm text-destructive">
                      {requestForm.formState.errors.username_or_email.message}
                    </p>
                  ) : null}
                </div>
                <Button
                  type="submit"
                  className="w-full"
                  disabled={requestForm.formState.isSubmitting}
                >
                  {requestForm.formState.isSubmitting ? (
                    <>
                      <Loader2 className="size-4 animate-spin" aria-hidden /> Sending…
                    </>
                  ) : (
                    "Send reset token"
                  )}
                </Button>
              </form>
            ) : (
              <>
                <Alert>
                  <AlertDescription>
                    If that account exists, a reset token has been sent. Paste it below.
                  </AlertDescription>
                </Alert>
                <form
                  className="space-y-4"
                  onSubmit={confirmForm.handleSubmit(async (values) => {
                    setErrorMessage(null);
                    try {
                      await authService.confirmPasswordReset(
                        values.token,
                        values.new_password
                      );
                      setDone(true);
                    } catch (err) {
                      setErrorMessage(
                        err instanceof Error ? err.message : "Reset failed."
                      );
                    }
                  })}
                >
                  <div className="space-y-2">
                    <Label htmlFor="token">Reset token</Label>
                    <Input id="token" {...confirmForm.register("token")} />
                    {confirmForm.formState.errors.token ? (
                      <p className="text-sm text-destructive">
                        {confirmForm.formState.errors.token.message}
                      </p>
                    ) : null}
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="new_password">New password</Label>
                    <Input
                      id="new_password"
                      type="password"
                      autoComplete="new-password"
                      {...confirmForm.register("new_password")}
                    />
                    {confirmForm.formState.errors.new_password ? (
                      <p className="text-sm text-destructive">
                        {confirmForm.formState.errors.new_password.message}
                      </p>
                    ) : null}
                  </div>
                  <Button
                    type="submit"
                    className="w-full"
                    disabled={confirmForm.formState.isSubmitting}
                  >
                    Set new password
                  </Button>
                </form>
              </>
            )}
          </>
        )}

        <p className="text-center text-sm text-muted-foreground">
          <Link href="/login" className="underline underline-offset-4">
            Back to sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
