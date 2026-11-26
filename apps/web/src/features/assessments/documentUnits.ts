import type { ActiveQuestionItem } from "./types";
import type {
  DiagnosticQuestion,
  DiagnosticStimulus,
} from "./diagnosticContracts";

export function unitDocuments(
  questions: Pick<DiagnosticQuestion, "id" | "documents" | "stimulus">[],
) {
  const documents = new Map<string, DiagnosticStimulus>();
  const owners: Record<string, string> = {};
  for (const question of questions) {
    for (const document of question.documents?.length
      ? question.documents
      : question.stimulus
        ? [question.stimulus]
        : []) {
      if (!documents.has(document.id)) {
        documents.set(document.id, document);
        owners[document.id] = question.id;
      }
    }
  }
  return { documents: [...documents.values()], owners };
}

export function sameQuestionSet(
  left: ActiveQuestionItem,
  right: ActiveQuestionItem,
) {
  if (left.sectionIndex !== right.sectionIndex) return false;
  return Boolean(
    left.question.question_set_id &&
    left.question.question_set_id === right.question.question_set_id,
  );
}

export function visibleDiagnosticQuestions(
  current: DiagnosticQuestion | null | undefined,
  delivered: DiagnosticQuestion[],
) {
  if (!current) return [];
  return current.question_set_id
    ? delivered.filter(
        (question) => question.question_set_id === current.question_set_id,
      )
    : [current];
}

export function questionUnit(questions: ActiveQuestionItem[], index: number) {
  const current = questions[index];
  if (!current) return [];
  let start = index;
  let end = index + 1;
  while (start > 0 && sameQuestionSet(current, questions[start - 1])) start--;
  while (end < questions.length && sameQuestionSet(current, questions[end]))
    end++;
  return questions.slice(start, end);
}
