"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ImageIcon, Trash2, Upload } from "lucide-react";
import { useRef } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { ApiError } from "@/services/client";
import { settingsService } from "@/services/settings";

/**
 * The school logo, printed on certificates, ID cards and reports. Uploads go to
 * a dedicated endpoint that checks the file and re-encodes it as a plain PNG.
 */
export function SchoolLogoCard({ canEdit }: { canEdit: boolean }) {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const logo = useQuery({
    queryKey: ["settings", "school", "logo"],
    queryFn: settingsService.getSchoolLogo,
  });

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["settings", "school"] });
    queryClient.invalidateQueries({ queryKey: ["certificates"] });
  };
  const onError = (error: unknown) =>
    toast.error(error instanceof ApiError ? error.message : "Could not update the logo.");

  const upload = useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return settingsService.uploadSchoolLogo(form);
    },
    onSuccess: () => {
      toast.success("Logo updated.");
      refresh();
    },
    onError,
  });

  const remove = useMutation({
    mutationFn: settingsService.removeSchoolLogo,
    onSuccess: () => {
      toast.success("Logo removed.");
      refresh();
    },
    onError,
  });

  const data = logo.data;
  const busy = upload.isPending || remove.isPending;

  return (
    <Card className="max-w-2xl">
      <CardContent className="flex flex-col gap-4 pt-6 sm:flex-row sm:items-center">
        <div className="flex size-28 shrink-0 items-center justify-center rounded-md border bg-[repeating-conic-gradient(#f1f5f9_0%_25%,#fff_0%_50%)] bg-[length:16px_16px]">
          {data?.logo ? (
            // eslint-disable-next-line @next/next/no-img-element -- a data URI, not a remote image
            <img src={data.logo} alt="School logo" className="max-h-24 max-w-24 object-contain" />
          ) : (
            <ImageIcon className="size-8 text-muted-foreground" aria-hidden />
          )}
        </div>
        <div className="min-w-0 flex-1 space-y-2">
          <div>
            <h2 className="font-medium">School logo</h2>
            <p className="text-sm text-muted-foreground">
              Printed on certificates, ID cards and reports. PNG or JPEG, up to 2 MB and at least
              120 pixels across; a square logo of 600 pixels or more prints sharply.
            </p>
            {data?.logo ? (
              <p className="mt-1 text-xs text-muted-foreground">
                Current logo: {data.width_px}×{data.height_px} pixels
              </p>
            ) : null}
          </div>
          {canEdit ? (
            <div className="flex flex-wrap gap-2">
              <input
                ref={input}
                type="file"
                accept="image/png,image/jpeg"
                className="hidden"
                aria-label="Logo image file"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) upload.mutate(file);
                  event.target.value = "";
                }}
              />
              <Button type="button" size="sm" disabled={busy} onClick={() => input.current?.click()}>
                <Upload className="size-4" aria-hidden />
                {upload.isPending ? "Uploading…" : data?.logo ? "Replace logo" : "Upload logo"}
              </Button>
              {data?.logo ? (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => remove.mutate()}
                >
                  <Trash2 className="size-4" aria-hidden />
                  Remove
                </Button>
              ) : null}
            </div>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}
