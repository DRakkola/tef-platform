/**
 * Authoritative data hook for the Student Assessment Results page (/attempts/:id/results).
 * Fetches authoritative attempt results and gracefully enriches with readiness, history,
 * and daily study plan data with independent fault tolerance.
 */

import { useState, useEffect, useCallback, useMemo } from "react";
import { apiClient, ApiError } from "@/core/api";
import { telemetry } from "@/features/analytics/telemetry";
import type {
  AttemptResults,
  AssessmentHistoryItem,
  ReadinessProfileSummary,
  DailyPlanTaskSummary,
  ProgressComparisonData,
} from "./types";

function getAuthHeaders(): Record<string, string> {
  return {
    "Content-Type": "application/json",
    Accept: "application/json",
  };
}

export function useAssessmentResults(
  attemptId?: string,
  endpointBase: string = "/attempts",
) {
  const [results, setResults] = useState<AttemptResults | null>(null);
  const [readiness, setReadiness] = useState<ReadinessProfileSummary | null>(
    null,
  );
  const [history, setHistory] = useState<AssessmentHistoryItem[]>([]);
  const [dailyPlan, setDailyPlan] = useState<DailyPlanTaskSummary[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [requiresAccount, setRequiresAccount] = useState<boolean>(false);
  const [hasSecondaryError, setHasSecondaryError] = useState<boolean>(false);

  const loadData = useCallback(async () => {
    if (!attemptId) return;

    setIsLoading(true);
    setError(null);
    setRequiresAccount(false);
    setHasSecondaryError(false);
    const headers = getAuthHeaders();

    // 1. Fetch authoritative attempt results (Critical)
    try {
      const data = await apiClient<AttemptResults>(
        `${endpointBase}/${attemptId}/results`,
        {
          credentials: "include",
          headers,
        },
      );
      setResults(data);
      setIsLoading(false);

      telemetry.track("result_viewed", {
        attemptId,
        assessmentId: data.assessment_id,
        scorePercentage: data.score?.percentage,
        estimatedLevel: data.score?.estimated_level,
      });
    } catch (err: any) {
      if (err instanceof ApiError && err.code === "RESULTS_REQUIRE_ACCOUNT") {
        setRequiresAccount(true);
      } else if (
        err instanceof ApiError &&
        (err.status === 403 || err.status === 401)
      ) {
        setError("Vous n'êtes pas autorisé à consulter ces résultats.");
      } else if (err instanceof ApiError && err.status === 404) {
        setError("Résultats introuvables pour cette session d'évaluation.");
      } else {
        setError(err?.message || "Impossible de charger vos résultats.");
      }
      setIsLoading(false);
      return;
    }

    // 2. Concurrently fetch supplementary services (Non-blocking & Fault Tolerant)
    try {
      const [readinessRes, historyRes, planRes] = await Promise.allSettled([
        apiClient<ReadinessProfileSummary>("/students/me/readiness", {
          credentials: "include",
          headers,
        }),
        apiClient<AssessmentHistoryItem[]>("/assessments/me/history?limit=10", {
          credentials: "include",
          headers,
        }),
        apiClient<{ tasks?: DailyPlanTaskSummary[] }>(
          "/students/me/daily-plan",
          { credentials: "include", headers },
        ),
      ]);

      // Readiness
      if (readinessRes.status === "fulfilled") {
        setReadiness(readinessRes.value);
      } else {
        setHasSecondaryError(true);
      }

      // History
      if (historyRes.status === "fulfilled") {
        setHistory(Array.isArray(historyRes.value) ? historyRes.value : []);
      } else {
        setHasSecondaryError(true);
      }

      // Daily Plan
      if (
        planRes.status === "fulfilled" &&
        Array.isArray(planRes.value?.tasks)
      ) {
        setDailyPlan(planRes.value.tasks);
      }
    } catch {
      setHasSecondaryError(true);
    } finally {
      setIsLoading(false);
    }
  }, [attemptId, endpointBase]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Compute comparison if a prior comparable attempt exists
  const comparison = useMemo<ProgressComparisonData | null>(() => {
    if (!results || !history || history.length === 0) return null;

    // Find the most recent completed attempt prior to the current one
    const priorAttempts = history.filter(
      (h) =>
        h.id !== results.attempt_id &&
        h.status === "submitted" &&
        typeof h.score_percentage === "number" &&
        // Prioritize same assessment or same assessment type
        h.assessment_id === results.assessment_id &&
        (!results.submitted_at ||
          !h.submitted_at ||
          Date.parse(h.submitted_at) < Date.parse(results.submitted_at)),
    );

    if (priorAttempts.length === 0) return null;

    const previousAttempt = priorAttempts[0];
    const currentScore = Math.round(results.score.percentage);
    const prevScore = Math.round(previousAttempt.score_percentage || 0);
    const scoreDelta = currentScore - prevScore;

    return {
      previousAttempt,
      scoreDelta,
      isImprovement: scoreDelta > 0,
      isComparable: true,
    };
  }, [results, history]);

  return {
    results,
    readiness,
    history,
    dailyPlan,
    comparison,
    isLoading,
    error,
    requiresAccount,
    hasSecondaryError,
    refetch: loadData,
  };
}
