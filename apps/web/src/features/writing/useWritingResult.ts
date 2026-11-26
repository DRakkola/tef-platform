/**
 * useWritingResult Hook.
 * State management and data synchronization for the Writing Result & Correction Experience.
 * Handles fetching attempt results, polling pending corrections, loading recommendations,
 * and firing privacy-safe telemetry events.
 */

import { useState, useEffect, useCallback, useRef } from "react";
import { apiFetch } from "@/core/api";
import { telemetry } from "@/features/analytics/telemetry";
import type { WritingResultDetail, WritingRecommendation } from "./types";

export interface UseWritingResultReturn {
  result: WritingResultDetail | null;
  recommendations: WritingRecommendation[];
  isLoading: boolean;
  isRefreshing: boolean;
  error: string | null;
  isPending: boolean;
  isCorrected: boolean;
  refetch: () => Promise<void>;
}

export function useWritingResult(
  attemptId: string | undefined,
): UseWritingResultReturn {
  const [result, setResult] = useState<WritingResultDetail | null>(null);
  const [recommendations, setRecommendations] = useState<
    WritingRecommendation[]
  >([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const pollingTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const isMountedRef = useRef<boolean>(true);

  const token =
    typeof window !== "undefined" ? localStorage.getItem("auth_token") : null;
  const authHeaders: Record<string, string> = {
    Accept: "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };

  // 1. Fetch Recommendations
  const fetchRecommendations = useCallback(async () => {
    try {
      const resp = await apiFetch("/api/v1/students/me/recommendations", {
        headers: authHeaders,
        credentials: "include",
      });
      if (resp.ok) {
        const data = await resp.json();
        const items = Array.isArray(data) ? data : data.items || [];
        const mapped: WritingRecommendation[] = items.map((r: any) => ({
          id: r.id || r.entity_id || String(Math.random()),
          skill_id: r.skill_id,
          skill_name: r.skill_name || r.title || "Compétence ciblée",
          skill_code: r.skill_code,
          category: r.category || "Grammaire",
          level: r.level || "B2",
          title: r.title || r.skill_name || "Exercice recommandé",
          reason:
            r.reason ||
            "Renforcez les notions identifiées lors de cette correction.",
          action_url: r.entity_id
            ? `/exercises/${r.entity_id}`
            : `/practice?category=${r.category || "writing"}`,
          action_label: "S'entraîner",
        }));
        if (mapped.length > 0) {
          setRecommendations(mapped);
          return;
        }
      }
    } catch {
      // Non-blocking for recommendation engine
    }

    setRecommendations([]);
  }, []);

  // 2. Fetch Writing Result
  const fetchResult = useCallback(
    async (isManualRefresh = false) => {
      if (!attemptId) return;

      if (isManualRefresh) {
        setIsRefreshing(true);
      } else if (!result) {
        setIsLoading(true);
      }
      setError(null);

      try {
        let resultData: WritingResultDetail | null = null;

        // Try direct attempt result endpoint
        const resp = await apiFetch(
          `/api/v1/writing/attempts/${attemptId}/result`,
          {
            headers: authHeaders,
            credentials: "include",
          },
        );

        if (resp.ok) {
          resultData = await resp.json();
        } else if (resp.status === 404) {
          // Fallback: Check if attemptId is actually a submissionId
          const subResp = await apiFetch(
            `/api/v1/writing/submissions/${attemptId}`,
            {
              headers: authHeaders,
              credentials: "include",
            },
          );
          if (subResp.ok) {
            const subData = await subResp.json();
            resultData = {
              attempt_id: subData.attempt_id || subData.id,
              submission_id: subData.id,
              status: subData.status,
              word_count: subData.word_count,
              submitted_at: subData.submitted_at,
              task: subData.task,
              content: subData.content,
              correction: subData.correction || null,
              is_simulated: true,
              disclaimer: "Score d'entraînement indicatif — Non officiel TEF.",
            };
          }
        }

        if (!resultData) {
          throw new Error("Résultat d'écriture introuvable ou indisponible.");
        }

        if (!isMountedRef.current) return;

        setResult(resultData);

        // Telemetry tracking (never includes essay text)
        telemetry.track("writing_result_viewed", {
          attempt_id: resultData.attempt_id,
          submission_id: resultData.submission_id,
          status: resultData.status,
          provider: resultData.correction?.provider || "none",
          estimated_level: resultData.correction?.estimated_level || "pending",
        });

        // Check if we need to poll for pending corrections
        const isStillPending =
          !resultData.correction ||
          [
            "submitted",
            "queued",
            "assigned",
            "in_review",
            "processing",
            "reviewing",
          ].includes(resultData.status.toLowerCase());

        if (isStillPending) {
          if (pollingTimerRef.current) clearTimeout(pollingTimerRef.current);
          pollingTimerRef.current = setTimeout(() => {
            if (isMountedRef.current) {
              fetchResult(false);
            }
          }, 6000);
        } else {
          if (pollingTimerRef.current) clearTimeout(pollingTimerRef.current);
        }
      } catch (err: any) {
        if (isMountedRef.current) {
          setError(err.message || "Erreur de chargement du résultat.");
        }
      } finally {
        if (isMountedRef.current) {
          setIsLoading(false);
          setIsRefreshing(false);
        }
      }
    },
    [attemptId, result],
  );

  useEffect(() => {
    isMountedRef.current = true;
    fetchResult(false);
    fetchRecommendations();

    return () => {
      isMountedRef.current = false;
      if (pollingTimerRef.current) clearTimeout(pollingTimerRef.current);
    };
  }, [attemptId]);

  const isPending =
    !result?.correction ||
    [
      "submitted",
      "queued",
      "assigned",
      "in_review",
      "processing",
      "reviewing",
    ].includes((result?.status || "").toLowerCase());

  const isCorrected =
    Boolean(result?.correction) &&
    ["corrected", "returned"].includes((result?.status || "").toLowerCase());

  return {
    result,
    recommendations,
    isLoading,
    isRefreshing,
    error,
    isPending,
    isCorrected,
    refetch: () => fetchResult(true),
  };
}
