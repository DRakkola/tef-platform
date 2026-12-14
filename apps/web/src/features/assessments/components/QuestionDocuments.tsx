import { useCallback, useEffect, useState } from "react";
import { cn } from "@/lib/utils";
import { DiagnosticDocument } from "./DiagnosticDocument";
import type { DiagnosticStimulus } from "../diagnosticContracts";

export function QuestionDocuments({
  documents,
  attemptId,
  questionId,
  assetEndpoint,
  documentOwners,
  onReady,
  layout,
}: {
  documents: DiagnosticStimulus[];
  attemptId: string;
  questionId: string;
  assetEndpoint?: string;
  documentOwners?: Record<string, string>;
  onReady: (ready: boolean) => void;
  layout?: "reading";
}) {
  const [readyIds, setReadyIds] = useState<Record<string, boolean>>({});
  const report = useCallback((id: string, ready: boolean) => {
    setReadyIds((previous) =>
      previous[id] === ready ? previous : { ...previous, [id]: ready },
    );
  }, []);
  const ready = documents.every((document) => readyIds[document.id]);
  useEffect(() => onReady(ready), [ready, onReady]);
  const gallery = layout === "reading" && documents.length > 1;
  return (
    <div
      className={cn(
        "min-w-0",
        gallery ? "grid grid-cols-2 gap-2 sm:gap-3" : "space-y-6",
      )}
    >
      {documents.map((document) => {
        const visual =
          document.modality !== "listening" &&
          Boolean(
            document.images?.length ||
            document.student_presentation?.asset_refs.length ||
            document.media_url,
          );
        return (
          <Document
            key={document.id}
            stimulus={document}
            attemptId={attemptId}
            questionId={documentOwners?.[document.id] ?? questionId}
            assetEndpoint={assetEndpoint?.replace(
              `/questions/${questionId}/`,
              `/questions/${documentOwners?.[document.id] ?? questionId}/`,
            )}
            report={report}
            readingLayout={layout === "reading"}
            galleryTile={gallery && visual}
            className={gallery && !visual ? "col-span-2" : undefined}
          />
        );
      })}
    </div>
  );
}

function Document({
  report,
  ...props
}: Omit<Parameters<typeof DiagnosticDocument>[0], "onReady"> & {
  report: (id: string, ready: boolean) => void;
}) {
  const onReady = useCallback(
    (ready: boolean) => report(props.stimulus.id, ready),
    [props.stimulus.id, report],
  );
  return (
    <DiagnosticDocument
      {...props}
      includeAudio={props.stimulus.modality === "listening"}
      onReady={onReady}
    />
  );
}
