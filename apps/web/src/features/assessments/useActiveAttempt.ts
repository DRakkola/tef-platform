import { useState, useEffect, useRef, useCallback, useMemo } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError } from "@/core/api";
import { AssessmentNotFoundError, studentRequest } from "./studentApi";
import type {
  AssessmentDetail,
  AttemptDetail,
  AttemptState,
  ActiveQuestionItem,
  SaveStatusState,
  TimerSeverity,
} from "./types";
import { z } from "zod";

const pendingSchema = z.record(
  z.string(),
  z.object({ optionId: z.string(), revision: z.number() }),
);
type PendingAnswer = z.infer<typeof pendingSchema>[string];

export function useActiveAttempt(attemptId?: string) {
  const queryClient = useQueryClient();
  const [attempt, setAttempt] = useState<AttemptDetail | null>(null);
  const [assessment, setAssessment] = useState<AssessmentDetail | null>(null);
  const [activeQuestionIndex, setActiveQuestionIndex] = useState(0);
  const [answersMap, setAnswersMap] = useState<Record<string, string>>({});
  const [flaggedQuestions, setFlaggedQuestions] = useState<Set<string>>(
    new Set(),
  );
  const [remainingSeconds, setRemainingSeconds] = useState<number | null>(null);
  const [saveStatus, setSaveStatus] = useState<SaveStatusState>("saved");
  const [isOnline, setIsOnline] = useState(navigator.onLine);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isNavigating, setIsNavigating] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isExpired, setIsExpired] = useState(false);
  const [isAlreadySubmitted, setIsAlreadySubmitted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const pending = useRef<Record<string, PendingAnswer>>({});
  const revision = useRef(0);
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const inFlight = useRef<Promise<boolean> | null>(null);
  const submitLock = useRef(false);
  const navigationLock = useRef(false);
  const finished = useRef(false);
  const clock = useRef<{
    at: number;
    remaining: number;
    offset: number;
  } | null>(null);
  const storageKey = `tef:pending-answers:${attemptId}`;

  const persistPending = useCallback(() => {
    try {
      if (Object.keys(pending.current).length)
        sessionStorage.setItem(storageKey, JSON.stringify(pending.current));
      else sessionStorage.removeItem(storageKey);
    } catch {
      /* Saving to the server remains available when browser storage is disabled. */
    }
  }, [storageKey]);

  const allQuestions = useMemo<ActiveQuestionItem[]>(
    () =>
      (assessment?.sections ?? [])
        .flatMap((section, sectionIndex) =>
          section.questions.map((question) => ({
            question,
            sectionIndex,
            sectionTitle: section.title,
            passageText: section.passage_text,
            mediaUrl: question.media_url || section.media_url || null,
            instructions: section.instructions,
            globalIndex: 0,
          })),
        )
        .map((item, globalIndex) => ({ ...item, globalIndex })),
    [assessment],
  );

  const flushAnswers = useCallback((): Promise<boolean> => {
    if (saveTimer.current) clearTimeout(saveTimer.current);
    if (inFlight.current) return inFlight.current;
    if (!Object.keys(pending.current).length) return Promise.resolve(true);
    if (!navigator.onLine) {
      setSaveStatus("offline");
      return Promise.resolve(false);
    }
    const task = async () => {
      setSaveStatus("saving");
      try {
        while (Object.keys(pending.current).length) {
          const [questionId, item] = Object.entries(pending.current)[0];
          const saved = await studentRequest<{ selected_option_id?: string }>(
            `/attempts/${attemptId}/answers/${questionId}`,
            {
              method: "PUT",
              body: JSON.stringify({
                selected_option_id: item.optionId,
                client_timestamp: new Date(
                  Date.now() + (clock.current?.offset ?? 0),
                ).toISOString(),
              }),
            },
          );
          if (
            saved?.selected_option_id !== undefined &&
            saved.selected_option_id !== item.optionId
          ) {
            throw new Error(
              "Cette réponse n’a pas encore été confirmée. Réessayez la sauvegarde.",
            );
          }
          if (pending.current[questionId]?.revision === item.revision)
            delete pending.current[questionId];
          persistPending();
        }
        setSaveStatus("saved");
        return true;
      } catch (cause) {
        setSaveStatus(navigator.onLine ? "error" : "offline");
        if (cause instanceof ApiError && cause.code === "ATTEMPT_EXPIRED")
          setIsExpired(true);
        return false;
      }
    };
    const promise = task().finally(() => {
      inFlight.current = null;
    });
    inFlight.current = promise;
    return promise;
  }, [attemptId, persistPending]);

  const reconcileState = useCallback(
    (state: AttemptState) => {
      const done = state.status === "submitted" || state.status === "abandoned";
      const expired =
        state.status === "expired" || Boolean(state.is_expired && !done);
      setIsAlreadySubmitted(done);
      setIsExpired(expired);
      finished.current = done || expired;
      if (done || expired) {
        pending.current = {};
        persistPending();
        return;
      }
      const restored: Record<string, string> = {};
      Object.entries(state.answers ?? {}).forEach(([id, answer]) => {
        if (typeof answer === "string") restored[id] = answer;
        else if (Array.isArray(answer) && answer[0]) restored[id] = answer[0];
      });
      for (const [id, item] of Object.entries(pending.current))
        restored[id] = item.optionId;
      setAnswersMap(restored);
      const remaining = Math.max(0, state.remaining_seconds);
      clock.current = {
        at: performance.now(),
        remaining,
        offset: state.server_time
          ? Date.parse(state.server_time) - Date.now()
          : 0,
      };
      setRemainingSeconds(remaining);
    },
    [persistPending],
  );

  const loadAttemptState = useCallback(async () => {
    if (!attemptId) return;
    setIsLoading(true);
    setError(null);
    try {
      let state: AttemptState;
      let data: AttemptDetail | undefined;
      try {
        state = await queryClient.fetchQuery({
          queryKey: ["attempts", attemptId, "state"],
          queryFn: () =>
            studentRequest<AttemptState>(`/attempts/${attemptId}/state`),
          staleTime: 0,
        });
      } catch (cause) {
        if (
          !(cause instanceof AssessmentNotFoundError) &&
          !(
            cause instanceof ApiError &&
            (cause.status === 404 || cause.status === undefined)
          )
        )
          throw cause;
        data = await studentRequest<AttemptDetail>(`/attempts/${attemptId}`);
        state = {
          ...data,
          attempt_id: data.id,
          server_time: "",
          is_expired: data.status === "expired",
          answered_count: data.answers?.length ?? 0,
          total_questions: 0,
          answers: Object.fromEntries(
            (data.answers ?? [])
              .filter((a) => a.selected_option_id)
              .map((a) => [a.question_id, a.selected_option_id!]),
          ),
        };
      }
      if (
        state.status === "submitted" ||
        state.status === "expired" ||
        state.status === "abandoned" ||
        state.is_expired
      ) {
        reconcileState(state);
        return;
      }
      data ??= await studentRequest<AttemptDetail>(`/attempts/${attemptId}`);
      setAttempt(data);
      const assessmentId = data.assessment_id;
      const definition = await queryClient.fetchQuery({
        queryKey: ["assessments", "detail", assessmentId, attemptId],
        queryFn: () =>
          studentRequest<AssessmentDetail>(`/assessments/${assessmentId}`),
        staleTime: 60000,
      });
      setAssessment(definition);
      const ids = new Set(
        definition.sections.flatMap((section) =>
          section.questions.map((q) => q.id),
        ),
      );
      try {
        const cached = pendingSchema.parse(
          JSON.parse(sessionStorage.getItem(storageKey) || "{}"),
        );
        pending.current = Object.fromEntries(
          Object.entries(cached).filter(([id]) => ids.has(id)),
        );
        revision.current = Math.max(
          0,
          ...Object.values(pending.current).map((item) => item.revision),
        );
      } catch {
        pending.current = {};
      }
      reconcileState(state);
      setActiveQuestionIndex(state.current_question_index ?? 0);
      if (Object.keys(pending.current).length) void flushAnswers();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Impossible de restaurer la session.",
      );
    } finally {
      setIsLoading(false);
    }
  }, [queryClient, attemptId, storageKey, reconcileState, flushAnswers]);

  useEffect(() => {
    void loadAttemptState();
    return () => {
      if (saveTimer.current) clearTimeout(saveTimer.current);
    };
  }, [loadAttemptState]);

  // Only the server's remaining duration starts the display clock. Wall-clock edits cannot reset it.
  useEffect(() => {
    const timer = setInterval(() => {
      if (!clock.current || finished.current) return;
      const next = Math.max(
        0,
        clock.current.remaining -
          Math.floor((performance.now() - clock.current.at) / 1000),
      );
      setRemainingSeconds(next);
      if (next === 0) {
        finished.current = true;
        setIsExpired(true);
      }
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  const syncState = useCallback(async () => {
    if (!attemptId || submitLock.current) return;
    try {
      if (
        navigationLock.current ||
        inFlight.current ||
        Object.keys(pending.current).length
      )
        return;
      const generation = revision.current;
      const state = await queryClient.fetchQuery({
        queryKey: ["attempts", attemptId, "state"],
        queryFn: () =>
          studentRequest<AttemptState>(`/attempts/${attemptId}/state`),
        staleTime: 0,
      });
      if (
        generation !== revision.current ||
        navigationLock.current ||
        inFlight.current
      )
        return;
      reconcileState(state);
      if (assessment?.navigation_policy === "linear")
        setActiveQuestionIndex((previous) =>
          Math.max(previous, state.current_question_index ?? 0),
        );
    } catch {
      /* The visible timer keeps its existing server deadline during a network interruption. */
    }
  }, [queryClient, attemptId, assessment?.navigation_policy, reconcileState]);
  useEffect(() => {
    const reconnect = () => {
      setIsOnline(true);
      void flushAnswers().then(syncState);
    };
    const offline = () => {
      setIsOnline(false);
      setSaveStatus("offline");
    };
    const visible = () => {
      if (document.visibilityState === "visible") void syncState();
    };
    const timer = setInterval(() => {
      if (navigator.onLine) void syncState();
    }, 30000);
    window.addEventListener("online", reconnect);
    window.addEventListener("offline", offline);
    document.addEventListener("visibilitychange", visible);
    return () => {
      clearInterval(timer);
      window.removeEventListener("online", reconnect);
      window.removeEventListener("offline", offline);
      document.removeEventListener("visibilitychange", visible);
    };
  }, [flushAnswers, syncState]);
  useEffect(() => {
    if (isExpired) void syncState();
  }, [isExpired, syncState]);

  const selectOption = useCallback(
    (questionId: string, optionId: string) => {
      if (finished.current || submitLock.current || navigationLock.current)
        return;
      setAnswersMap((previous) => ({ ...previous, [questionId]: optionId }));
      pending.current[questionId] = { optionId, revision: ++revision.current };
      persistPending();
      setSaveStatus(navigator.onLine ? "saving" : "offline");
      if (saveTimer.current) clearTimeout(saveTimer.current);
      saveTimer.current = setTimeout(() => {
        void flushAnswers();
      }, 250);
    },
    [flushAnswers, persistPending],
  );

  const submitAttempt = useCallback(async () => {
    if (!attemptId || submitLock.current) return false;
    submitLock.current = true;
    setIsSubmitting(true);
    setActionError(null);
    try {
      if (!navigator.onLine)
        throw new Error("Reconnectez-vous avant de soumettre votre copie.");
      if (!(await flushAnswers()))
        throw new Error(
          "Certaines réponses ne sont pas enregistrées. Réessayez avant de soumettre.",
        );
      await studentRequest(`/attempts/${attemptId}/submit`, { method: "POST" });
      finished.current = true;
      pending.current = {};
      persistPending();
      setIsAlreadySubmitted(true);
      void queryClient.invalidateQueries({ queryKey: ["assessments"] });
      return true;
    } catch (cause) {
      setActionError(
        cause instanceof Error
          ? cause.message
          : "La soumission a échoué. Vous pouvez réessayer.",
      );
      return false;
    } finally {
      submitLock.current = false;
      setIsSubmitting(false);
    }
  }, [queryClient, attemptId, flushAnswers, persistPending]);

  const goToQuestion = useCallback(
    async (index: number) => {
      if (
        index < 0 ||
        index >= allQuestions.length ||
        finished.current ||
        submitLock.current ||
        navigationLock.current
      )
        return;
      if (assessment?.navigation_policy !== "linear") {
        setActiveQuestionIndex(index);
        return;
      }
      if (index !== activeQuestionIndex + 1) return;
      navigationLock.current = true;
      setIsNavigating(true);
      setActionError(null);
      try {
        if (!(await flushAnswers()))
          throw new Error("Enregistrez vos réponses avant de continuer.");
        await studentRequest(`/attempts/${attemptId}/navigation`, {
          method: "POST",
          body: JSON.stringify({ question_index: index }),
        });
        revision.current += 1;
        setActiveQuestionIndex(index);
      } catch (cause) {
        setActionError(
          cause instanceof Error
            ? cause.message
            : "Impossible de passer à la question suivante.",
        );
      } finally {
        navigationLock.current = false;
        setIsNavigating(false);
      }
    },
    [
      activeQuestionIndex,
      allQuestions.length,
      assessment?.navigation_policy,
      attemptId,
      flushAnswers,
    ],
  );

  const toggleFlag = useCallback(
    (id: string) =>
      setFlaggedQuestions((previous) => {
        const next = new Set(previous);
        if (next.has(id)) next.delete(id);
        else next.add(id);
        return next;
      }),
    [],
  );
  const timerSeverity: TimerSeverity = isExpired
    ? "expired"
    : remainingSeconds !== null && remainingSeconds <= 60
      ? "critical"
      : remainingSeconds !== null && remainingSeconds <= 300
        ? "warning"
        : "normal";
  return {
    attempt,
    assessment,
    allQuestions,
    activeQuestionIndex,
    currentQuestionItem: allQuestions[activeQuestionIndex] ?? null,
    answersMap,
    flaggedQuestions,
    remainingSeconds,
    timerSeverity,
    saveStatus,
    isOnline,
    isSubmitting,
    isNavigating,
    isLoading,
    isExpired,
    isAlreadySubmitted,
    error,
    actionError,
    answeredCount: Object.keys(answersMap).length,
    totalQuestions: allQuestions.length,
    isFirstQuestion:
      activeQuestionIndex === 0 || assessment?.navigation_policy === "linear",
    isLastQuestion: activeQuestionIndex === allQuestions.length - 1,
    selectOption,
    goToQuestion,
    nextQuestion: () => {
      void goToQuestion(activeQuestionIndex + 1);
    },
    prevQuestion: () => {
      void goToQuestion(activeQuestionIndex - 1);
    },
    toggleFlag,
    submitAttempt,
    retrySave: flushAnswers,
    flushAnswers,
    reload: loadAttemptState,
  };
}
