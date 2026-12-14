import { useMutation, useQuery } from "@tanstack/react-query";
import { apiClient, ApiError } from "@/core/api";
import { telemetry } from "@/features/analytics/telemetry";
import {
  diagnosticCompletionSchema,
  diagnosticNextSchema,
} from "./diagnosticContracts";

type DiagnosticAnswer = { questionId: string; selectedOptionId: string };

export function useDiagnosticAttempt(attemptId?: string) {
  const base = `/guest/diagnostic/attempts/${attemptId}`;
  const next = useQuery({
    queryKey: ["diagnostic", attemptId, "next"],
    queryFn: async () =>
      diagnosticNextSchema.parse(
        await apiClient(`${base}/next`, {
          method: "POST",
          credentials: "include",
        }),
      ),
    enabled: Boolean(attemptId),
    retry: false,
    refetchOnWindowFocus: false,
    staleTime: Infinity,
    gcTime: 0,
  });
  const answer = useMutation({
    mutationFn: async (answers: DiagnosticAnswer[]) => {
      // The attempt advances only after all unanswered items in the set are saved.
      for (const { questionId, selectedOptionId } of answers) {
        await apiClient(`${base}/answers/${questionId}`, {
          method: "PUT",
          credentials: "include",
          body: JSON.stringify({ selected_option_id: selectedOptionId }),
        });
        telemetry.track("diagnostic_answer_submitted", {
          attemptId,
          questionId,
        });
      }
      return answers;
    },
    onSuccess: async () => {
      await next.refetch();
    },
  });
  const completion = useQuery({
    queryKey: ["diagnostic", attemptId, "completion"],
    queryFn: async () =>
      diagnosticCompletionSchema.parse(
        await apiClient(`${base}/submit`, {
          method: "POST",
          credentials: "include",
        }),
      ),
    enabled: Boolean(attemptId && next.data?.finished),
    retry: false,
    refetchOnWindowFocus: false,
    staleTime: Infinity,
    gcTime: 0,
  });
  const failure = completion.error || next.error || answer.error;
  const terminal =
    failure instanceof ApiError &&
    [
      "ATTEMPT_EXPIRED",
      "GUEST_SESSION_EXPIRED",
      "GUEST_SESSION_REQUIRED",
      "GUEST_SESSION_INVALID",
    ].includes(failure.code);
  return {
    question: next.data?.question,
    questions: next.data?.questions.length
      ? next.data.questions
      : next.data?.question
        ? [next.data.question]
        : [],
    savedAnswers: next.data?.saved_answers ?? {},
    orderIndex: next.data?.order_index,
    progress: next.data?.progress,
    expiresAt: next.data?.expires_at,
    finished: next.data?.finished,
    completion: completion.data,
    isLoading: next.isPending || next.isFetching,
    isSubmittingAnswer: answer.isPending,
    isSubmitting: completion.isFetching,
    answerSaved: Boolean(
      answer.data?.some(
        ({ questionId }) => questionId === next.data?.question?.id,
      ),
    ),
    error: failure?.message,
    terminal,
    retry: () => {
      if (next.data?.finished) void completion.refetch();
      else
        void next.refetch().then(({ isSuccess }) => {
          if (isSuccess) answer.reset();
        });
    },
    confirmAnswers: answer.mutate,
  };
}
