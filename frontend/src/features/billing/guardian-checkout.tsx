"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/providers/auth-provider";
import { guardianPaymentStatus, hasUnresolvedGuardianPayment } from "@/lib/guardian-payment-state.mjs";
import { api, ApiError } from "@/services/client";

type Attempt = { reference: string; request_id: string | null; amount: string; currency: string; status: string; initiation_state: string; requires_review: boolean; instructions: string };
type Attempts = { available: boolean; results: Attempt[] };

export function GuardianCheckout({ learnerId }: { learnerId: string }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [amount, setAmount] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const memoryRequestId = useRef<{ key: string; id: string } | null>(null);
  const key = ["guardian-paynow-attempts", user?.id, learnerId];
  const attempts = useQuery({ queryKey: key, queryFn: () => api.get<Attempts>("/billing/paynow/checkout/", { params: { learner: learnerId } }), enabled: Boolean(user), retry: false });
  const storageKey = `paynow-checkout-${user?.id}-${learnerId}`;
  const pending = hasUnresolvedGuardianPayment(attempts.data?.results ?? []);

  const start = useMutation({
    mutationFn: () => {
      let requestId = memoryRequestId.current?.key === storageKey ? memoryRequestId.current.id : null;
      try {
        requestId ||= sessionStorage.getItem(storageKey);
        const old = attempts.data?.results.find((item) => item.request_id === requestId);
        if (old?.status === "posted" && !old.requires_review) requestId = null;
        requestId ||= crypto.randomUUID();
        sessionStorage.setItem(storageKey, requestId);
      } catch {
        requestId ||= crypto.randomUUID();
      }
      memoryRequestId.current = { key: storageKey, id: requestId };
      return api.post<Attempt>("/billing/paynow/checkout/", { learner: Number(learnerId), amount, phone, email, request_id: requestId });
    },
    onSuccess: () => { toast.success("Payment request recorded. Check its status below."); void queryClient.invalidateQueries({ queryKey: key }); },
    onError: (error) => { toast.error(error instanceof ApiError ? error.message : "Could not confirm the request. Refresh the school record before trying again."); void queryClient.invalidateQueries({ queryKey: key }); },
  });

  return <Card className="print:hidden"><CardHeader><CardTitle>Pay with EcoCash</CardTitle></CardHeader><CardContent className="space-y-4 text-sm">
    {attempts.isLoading ? <p>Loading payment availability…</p> : attempts.isError ? <p>Payment availability could not be loaded. <Button type="button" size="sm" variant="outline" onClick={() => { void attempts.refetch(); }}>Try again</Button></p> : <>
      {!attempts.data?.available && <p>Online payment is currently unavailable. Contact the school for payment options.</p>}
      {attempts.data?.results.length ? <div className="space-y-2"><p className="font-medium">Recent payment attempts</p><ul className="space-y-2">{attempts.data.results.map((item) => <li key={item.reference} className="rounded-md border p-3"><p>{item.currency} {item.amount} · <strong>{guardianPaymentStatus(item)}</strong></p><p className="break-all text-xs text-muted-foreground">Reference: {item.reference}</p>{item.instructions && <p className="mt-1 whitespace-pre-wrap">{item.instructions}</p>}</li>)}</ul><Button type="button" size="sm" variant="outline" disabled={attempts.isFetching} onClick={() => { void attempts.refetch(); }}>Refresh school record</Button></div> : null}
      {pending && <p className="rounded-md border border-amber-500/40 bg-amber-500/10 p-3">An earlier attempt is unresolved. Do not make another payment until the school confirms its outcome.</p>}
      {attempts.data?.available && !pending && <form className="grid gap-3 sm:grid-cols-2" onSubmit={(event) => { event.preventDefault(); start.mutate(); }}>
        <p className="text-muted-foreground sm:col-span-2">Enter an amount no greater than the current balance after available credit. Check your phone for the EcoCash prompt; starting a request does not confirm payment.</p>
        <div><Label htmlFor={`checkout-amount-${learnerId}`}>Amount</Label><Input id={`checkout-amount-${learnerId}`} type="number" min="0.01" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} required /></div>
        <div><Label htmlFor={`checkout-phone-${learnerId}`}>EcoCash number</Label><Input id={`checkout-phone-${learnerId}`} inputMode="numeric" pattern="(?:0[0-9]{9}|263[0-9]{9})" value={phone} onChange={(event) => setPhone(event.target.value)} required /></div>
        <div className="sm:col-span-2"><Label htmlFor={`checkout-email-${learnerId}`}>Email address</Label><Input id={`checkout-email-${learnerId}`} type="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></div>
        <div className="sm:col-span-2"><Button type="submit" disabled={start.isPending}>{start.isPending ? "Starting…" : "Start EcoCash payment"}</Button></div>
      </form>}
    </>}
  </CardContent></Card>;
}
