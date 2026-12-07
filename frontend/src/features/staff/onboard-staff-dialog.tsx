"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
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
import { useAuth } from "@/providers/auth-provider";
import { api } from "@/services/client";
import { ApiError } from "@/services/client";
import { staffService } from "@/services/staff";
import type { Paginated, RoleSummary } from "@/types/api";

const schema = z.object({
  first_name: z.string().min(1, "First name is required"),
  last_name: z.string().min(1, "Last name is required"),
  email: z.string().email("Enter a valid email").or(z.literal("")).optional(),
  employee_id: z.string().optional(),
  contact_no: z.string().optional(),
});

type FormValues = z.infer<typeof schema>;

export function OnboardStaffDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [department, setDepartment] = useState<string>("none");
  const [designation, setDesignation] = useState<string>("none");
  const [roleCodes, setRoleCodes] = useState<string[]>([]);
  // BR-STF-007: only an account administrator may give roles while onboarding.
  const { can } = useAuth();
  const canGrantRoles = can("administration.user", "change");

  const departments = useQuery({
    queryKey: ["staff", "departments"],
    queryFn: () => staffService.listDepartments({ page_size: 100 }),
  });
  const designations = useQuery({
    queryKey: ["staff", "designations"],
    queryFn: () => staffService.listDesignations({ page_size: 100 }),
  });
  const roles = useQuery({
    queryKey: ["auth", "roles"],
    queryFn: () =>
      api.get<Paginated<RoleSummary>>("/auth/roles/", {
        params: { page_size: 100 },
      }),
    enabled: canGrantRoles,
  });

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { first_name: "", last_name: "", email: "" },
  });

  const onboard = useMutation({
    mutationFn: (values: FormValues) =>
      staffService.onboard({
        ...values,
        email: values.email || undefined,
        employee_id: values.employee_id || undefined,
        department: department === "none" ? null : Number(department),
        designation: designation === "none" ? null : Number(designation),
        role_codes: canGrantRoles ? roleCodes : [],
      }),
    onSuccess: (staff) => {
      toast.success(`${staff.full_name} onboarded as ${staff.employee_id}.`);
      queryClient.invalidateQueries({ queryKey: ["staff"] });
      setOpen(false);
      setRoleCodes([]);
      setDepartment("none");
      setDesignation("none");
      form.reset({ first_name: "", last_name: "", email: "" });
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        if (error.isValidation && error.details) {
          for (const [field, messages] of Object.entries(error.details)) {
            if (field in form.getValues()) {
              form.setError(field as keyof FormValues, {
                message: messages[0],
              });
            } else {
              toast.error(messages[0]);
            }
          }
          return;
        }
        // 409 for a duplicate employee ID or email.
        toast.error(error.message);
        return;
      }
      toast.error("Could not onboard the staff member.");
    },
  });

  function toggleRole(code: string, checked: boolean) {
    setRoleCodes((prev) =>
      checked ? [...prev, code] : prev.filter((c) => c !== code),
    );
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm">
          <UserPlus className="size-4" aria-hidden /> Onboard staff
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        <form onSubmit={form.handleSubmit((v) => onboard.mutate(v))} noValidate>
          <DialogHeader>
            <DialogTitle>Onboard a staff member</DialogTitle>
            <DialogDescription>
              Creates their profile and a portal login. Leave the employee ID
              blank to allocate the next one.
            </DialogDescription>
          </DialogHeader>

          <div className="grid gap-4 py-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="s-first">First name</Label>
              <Input id="s-first" {...form.register("first_name")} />
              {form.formState.errors.first_name ? (
                <p className="text-sm text-destructive">
                  {form.formState.errors.first_name.message}
                </p>
              ) : null}
            </div>

            <div className="space-y-2">
              <Label htmlFor="s-last">Last name</Label>
              <Input id="s-last" {...form.register("last_name")} />
              {form.formState.errors.last_name ? (
                <p className="text-sm text-destructive">
                  {form.formState.errors.last_name.message}
                </p>
              ) : null}
            </div>

            <div className="space-y-2">
              <Label htmlFor="s-email">Email</Label>
              <Input id="s-email" type="email" {...form.register("email")} />
              {form.formState.errors.email ? (
                <p className="text-sm text-destructive">
                  {form.formState.errors.email.message}
                </p>
              ) : null}
            </div>

            <div className="space-y-2">
              <Label htmlFor="s-empid">Employee ID (optional)</Label>
              <Input
                id="s-empid"
                placeholder="Auto"
                {...form.register("employee_id")}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="s-dept">Department</Label>
              <Select value={department} onValueChange={setDepartment}>
                <SelectTrigger id="s-dept">
                  <SelectValue placeholder="None" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">None</SelectItem>
                  {departments.data?.results.map((d) => (
                    <SelectItem key={d.id} value={String(d.id)}>
                      {d.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-2">
              <Label htmlFor="s-desig">Designation</Label>
              <Select value={designation} onValueChange={setDesignation}>
                <SelectTrigger id="s-desig">
                  <SelectValue placeholder="None" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">None</SelectItem>
                  {designations.data?.results.map((d) => (
                    <SelectItem key={d.id} value={String(d.id)}>
                      {d.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {canGrantRoles ? (
              <div className="space-y-2 sm:col-span-2">
                <Label>Roles</Label>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                  {roles.data?.results.map((role) => (
                    <label
                      key={role.id}
                      className="flex items-center gap-2 rounded-md border p-2 text-sm"
                    >
                      <Checkbox
                        checked={roleCodes.includes(role.code)}
                        onCheckedChange={(c) =>
                          toggleRole(role.code, c === true)
                        }
                      />
                      {role.name}
                    </label>
                  ))}
                </div>
                <p className="text-xs text-muted-foreground">
                  A staff member may hold several roles — all of them apply.
                </p>
              </div>
            ) : (
              <p className="text-xs text-muted-foreground sm:col-span-2">
                Roles are given by an account administrator once the staff
                member is onboarded.
              </p>
            )}
          </div>

          <DialogFooter>
            <Button type="submit" disabled={onboard.isPending}>
              {onboard.isPending ? "Onboarding…" : "Onboard"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
