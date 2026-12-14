import { apiClient } from "@/core/api";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { OralReport, reportSchema } from "./components/OralReport";
import { FeedbackCard } from "@/features/learning/FeedbackCard";
import { MicroFeedbackWidget } from "@/features/feedback/MicroFeedbackWidget";
import React, { useState, useEffect } from "react";
import {
  useParams,
  useNavigate,
  useSearchParams,
  useLocation,
} from "react-router-dom";
import { z } from "zod";
import { AlertCircle, ArrowRight, CheckCircle2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useSpeakingSession } from "./useSpeakingSession";
import { AiVoiceSession } from "./components/AiVoiceSession";
import { SpeakingMission } from "./components/SpeakingMission";
import { SpeakingTimer } from "./components/SpeakingTimer";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { useSpeakingWebRTC } from "./useSpeakingWebRTC";

import {
  FocusedSpeakingShell,
  SpeakingTopBar,
  ReconnectingBanner,
  MicrophonePermission,
  SpeakingParticipant,
  SpeakingPrompt,
  SpeakingControls,
  SpeakingTranscript,
  LeaveSpeakingDialog,
  SpeakingSessionComplete,
} from "./components";

export const SpeakingSessionPage: React.FC = () => {
  const { sessionId: paramSessionId, id: paramId } = useParams<{
    sessionId?: string;
    id?: string;
  }>();
  const sessionId = paramSessionId || paramId;
  return <SessionWorkspace key={sessionId} sessionId={sessionId} />;
};

function SessionWorkspace({ sessionId }: { sessionId?: string }) {
  const navigate = useNavigate();
  const location = useLocation();
  const exitRef = React.useRef<HTMLButtonElement>(null);
  const [replay, setReplay] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [consentError, setConsentError] = useState("");
  const [pending, setPending] = useState(false);
  const [params] = useSearchParams();
  const simulation = z.uuid().safeParse(params.get("simulation"));
  const mode = z
    .enum(["practice", "evaluation"])
    .catch("evaluation")
    .parse(params.get("mode"));
  const isPractice = !simulation.success && mode === "practice";
  const returnPath = simulation.success
    ? `/simulations/full/${simulation.data}`
    : params.get("mode") === "evaluation"
      ? "/speaking?mode=evaluation"
      : "/speaking";

  const [isLeaveDialogOpen, setIsLeaveDialogOpen] = useState<boolean>(false);
  const [hasJoinedExam, setHasJoinedExam] = useState<boolean>(false);

  // 1. Session Lifecycle Hook
  const {
    session,
    assessment,
    reload,
    isLoading,
    error: sessionError,
    remainingSeconds,
    workspaceState,
    evaluation,
    currentPromptIndex,
    startSession,
    completeSession,
    nextPrompt,
  } = useSpeakingSession({
    sessionId,
  });

  const {
    exam,
    activeSection,
    completeSection,
    startSectionB,
    reload: reloadExam,
  } = assessment;
  const practice = session?.voice_mode
    ? session.voice_mode !== "simulation"
    : isPractice;
  const report = reportSchema.safeParse(evaluation?.evidence_snapshot);
  const finished =
    workspaceState === "submitted" ||
    session?.status === "completed" ||
    session?.status === "expired";
  const preparing = exam?.state === "section_b_preparing";
  const timedSection =
    exam?.state === "section_a_active" || exam?.state === "section_b_active";
  const effectiveRemainingSeconds = preparing
    ? (assessment.prepRemainingSeconds ?? 60)
    : timedSection
      ? assessment.remainingSeconds
      : remainingSeconds;
  const audio = useSpeakingWebRTC({
    roomId: session?.room_id,
    human: session?.session_type !== "ai",
    onEnded: () => void reload(),
    sessionId: session?.id,
    enabled:
      hasJoinedExam &&
      !finished &&
      !preparing &&
      !sessionError &&
      workspaceState !== "ending" &&
      ![
        "expired",
        "cancelled",
        "completed",
        "evaluated",
        "evaluating",
      ].includes(exam?.state ?? ""),
    iceServers: session?.ice_servers,
  });
  const {
    connectionState,
    isMuted,
    hasMicPermission,
    stopAllPcmPlayback,
    micLevel,
    isReconnecting,
    aiState,
    activeTurn,
    liveTranscript,
    audioInputMode,
    setAudioInputMode,
    isPttActive,
    togglePtt,
    requestMicPermission,
    resumeAudioContext,
    toggleMute,
    reconnect,
    cleanup,
  } = audio;
  useEffect(() => () => cleanup(), [cleanup]);
  useEffect(() => {
    if (finished || sessionError || workspaceState === "ending") cleanup();
    if (preparing) stopAllPcmPlayback();
  }, [
    finished,
    sessionError,
    workspaceState,
    preparing,
    cleanup,
    stopAllPcmPlayback,
  ]);

  async function join() {
    if (session?.voice_mode && !session.consent_given) {
      if (!processing) {
        setConsentError(
          "Confirmez le traitement de votre voix pour rejoindre la séance.",
        );
        return;
      }
      try {
        await apiClient("/speaking/sessions/" + session.id + "/consent", {
          method: "POST",
          body: JSON.stringify({ processing: true, replay }),
        });
      } catch {
        setConsentError("Impossible de confirmer votre choix. Réessayez.");
        return;
      }
    }
    await resumeAudioContext();
    if (session?.status === "scheduled") {
      // A conversation may also have an exam record. Only the evaluation
      // launch returns a structured exam to start. URL mode is display only.
      const launch = z.object({ examId: z.uuid() }).safeParse(location.state);
      if (launch.success && launch.data.examId === session.exam_id) {
        if (!(await assessment.start())) return;
        await reload();
      } else {
        if (!(await startSession())) return;
        if (session.exam_id) await reloadExam();
      }
    }
    setHasJoinedExam(true);
  }

  async function transition(action: () => Promise<void>) {
    if (pending) return;
    setPending(true);
    try {
      await action();
    } finally {
      setPending(false);
    }
  }
  // Handle confirming leave
  const handleConfirmLeave = () => {
    cleanup();
    setIsLeaveDialogOpen(false);
    navigate(returnPath);
  };

  // ==========================================
  // Shared route states and AI session.
  const joined = hasJoinedExam && hasMicPermission === true;
  const loading =
    isLoading ||
    (workspaceState === "ending" && !finished) ||
    (!finished && !!session?.exam_id && !exam && !assessment.error);
  const unavailable =
    !session ||
    sessionError ||
    session.status === "cancelled" ||
    exam?.state === "cancelled" ||
    exam?.state === "expired";
  const live = joined && !finished && !loading && !unavailable;
  const leave = () => {
    if (live) setIsLeaveDialogOpen(true);
    else {
      cleanup();
      navigate(finished && !simulation.success ? "/dashboard" : returnPath);
    }
  };
  const topBar = (
    <div className="mx-auto flex min-h-16 w-full max-w-7xl items-center gap-2 px-4 sm:gap-4 sm:px-8">
      <h1 className="min-w-0 flex-1 text-sm font-bold tracking-tight sm:text-lg">
        Expression orale
        {finished
          ? " · Bilan"
          : live
            ? ""
            : loading || unavailable
              ? ""
              : " · Préparation"}
      </h1>
      {live && (
        <>
          {connectionState === "connected" && !preparing && (
            <span
              role="status"
              className="hidden items-center gap-1.5 text-sm font-medium text-success sm:flex"
            >
              <CheckCircle2 className="size-4" aria-hidden="true" />
              Connecté
            </span>
          )}
          <SpeakingTimer
            remainingSeconds={effectiveRemainingSeconds}
            preparation={preparing}
          />
        </>
      )}
      <Button
        ref={exitRef}
        variant="ghost"
        aria-label="Quitter"
        className="min-h-11 min-w-11 px-2"
        onClick={leave}
      >
        <X aria-hidden="true" />
        <span className="hidden sm:inline">Quitter</span>
      </Button>
    </div>
  );
  if (loading)
    return (
      <FocusedSpeakingShell topBar={topBar}>
        <div
          aria-busy="true"
          aria-label="Chargement de la séance"
          className="w-full max-w-md space-y-4"
        >
          <Skeleton className="mx-auto size-36 rounded-full" />
          <Skeleton className="h-8" />
          <Skeleton className="h-16" />
          <Skeleton className="h-12 rounded-full" />
        </div>
      </FocusedSpeakingShell>
    );
  if (unavailable || !session)
    return (
      <FocusedSpeakingShell topBar={topBar}>
        <Alert className="max-w-md">
          <AlertCircle aria-hidden="true" />
          <AlertTitle>
            {session?.status === "cancelled"
              ? "Séance annulée"
              : "Séance indisponible"}
          </AlertTitle>
          <AlertDescription>
            Vérifiez votre accès à cette séance ou revenez à l’espace
            d’expression orale.
          </AlertDescription>
          <div className="col-start-2 flex flex-wrap gap-2 pt-3">
            {session?.status !== "cancelled" && (
              <Button
                size="xl"
                onClick={() => {
                  setHasJoinedExam(false);
                  void reload();
                }}
              >
                Réessayer
              </Button>
            )}
            <Button size="xl" variant="outline" onClick={leave}>
              Retour
            </Button>
          </div>
        </Alert>
      </FocusedSpeakingShell>
    );
  if (finished)
    return (
      <FocusedSpeakingShell topBar={topBar}>
        <div className="w-full max-w-2xl space-y-4">
          <SpeakingSessionComplete
            simulation={simulation.success}
            evaluation={evaluation}
            detailed={report.success}
            isExpired={session.status === "expired"}
            onRestart={() => navigate(returnPath)}
          />
          {report.success && (
            <OralReport data={report.data} session={session} />
          )}
          {!evaluation && session.session_type === "ai" && (
            <FeedbackCard sessionId={session.id} />
          )}
          <div className="flex justify-end">
            <MicroFeedbackWidget inline />
          </div>
        </div>
      </FocusedSpeakingShell>
    );

  const examError = assessment.error && (
    <Alert variant="destructive" className="mx-auto max-w-lg">
      <AlertCircle aria-hidden="true" />
      <AlertTitle>Épreuve indisponible</AlertTitle>
      <AlertDescription>
        Vérifiez votre connexion et actualisez l’épreuve pour récupérer la
        section en cours.
      </AlertDescription>
      <Button
        variant="outline"
        className="col-start-2 mt-2 min-h-11 justify-self-start"
        onClick={() => void reloadExam()}
      >
        Actualiser l’épreuve
      </Button>
    </Alert>
  );
  if (!joined)
    return (
      <FocusedSpeakingShell topBar={topBar}>
        <div className="w-full space-y-4">
          {examError}
          {!assessment.error && (
            <MicrophonePermission
              consent={
                session.voice_mode &&
                !session.consent_given && (
                  <div className="space-y-2 text-sm">
                    <Label className="flex min-h-11 items-start gap-2 leading-5">
                      <Checkbox
                        checked={processing}
                        onCheckedChange={(v) => {
                          setProcessing(v === true);
                          setConsentError("");
                        }}
                      />
                      J’accepte le traitement de ma voix par Gemini pour
                      l’échange et le bilan. Sans réécoute, la plateforme
                      supprime les extraits après l’analyse.
                    </Label>
                    <Label className="flex min-h-11 items-start gap-2 leading-5">
                      <Checkbox
                        checked={replay}
                        onCheckedChange={(v) => setReplay(v === true)}
                      />
                      Conserver mes extraits privés pendant 30 jours pour les
                      réécouter (facultatif).
                    </Label>
                    {consentError && (
                      <p role="alert" className="text-destructive">
                        {consentError}
                      </p>
                    )}
                  </div>
                )
              }
              showOrb={session.session_type === "ai"}
              micLevel={micLevel}
              hasPermission={hasMicPermission}
              onRequestPermission={requestMicPermission}
              audioInputMode={audioInputMode}
              onAudioInputModeChange={setAudioInputMode}
              onContinue={join}
            />
          )}
        </div>
      </FocusedSpeakingShell>
    );

  if (session.session_type === "ai") {
    const busy = pending || workspaceState === "ending" || assessment.isLoading;
    const sectionB =
      (!session.voice_mode || session.voice_mode === "simulation") &&
      exam?.state === "section_b_active";
    return (
      <FocusedSpeakingShell topBar={topBar} wide>
        {examError}
        <div
          className={cn(
            "grid w-full min-w-0 rounded-3xl border bg-card lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] lg:overflow-hidden",
            !preparing && "lg:h-[clamp(40rem,calc(100dvh-9rem),52rem)]",
          )}
        >
          <SpeakingMission
            timed={session.voice_mode !== "free" && (timedSection || preparing)}
            key={activeSection?.id}
            section={activeSection}
            session={session}
            busy={busy}
            advance={
              (!session.voice_mode || session.voice_mode === "simulation") &&
              exam?.state === "section_a_active"
                ? () => void transition(() => completeSection("section_a"))
                : undefined
            }
          />
          {preparing ? (
            <div className="flex flex-col items-center justify-center gap-4 p-4 text-center sm:p-8">
              <Badge variant="warning">Préparation · Section B</Badge>
              <h2 className="text-h3">Préparez votre argumentation</h2>
              <p className="max-w-sm text-sm leading-relaxed text-muted-foreground">
                Lisez le document et préparez vos arguments. Vous avez 60
                secondes pour vous préparer. Pensez à tutoyer votre
                interlocuteur.
              </p>
              <Button
                size="xl"
                disabled={busy}
                className="max-w-full whitespace-normal px-3 sm:px-5"
                onClick={() => void transition(startSectionB)}
              >
                Commencer la section B<ArrowRight aria-hidden="true" />
              </Button>
            </div>
          ) : (
            <AiVoiceSession
              audio={audio}
              practice={practice}
              busy={busy}
              endLabel={
                sectionB ? "Terminer l'épreuve" : "Terminer l'entretien"
              }
              onEnd={() =>
                void transition(
                  sectionB
                    ? () => completeSection("section_b")
                    : completeSession,
                )
              }
            />
          )}
        </div>
        <LeaveSpeakingDialog
          returnFocus={exitRef}
          isOpen={isLeaveDialogOpen}
          onClose={() => setIsLeaveDialogOpen(false)}
          onConfirmLeave={handleConfirmLeave}
        />
      </FocusedSpeakingShell>
    );
  }
  const teacherParticipant = session.participants.find(
    (p) => p.role === "teacher",
  );

  return (
    <FocusedSpeakingShell
      topBar={
        <SpeakingTopBar
          title={session.topic}
          sessionType={session.session_type}
          connectionState={connectionState}
          isReconnecting={isReconnecting}
          isMuted={isMuted}
          remainingSeconds={effectiveRemainingSeconds}
          onToggleMute={toggleMute}
          onLeaveClick={() => setIsLeaveDialogOpen(true)}
        />
      }
      reconnectBanner={
        isReconnecting ? <ReconnectingBanner onRetry={reconnect} /> : undefined
      }
    >
      <audio
        autoPlay
        ref={(element) => {
          if (element && element.srcObject !== audio.remoteStream)
            element.srcObject = audio.remoteStream ?? null;
        }}
      />
      <div className="w-full space-y-6 animate-in fade-in duration-300">
        <SpeakingPrompt
          topic={session.topic}
          level={session.level}
          currentQuestion={currentPromptIndex + 1}
          totalQuestions={1}
          context="Séance avec professeur certifié"
          objective="Posez une dizaine de questions formelles pour obtenir des informations détaillées sur l'annonce."
        />
        {/* Participant Audio Card */}
        <SpeakingParticipant
          sessionType={session.session_type}
          participant={teacherParticipant}
          aiState={aiState}
          activeTurn={activeTurn}
          isRemoteSpeaking={connectionState === "connected" && !isMuted}
        />

        {/* Optional Collapsible Transcript */}
        <SpeakingTranscript transcript={liveTranscript || null} />

        {/* Primary Controls & Audio Meter */}
        <SpeakingControls
          isMuted={isMuted}
          micLevel={micLevel}
          onToggleMute={toggleMute}
          audioInputMode={audioInputMode}
          onAudioInputModeChange={setAudioInputMode}
          isPttActive={isPttActive}
          onTogglePtt={togglePtt}
          onLeaveClick={() => setIsLeaveDialogOpen(true)}
          onCompleteClick={completeSession}
          onNextPrompt={nextPrompt}
        />

        {/* Leave Confirmation Dialog */}
        <LeaveSpeakingDialog
          isOpen={isLeaveDialogOpen}
          onClose={() => setIsLeaveDialogOpen(false)}
          onConfirmLeave={handleConfirmLeave}
          isTeacherSession
        />
      </div>
    </FocusedSpeakingShell>
  );
}
