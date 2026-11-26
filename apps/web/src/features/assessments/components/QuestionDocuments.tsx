import { useCallback, useEffect, useState } from "react";
import { DiagnosticDocument } from "./DiagnosticDocument";
import type { DiagnosticStimulus } from "../diagnosticContracts";

export function QuestionDocuments({
  documents,
  attemptId,
  questionId,
  assetEndpoint,
  documentOwners,
  onReady,
}: {
  documents: DiagnosticStimulus[];
  attemptId: string;
  questionId: string;
  assetEndpoint?: string;
  documentOwners?: Record<string, string>;
  onReady: (ready: boolean) => void;
}) {
  const [readyIds, setReadyIds] = useState<Record<string, boolean>>({});
  const report = useCallback((id: string, ready: boolean) => {
    setReadyIds((previous) =>
      previous[id] === ready ? previous : { ...previous, [id]: ready },
    );
  }, []);
  const ready = documents.every((document) => readyIds[document.id]);
  useEffect(() => onReady(ready), [ready, onReady]);
  return (
    <div className="space-y-6">
      {documents.map((document) => (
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
        />
      ))}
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
