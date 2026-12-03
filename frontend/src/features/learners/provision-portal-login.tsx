"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";

export function ProvisionPortalLogin({ kind, id, name }: { kind: "learners" | "guardians"; id: number; name: string }) {
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const queryClient = useQueryClient();
  const provision = useMutation({
    mutationFn: () => learnersService.provisionPortalLogin(kind, id, password),
    onSuccess: (result) => {
      toast.success(`Portal login created: ${result.username}. The user must change the password at first sign-in.`);
      setPassword(""); setConfirm(""); setOpen(false);
      void queryClient.invalidateQueries({ queryKey: ["learners"] });
    },
    onError: (error) => toast.error(error instanceof ApiError ? (error.details?.temporary_password?.[0] ?? error.message) : "Could not create the portal login."),
  });
  function changeOpen(next: boolean) { setOpen(next); if (!next) { setPassword(""); setConfirm(""); } }
  return <Dialog open={open} onOpenChange={changeOpen}><DialogTrigger asChild><Button size="sm" variant="outline">Create portal login</Button></DialogTrigger><DialogContent>
    <form method="post" onSubmit={(event) => { event.preventDefault(); if (password && password === confirm) provision.mutate(); }}>
      <DialogHeader><DialogTitle>Create portal login</DialogTitle><DialogDescription>Create an account for {name}. Share the temporary password securely; they must change it at first sign-in.</DialogDescription></DialogHeader>
      <div className="space-y-4 py-4"><div className="space-y-2"><Label htmlFor={`portal-password-${kind}-${id}`}>Temporary password</Label><Input id={`portal-password-${kind}-${id}`} type="password" autoComplete="new-password" minLength={10} value={password} onChange={(event) => setPassword(event.target.value)} required /><p className="text-xs text-muted-foreground">Use at least 10 characters and avoid common passwords.</p></div><div className="space-y-2"><Label htmlFor={`portal-confirm-${kind}-${id}`}>Confirm password</Label><Input id={`portal-confirm-${kind}-${id}`} type="password" autoComplete="new-password" value={confirm} onChange={(event) => setConfirm(event.target.value)} required />{confirm && password !== confirm ? <p className="text-sm text-destructive">Passwords do not match.</p> : null}</div></div>
      <DialogFooter><Button type="button" variant="ghost" onClick={() => changeOpen(false)}>Cancel</Button><Button type="submit" disabled={provision.isPending || password.length < 10 || password !== confirm}>{provision.isPending ? "Creating…" : "Create login"}</Button></DialogFooter>
    </form></DialogContent></Dialog>;
}
