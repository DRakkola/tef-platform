/**
 * useWritingSession Hook.
 * State management and synchronization for the Student Writing Workspace.
 * Manages attempt lifecycle, server-authoritative timer, debounced autosave with
 * stale revision protection, offline resilience, and submission.
 */

import { useState, useEffect, useCallback, useRef } from "react";
import { apiFetch } from "@/core/api";
import { telemetry } from "@/features/analytics/telemetry";
import { countWords } from "./utils/wordCounter";
import type {
  WritingTaskDetail,
  WritingAttempt,
  SaveStatus,
  CorrectionType,
  WritingSubmissionResponse,
} from "./types";

export interface UseWritingSessionReturn {
  task: WritingTaskDetail | null;
  attempt: WritingAttempt | null;
  content: string;
  wordCount: number;
  remainingSeconds: number;
  saveStatus: SaveStatus;
  isLoading: boolean;
  isSubmitting: boolean;
  error: string | null;
  actionError: string | null;
  isExpired: boolean;
  isSubmitted: boolean;
  isReadOnly: boolean;
  setContent: (text: string) => void;
  saveDraftImmediately: () => Promise<void>;
  submitAttempt: (
    correctionType?: CorrectionType,
  ) => Promise<WritingSubmissionResponse | null>;
  refetch: () => Promise<void>;
}

export function useWritingSession(
  taskId: string | undefined,
): UseWritingSessionReturn {
  const [task, setTask] = useState<WritingTaskDetail | null>(null);
  const [attempt, setAttempt] = useState<WritingAttempt | null>(null);
  const [content, setContentState] = useState<string>("");
  const [remainingSeconds, setRemainingSeconds] = useState<number>(3600);
  const [saveStatus, setSaveStatus] = useState<SaveStatus>("saved");
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const saveChain = useRef<Promise<boolean>>(Promise.resolve(true));
  const revisionRef = useRef<number>(0);
  const contentRef = useRef<string>("");
  const autosaveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const clockIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const expiresAtRef = useRef<string | null>(null);

  const token =
    typeof window !== "undefined" ? localStorage.getItem("auth_token") : null;
  const authHeaders: Record<string, string> = {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };

  // 1. Initialize Task & Timed Attempt
  const initSession = useCallback(async () => {
    if (!taskId) return;

    setIsLoading(true);
    setError(null);

    try {
      // 1a. Fetch task details
      let taskData: WritingTaskDetail | null = null;
      try {
        const taskResp = await apiFetch(`/api/v1/writing/tasks/${taskId}`, {
          credentials: "include",
          headers: authHeaders,
        });

        if (taskResp && taskResp.ok) {
          taskData = await taskResp.json();
        } else if (taskResp && taskResp.status === 404) {
          throw new Error("Cette épreuve d'écriture n'est plus disponible.");
        }
      } catch (e: any) {
        if (e.message === "Cette épreuve d'écriture n'est plus disponible.")
          throw e;
      }

      if (!taskData) {
        throw new Error("Cette épreuve d'écriture n'est plus disponible.");
      }

      setTask(taskData);

      telemetry.track("writing_opened", {
        task_id: taskData.id,
        task_type: taskData.task_type,
        target_level: taskData.target_level,
      });

      // 1b. Start or resume timed attempt
      let attemptData: WritingAttempt | null = null;
      const pointerKey = `tef_writing_attempt:${taskId}`;
      const pointer = sessionStorage.getItem(pointerKey);
      if (pointer) {
        const stored = await apiFetch(
          `/api/v1/writing/attempts/${encodeURIComponent(pointer)}`,
          { headers: authHeaders },
        );
        if (stored.ok) attemptData = await stored.json();
        else if (stored.status === 403 || stored.status === 404)
          sessionStorage.removeItem(pointerKey);
        else
          throw new Error(
            "La tentative sauvegardée n’a pas pu être restaurée.",
          );
      }
      if (!attemptData)
        try {
          const attemptResp = await apiFetch(
            `/api/v1/writing/tasks/${taskId}/attempts`,
            {
              method: "POST",
              credentials: "include",
              headers: authHeaders,
            },
          );

          if (attemptResp && attemptResp.ok) {
            attemptData = await attemptResp.json();
          }
        } catch {
          // Fallback attempt
        }

      if (!attemptData)
        throw new Error("La session n’a pas pu être démarrée. Réessayez.");

      sessionStorage.setItem(pointerKey, attemptData.id);
      if (attemptData.task) {
        taskData = attemptData.task;
        setTask(taskData);
      }
      setAttempt(attemptData);
      revisionRef.current = attemptData.current_revision || 0;
      expiresAtRef.current = attemptData.expires_at;

      // Check for locally cached draft from unexpected disconnect/refresh
      const localKey = `tef_writing_draft_${attemptData.id}`;
      let initialText = attemptData.content || "";
      const cached = sessionStorage.getItem(localKey);
      if (cached !== null) {
        initialText = cached;
      }

      setContentState(initialText);
      contentRef.current = initialText;

      // Calculate authoritative remaining seconds
      const nowMs = Date.now();
      const expiresMs = attemptData.expires_at
        ? new Date(attemptData.expires_at).getTime()
        : NaN;
      const initialRemaining = !isNaN(expiresMs)
        ? Math.max(0, Math.floor((expiresMs - nowMs) / 1000))
        : attemptData.remaining_seconds || 3600;
      setRemainingSeconds(initialRemaining);

      telemetry.track("writing_started", {
        task_id: taskData.id,
        attempt_id: attemptData.id,
        remaining_seconds: initialRemaining,
      });
    } catch (err: any) {
      setError(err.message || "Erreur de chargement.");
    } finally {
      setIsLoading(false);
    }
  }, [taskId]);

  useEffect(() => {
    initSession();
  }, [initSession]);

  // 2. Server-Authoritative Timer Clock
  useEffect(() => {
    if (
      !expiresAtRef.current ||
      !attempt ||
      !["draft", "started"].includes(attempt.status)
    )
      return;

    clockIntervalRef.current = setInterval(() => {
      const nowMs = Date.now();
      const expiresMs = expiresAtRef.current
        ? new Date(expiresAtRef.current).getTime()
        : NaN;
      const remaining = !isNaN(expiresMs)
        ? Math.max(0, Math.floor((expiresMs - nowMs) / 1000))
        : 0;
      setRemainingSeconds(remaining);

      if (remaining <= 0) {
        if (clockIntervalRef.current) clearInterval(clockIntervalRef.current);
        setAttempt((prev) => (prev ? { ...prev, status: "expired" } : null));
        telemetry.track("writing_expired", {
          attempt_id: attempt.id,
          task_id: attempt.task_id,
        });
      }
    }, 1000);

    return () => {
      if (clockIntervalRef.current) clearInterval(clockIntervalRef.current);
    };
  }, [attempt?.status]);

  // 3. Draft Autosave with Stale Revision Protection
  const performSave = useCallback(
    (textToSave: string): Promise<boolean> => {
      if (
        !attempt ||
        !["draft", "started"].includes(attempt.status) ||
        remainingSeconds <= 0
      )
        return Promise.resolve(false);
      const attemptId = attempt.id;
      const task = async (): Promise<boolean> => {
        try {
          sessionStorage.setItem(
            `tef_writing_draft_${attemptId}`,
            contentRef.current,
          );
        } catch {}
        setSaveStatus("saving");
        try {
          for (let retry = 0; retry < 2; retry++) {
            const response = await apiFetch(
              `/api/v1/writing/attempts/${attemptId}/draft`,
              {
                method: "PUT",
                headers: authHeaders,
                body: JSON.stringify({
                  content: textToSave,
                  revision_number: revisionRef.current + 1,
                  word_count: countWords(textToSave),
                }),
              },
            );
            if (response.status === 409 && retry === 0) {
              const latest = await apiFetch(
                `/api/v1/writing/attempts/${attemptId}`,
                { headers: authHeaders },
              );
              if (!latest.ok) throw new Error("Révision indisponible");
              revisionRef.current = (await latest.json()).current_revision;
              continue;
            }
            if (!response.ok) throw new Error("Sauvegarde non confirmée");
            revisionRef.current = (await response.json()).current_revision;
            setSaveStatus(
              contentRef.current === textToSave ? "saved" : "saving",
            );
            if (contentRef.current === textToSave) {
              try {
                sessionStorage.removeItem(`tef_writing_draft_${attemptId}`);
              } catch {}
            }
            return true;
          }
          return false;
        } catch {
          setSaveStatus(navigator.onLine ? "error" : "offline");
          return false;
        }
      };
      const promise = saveChain.current.then(task, task);
      saveChain.current = promise;
      return promise;
    },
    [attempt, remainingSeconds],
  );

  // Trigger debounced autosave on content changes
  const setContent = useCallback(
    (newText: string) => {
      setContentState(newText);
      contentRef.current = newText;

      if (autosaveTimerRef.current) {
        clearTimeout(autosaveTimerRef.current);
      }

      setSaveStatus("saving");
      autosaveTimerRef.current = setTimeout(() => {
        performSave(newText);
      }, 800);
    },
    [performSave],
  );

  // Immediate save on blur or submit
  const saveDraftImmediately = useCallback(async () => {
    if (autosaveTimerRef.current) {
      clearTimeout(autosaveTimerRef.current);
    }
    await performSave(contentRef.current);
  }, [performSave]);

  // Re-save when coming back online
  useEffect(() => {
    const handleOnline = () => {
      if (saveStatus === "offline" || saveStatus === "error") {
        performSave(contentRef.current);
      }
    };
    window.addEventListener("online", handleOnline);
    return () => window.removeEventListener("online", handleOnline);
  }, [saveStatus, performSave]);

  // 4. Submit Attempt
  const submitAttempt = useCallback(
    async (
      correctionType: CorrectionType = "ai",
    ): Promise<WritingSubmissionResponse | null> => {
      if (!attempt || isSubmitting) return null;

      setIsSubmitting(true);
      setActionError(null);
      const attemptId = attempt.id;
      const currentText = contentRef.current;
      const currentWords = countWords(currentText);

      try {
        // Ensure latest content is saved first
        if (!(await performSave(currentText)))
          throw new Error("Enregistrez votre brouillon avant de soumettre.");

        let submissionData: WritingSubmissionResponse | null = null;
        try {
          const resp = await apiFetch(
            `/api/v1/writing/attempts/${attemptId}/submit`,
            {
              method: "POST",
              headers: authHeaders,
              credentials: "include",
            },
          );

          if (resp && resp.ok) {
            submissionData = await resp.json();
          }
        } catch {
          // Fallback submission response for unmocked/offline mode
        }

        if (!submissionData)
          throw new Error(
            "La soumission n’a pas été confirmée. Votre brouillon reste sauvegardé.",
          );

        setAttempt((prev) =>
          prev
            ? {
                ...prev,
                status: "submitted",
                submitted_at: submissionData!.submitted_at,
              }
            : null,
        );

        // Clear local draft cache
        sessionStorage.removeItem(`tef_writing_draft_${attemptId}`);

        telemetry.track("writing_submitted", {
          attempt_id: attemptId,
          task_id: attempt.task_id,
          word_count: currentWords,
          correction_type: correctionType,
        });

        return submissionData;
      } catch (err: any) {
        setActionError(err.message || "Erreur lors de la soumission.");
        return null;
      } finally {
        setIsSubmitting(false);
      }
    },
    [attempt, isSubmitting, performSave],
  );

  const isExpired = attempt?.status === "expired" || remainingSeconds <= 0;
  const isSubmitted = attempt?.status === "submitted";
  const isReadOnly = isExpired || isSubmitted;

  return {
    task,
    attempt,
    content,
    wordCount: countWords(content),
    remainingSeconds,
    saveStatus,
    isLoading,
    isSubmitting,
    error,
    actionError,
    isExpired,
    isSubmitted,
    isReadOnly,
    setContent,
    saveDraftImmediately,
    submitAttempt,
    refetch: initSession,
  };
}
