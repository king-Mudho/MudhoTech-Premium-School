"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import { useAuth } from "@/providers/auth-provider";
import type { Gender } from "@/types/learners";

const schema = z.object({
  first_name: z.string().trim().min(1, "First name is required").max(100),
  middle_name: z.string().max(100).optional(),
  last_name: z.string().trim().min(1, "Surname is required").max(100),
  gender: z.enum(["female", "male", "other"]),
  date_of_birth: z.string().min(1, "Date of birth is required"),
  nationality: z.string().trim().min(1, "Nationality is required").max(100),
  country_of_birth: z.string().max(100).optional(),
  place_of_birth: z.string().max(150).optional(),
  home_language: z.string().max(100).optional(),
  other_languages: z.string().max(250).optional(),
  current_address: z.string().optional(),
  previous_school: z.string().optional(),
  email: z.union([z.literal(""), z.string().email("Enter a valid email address")]).optional(),
  admission_no: z.string().optional(),
  phone: z.string().optional(),
});

type FormValues = z.infer<typeof schema>;

export function AdmitLearnerDialog() {
  const queryClient = useQueryClient();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [createLogin, setCreateLogin] = useState(false);
  const { can } = useAuth();

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { first_name: "", middle_name: "", last_name: "", date_of_birth: "", nationality: "" },
  });
  const gender = useWatch({ control: form.control, name: "gender" });

  const admit = useMutation({
    mutationFn: (values: FormValues) =>
      learnersService.create({
        ...values,
        date_of_birth: values.date_of_birth || null,
        admission_no: values.admission_no || undefined,
        create_login: createLogin,
      }),
    onSuccess: (learner) => {
      toast.success(`${learner.full_name} admitted as ${learner.admission_no}.`);
      queryClient.invalidateQueries({ queryKey: ["learners"] });
      setOpen(false);
      form.reset({ first_name: "", middle_name: "", last_name: "", date_of_birth: "", nationality: "" });
      setCreateLogin(false);
      router.push(`/learners/${learner.id}`);
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        if (error.isValidation && error.details) {
          for (const [field, messages] of Object.entries(error.details)) {
            if (field in form.getValues()) {
              form.setError(field as keyof FormValues, { message: messages[0] });
            } else {
              toast.error(messages[0]);
            }
          }
          return;
        }
        // 409 when the admission number is already taken.
        toast.error(error.message);
        return;
      }
      toast.error("Could not admit the learner.");
    },
  });

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm">
          <UserPlus className="size-4" aria-hidden /> Admit learner
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <form
          onSubmit={form.handleSubmit((values) => admit.mutate(values))}
          noValidate
        >
          <DialogHeader>
            <DialogTitle>Admit a learner</DialogTitle>
            <DialogDescription>
              Enter the learner’s details. After saving, link a guardian and enrol the learner into a class. Leave the admission number blank to allocate it automatically.
            </DialogDescription>
          </DialogHeader>

          <div className="grid gap-4 py-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="first_name">First name *</Label>
              <Input id="first_name" {...form.register("first_name")} />
              {form.formState.errors.first_name ? (
                <p className="text-sm text-destructive">
                  {form.formState.errors.first_name.message}
                </p>
              ) : null}
            </div>

            <div className="space-y-2">
              <Label htmlFor="middle_name">Middle name (optional)</Label>
              <Input id="middle_name" {...form.register("middle_name")} />
            </div>

            <div className="space-y-2">
              <Label htmlFor="last_name">Surname *</Label>
              <Input id="last_name" {...form.register("last_name")} />
              {form.formState.errors.last_name ? (
                <p className="text-sm text-destructive">
                  {form.formState.errors.last_name.message}
                </p>
              ) : null}
            </div>

            <div className="space-y-2">
              <Label htmlFor="gender">Gender *</Label>
              <Select
                value={gender ?? ""}
                onValueChange={(v) => form.setValue("gender", v as Gender, { shouldValidate: true })}
              >
                <SelectTrigger id="gender">
                  <SelectValue placeholder="Select gender" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="female">Female</SelectItem>
                  <SelectItem value="male">Male</SelectItem>
                  <SelectItem value="other">Other</SelectItem>
                </SelectContent>
              </Select>
              {form.formState.errors.gender ? <p className="text-sm text-destructive">Select a gender.</p> : null}
            </div>

            <div className="space-y-2">
              <Label htmlFor="date_of_birth">Date of birth *</Label>
              <Input id="date_of_birth" type="date" {...form.register("date_of_birth")} />
              {form.formState.errors.date_of_birth ? <p className="text-sm text-destructive">{form.formState.errors.date_of_birth.message}</p> : null}
            </div>

            {([
              ["nationality", "Nationality *"],
              ["country_of_birth", "Country of birth"],
              ["place_of_birth", "Place of birth"],
              ["home_language", "Home language"],
              ["other_languages", "Other languages"],
              ["current_address", "Residential address"],
              ["previous_school", "Previous school"],
              ["email", "Student email"],
            ] as const).map(([field, label]) => (
              <div className="space-y-2" key={field}>
                <Label htmlFor={field}>{label}</Label>
                <Input id={field} type={field === "email" ? "email" : "text"} {...form.register(field)} />
                {form.formState.errors[field] ? <p className="text-sm text-destructive">{form.formState.errors[field]?.message}</p> : null}
              </div>
            ))}

            <div className="space-y-2">
              <Label htmlFor="admission_no">Admission no. (optional)</Label>
              <Input
                id="admission_no"
                placeholder="Auto"
                {...form.register("admission_no")}
              />
              {form.formState.errors.admission_no ? (
                <p className="text-sm text-destructive">
                  {form.formState.errors.admission_no.message}
                </p>
              ) : null}
            </div>

            <div className="space-y-2">
              <Label htmlFor="phone">Phone</Label>
              <Input id="phone" {...form.register("phone")} />
            </div>

            <label className="flex items-center gap-2 text-sm sm:col-span-2">
              <Checkbox
                checked={createLogin}
                disabled={!can("administration.user", "approve")}
                onCheckedChange={(c) => setCreateLogin(c === true)}
              />
              Create a portal login now (an administrator must set its password afterwards)
            </label>
          </div>

          <DialogFooter>
            <Button type="submit" disabled={admit.isPending}>
              {admit.isPending ? "Admitting…" : "Admit learner"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
