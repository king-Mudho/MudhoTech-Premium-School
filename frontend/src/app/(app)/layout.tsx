"use client";

import { useRouter, usePathname } from "next/navigation";
import { useEffect } from "react";

import { Header } from "@/components/layout/header";
import { Sidebar } from "@/components/layout/sidebar";
import { ErrorState, LoadingState } from "@/components/shared/states";
import { useAuth } from "@/providers/auth-provider";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, isLoading, sessionError, explicitlyLoggedOut, refresh, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!isLoading && !sessionError && !user) {
      // Preserve where they were headed so the session survives a re-login.
      router.replace(explicitlyLoggedOut ? "/login" : `/login?next=${encodeURIComponent(pathname)}`);
    } else if (user?.must_change_password && pathname !== "/account/password") {
      router.replace("/account/password");
    }
  }, [user, isLoading, sessionError, explicitlyLoggedOut, router, pathname]);

  if (isLoading) {
    return <LoadingState label="Loading your workspace…" className="min-h-dvh" />;
  }

  if (sessionError) {
    return <div className="mx-auto max-w-lg px-4 py-16"><ErrorState title="Unable to check your session" message="The server could not be reached. Check your connection and try again." onRetry={() => { void refresh(); }} /></div>;
  }

  if (!user) return null;

  if (user.must_change_password) {
    if (pathname !== "/account/password") return <LoadingState label="Opening password setup…" className="min-h-dvh" />;
    return (
      <main className="mx-auto max-w-2xl px-4 py-10">
        <p className="mb-6 rounded-lg border bg-card p-4 text-sm">For your account security, change your temporary password before continuing.</p>
        {children}
        <Button variant="outline" className="mt-6" onClick={async () => {
          try { await logout(); router.replace("/login"); }
          catch { toast.error("Could not sign out. Check your connection and try again."); }
        }}>Sign out</Button>
      </main>
    );
  }

  return (
    <div className="flex min-h-dvh bg-background">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header />
        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div className="mx-auto w-full max-w-[88rem]">{children}</div>
        </main>
      </div>
    </div>
  );
}
