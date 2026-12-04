import { useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Loader2, Upload } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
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
import { Skeleton } from "@/components/ui/skeleton";
import { BankError } from "../questions/bank/BankFeedback";
import {
  getTranscriptionSettings,
  uploadTranscription,
  type audioJobSchema,
} from "./listeningApi";

const uploadSchema = z.object({
  title: z.string().trim().min(1, "Donnez un titre.").max(255),
  file: z
    .file("Sélectionnez un fichier audio.")
    .min(1, "Le fichier est vide.")
    .refine(
      (file) => /\.(wav|mp3)$/i.test(file.name),
      "Choisissez un fichier WAV ou MP3.",
    ),
});
type UploadFields = z.infer<typeof uploadSchema>;

export function UploadListeningAudio({
  onQueued,
}: {
  onQueued: (job: z.infer<typeof audioJobSchema>) => void;
}) {
  const [open, setOpen] = useState(false);
  const request = useRef<(UploadFields & { id: string }) | null>(null);
  const settings = useQuery({
    queryKey: ["listening-transcription-settings"],
    queryFn: getTranscriptionSettings,
    enabled: open,
  });
  const form = useForm<UploadFields>({
    resolver: zodResolver(uploadSchema),
    defaultValues: { title: "" },
  });
  const upload = useMutation({
    mutationFn: ({ title, file }: UploadFields) => {
      const prior = request.current;
      const id =
        prior?.file === file && prior.title === title
          ? prior.id
          : crypto.randomUUID();
      request.current = { title, file, id };
      return uploadTranscription(title, file, id);
    },
    onSuccess: (job) => {
      request.current = null;
      form.reset();
      setOpen(false);
      onQueued(job);
    },
  });
  const limits = settings.data;
  const maximumMb = limits ? limits.max_bytes / (1024 * 1024) : null;

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (upload.isPending) return;
        if (!next) {
          form.reset();
          upload.reset();
          request.current = null;
        }
        setOpen(next);
      }}
    >
      <DialogTrigger asChild>
        <Button variant="outline" className="min-h-11 whitespace-normal">
          <Upload aria-hidden="true" /> Importer et transcrire un audio
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Importer un audio à transcrire</DialogTitle>
          <DialogDescription>
            Gemini transcrit le fichier en arrière-plan. L’audio d’origine et le
            transcript privé sont rattachés à un nouveau brouillon à vérifier.
          </DialogDescription>
        </DialogHeader>
        {settings.isPending ? (
          <Skeleton
            className="h-28"
            aria-label="Vérification de la disponibilité"
          />
        ) : settings.isError ? (
          <BankError
            error={settings.error}
            onRetry={() => void settings.refetch()}
          />
        ) : !limits?.available ? (
          <Alert>
            <AlertTitle>Transcription indisponible</AlertTitle>
            <AlertDescription>
              La connexion Gemini doit être configurée sur le serveur.
            </AlertDescription>
          </Alert>
        ) : (
          <form
            className="space-y-4"
            onSubmit={form.handleSubmit((fields) => {
              if (fields.file.size > limits.max_bytes) {
                form.setError("file", {
                  message: `Limitez le fichier à ${maximumMb} Mo.`,
                });
                return;
              }
              upload.mutate(fields);
            })}
          >
            <div className="space-y-2">
              <Label htmlFor="audio-transcription-title">Titre éditorial</Label>
              <Input
                id="audio-transcription-title"
                disabled={upload.isPending}
                aria-invalid={Boolean(form.formState.errors.title)}
                aria-describedby="audio-transcription-title-error"
                {...form.register("title")}
              />
              <p
                id="audio-transcription-title-error"
                className="text-sm text-destructive"
              >
                {form.formState.errors.title?.message}
              </p>
            </div>
            <div className="space-y-2">
              <Label htmlFor="audio-transcription-file">Fichier audio</Label>
              <Controller
                name="file"
                control={form.control}
                render={({ field: { onChange, onBlur, ref, name } }) => (
                  <Input
                    ref={ref}
                    name={name}
                    id="audio-transcription-file"
                    type="file"
                    accept=".wav,.mp3,audio/wav,audio/mpeg"
                    disabled={upload.isPending}
                    aria-invalid={Boolean(form.formState.errors.file)}
                    aria-describedby="audio-transcription-file-hint audio-transcription-file-error"
                    onBlur={onBlur}
                    onChange={(event) => {
                      const file = event.target.files?.[0] ?? null;
                      onChange(file);
                      if (file && !form.getValues("title")) {
                        form.setValue(
                          "title",
                          file.name.replace(/\.[^.]+$/, "").slice(0, 255),
                        );
                      }
                    }}
                  />
                )}
              />
              <p
                id="audio-transcription-file-hint"
                className="text-sm text-muted-foreground"
              >
                WAV ou MP3 · {maximumMb} Mo et 10 minutes maximum.
              </p>
              <p
                id="audio-transcription-file-error"
                className="text-sm text-destructive"
              >
                {form.formState.errors.file?.message}
              </p>
            </div>
            {upload.isError && <BankError error={upload.error} />}
            <DialogFooter>
              <Button
                type="submit"
                className="min-h-11"
                disabled={upload.isPending}
              >
                {upload.isPending && (
                  <Loader2 className="animate-spin" aria-hidden="true" />
                )}
                {upload.isPending
                  ? "Import en cours…"
                  : "Lancer la transcription"}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}
