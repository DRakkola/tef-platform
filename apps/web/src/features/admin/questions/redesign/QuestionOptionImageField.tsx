import { useId, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ImageIcon, Loader2 } from "lucide-react";
import { z } from "zod";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { getMediaPresignedUrl, uploadMediaAsset } from "../../api";
import type { QuestionOptionImageEdit } from "../../types";
import { safeMediaUrl } from "../bank/mediaSafety";
import type { OptionImageBlock } from "./questionOptionImages";

const imageFile = z.file().min(1).max(10 * 1024 * 1024).mime([
  "image/png",
  "image/jpeg",
  "image/webp",
]);

export type OptionImageUpdate = (
  current: QuestionOptionImageEdit | null | undefined,
) => QuestionOptionImageEdit | null;

export function QuestionOptionImageField({
  letter,
  saved,
  current,
  required,
  disabled,
  loading,
  loadError,
  retry,
  onChange,
  onUploadChange,
}: {
  letter: string;
  saved?: OptionImageBlock & { url?: string };
  current?: QuestionOptionImageEdit | null;
  required: boolean;
  disabled: boolean;
  loading: boolean;
  loadError: boolean;
  retry: () => void;
  onChange: (update: OptionImageUpdate) => void;
  onUploadChange?: (busy: boolean) => void;
}) {
  const id = useId();
  const [fileError, setFileError] = useState("");
  const [brokenUrl, setBrokenUrl] = useState<string>();
  const upload = useMutation({
    mutationFn: (file: File) => uploadMediaAsset(file, file.name.slice(0, 255), "image"),
    onSuccess: (media) => {
      onChange((value) => ({
        media_asset_id: media.id,
        alternative_text: value?.alternative_text ?? saved?.alternative_text ?? "",
      }));
    },
    onSettled: () => onUploadChange?.(false),
  });
  const draftPreview = useQuery({
    queryKey: ["admin-media", "option-image", current?.media_asset_id],
    queryFn: () => getMediaPresignedUrl(current!.media_asset_id!, 300),
    enabled: Boolean(current?.media_asset_id),
    staleTime: 240_000,
    retry: false,
  });
  const hasImage = current !== null && Boolean(current?.media_asset_id || saved);
  const preview = current?.media_asset_id ? draftPreview.data?.url : saved?.url;
  const url = preview && safeMediaUrl(preview) ? preview : undefined;
  const waitingForPreview = current?.media_asset_id ? draftPreview.isFetching : loading;
  const previewError = current?.media_asset_id ? draftPreview.isError : loadError;
  const retryPreview = () => {
    setBrokenUrl(undefined);
    if (current?.media_asset_id) void draftPreview.refetch();
    else retry();
  };
  const alt = current?.alternative_text ?? saved?.alternative_text ?? "";

  return (
    <div className="space-y-3 rounded-2xl border bg-surface-muted p-3">
      {hasImage && (
        <div className="grid gap-3 sm:grid-cols-[minmax(0,10rem)_minmax(0,1fr)]">
          {url && brokenUrl !== url ? (
            <img
              src={url}
              alt={alt || `Aperçu de l’image de l’option ${letter}`}
              className="aspect-[4/3] w-full rounded-lg border bg-card object-contain"
              onError={() => setBrokenUrl(url)}
            />
          ) : waitingForPreview ? (
            <Skeleton className="aspect-[4/3] w-full rounded-lg" aria-label="Chargement de l’image" />
          ) : (
            <div className="flex min-h-24 flex-col items-center justify-center gap-2 rounded-lg border border-dashed px-3 text-center text-sm text-muted-foreground">
              <ImageIcon className="size-5" aria-hidden />
              {previewError || (Boolean(url) && brokenUrl === url) ? (
                <Button type="button" variant="ghost" className="min-h-11" onClick={retryPreview}>
                  Réessayer l’aperçu
                </Button>
              ) : "Image à fournir"}
            </div>
          )}
          <div className="min-w-0 space-y-2">
            <Label htmlFor={`${id}-alt`}>Texte alternatif de l’option {letter}</Label>
            <Input
              id={`${id}-alt`}
              value={alt}
              maxLength={1000}
              className="min-h-11"
              onChange={(event) => {
                const alternative_text = event.currentTarget.value;
                onChange((value) => ({ ...value, alternative_text }));
              }}
              disabled={disabled}
              placeholder="Décrivez ce que l’image montre"
            />
          </div>
        </div>
      )}
      {!disabled && (
        <div className="flex flex-wrap items-center gap-2">
          <Input
            id={`${id}-file`}
            type="file"
            className="peer sr-only"
            accept="image/png,image/jpeg,image/webp"
            disabled={upload.isPending}
            onChange={(event) => {
              const input = event.currentTarget;
              const file = input.files?.[0];
              input.value = "";
              if (!file) return;
              const parsed = imageFile.safeParse(file);
              setFileError(parsed.success ? "" : "Choisissez une image PNG, JPEG ou WebP de 10 Mo maximum.");
              upload.reset();
              if (parsed.success) {
                onUploadChange?.(true);
                upload.mutate(parsed.data);
              }
            }}
          />
          <Label
            htmlFor={`${id}-file`}
            className={`${buttonVariants({ variant: "outline", size: "sm" })} min-h-11 cursor-pointer peer-focus-visible:ring-2 peer-focus-visible:ring-ring`}
          >
            {upload.isPending ? <Loader2 className="size-4 motion-safe:animate-spin" /> : <ImageIcon className="size-4" />}
            {upload.isPending ? "Téléversement…" : `${hasImage && url ? "Remplacer" : "Importer"} l’image ${letter}`}
          </Label>
          {!required && hasImage && (
            <Button type="button" variant="ghost" className="min-h-11" disabled={upload.isPending} onClick={() => onChange(() => null)}>
              Retirer l’image
            </Button>
          )}
        </div>
      )}
      {(fileError || upload.isError) && (
        <Alert variant="destructive">
          <AlertTitle>Image non importée</AlertTitle>
          <AlertDescription>{fileError || "Le fichier n’a pas été téléversé. Réessayez."}</AlertDescription>
        </Alert>
      )}
    </div>
  );
}
