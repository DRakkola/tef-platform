/**
 * Adaptive diagnostic attempt hook (reading).
 *
 * Drives the server-authoritative public guest flow under
 * `/api/v1/guest/diagnostic/*`. Every request relies on the shared `apiClient`
 * (Bearer token when signed in, CSRF double-submit cookie for guests) and sends
 * `credentials: "include"` so the HttpOnly `guest_session` cookie is honoured.
 *
 * Scoring is never computed client-side: the guest endpoints return questions
 * and progress only, and completion stays locked until the user has an account.
 */
import { useCallback, useEffect, useState } from "react"
import { apiClient, ApiError } from "@/core/api"
import { telemetry } from "@/features/analytics/telemetry"

export interface DiagnosticOption {
  id: string
  content: string
  order_index: number
}

export interface DiagnosticQuestion {
  id: string
  prompt: string
  question_type: string
  response_type?: string
  instructions?: string | null
  media_url?: string | null
  options: DiagnosticOption[]
}

export interface DiagnosticProgress {
  answered_count: number
  delivered_count: number
  min_items: number
  max_items: number
}

interface DiagnosticNextResponse {
  finished: boolean
  question?: DiagnosticQuestion | null
  order_index?: number | null
  progress: DiagnosticProgress
}

export interface DiagnosticCompletion {
  attempt_id: string
  status: string
  submitted_at?: string | null
  completed: boolean
  results_locked: boolean
  results_require_account: boolean
}

export function useDiagnosticAttempt(attemptId?: string) {
  const [question, setQuestion] = useState<DiagnosticQuestion | null>(null)
  const [orderIndex, setOrderIndex] = useState<number | null>(null)
  const [progress, setProgress] = useState<DiagnosticProgress | null>(null)
  const [finished, setFinished] = useState<boolean>(false)
  const [isLoading, setIsLoading] = useState<boolean>(true)
  const [isSubmittingAnswer, setIsSubmittingAnswer] = useState<boolean>(false)
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false)
  const [completion, setCompletion] = useState<DiagnosticCompletion | null>(null)
  const [resultsLocked, setResultsLocked] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)

  const fetchNext = useCallback(async () => {
    if (!attemptId) return
    setIsLoading(true)
    setError(null)
    try {
      const data = await apiClient<DiagnosticNextResponse>(
        `/guest/diagnostic/attempts/${attemptId}/next`,
        { method: "POST", credentials: "include" }
      )
      setProgress(data.progress || null)
      if (data.finished) {
        setFinished(true)
        setQuestion(null)
        setOrderIndex(null)
        return
      }
      setFinished(false)
      setQuestion(data.question || null)
      setOrderIndex(typeof data.order_index === "number" ? data.order_index : null)
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur inattendue")
    } finally {
      setIsLoading(false)
    }
  }, [attemptId])

  const answerQuestion = useCallback(
    async (questionId: string, selectedOptionId: string): Promise<boolean> => {
      if (!attemptId) return false
      setIsSubmittingAnswer(true)
      setError(null)
      try {
        await apiClient(`/guest/diagnostic/attempts/${attemptId}/answers/${questionId}`, {
          method: "PUT",
          credentials: "include",
          body: JSON.stringify({ selected_option_id: selectedOptionId }),
        })
        telemetry.track("diagnostic_answer_submitted", { attemptId, questionId })
        await fetchNext()
        return true
      } catch (e) {
        setError(e instanceof Error ? e.message : "Erreur inattendue")
        return false
      } finally {
        setIsSubmittingAnswer(false)
      }
    },
    [attemptId, fetchNext]
  )

  const submitDiagnostic = useCallback(async (): Promise<boolean> => {
    if (!attemptId) return false
    setIsSubmitting(true)
    setError(null)
    try {
      const data = await apiClient<DiagnosticCompletion>(
        `/guest/diagnostic/attempts/${attemptId}/submit`,
        { method: "POST", credentials: "include" }
      )
      setCompletion(data)
      setResultsLocked(data.results_require_account)
      telemetry.track("diagnostic_submitted", { attemptId, resultsLocked: data.results_locked })
      return true
    } catch (e) {
      if (e instanceof ApiError && e.code === "RESULTS_REQUIRE_ACCOUNT") {
        setResultsLocked(true)
        return true
      }
      setError(e instanceof Error ? e.message : "Erreur inattendue")
      return false
    } finally {
      setIsSubmitting(false)
    }
  }, [attemptId])

  useEffect(() => {
    fetchNext()
  }, [fetchNext])

  return {
    question,
    orderIndex,
    progress,
    finished,
    isLoading,
    isSubmittingAnswer,
    isSubmitting,
    completion,
    resultsLocked,
    error,
    fetchNext,
    answerQuestion,
    submitDiagnostic,
  }
}
