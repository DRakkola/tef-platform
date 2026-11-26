import { useCallback, useState } from "react";
import { useParams } from "react-router-dom";
import { QuestionDocuments } from "./QuestionDocuments";
import { QuestionPanel } from "./QuestionPanel";
import { questionUnit, unitDocuments } from "../documentUnits";
import type { ReadingLayoutProps } from "./ReadingLayout";

export function DocumentQuestions({
  currentQuestionItem,
  activeQuestionIndex,
  allQuestions,
  totalQuestions,
  answersMap,
  flaggedQuestions,
  onSelectOption,
  onToggleFlag,
  disabled,
  linearNavigation,
}: Pick<
  ReadingLayoutProps,
  | "currentQuestionItem"
  | "activeQuestionIndex"
  | "allQuestions"
  | "totalQuestions"
  | "answersMap"
  | "flaggedQuestions"
  | "onSelectOption"
  | "onToggleFlag"
  | "disabled"
  | "linearNavigation"
>) {
  const { id: attemptId } = useParams();
  const question = currentQuestionItem.question;
  const unit = questionUnit(allQuestions, activeQuestionIndex);
  const items = unit.length ? unit : [currentQuestionItem];
  const unitId = String(items[0].question.id);
  const { documents, owners } = unitDocuments(
    items.map((item) => item.question),
  );
  const [readyId, setReadyId] = useState<string | null>(null);
  const onReady = useCallback(
    (ready: boolean) => setReadyId(ready ? unitId : null),
    [unitId],
  );
  const pending = Boolean(documents.length && readyId !== unitId);
  return (
    <div className="space-y-6">
      {question.group_instruction && (
        <p className="text-sm leading-relaxed">{question.group_instruction}</p>
      )}
      {documents.length > 0 && attemptId && (
        <QuestionDocuments
          key={unitId}
          documents={documents}
          documentOwners={owners}
          attemptId={attemptId}
          questionId={unitId}
          assetEndpoint={`/attempts/${attemptId}/questions/${unitId}/assets`}
          onReady={onReady}
        />
      )}
      {items.map((item) => (
        <QuestionPanel
          key={item.question.id}
          question={item.question}
          questionNumber={item.globalIndex + 1}
          totalQuestions={totalQuestions}
          selectedAnswer={answersMap[item.question.id] || null}
          onSelectAnswer={(value) => onSelectOption(item.question.id, value)}
          isFlagged={flaggedQuestions.has(item.question.id)}
          onToggleFlag={() => onToggleFlag(item.question.id)}
          hideDocuments
          disabled={
            disabled ||
            pending ||
            Boolean(
              linearNavigation && item.globalIndex !== activeQuestionIndex,
            )
          }
        />
      ))}
    </div>
  );
}
