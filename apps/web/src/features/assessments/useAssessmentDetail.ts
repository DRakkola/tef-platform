/**
 * Data fetching and action hook for the Student Assessment Details page.
 * Manages assessment metadata, authoritative active attempt detection,
 * historical attempt resolution, and attempt initialization with auth handling.
 */

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { telemetry } from "@/features/analytics/telemetry";
import type { AssessmentDetail, AttemptDetail } from "./types";
import {
  AuthRequiredError,
  AssessmentNotFoundError,
  studentRequest,
  fetchActiveAttempt,
  fetchHistory,
  fetchRecommendation,
} from "./studentApi";
export { AuthRequiredError, AssessmentNotFoundError };
const fetchAssessmentDetail = (id: string) =>
  studentRequest<AssessmentDetail>(`/assessments/${id}`);

export function useAssessmentDetail(assessmentId?: string) {
  const [isStarting, setIsStarting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  // 1. Assessment metadata
  const assessmentQuery = useQuery({
    queryKey: ["assessments", "detail", assessmentId],
    queryFn: () => fetchAssessmentDetail(assessmentId!),
    enabled: Boolean(assessmentId),
    staleTime: 60 * 1000,
  });

  // 2. Active in-progress attempt
  const activeAttemptQuery = useQuery({
    queryKey: ["assessments", "active-attempt"],
    queryFn: fetchActiveAttempt,
    staleTime: 10 * 1000,
  });

  // 3. Historical attempts
  const historyQuery = useQuery({
    queryKey: ["assessments", "history", assessmentId],
    queryFn: () =>
      fetchHistory(
        `limit=1&assessment_id=${encodeURIComponent(assessmentId!)}`,
      ),
    enabled: Boolean(assessmentId),
    staleTime: 30 * 1000,
  });

  // 4. Recommendation
  const recommendationQuery = useQuery({
    queryKey: ["assessments", "recommendation"],
    queryFn: fetchRecommendation,
    staleTime: 60 * 1000,
  });

  // Track details viewed
  useEffect(() => {
    if (assessmentQuery.data) {
      telemetry.track("assessment_details_viewed", {
        assessmentId: assessmentQuery.data.id,
        title: assessmentQuery.data.title,
        assessmentType: assessmentQuery.data.assessment_type,
        level: assessmentQuery.data.level,
      });
    }
  }, [assessmentQuery.data]);

  // Derive contextual relationships
  const assessment = assessmentQuery.data || null;
  const activeAttempt = activeAttemptQuery.data || null;
  const isActiveOnThisTest = Boolean(
    activeAttempt &&
    assessmentId &&
    activeAttempt.assessment_id === assessmentId,
  );

  const history = historyQuery.data || [];
  const lastAttempt = history.find((h) => h.assessment_id === assessmentId);

  const rawRecommendation = recommendationQuery.data || null;
  const recommendationForThisTest =
    rawRecommendation && rawRecommendation.assessment_id === assessmentId
      ? rawRecommendation
      : null;

  const totalQuestions = assessment?.planned_question_count ||
    assessment?.sections?.reduce(
      (sum, s) => sum + (s.questions?.length || 0),
      0,
    ) || 0;

  // Start / initialize attempt API call
  const startAttempt = async (quoteKey?: string): Promise<AttemptDetail> => {
    if (!assessmentId) {
      throw new Error("Identifiant d'épreuve manquant.");
    }
    setIsStarting(true);
    setActionError(null);

    telemetry.track("assessment_start_clicked", {
      assessmentId,
      title: assessment?.title,
    });

    try {
      const attempt = await studentRequest<AttemptDetail>(
        `/assessments/${assessmentId}/attempts`,
        { method: "POST", body: quoteKey ? JSON.stringify({ quote_key: quoteKey }) : undefined },
      );
      telemetry.track("assessment_start_confirmed", {
        assessmentId,
        attemptId: attempt.id,
      });
      return attempt;
    } catch (err: any) {
      setActionError(err.message || "Erreur lors du démarrage.");
      throw err;
    } finally {
      setIsStarting(false);
    }
  };

  return {
    assessment,
    activeAttempt,
    isActiveOnThisTest,
    lastAttempt,
    recommendation: recommendationForThisTest,
    totalQuestions,
    isLoading: assessmentQuery.isLoading || activeAttemptQuery.isLoading,
    startBlocked: activeAttemptQuery.isError,
    isStarting,
    actionError,
    isNotFoundError:
      assessmentQuery.error instanceof AssessmentNotFoundError ||
      (assessmentQuery.error as any)?.name === "AssessmentNotFoundError",
    isAuthError:
      assessmentQuery.error instanceof AuthRequiredError ||
      (assessmentQuery.error as any)?.name === "AuthRequiredError" ||
      (assessmentQuery.error as any)?.message === "AUTH_REQUIRED",
    error: assessmentQuery.error || actionError,
    refetch: () => {
      assessmentQuery.refetch();
      activeAttemptQuery.refetch();
      historyQuery.refetch();
    },
    startAttempt,
  };
}
