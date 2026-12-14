import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { z } from "zod";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { X, ZoomIn } from "lucide-react";
import { apiClient } from "@/core/api";
import { AudioPlayer } from "@/components/common/AudioPlayer";
import { cn } from "@/lib/utils";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Sheet,
  SheetClose,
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
  readingLayout = false,
  galleryTile = false,
  className,
}: {
  stimulus: DiagnosticStimulus;
  attemptId: string;
  questionId: string;
  onReady: (ready: boolean) => void;
  assetEndpoint?: string;
  includeAudio?: boolean;
  readingLayout?: boolean;
  galleryTile?: boolean;
  className?: string;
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
    stimulus.audio_assets?.some(
      (ref) =>
        assets.data &&
        !assets.data.some(
          (asset) =>
            asset.asset?.id === ref.id && asset.asset.revision === ref.revision,
        ),
    ),
  );
  useEffect(() => onReady(ready), [onReady, ready]);
  function retryDocument() {
    setImageFailed(false);
    setLoadedImages([]);
    setImageAttempt((previous) => previous + 1);
    if (needsAssets) void assets.refetch();
  }
  const byPath = new Map(
    assets.data?.map((asset) => [asset.path, asset.url]) ?? [],
  );
  const documentTitle =
    stimulus.display_label ||
    stimulus.title ||
    (includeAudio ? "Document d’écoute" : "Document de lecture");
  const source = presentation?.markdown ?? stimulus.content_text;
  const firstHeading = readingLayout
    ? source?.match(/^#{1,6}[ \t]+(.+?)[ \t]*(?:\r?\n|$)/)
    : null;
  const markdown =
    firstHeading?.[1] === documentTitle
      ? source?.slice(firstHeading[0].length).trimStart()
      : source;
  const standaloneImages = (stimulus.images ?? []).map((image) => ({
    ...image,
    url: assets.data?.find(
      (asset) =>
        asset.asset?.id === image.asset.id &&
        asset.asset?.revision === image.asset.revision,
    )?.url,
  }));
  const illustration = (url: string, alt: string, zoom: boolean) => {
    const image = (
      <img
        key={imageAttempt}
        src={url}
        alt={alt}
        referrerPolicy="no-referrer"
        className={cn(
          "h-auto max-w-full rounded-xl",
          readingLayout && "mx-auto rounded-lg",
          galleryTile && "max-h-20 w-full object-contain sm:max-h-44",
        )}
        onLoad={() => imageLoaded(url)}
        onError={() => setImageFailed(true)}
      />
    );
    if (!zoom) return image;
    return (
      <Sheet>
        <SheetTrigger asChild>
          <Button
            variant="ghost"
            className={cn(
              "h-auto min-h-11 w-full p-0",
              readingLayout && "relative rounded-lg",
            )}
            aria-label={
              readingLayout
                ? `Agrandir l’illustration · ${alt}`
                : "Agrandir l’illustration"
            }
          >
            {image}
            {readingLayout && (
              <span className="absolute right-1 top-1 rounded-md border border-border bg-card p-1 text-foreground shadow-xs">
                <ZoomIn aria-hidden="true" />
              </span>
            )}
          </Button>
        </SheetTrigger>
        <SheetContent
          side="bottom"
          showCloseButton={!readingLayout}
          className={cn(
            "max-h-[90dvh] overflow-auto",
            readingLayout && "rounded-t-xl",
          )}
        >
          <SheetHeader className={readingLayout ? "pr-16" : undefined}>
            <SheetTitle>
              {readingLayout ? alt : "Illustration du document"}
            </SheetTitle>
            <SheetDescription>
              Faites défiler l’image pour lire ses détails.
            </SheetDescription>
          </SheetHeader>
          <img
            src={url}
            alt={alt}
            className="mx-auto h-auto max-w-full"
            referrerPolicy="no-referrer"
          />
          {readingLayout && (
            <SheetClose asChild>
              <Button
                variant="ghost"
                className="absolute right-2 top-2 size-11"
                aria-label="Fermer l’illustration"
              >
                <X aria-hidden="true" />
              </Button>
            </SheetClose>
          )}
        </SheetContent>
      </Sheet>
    );
  };
  return (
    <Card
      className={cn(
        "min-w-0",
        !readingLayout && "rounded-2xl border-0 shadow-sm",
        className,
      )}
    >
      <CardHeader
        className={cn(
          readingLayout && "p-3 sm:p-4",
          galleryTile && "p-2.5 sm:pb-3",
        )}
      >
        <CardTitle
          as={readingLayout ? "h2" : "h3"}
          className={cn(
            "text-base font-medium",
            galleryTile && "text-sm sm:text-sm",
          )}
        >
          {documentTitle}
        </CardTitle>
      </CardHeader>
      <CardContent
        className={cn(
          readingLayout && "px-3 pb-3 sm:px-4 sm:pb-4",
          galleryTile && "px-2.5 pb-2.5",
        )}
      >
        {(needsAssets || legacyImage || legacyAudio) &&
          !ready &&
          !unavailable && (
            <Skeleton
              className={cn(
                "mb-4 h-48 rounded-xl",
                galleryTile && "h-20 sm:h-28",
              )}
              aria-label="Chargement de l’illustration"
            />
          )}
        {unavailable && (
          <Alert
            variant={readingLayout ? "destructive" : "default"}
            className="mb-4"
          >
            <AlertTitle>
              {includeAudio
                ? "Audio indisponible"
                : "Illustration indisponible"}
            </AlertTitle>
            <AlertDescription>
              {missingRecording
                ? "Aucun enregistrement n’est associé à ce document."
                : "Attendez le chargement du document avant de répondre."}
              {!missingRecording && (
                <Button
                  variant="outline"
                  className="mt-3 flex min-h-11"
                  onClick={retryDocument}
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
          className={cn(
            "space-y-4 text-sm leading-7 [&_p]:my-4 [&_li]:my-1 [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5 [&_h2]:text-lg [&_h2]:font-semibold [&_h3]:font-semibold",
            readingLayout &&
              "space-y-2 leading-relaxed wrap-break-word [&_p]:my-2 [&_p:first-child]:mt-0 [&_p:last-child]:mb-0",
          )}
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
                  return illustration(
                    url,
                    alt ||
                      (readingLayout
                        ? documentTitle
                        : "Illustration du document"),
                    true,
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
                  {illustration(image.url, image.alt, readingLayout)}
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
                <figure key={asset.path}>
                  {illustration(
                    asset.url,
                    readingLayout ? documentTitle : "Illustration du document",
                    readingLayout,
                  )}
                </figure>
              ))}
          {!includeAudio &&
            !presentation &&
            stimulus.media_url &&
            safeMediaUrl(stimulus.media_url) &&
            illustration(
              stimulus.media_url,
              readingLayout ? documentTitle : stimulus.title,
              readingLayout,
            )}
          {includeAudio &&
            (assets.data || [])
              .filter(
                (asset) =>
                  asset.media_type.startsWith("audio/") &&
                  safeMediaUrl(asset.url),
              )
              .map((asset, index) => (
                <AudioPlayer
                  key={`${asset.path}:${imageAttempt}`}
                  variant="inline"
                  preload="metadata"
                  src={asset.url}
                  title={`Document sonore ${index + 1}`}
                  onLoadedMetadata={() => imageLoaded(asset.url)}
                  onMediaError={() => setImageFailed(true)}
                  onRetry={retryDocument}
                />
              ))}
          {legacyAudio && safeMediaUrl(legacyAudio) && (
            <AudioPlayer
              key={imageAttempt}
              variant="inline"
              preload="metadata"
              src={legacyAudio}
              title="Document sonore"
              onLoadedMetadata={() => imageLoaded(legacyAudio)}
              onMediaError={() => setImageFailed(true)}
              onRetry={retryDocument}
            />
          )}
        </article>
      </CardContent>
    </Card>
  );
}
