import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { z } from "zod";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { apiClient } from "@/core/api";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Sheet,
  SheetTrigger,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet";
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from "@/components/ui/table";
import {
  safeAssetPath,
  safeMediaUrl,
} from "@/features/admin/questions/bank/mediaSafety";
import type { DiagnosticStimulus } from "../diagnosticContracts";

const assetsSchema = z.object({
  items: z.array(
    z.object({
      path: z.string(),
      url: z.string(),
      media_type: z.string(),
      asset: z.object({ id: z.string(), revision: z.number() }).nullish(),
    }),
  ),
  total: z.number().int().nonnegative(),
});
export function DiagnosticDocument({
  stimulus,
  attemptId,
  questionId,
  onReady,
  assetEndpoint,
  includeAudio = false,
}: {
  stimulus: DiagnosticStimulus;
  attemptId: string;
  questionId: string;
  onReady: (ready: boolean) => void;
  assetEndpoint?: string;
  includeAudio?: boolean;
}) {
  const presentation = stimulus.student_presentation;
  const references = [
    ...(presentation?.asset_refs ?? []),
    ...(stimulus.images ?? []).map((image) => image.asset),
    ...(stimulus.audio_assets ?? []),
  ];
  const referenceKeys = new Set(
    references.map((ref) => `${ref.id}:${ref.revision}`),
  );
  const needsAssets = references.length > 0;
  const legacyImage = !presentation && !includeAudio && stimulus.media_url;
  const legacyAudio = !presentation && includeAudio && stimulus.media_url;
  const [loadedImages, setLoadedImages] = useState<string[]>([]);
  const [imageFailed, setImageFailed] = useState(false);
  const [imageAttempt, setImageAttempt] = useState(0);
  const imageLoaded = (url: string) =>
    setLoadedImages((previous) =>
      previous.includes(url) ? previous : [...previous, url],
    );
  const assets = useQuery({
    queryKey: [
      "candidate-document",
      attemptId,
      questionId,
      stimulus.id,
      assetEndpoint,
      "assets",
    ],
    queryFn: async () => {
      const endpoint =
        assetEndpoint ||
        `/guest/diagnostic/attempts/${attemptId}/questions/${questionId}/assets`;
      const first = assetsSchema.parse(
        await apiClient(`${endpoint}?page=1&page_size=100`, {
          credentials: "include",
        }),
      );
      const count = first.total;
      const rest = await Promise.all(
        Array.from(
          { length: Math.max(0, Math.ceil(count / 100) - 1) },
          async (_, i) =>
            assetsSchema.parse(
              await apiClient(`${endpoint}?page=${i + 2}&page_size=100`, {
                credentials: "include",
              }),
            ),
        ),
      );
      return [...first.items, ...rest.flatMap((page) => page.items)].filter(
        (asset) =>
          asset.asset
            ? referenceKeys.has(`${asset.asset.id}:${asset.asset.revision}`)
            : Boolean(presentation?.markdown.includes(asset.path)),
      );
    },
    enabled: needsAssets,
    retry: false,
    staleTime: 120000,
    refetchInterval: needsAssets ? 240000 : false,
  });
  const ready =
    !imageFailed &&
    (!needsAssets ||
      Boolean(
        assets.data &&
        assets.data.length === referenceKeys.size &&
        assets.data.every(
          (asset) =>
            safeMediaUrl(asset.url) && loadedImages.includes(asset.url),
        ),
      )) &&
    (!legacyImage ||
      Boolean(
        safeMediaUrl(legacyImage) && loadedImages.includes(legacyImage),
      )) &&
    (!legacyAudio ||
      Boolean(safeMediaUrl(legacyAudio) && loadedImages.includes(legacyAudio)));
  const unavailable =
    imageFailed ||
    (needsAssets && assets.isError) ||
    Boolean(legacyImage && !safeMediaUrl(legacyImage)) ||
    Boolean(legacyAudio && !safeMediaUrl(legacyAudio)) ||
    Boolean(
      needsAssets &&
      assets.data &&
      (assets.data.length !== referenceKeys.size ||
        assets.data.some((asset) => !safeMediaUrl(asset.url))),
    );
  const missingRecording = Boolean(
    stimulus.audio_assets?.some((ref) => assets.data && !assets.data.some(
      (asset) => asset.asset?.id === ref.id && asset.asset.revision === ref.revision,
    )),
  );
  useEffect(() => onReady(ready), [onReady, ready]);
  const byPath = new Map(
    assets.data?.map((asset) => [asset.path, asset.url]) ?? [],
  );
  const markdown = presentation?.markdown ?? stimulus.content_text;
  const standaloneImages = (stimulus.images ?? []).map((image) => ({
    ...image,
    url: assets.data?.find(
      (asset) =>
        asset.asset?.id === image.asset.id &&
        asset.asset?.revision === image.asset.revision,
    )?.url,
  }));
  return (
    <Card className="rounded-2xl border-0 shadow-sm">
      <CardHeader>
        <CardTitle className="text-base font-medium">
          {stimulus.display_label ||
            stimulus.title ||
            (includeAudio ? "Document d’écoute" : "Document de lecture")}
        </CardTitle>
      </CardHeader>
      <CardContent>
        {(needsAssets || legacyImage || legacyAudio) &&
          !ready &&
          !unavailable && (
            <Skeleton
              className="mb-4 h-48 rounded-xl"
              aria-label="Chargement de l’illustration"
            />
          )}
        {unavailable && (
          <Alert className="mb-4">
            <AlertTitle>{includeAudio ? "Audio indisponible" : "Illustration indisponible"}</AlertTitle>
            <AlertDescription>
              {missingRecording
                ? "Aucun enregistrement n’est associé à ce document."
                : "Attendez le chargement du document avant de répondre."}
              {!missingRecording && (
                <Button
                  variant="outline"
                  className="mt-3 flex min-h-11"
                  onClick={() => {
                    setImageFailed(false);
                    setLoadedImages([]);
                    setImageAttempt((previous) => previous + 1);
                    if (needsAssets) void assets.refetch();
                  }}
                >
                  Réessayer
                </Button>
              )}
            </AlertDescription>
          </Alert>
        )}
        <article
          aria-label={
            includeAudio ? "Document d’écoute" : "Document de lecture"
          }
          className="space-y-4 text-sm leading-7 [&_p]:my-4 [&_li]:my-1 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5 [&_h2]:text-lg [&_h2]:font-semibold [&_h3]:font-semibold"
        >
          {markdown && (
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              skipHtml
              urlTransform={(url, key) =>
                key === "src" ? (safeAssetPath(url) ? url : "") : ""
              }
              components={{
                a: ({ children }) => <>{children}</>,
                p: ({ children, node }) =>
                  node?.children.some(
                    (child) =>
                      child.type === "element" && child.tagName === "img",
                  ) ? (
                    <div>{children}</div>
                  ) : (
                    <p>{children}</p>
                  ),
                table: ({ children }) => <Table>{children}</Table>,
                thead: ({ children }) => <TableHeader>{children}</TableHeader>,
                tbody: ({ children }) => <TableBody>{children}</TableBody>,
                tr: ({ children }) => <TableRow>{children}</TableRow>,
                th: ({ children }) => <TableHead>{children}</TableHead>,
                td: ({ children }) => <TableCell>{children}</TableCell>,
                img: ({ src, alt }) => {
                  const url =
                    typeof src === "string" ? byPath.get(src) : undefined;
                  if (!url || !safeMediaUrl(url)) return null;
                  return (
                    <Sheet>
                      <SheetTrigger asChild>
                        <Button
                          variant="ghost"
                          className="h-auto min-h-11 w-full p-0"
                          aria-label="Agrandir l’illustration"
                        >
                          <img
                            key={imageAttempt}
                            src={url}
                            onLoad={() => imageLoaded(url)}
                            onError={() => setImageFailed(true)}
                            alt={alt || "Illustration du document"}
                            referrerPolicy="no-referrer"
                            className="h-auto max-w-full rounded-xl"
                          />
                        </Button>
                      </SheetTrigger>
                      <SheetContent
                        side="bottom"
                        className="max-h-[90dvh] overflow-auto"
                      >
                        <SheetHeader>
                          <SheetTitle>Illustration du document</SheetTitle>
                          <SheetDescription>
                            Faites défiler l’image pour lire ses détails.
                          </SheetDescription>
                        </SheetHeader>
                        <img
                          src={url}
                          alt={alt || "Illustration du document"}
                          className="mx-auto h-auto max-w-full"
                          referrerPolicy="no-referrer"
                        />
                      </SheetContent>
                    </Sheet>
                  );
                },
              }}
            >
              {markdown}
            </ReactMarkdown>
          )}
          {standaloneImages.map(
            (image) =>
              image.url &&
              safeMediaUrl(image.url) && (
                <figure key={`${image.asset.id}:${image.asset.revision}`}>
                  <img
                    key={imageAttempt}
                    src={image.url}
                    alt={image.alt}
                    className="h-auto max-w-full rounded-xl"
                    referrerPolicy="no-referrer"
                    onLoad={() => imageLoaded(image.url!)}
                    onError={() => setImageFailed(true)}
                  />
                  {image.caption && (
                    <figcaption className="text-sm text-muted-foreground">
                      {image.caption}
                    </figcaption>
                  )}
                </figure>
              ),
          )}
          {presentation &&
            assets.data
              ?.filter(
                (asset) =>
                  asset.media_type.startsWith("image/") &&
                  !markdown?.includes(asset.path) &&
                  safeMediaUrl(asset.url),
              )
              .map((asset) => (
                <img
                  key={`${asset.path}:${imageAttempt}`}
                  src={asset.url}
                  alt="Illustration du document"
                  className="h-auto max-w-full rounded-xl"
                  referrerPolicy="no-referrer"
                  onLoad={() => imageLoaded(asset.url)}
                  onError={() => setImageFailed(true)}
                />
              ))}
          {!includeAudio &&
            !presentation &&
            stimulus.media_url &&
            safeMediaUrl(stimulus.media_url) && (
              <img
                key={`image-${imageAttempt}`}
                src={stimulus.media_url}
                onLoad={() => imageLoaded(stimulus.media_url!)}
                onError={() => setImageFailed(true)}
                alt={stimulus.title}
                className="h-auto max-w-full rounded-xl"
                referrerPolicy="no-referrer"
              />
            )}
          {includeAudio &&
            (assets.data || [])
              .filter(
                (asset) =>
                  asset.media_type.startsWith("audio/") &&
                  safeMediaUrl(asset.url),
              )
              .map((asset) => (
                <audio
                  key={`${asset.path}:${imageAttempt}`}
                  controls
                  preload="metadata"
                  src={asset.url}
                  aria-label="Document sonore"
                  className="w-full"
                  onLoadedMetadata={() => imageLoaded(asset.url)}
                  onError={() => setImageFailed(true)}
                />
              ))}
          {legacyAudio && safeMediaUrl(legacyAudio) && (
            <audio
              key={imageAttempt}
              controls
              preload="metadata"
              src={legacyAudio}
              aria-label="Document sonore"
              className="w-full"
              onLoadedMetadata={() => imageLoaded(legacyAudio)}
              onError={() => setImageFailed(true)}
            />
          )}
        </article>
      </CardContent>
    </Card>
  );
}
