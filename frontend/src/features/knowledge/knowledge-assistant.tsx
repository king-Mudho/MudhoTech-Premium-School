"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { BookOpen, MessageCircle, Send, Sparkles, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { api } from "@/services/client";

type Topic = { title: string; path: string };
type Reply = { answer: string; mode: "ai" | "guide"; links: Topic[]; notice?: string };
type Message = { question: string; reply: Reply };

export function KnowledgeAssistant() {
  const [open, setOpen] = useState(false);
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [failure, setFailure] = useState("");
  const help = useQuery({
    queryKey: ["knowledge", "topics"],
    queryFn: () => api.get<{ mode: "ai" | "guide"; topics: Topic[] }>("/knowledge/"),
    enabled: open,
  });
  const ask = useMutation({
    mutationFn: (text: string) => api.post<Reply>("/knowledge/", { question: text, history: messages.slice(-4).map((item) => item.question.slice(0, 600)) }),
    onSuccess: (reply, text) => { setMessages((current) => [...current, { question: text, reply }]); setQuestion(""); setFailure(""); },
    onError: () => setFailure("The assistant could not respond. Please try again."),
  });
  function submit(text: string) {
    const trimmed = text.trim();
    if (!trimmed || ask.isPending) return;
    setFailure("");
    ask.mutate(trimmed);
  }

  return <Sheet open={open} onOpenChange={setOpen}>
    <SheetTrigger asChild><Button variant="outline" size="sm" aria-label="Open knowledge assistant" className="border-primary/20 bg-primary/5 text-primary hover:bg-primary/10"><Sparkles className="size-4" aria-hidden /><span className="hidden sm:inline">Ask assistant</span></Button></SheetTrigger>
    <SheetContent side="right" className="w-full gap-0 p-0 sm:max-w-lg">
      <SheetHeader className="border-b bg-gradient-to-br from-primary/10 via-background to-background px-6 py-6 pe-14">
        <div className="mb-3 grid size-10 place-items-center rounded-xl bg-primary text-primary-foreground shadow-sm"><Sparkles className="size-5" aria-hidden /></div>
        <SheetTitle className="text-lg">Knowledge assistant</SheetTitle>
        <SheetDescription>Find your way around the school system.</SheetDescription>
        <span className="mt-2 inline-flex w-fit items-center gap-1.5 rounded-full border bg-background px-2.5 py-1 text-xs font-medium text-muted-foreground"><span className="size-1.5 rounded-full bg-emerald-500" />{help.isLoading ? "Connecting…" : help.isError ? "Unavailable" : help.data?.mode === "ai" ? "AI assistance enabled" : "Built-in guide"}</span>
      </SheetHeader>
      <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-5 py-5" aria-live="polite">
        {messages.length === 0 ? <>
          <div className="rounded-2xl border bg-muted/30 p-4"><p className="font-semibold">How can I help?</p><p className="mt-1 text-sm leading-relaxed text-muted-foreground">{help.data?.mode === "ai" ? "Ask a learning question or get help using the system. Product guidance is limited to the areas available to your role." : "Ask how to use a feature, or choose a topic below. Answers come from the system guide and the areas available to your role."}</p></div>
          <div><p className="mb-3 text-xs font-semibold uppercase tracking-wider text-muted-foreground">Explore a topic</p>
            {help.isLoading ? <p className="text-sm text-muted-foreground">Loading topics…</p> : help.isError ? <div className="text-sm text-destructive">Could not load help. <button className="underline" onClick={() => help.refetch()}>Try again</button></div> : <div className="grid gap-2">{help.data?.topics.slice(0, 6).map((topic) => <button key={topic.path} type="button" onClick={() => submit(topic.title)} disabled={ask.isPending} className="flex items-center gap-3 rounded-xl border bg-card px-3 py-3 text-left text-sm transition-colors hover:border-primary/40 hover:bg-primary/5"><BookOpen className="size-4 shrink-0 text-primary" aria-hidden /><span>{topic.title}</span></button>)}</div>}
          </div>
        </> : messages.map((item, index) => <div key={`${index}-${item.question}`} className="space-y-3">
          <div className="ml-8 rounded-2xl rounded-br-sm bg-primary px-4 py-3 text-sm text-primary-foreground">{item.question}</div>
          <div className="mr-4 rounded-2xl rounded-bl-sm border bg-card px-4 py-3 text-sm leading-relaxed"><div className="mb-2 flex items-center gap-2 text-xs font-semibold text-primary"><MessageCircle className="size-3.5" aria-hidden />{item.reply.mode === "ai" ? "AI answer" : "System guide"}</div><p className="whitespace-pre-wrap">{item.reply.answer}</p>{item.reply.notice ? <p className="mt-3 text-xs text-muted-foreground">{item.reply.notice}</p> : null}{item.reply.links.length ? <div className="mt-3 flex flex-wrap gap-2">{item.reply.links.map((link) => <Link key={link.path} href={link.path} onClick={() => setOpen(false)} className="rounded-full border border-primary/20 px-3 py-1 text-xs font-medium text-primary hover:bg-primary/5">{link.title} →</Link>)}</div> : null}</div>
        </div>)}
        {ask.isPending ? <p role="status" className="text-sm text-muted-foreground">Finding an answer…</p> : null}
        {failure ? <p role="alert" className="text-sm text-destructive">{failure}</p> : null}
      </div>
      <div className="border-t bg-background p-4">
        <p className="mb-3 text-xs leading-relaxed text-muted-foreground">{help.data?.mode === "ai" ? "Your questions in this conversation are sent to OpenAI. Do not include private learner or staff information." : "Built-in guide mode. AI answers require administrator setup."}</p>
        <form className="flex gap-2" onSubmit={(event) => { event.preventDefault(); submit(question); }}><label htmlFor="knowledge-question" className="sr-only">Ask a question</label><Input id="knowledge-question" maxLength={1200} value={question} disabled={ask.isPending} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask a question…" /><Button type="submit" size="icon" disabled={!question.trim() || ask.isPending} aria-label="Send question"><Send className="size-4" aria-hidden /></Button></form>
        {messages.length ? <button type="button" onClick={() => setMessages([])} className="mt-3 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"><Trash2 className="size-3" aria-hidden /> Clear conversation</button> : null}
      </div>
    </SheetContent>
  </Sheet>;
}
