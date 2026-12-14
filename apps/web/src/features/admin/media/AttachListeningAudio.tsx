import { useId, useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { zodResolver } from "@hookform/resolvers/zod";
import { Controller, useForm } from "react-hook-form";
import { Loader2, Upload } from "lucide-react";
import { z } from "zod";
import { ApiError } from "@/core/api";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { BankError } from "../questions/bank/BankFeedback";
import { uploadTranscriptAudio } from "./listeningApi";

const schema = z.object({
  file: z.file("Sélectionnez un fichier audio.")
    .min(1, "Le fichier est vide.")
    .max(10 * 1024 * 1024, "Le fichier dépasse 10 Mo.")
    .refine((file) => /\.(wav|mp3)$/i.test(file.name), "Choisissez un fichier WAV ou MP3."),
});
type Upload = z.infer<typeof schema>;

export function AttachListeningAudio({
  stimulusId,
  title,
  version,
  hasAudio,
  disabled,
  onAttached,
  onReload,
}: {
  stimulusId: string;
  title: string;
  version: number;
  hasAudio: boolean;
  disabled: boolean;
  onAttached: () => void;
  onReload: () => void;
}) {
  const [open, setOpen] = useState(false);
  const fileId = useId();
  const request = useRef<{ file: File; version: number; id: string } | null>(null);
  const form = useForm<Upload>({ resolver: zodResolver(schema) });
  const action = hasAudio ? "Remplacer l’audio" : "Joindre un audio";
  const upload = useMutation({
    mutationFn: ({ file }: Upload) => {
      const prior = request.current;
      const id = prior?.file === file && prior.version === version ? prior.id : crypto.randomUUID();
      request.current = { file, version, id };
      return uploadTranscriptAudio(stimulusId, version, file, id);
    },
    onSuccess: () => {
      request.current = null;
      form.reset();
      setOpen(false);
      onAttached();
    },
  });
  const conflict = upload.error instanceof ApiError && upload.error.code === "CONCURRENT_MODIFICATION_CONFLICT";

  return (
    <Dialog open={open} onOpenChange={(next) => {
      if (upload.isPending) return;
      if (!next) {
        form.reset();
        upload.reset();
        request.current = null;
      }
      setOpen(next);
    }}>
      <DialogTrigger asChild>
        <Button type="button" variant="outline" disabled={disabled} className="min-h-11">
          <Upload aria-hidden="true" /> {action}
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{action}</DialogTitle>
          <DialogDescription className="break-words">
            Le fichier sera rattaché à « {title} » dans une nouvelle version du document.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={form.handleSubmit((values) => upload.mutate(values))} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor={fileId}>Fichier audio</Label>
            <Controller name="file" control={form.control} render={({ field }) => (
              <Input
                id={fileId}
                name={field.name}
                ref={field.ref}
                type="file"
                accept=".wav,.mp3,audio/wav,audio/mpeg"
                disabled={upload.isPending}
                aria-invalid={Boolean(form.formState.errors.file)}
                aria-describedby={`${fileId}-hint${form.formState.errors.file ? ` ${fileId}-error` : ""}`}
                onBlur={field.onBlur}
                onChange={(event) => field.onChange(event.target.files?.[0] ?? null)}
              />
            )} />
            <p id={`${fileId}-hint`} className="text-sm text-muted-foreground">
              WAV ou MP3 · 10 Mo et 10 minutes maximum.
            </p>
            {form.formState.errors.file && (
              <p id={`${fileId}-error`} role="alert" className="text-sm text-destructive">
                {form.formState.errors.file.message}
              </p>
            )}
          </div>
          {upload.isError && <BankError error={upload.error} onRetry={conflict ? () => {
            upload.reset();
            onReload();
          } : undefined} />}
          <DialogFooter>
            <DialogClose asChild>
              <Button type="button" variant="outline" disabled={upload.isPending} className="min-h-11">
                Annuler
              </Button>
            </DialogClose>
            <Button type="submit" disabled={upload.isPending || disabled || conflict} className="min-h-11">
              {upload.isPending && <Loader2 aria-hidden="true" className="motion-safe:animate-spin" />}
              {upload.isPending ? "Import en cours…" : action}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
