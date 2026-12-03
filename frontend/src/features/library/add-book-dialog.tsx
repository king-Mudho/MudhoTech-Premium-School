"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/client";
import { libraryService } from "@/services/library";

export function AddBookDialog() {
  const [open, setOpen] = useState(false);
  const [accession, setAccession] = useState("");
  const [title, setTitle] = useState("");
  const [author, setAuthor] = useState("");
  const [isbn, setIsbn] = useState("");
  const [rack, setRack] = useState("");
  const [copies, setCopies] = useState("1");
  const [cost, setCost] = useState("0.00");
  const queryClient = useQueryClient();
  const create = useMutation({
    mutationFn: () => libraryService.createBook({ accession_no: accession.trim(), title: title.trim(), author: author.trim(), isbn: isbn.trim(), rack: rack.trim(), total_copies: Number(copies), unit_cost: cost }),
    onSuccess: () => { toast.success("Book added to the catalogue."); setOpen(false); setAccession(""); setTitle(""); setAuthor(""); setIsbn(""); setRack(""); setCopies("1"); setCost("0.00"); void queryClient.invalidateQueries({ queryKey: ["library"] }); },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Could not add the book."),
  });
  return <Dialog open={open} onOpenChange={setOpen}><DialogTrigger asChild><Button><Plus className="size-4" /> Add book</Button></DialogTrigger><DialogContent>
    <form method="post" onSubmit={(event) => { event.preventDefault(); create.mutate(); }} className="space-y-4">
      <DialogHeader><DialogTitle>Add a book</DialogTitle><DialogDescription>Record a title and the number of physical copies held by the library.</DialogDescription></DialogHeader>
      <div className="grid gap-4 sm:grid-cols-2"><div className="space-y-2"><Label htmlFor="book-accession">Accession number</Label><Input id="book-accession" value={accession} onChange={(e) => setAccession(e.target.value)} maxLength={50} required /></div><div className="space-y-2"><Label htmlFor="book-title">Title</Label><Input id="book-title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={250} required /></div><div className="space-y-2"><Label htmlFor="book-author">Author</Label><Input id="book-author" value={author} onChange={(e) => setAuthor(e.target.value)} maxLength={200} /></div><div className="space-y-2"><Label htmlFor="book-isbn">ISBN</Label><Input id="book-isbn" value={isbn} onChange={(e) => setIsbn(e.target.value)} maxLength={20} /></div><div className="space-y-2"><Label htmlFor="book-rack">Rack</Label><Input id="book-rack" value={rack} onChange={(e) => setRack(e.target.value)} maxLength={50} /></div><div className="space-y-2"><Label htmlFor="book-copies">Copies held</Label><Input id="book-copies" type="number" min={0} max={32767} step={1} value={copies} onChange={(e) => setCopies(e.target.value)} required /></div><div className="space-y-2"><Label htmlFor="book-cost">Cost per copy (base currency)</Label><Input id="book-cost" type="number" min={0} step="0.0001" value={cost} onChange={(e) => setCost(e.target.value)} required /></div></div>
      <DialogFooter><Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" disabled={create.isPending || !accession.trim() || !title.trim() || copies === "" || cost === ""}>{create.isPending ? "Saving…" : "Save book"}</Button></DialogFooter>
    </form></DialogContent></Dialog>;
}
