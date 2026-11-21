import { useQuery } from "@tanstack/react-query";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogTrigger,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { documentAssets } from "./api";
import type { Presentation } from "./contracts";
import "./documents.css";

import { safeAssetPath, safeMediaUrl } from "./mediaSafety";

function StimulusImage({ url, alt }: { url: string; alt: string }) {
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          className="h-auto min-h-11 w-full p-0 hover:bg-transparent"
          aria-label="Agrandir l’illustration"
        >
          <img
            src={url}
            alt={alt}
            loading="lazy"
            referrerPolicy="no-referrer"
          />
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[92dvh] overflow-auto sm:max-w-6xl">
        <DialogHeader>
          <DialogTitle>Illustration du document</DialogTitle>
          <DialogDescription>
            Faites défiler l’image pour lire ses détails.
          </DialogDescription>
        </DialogHeader>
        <div className="overflow-auto">
          <img
            src={url}
            alt={alt}
            className="h-auto min-w-[600px] w-full"
            referrerPolicy="no-referrer"
          />
        </div>
      </DialogContent>
    </Dialog>
  );
}
export function RichStimulus({
  presentation,
  stimulusId,
  version,
}: {
  presentation: Presentation;
  stimulusId?: string;
  version?: number;
}) {
  const assets = useQuery({
    queryKey: ["question-bank", "assets", stimulusId, version],
    queryFn: () => documentAssets(stimulusId!, version),
    enabled: Boolean(stimulusId && presentation.asset_refs.length),
    staleTime: 120000,
    refetchInterval: 240000,
  });
  const byPath = new Map(
    (assets.data?.items ?? []).map((a) => [a.path, a.url]),
  );
  return (
    <article
      aria-label="Document candidat"
      className={`bank-source-document bank-doc-${presentation.document_type}`}
    >
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        urlTransform={(value, key) =>
          key === "src"
            ? safeAssetPath(value)
              ? value
              : ""
            : /^(https:\/\/|mailto:)/i.test(value)
              ? value
              : ""
        }
        components={{
          p: ({ children, node }) =>
            node?.children.some(
              (child) => child.type === "element" && child.tagName === "img",
            ) ? (
              <div className="my-4">{children}</div>
            ) : (
              <p>{children}</p>
            ),
          a: ({ href, children }) =>
            href && /^(https:\/\/|mailto:)/i.test(href) ? (
              <a href={href} target="_blank" rel="noopener noreferrer">
                {children}
              </a>
            ) : (
              <>{children}</>
            ),
          img: ({ src, alt }) => {
            const path = typeof src === "string" ? src : "";
            const url = byPath.get(path);
            if (assets.isFetching && !url)
              return (
                <Skeleton
                  className="h-56 w-full rounded-xl"
                  aria-label="Chargement de l’illustration"
                />
              );
            return url && safeAssetPath(path) && safeMediaUrl(url) ? (
              <StimulusImage
                url={url}
                alt={alt || "Illustration du document"}
              />
            ) : (
              <Alert>
                <AlertDescription>
                  Illustration indisponible.{" "}
                  {assets.isError ? "Réessayez en rouvrant l’aperçu." : ""}
                </AlertDescription>
              </Alert>
            );
          },
          table: ({ children }) => (
            <div className="overflow-x-auto">
              <table>{children}</table>
            </div>
          ),
        }}
      >
        {presentation.markdown}
      </ReactMarkdown>
      {(assets.data?.items || [])
        .filter(
          (asset) =>
            asset.media_type.startsWith("audio/") && safeMediaUrl(asset.url),
        )
        .map((asset, index) => (
          <audio
            key={asset.path}
            controls
            preload="none"
            src={asset.url}
            aria-label={`Extrait audio ${index + 1}`}
            className="mt-4 w-full"
          >
            Lecture audio indisponible.
          </audio>
        ))}
    </article>
  );
}
