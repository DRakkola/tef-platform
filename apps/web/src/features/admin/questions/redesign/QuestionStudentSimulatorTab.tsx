import React, { useState, useMemo, useEffect } from "react";
import {
  UserCheck,
  CheckCircle2,
  XCircle,
  HelpCircle,
  Headphones,
  RefreshCw,
  ArrowRight,
  Clock,
  PenTool,
  Mic,
  Users,
  AlertTriangle,
  FileText,
  Sparkles,
  Layers,
  Play,
  RotateCcw,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import type { QuestionItem, QuestionOption } from "../../types";
import { renderHighlightedGapText } from "../components/StimulusRenderer";

interface QuestionStudentSimulatorTabProps {
  question: Partial<QuestionItem>;
}

export const QuestionStudentSimulatorTab: React.FC<QuestionStudentSimulatorTabProps> = ({
  question,
}) => {
  const [viewMode, setViewMode] = useState<"candidate" | "correction">("candidate");

  // Interactive Candidate States
  const [selectedOptions, setSelectedOptions] = useState<Record<number, boolean>>({});
  const [selectedGapOptions, setSelectedGapOptions] = useState<Record<string, number>>({});
  const [candidateMatches, setCandidateMatches] = useState<Record<string, string>>({});
  const [candidateShortText, setCandidateShortText] = useState("");
  const [candidateWritingText, setCandidateWritingText] = useState("");
  const [isPrepTimerRunning, setIsPrepTimerRunning] = useState(false);
  const [prepTimeRemaining, setPrepTimeRemaining] = useState<number | null>(null);

  const scoringPayload = question.scoring_payload || {};
  const effectiveType = (question.response_type || question.question_type || "single_choice") as string;
  const options = question.options || [];
  const rawStimulus: any = question.stimulus || {};
  const stimulusText = question.stimulus_text || rawStimulus.content_text || rawStimulus.content || "";
  const stimulusTitle = (question as any).stimulus_title || rawStimulus.title;
  const audioUrl = question.media_url || question.audio_url;
  const modalityStr = (question as any).modality || rawStimulus.modality || "Compréhension";

  // Grouped gaps if this is a multi-gap cloze question
  const gapsData = useMemo(() => {
    if (Array.isArray(scoringPayload.gaps) && scoringPayload.gaps.length > 0) {
      return scoringPayload.gaps;
    }
    if (Array.isArray(question.response_metadata?.gaps) && question.response_metadata.gaps.length > 0) {
      return question.response_metadata.gaps;
    }
    if (question.options && question.options.length > 0) {
      const hasPrefix = question.options.some((o) => /^\[\d+\]\s*/.test(o.content));
      if (hasPrefix) {
        const grouped: Record<string, any[]> = {};
        question.options.forEach((opt) => {
          const match = opt.content.match(/^\[(\d+)\]\s*(.*)/);
          if (match) {
            const gapId = match[1];
            if (!grouped[gapId]) grouped[gapId] = [];
            grouped[gapId].push({
              ...opt,
              content: match[2],
            });
          }
        });
        return Object.entries(grouped).map(([gapId, opts], idx) => ({
          gap_id: gapId,
          order_index: idx,
          options: opts,
        }));
      }
    }
    return null;
  }, [scoringPayload, question.response_metadata, question.options]);

  const isGapFill = Boolean(
    effectiveType === "gap_fill" ||
    effectiveType === "cloze" ||
    (gapsData && gapsData.length > 0) ||
    question.options?.some((o) => /^\[\d+\]\s*/.test(o.content))
  );

  // --- Matching Data Resolution ---
  const matchingData = useMemo(() => {
    if (effectiveType !== "matching") return null;
    const targetPool: Array<{ id: string; label: string; text: string }> =
      Array.isArray(scoringPayload.target_pool) && scoringPayload.target_pool.length > 0
        ? scoringPayload.target_pool
        : [
            { id: "T1", label: "A", text: "Option A" },
            { id: "T2", label: "B", text: "Option B" },
            { id: "T3", label: "C", text: "Option C" },
            { id: "T4", label: "D", text: "Option D (Distracteur)" },
          ];

    const sources: Array<{ id: string; label: string; text: string; target_id: string; explanation?: string }> =
      Array.isArray(scoringPayload.sources) && scoringPayload.sources.length > 0
        ? scoringPayload.sources
        : Array.isArray(scoringPayload.pairs) && scoringPayload.pairs.length > 0
        ? scoringPayload.pairs.map((p: any, idx: number) => ({
            id: p.source_id || `S${idx + 1}`,
            label: `Élément ${idx + 1}`,
            text: p.left || p.left_text || `Élément ${idx + 1}`,
            target_id: p.target_id || (targetPool[idx]?.id || "T1"),
            explanation: p.explanation || "",
          }))
        : [
            { id: "S1", label: "Élément 1", text: "Énoncé 1", target_id: targetPool[0]?.id || "T1" },
            { id: "S2", label: "Élément 2", text: "Énoncé 2", target_id: targetPool[1]?.id || "T2" },
            { id: "S3", label: "Élément 3", text: "Énoncé 3", target_id: targetPool[2]?.id || "T3" },
          ];

    return { targetPool, sources };
  }, [effectiveType, scoringPayload]);

  // --- Short Text Data Resolution ---
  const shortTextAcceptedAnswers = useMemo(() => {
    if (effectiveType !== "short_text" && effectiveType !== "text_input") return [];
    if (Array.isArray(scoringPayload.accepted_answers) && scoringPayload.accepted_answers.length > 0) {
      return scoringPayload.accepted_answers.filter(Boolean);
    }
    return options.filter((o) => o.is_correct).map((o) => o.content.trim()).filter(Boolean);
  }, [effectiveType, scoringPayload, options]);

  // Normalize string helper for short text evaluation
  const normalizeText = (str: string, ignoreAccents: boolean, ignoreCase: boolean, trim: boolean) => {
    let out = str;
    if (trim) out = out.trim().replace(/\s+/g, " ");
    if (ignoreCase) out = out.toLowerCase();
    if (ignoreAccents) {
      out = out.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    }
    return out;
  };

  const isShortTextMatch = useMemo(() => {
    if (!candidateShortText.trim() || shortTextAcceptedAnswers.length === 0) return false;
    const ignoreCase = scoringPayload.ignore_case !== false;
    const ignoreAccents = scoringPayload.ignore_accents !== false;
    const trim = scoringPayload.trim_whitespace !== false;
    const candidateNorm = normalizeText(candidateShortText, ignoreAccents, ignoreCase, trim);

    return shortTextAcceptedAnswers.some((ans: string) => {
      const ansNorm = normalizeText(ans, ignoreAccents, ignoreCase, trim);
      return candidateNorm === ansNorm;
    });
  }, [candidateShortText, shortTextAcceptedAnswers, scoringPayload]);

  // --- Writing Data Resolution ---
  const writingMinWords = scoringPayload.min_words ?? 80;
  const writingMaxWords = scoringPayload.max_words ?? 120;
  const writingTimeLimit = scoringPayload.time_limit_minutes ?? 20;
  const writingCriteria = scoringPayload.rubric || scoringPayload.criteria || [
    { id: "c1", name: "Respect de la consigne et du format", max_points: 2.5, description: "Conformité de la production au sujet proposé." },
    { id: "c2", name: "Cohérence textuelle et enchaînement logique", max_points: 2.5, description: "Organisation des idées et connecteurs." },
    { id: "c3", name: "Richesse lexicale et précision", max_points: 2.5, description: "Vocabulaire varié et adapté." },
    { id: "c4", name: "Correction morphosyntaxique", max_points: 2.5, description: "Accords, syntaxe et orthographe." },
  ];
  const writingWordCount = candidateWritingText.trim().split(/\s+/).filter(Boolean).length;

  // --- Speaking Data Resolution ---
  const speakingPrepTime = scoringPayload.prep_time_seconds ?? 60;
  const speakingInterviewTime = scoringPayload.interview_time_seconds ?? scoringPayload.record_time_seconds ?? 300;
  const speakingObjective = scoringPayload.candidate_objective || "Posez au moins 10 questions précises et variées pour obtenir des renseignements sur cette offre.";
  const speakingExaminerRole = scoringPayload.examiner_role || "Professionnel / Réceptionniste";
  const speakingExaminerInstructions = scoringPayload.examiner_instructions || "Répondez aux questions posées de manière courtoise et concise.";
  const speakingCriteria = scoringPayload.rubric || scoringPayload.criteria || [
    { id: "c1", name: "Capacité à poser des questions variées & pertinentes", max_points: 2.5, description: "Diversification des formes interrogatives." },
    { id: "c2", name: "Aisance & fluidité de l'interaction", max_points: 2.5, description: "Débit naturel et réactivité." },
    { id: "c3", name: "Maîtrise phonétique & prononciation", max_points: 2.5, description: "Prononciation intelligible et intonation juste." },
    { id: "c4", name: "Correction morphosyntaxique & registre", max_points: 2.5, description: "Formules formelles ou familières appropriées." },
  ];

  // Prep Timer Effect
  useEffect(() => {
    let interval: any = null;
    if (isPrepTimerRunning && prepTimeRemaining !== null && prepTimeRemaining > 0) {
      interval = setInterval(() => {
        setPrepTimeRemaining((prev) => (prev !== null && prev > 0 ? prev - 1 : 0));
      }, 1000);
    } else if (prepTimeRemaining === 0) {
      setIsPrepTimerRunning(false);
    }
    return () => clearInterval(interval);
  }, [isPrepTimerRunning, prepTimeRemaining]);

  const handleStartPrepTimer = () => {
    if (prepTimeRemaining === null) {
      setPrepTimeRemaining(speakingPrepTime);
    }
    setIsPrepTimerRunning(true);
  };

  const handleResetPrepTimer = () => {
    setIsPrepTimerRunning(false);
    setPrepTimeRemaining(speakingPrepTime);
  };

  // Choice Handlers
  const handleOptionSelect = (idx: number) => {
    if (viewMode === "correction") return;
    if (effectiveType === "multiple_choice") {
      setSelectedOptions((prev) => ({ ...prev, [idx]: !prev[idx] }));
    } else {
      setSelectedOptions({ [idx]: true });
    }
  };

  const handleResetAttempt = () => {
    setSelectedOptions({});
    setSelectedGapOptions({});
    setCandidateMatches({});
    setCandidateShortText("");
    setCandidateWritingText("");
    setIsPrepTimerRunning(false);
    setPrepTimeRemaining(null);
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      {/* Simulator Control Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 p-3.5 rounded-2xl border border-border bg-card shadow-xs">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold text-foreground">Mode de simulation :</span>
          <div className="inline-flex rounded-xl border border-border p-1 bg-muted/30">
            <button
              type="button"
              onClick={() => setViewMode("candidate")}
              className={`px-3 py-1 rounded-lg text-xs font-semibold transition flex items-center gap-1.5 ${
                viewMode === "candidate"
                  ? "bg-primary text-primary-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              <UserCheck className="h-3.5 w-3.5" />
              Vue Candidat (Examen réel)
            </button>
            <button
              type="button"
              onClick={() => setViewMode("correction")}
              className={`px-3 py-1 rounded-lg text-xs font-semibold transition flex items-center gap-1.5 ${
                viewMode === "correction"
                  ? "bg-emerald-600 text-white shadow-xs"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              Vue Correction (Didactique)
            </button>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleResetAttempt}
            className="text-xs h-8 gap-1.5"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Réinitialiser le test
          </Button>
          <span className="text-2xs font-mono font-bold px-2 py-1 rounded bg-muted text-muted-foreground">
            {question.points || 1} pt{(question.points || 1) > 1 ? "s" : ""}
          </span>
        </div>
      </div>

      {/* Main Authentic Exam Container */}
      <div className="rounded-2xl border border-border bg-card shadow-sm overflow-hidden">
        {/* Exam Section Header */}
        <div className="p-4 bg-muted/20 border-b border-border flex items-center justify-between text-xs text-muted-foreground">
          <div className="flex items-center gap-2">
            <span className="font-bold text-foreground uppercase tracking-wide text-2xs">
              Épreuve de {modalityStr}
            </span>
            <span>•</span>
            <span className="px-2 py-0.5 rounded bg-muted font-bold text-2xs">
              Niveau {question.target_cefr || question.level || "B1"}
            </span>
            <span>•</span>
            <span className="px-2 py-0.5 rounded bg-primary/10 text-primary font-bold text-2xs">
              {effectiveType}
            </span>
          </div>
          <span className="text-2xs font-mono text-muted-foreground font-semibold">
            Format officiel TEF
          </span>
        </div>

        <div className="p-6 space-y-6">
          {/* Audio Player if stimulus has media */}
          {audioUrl && (
            <div className="p-4 rounded-xl border border-border bg-muted/30 flex items-center gap-3">
              <Headphones className="h-5 w-5 text-primary shrink-0" />
              <div className="flex-1">
                <span className="text-xs font-semibold text-foreground block mb-1">
                  Document audio d'examen
                </span>
                <audio controls className="w-full h-8" src={audioUrl}>
                  Votre navigateur ne supporte pas l'élément audio.
                </audio>
              </div>
            </div>
          )}

          {/* Stimulus Document Support */}
          {stimulusText && (
            <div className="p-5 rounded-2xl border border-border/80 bg-muted/10 space-y-3">
              {stimulusTitle && (
                <h4 className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
                  {stimulusTitle}
                </h4>
              )}
              <div className="text-xs leading-relaxed text-foreground font-serif whitespace-pre-wrap">
                {isGapFill && gapsData
                  ? renderHighlightedGapText(stimulusText)
                  : stimulusText}
              </div>
            </div>
          )}

          {/* Question Prompt / Instruction */}
          {question.prompt && (
            <div className="space-y-1">
              <span className="text-3xs uppercase font-bold text-muted-foreground tracking-wider">
                Consigne
              </span>
              <p className="text-sm font-semibold text-foreground leading-snug">
                {question.prompt}
              </p>
            </div>
          )}

          {/* =========================================================================
              1. SINGLE / MULTIPLE CHOICE SIMULATOR
             ========================================================================= */}
          {!isGapFill && (effectiveType === "single_choice" || effectiveType === "multiple_choice") && (
            <div className="space-y-2.5 pt-2">
              {options.map((opt, idx) => {
                const isSelected = !!selectedOptions[idx];
                const isCorrect = opt.is_correct;

                let rowStyle = "border-border/70 hover:border-border bg-card";
                if (viewMode === "candidate") {
                  if (isSelected) {
                    rowStyle = "border-primary bg-primary/10 font-semibold shadow-xs";
                  }
                } else {
                  // Correction mode
                  if (isCorrect) {
                    rowStyle = "border-emerald-500 bg-emerald-500/15 font-bold text-emerald-950 dark:text-emerald-200";
                  } else if (isSelected && !isCorrect) {
                    rowStyle = "border-rose-500 bg-rose-500/15 text-rose-950 dark:text-rose-200 line-through";
                  }
                }

                return (
                  <div
                    key={idx}
                    onClick={() => handleOptionSelect(idx)}
                    className={`p-3.5 rounded-xl border text-xs flex items-center justify-between cursor-pointer transition ${rowStyle}`}
                  >
                    <div className="flex items-center gap-3">
                      <span className="h-6 w-6 rounded-lg bg-muted text-foreground flex items-center justify-center font-bold text-xs shrink-0">
                        {String.fromCharCode(65 + idx)}
                      </span>
                      <span>{opt.content}</span>
                    </div>

                    {viewMode === "correction" && (
                      <div className="flex items-center gap-1.5 shrink-0">
                        {isCorrect && (
                          <span className="flex items-center gap-1 text-2xs font-bold text-emerald-600 dark:text-emerald-400">
                            <CheckCircle2 className="h-3.5 w-3.5" /> Bonne réponse
                          </span>
                        )}
                        {isSelected && !isCorrect && (
                          <span className="flex items-center gap-1 text-2xs font-bold text-rose-600 dark:text-rose-400">
                            <XCircle className="h-3.5 w-3.5" /> Votre choix erroné
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {/* =========================================================================
              2. MATCHING SIMULATOR (Target Choice Pool & Distractors)
             ========================================================================= */}
          {!isGapFill && effectiveType === "matching" && matchingData && (
            <div className="space-y-4 pt-2">
              {/* Target choices preview header */}
              <div className="p-3.5 rounded-xl border border-primary/20 bg-primary/5 space-y-2">
                <span className="text-2xs font-bold uppercase tracking-wider text-primary flex items-center gap-1.5">
                  <Layers className="h-3.5 w-3.5" />
                  Réservoir de propositions disponibles ({matchingData.targetPool.length} choix) :
                </span>
                <div className="flex flex-wrap gap-2">
                  {matchingData.targetPool.map((t) => (
                    <span
                      key={t.id}
                      className="px-2.5 py-1 rounded-lg border border-border bg-card text-2xs font-medium text-foreground flex items-center gap-1.5 shadow-2xs"
                    >
                      <strong className="text-primary">{t.label}:</strong> {t.text}
                    </span>
                  ))}
                </div>
              </div>

              {/* Source items matching table */}
              <div className="space-y-2.5">
                {matchingData.sources.map((source, idx) => {
                  const candidateChosenTargetId = candidateMatches[source.id] || "";
                  const expectedTarget = matchingData.targetPool.find((t) => t.id === source.target_id);
                  const candidateTarget = matchingData.targetPool.find((t) => t.id === candidateChosenTargetId);
                  const isCorrect = candidateChosenTargetId === source.target_id;

                  return (
                    <div
                      key={source.id}
                      className={`p-3.5 rounded-xl border transition ${
                        viewMode === "correction"
                          ? isCorrect
                            ? "border-emerald-500/40 bg-emerald-500/10"
                            : "border-rose-500/40 bg-rose-500/10"
                          : "border-border bg-card"
                      }`}
                    >
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                        <div className="flex items-center gap-2.5 flex-1">
                          <span className="h-6 w-6 rounded bg-muted text-foreground flex items-center justify-center font-mono font-bold text-2xs shrink-0">
                            #{idx + 1}
                          </span>
                          <span className="text-xs font-semibold text-foreground">
                            {source.text}
                          </span>
                        </div>

                        {/* Candidate Dropdown in Real Exam Mode */}
                        {viewMode === "candidate" ? (
                          <div className="flex items-center gap-2 shrink-0">
                            <span className="text-3xs font-semibold text-muted-foreground">Associer à :</span>
                            <select
                              value={candidateChosenTargetId}
                              onChange={(e) =>
                                setCandidateMatches((prev) => ({
                                  ...prev,
                                  [source.id]: e.target.value,
                                }))
                              }
                              className="h-8 rounded-lg border border-border bg-background px-2.5 text-xs font-semibold text-foreground"
                            >
                              <option value="">-- Choisir une proposition --</option>
                              {matchingData.targetPool.map((t) => (
                                <option key={t.id} value={t.id}>
                                  {t.label} : {t.text}
                                </option>
                              ))}
                            </select>
                          </div>
                        ) : (
                          /* Correction View */
                          <div className="flex items-center gap-2 shrink-0">
                            {isCorrect ? (
                              <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-xs font-bold shadow-2xs">
                                <CheckCircle2 className="h-3.5 w-3.5" />
                                {expectedTarget ? `${expectedTarget.label}: ${expectedTarget.text}` : "Correct"}
                              </span>
                            ) : (
                              <div className="flex items-center gap-2">
                                {candidateTarget ? (
                                  <span className="px-2 py-0.5 rounded bg-rose-500/20 text-rose-700 dark:text-rose-300 text-2xs line-through font-semibold">
                                    {candidateTarget.label}: {candidateTarget.text}
                                  </span>
                                ) : (
                                  <span className="text-2xs text-muted-foreground italic">Non répondu</span>
                                )}
                                <ArrowRight className="h-3.5 w-3.5 text-emerald-600" />
                                <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-700 dark:text-emerald-300 text-2xs font-bold">
                                  Attendu : {expectedTarget?.label}: {expectedTarget?.text}
                                </span>
                              </div>
                            )}
                          </div>
                        )}
                      </div>

                      {/* Didactic explanation for this pair */}
                      {viewMode === "correction" && source.explanation && (
                        <p className="mt-2 text-2xs text-muted-foreground border-t border-border/40 pt-1.5">
                          <strong className="text-foreground">Explication : </strong>
                          {source.explanation}
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* =========================================================================
              3. SHORT RESPONSE SIMULATOR (With Tolerance Rules)
             ========================================================================= */}
          {!isGapFill && (effectiveType === "short_text" || effectiveType === "text_input") && (
            <div className="space-y-4 pt-2">
              <div className="space-y-2">
                <input
                  type="text"
                  value={candidateShortText}
                  onChange={(e) => setCandidateShortText(e.target.value)}
                  placeholder="Tapez votre réponse courte ici..."
                  disabled={viewMode === "correction"}
                  className="w-full rounded-xl border border-border bg-background p-3.5 text-xs font-semibold focus:outline-none focus:ring-1 focus:ring-primary shadow-2xs"
                />
                <div className="flex items-center justify-between text-3xs text-muted-foreground px-1">
                  <span>{candidateShortText.length} caractères</span>
                  <span>Tolérance : casse et accents ignorés</span>
                </div>
              </div>

              {/* Correction View for Short Text */}
              {viewMode === "correction" && (
                <div
                  className={`p-4 rounded-xl border space-y-2.5 ${
                    isShortTextMatch
                      ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-900 dark:text-emerald-200"
                      : "border-rose-500/40 bg-rose-500/10 text-rose-900 dark:text-rose-200"
                  }`}
                >
                  <div className="flex items-center gap-2 font-bold text-xs">
                    {isShortTextMatch ? (
                      <>
                        <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                        Réponse validée ! Votre saisie correspond aux variantes autorisées.
                      </>
                    ) : (
                      <>
                        <XCircle className="h-4 w-4 text-rose-600" />
                        Réponse incorrecte ou non reconnue.
                      </>
                    )}
                  </div>

                  <div className="text-xs pt-1 border-t border-current/20">
                    <span className="font-bold">Variantes acceptées : </span>
                    {shortTextAcceptedAnswers.length > 0 ? (
                      <span className="font-mono">{shortTextAcceptedAnswers.join(" • ")}</span>
                    ) : (
                      <span className="italic">Aucune variante enregistrée</span>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* =========================================================================
              4. WRITING TASK SIMULATOR (Live Word Counter & Rubric)
             ========================================================================= */}
          {effectiveType === "long_text" && (
            <div className="space-y-4 pt-2">
              {/* Task Specifications Header */}
              <div className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-xl border border-border/70 bg-muted/20 text-xs">
                <div className="flex items-center gap-3">
                  <span className="flex items-center gap-1 font-semibold text-foreground">
                    <Clock className="h-3.5 w-3.5 text-primary" />
                    Temps conseillé : {writingTimeLimit} min
                  </span>
                  <span>•</span>
                  <span className="flex items-center gap-1 font-semibold text-foreground">
                    <PenTool className="h-3.5 w-3.5 text-emerald-600" />
                    Longueur attendue : {writingMinWords} à {writingMaxWords} mots
                  </span>
                </div>

                {/* Word Counter Badge */}
                <div className="flex items-center gap-1.5">
                  <span className="text-3xs font-semibold text-muted-foreground">Compteur :</span>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-2xs font-bold ${
                      writingWordCount < writingMinWords
                        ? "bg-amber-500/20 text-amber-700 dark:text-amber-300"
                        : writingWordCount <= writingMaxWords
                        ? "bg-emerald-600 text-white shadow-2xs"
                        : "bg-rose-500/20 text-rose-700 dark:text-rose-300"
                    }`}
                  >
                    {writingWordCount} / {writingMinWords}-{writingMaxWords} mots
                  </span>
                </div>
              </div>

              {/* Real Exam Writing Textarea */}
              <div className="space-y-1.5">
                <textarea
                  value={candidateWritingText}
                  onChange={(e) => setCandidateWritingText(e.target.value)}
                  placeholder="Rédigez ici votre production écrite selon les consignes officielles..."
                  disabled={viewMode === "correction"}
                  rows={9}
                  className="w-full rounded-2xl border border-border bg-background p-4 text-xs font-mono leading-relaxed resize-y focus:outline-none focus:ring-1 focus:ring-primary shadow-xs"
                />

                {/* Word counter progress notice */}
                {viewMode === "candidate" && (
                  <div className="text-2xs text-muted-foreground flex items-center justify-between px-1">
                    {writingWordCount < writingMinWords ? (
                      <span className="text-amber-600 dark:text-amber-400 font-semibold flex items-center gap-1">
                        <AlertTriangle className="h-3 w-3" />
                        Encore {writingMinWords - writingWordCount} mot(s) pour atteindre le minimum requis ({writingMinWords} mots).
                      </span>
                    ) : writingWordCount <= writingMaxWords ? (
                      <span className="text-emerald-600 dark:text-emerald-400 font-semibold flex items-center gap-1">
                        <CheckCircle2 className="h-3 w-3" />
                        Longueur idéale dans la fourchette requise !
                      </span>
                    ) : (
                      <span className="text-rose-600 dark:text-rose-400 font-semibold flex items-center gap-1">
                        <AlertTriangle className="h-3 w-3" />
                        Dépassement de {writingWordCount - writingMaxWords} mot(s) au-dessus du plafond autorisé ({writingMaxWords} mots).
                      </span>
                    )}
                  </div>
                )}
              </div>

              {/* Correction View: Evaluation Rubric & Model Essay */}
              {viewMode === "correction" && (
                <div className="space-y-4 pt-2 border-t border-border">
                  <div className="p-4 rounded-xl border border-border bg-card space-y-3">
                    <h5 className="text-xs font-bold text-foreground flex items-center gap-2">
                      <Sparkles className="h-4 w-4 text-primary" />
                      Grille officielle d'évaluation TEF de la production écrite
                    </h5>
                    <div className="space-y-2">
                      {writingCriteria.map((c: any, i: number) => (
                        <div
                          key={c.id || i}
                          className="p-2.5 rounded-lg border border-border/70 bg-muted/20 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
                        >
                          <div>
                            <span className="font-bold text-foreground block">{c.name}</span>
                            <span className="text-2xs text-muted-foreground">{c.description}</span>
                          </div>
                          <span className="px-2 py-0.5 rounded bg-muted font-bold text-2xs text-primary shrink-0">
                            {c.max_points} pts
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {scoringPayload.sample_response && (
                    <div className="p-4 rounded-xl border border-primary/20 bg-primary/5 space-y-2">
                      <span className="text-xs font-bold text-primary flex items-center gap-1.5">
                        <FileText className="h-3.5 w-3.5" />
                        Exemple de production modèle étalon :
                      </span>
                      <p className="text-xs text-foreground font-serif leading-relaxed whitespace-pre-wrap">
                        {scoringPayload.sample_response}
                      </p>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* =========================================================================
              5. SPEAKING TASK SIMULATOR (Roleplay Briefing & Examiner Evaluation)
             ========================================================================= */}
          {effectiveType === "spoken_response" && (
            <div className="space-y-4 pt-2">
              {/* Task Mode Banner */}
              <div className="p-3.5 rounded-xl border border-primary/30 bg-primary/10 flex items-center justify-between text-xs">
                <div className="flex items-center gap-2">
                  <Mic className="h-4 w-4 text-primary" />
                  <span className="font-bold text-foreground">
                    Épreuve d'Expression Orale interactive en direct
                  </span>
                </div>
                <span className="px-2.5 py-0.5 rounded-full bg-primary text-primary-foreground font-bold text-3xs uppercase">
                  Avec interlocuteur (Enseignant / IA)
                </span>
              </div>

              {/* Roleplay Scenario Card */}
              <div className="p-4 rounded-xl border border-border bg-card space-y-3">
                <h5 className="text-xs font-bold text-foreground flex items-center gap-1.5 border-b border-border/60 pb-2">
                  <Users className="h-4 w-4 text-emerald-600" />
                  Scénario du jeu de rôle officiel TEF
                </h5>

                <div className="space-y-2.5 text-xs">
                  <div>
                    <span className="text-2xs uppercase font-bold text-muted-foreground block">
                      Votre rôle & consigne (Candidat) :
                    </span>
                    <p className="text-foreground font-medium mt-0.5">{speakingObjective}</p>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1 border-t border-border/40">
                    <div>
                      <span className="text-2xs uppercase font-bold text-muted-foreground block">
                        Rôle de l'examinateur :
                      </span>
                      <p className="text-foreground font-medium">{speakingExaminerRole}</p>
                    </div>
                    {viewMode === "correction" && (
                      <div>
                        <span className="text-2xs uppercase font-bold text-muted-foreground block">
                          Comportement de l'examinateur :
                        </span>
                        <p className="text-foreground font-medium">{speakingExaminerInstructions}</p>
                      </div>
                    )}
                  </div>
                </div>
              </div>

              {/* Preparation Countdown Simulator */}
              <div className="p-4 rounded-xl border border-border/80 bg-muted/20 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
                <div className="flex items-center gap-3">
                  <Clock className="h-4 w-4 text-primary" />
                  <div>
                    <span className="font-bold text-foreground block">
                      Compte à rebours de préparation officielle
                    </span>
                    <span className="text-2xs text-muted-foreground">
                      Temps de préparation : {Math.round(speakingPrepTime / 60)} min • Échange avec l'examinateur : {Math.round(speakingInterviewTime / 60)} min
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <span className="font-mono text-sm font-bold px-3 py-1 rounded-lg bg-card border border-border text-foreground">
                    {prepTimeRemaining !== null
                      ? `${Math.floor(prepTimeRemaining / 60)}:${String(prepTimeRemaining % 60).padStart(2, "0")}`
                      : `${Math.floor(speakingPrepTime / 60)}:${String(speakingPrepTime % 60).padStart(2, "0")}`}
                  </span>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={isPrepTimerRunning ? () => setIsPrepTimerRunning(false) : handleStartPrepTimer}
                    className="h-8 text-xs gap-1 font-semibold"
                  >
                    <Play className="h-3 w-3" />
                    {isPrepTimerRunning ? "Pause" : "Démarrer chrono"}
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={handleResetPrepTimer}
                    className="h-8 w-8 p-0 text-muted-foreground"
                    title="Réinitialiser"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>

              {/* Correction View: Oral Evaluation Grid & Notes */}
              {viewMode === "correction" && (
                <div className="space-y-4 pt-2 border-t border-border">
                  <div className="p-4 rounded-xl border border-border bg-card space-y-3">
                    <h5 className="text-xs font-bold text-foreground flex items-center gap-2">
                      <Sparkles className="h-4 w-4 text-emerald-600" />
                      Grille officielle TEF d'évaluation de la prestation orale
                    </h5>
                    <div className="space-y-2">
                      {speakingCriteria.map((c: any, i: number) => (
                        <div
                          key={c.id || i}
                          className="p-2.5 rounded-lg border border-border/70 bg-muted/20 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
                        >
                          <div>
                            <span className="font-bold text-foreground block">{c.name}</span>
                            <span className="text-2xs text-muted-foreground">{c.description}</span>
                          </div>
                          <span className="px-2 py-0.5 rounded bg-muted font-bold text-2xs text-primary shrink-0">
                            {c.max_points} pts
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {scoringPayload.sample_response && (
                    <div className="p-4 rounded-xl border border-primary/20 bg-primary/5 space-y-2">
                      <span className="text-xs font-bold text-primary flex items-center gap-1.5">
                        <FileText className="h-3.5 w-3.5" />
                        Points clés / Questions types attendues lors de l'entretien :
                      </span>
                      <p className="text-xs text-foreground font-serif leading-relaxed whitespace-pre-wrap">
                        {scoringPayload.sample_response}
                      </p>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* =========================================================================
              6. MULTI-GAP CLOZE SIMULATOR
             ========================================================================= */}
          {isGapFill && gapsData && (
            <div className="space-y-4 pt-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-foreground">
                  Sélectionnez la proposition correcte pour chaque lacune :
                </span>
                <span className="text-2xs font-mono font-bold px-2 py-0.5 rounded bg-muted text-muted-foreground">
                  {Object.keys(selectedGapOptions).length} / {gapsData.length} répondu(s)
                </span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {gapsData.map((gap: any, gapIdx: number) => {
                  const gapId = gap.gap_id || gap.id || String(gapIdx + 1);
                  const gapOpts: QuestionOption[] = gap.options || [];
                  const selectedOptIdx = selectedGapOptions[gapId];

                  return (
                    <div
                      key={gapId}
                      className="p-4 rounded-xl border border-border bg-card space-y-3"
                    >
                      <div className="flex items-center justify-between border-b border-border/40 pb-2">
                        <span className="text-xs font-bold text-foreground flex items-center gap-2">
                          <span className="h-5 w-5 rounded bg-primary text-primary-foreground flex items-center justify-center text-2xs font-mono font-bold">
                            {gapIdx + 1}
                          </span>
                          Lacune ({gapId})
                        </span>
                        {gap.cue_text && (
                          <span className="text-2xs text-muted-foreground italic">
                            Indice : {gap.cue_text}
                          </span>
                        )}
                      </div>

                      <div className="space-y-2">
                        {gapOpts.map((opt, optIdx) => {
                          const isSelected = selectedOptIdx === optIdx;
                          const isCorrect = opt.is_correct;

                          let btnStyle = "border-border/70 hover:border-border bg-background";
                          if (viewMode === "candidate") {
                            if (isSelected) {
                              btnStyle = "border-primary bg-primary/10 font-semibold shadow-xs";
                            }
                          } else {
                            if (isCorrect) {
                              btnStyle = "border-emerald-500 bg-emerald-500/15 font-bold text-emerald-950 dark:text-emerald-200";
                            } else if (isSelected && !isCorrect) {
                              btnStyle = "border-rose-500 bg-rose-500/15 text-rose-950 dark:text-rose-200 line-through";
                            }
                          }

                          return (
                            <div
                              key={optIdx}
                              onClick={() => {
                                if (viewMode === "correction") return;
                                setSelectedGapOptions((prev) => ({
                                  ...prev,
                                  [gapId]: optIdx,
                                }));
                              }}
                              className={`p-2.5 rounded-lg border text-xs flex flex-col gap-1 cursor-pointer transition ${btnStyle}`}
                            >
                              <div className="flex items-center justify-between">
                                <div className="flex items-center gap-2">
                                  <span className="h-4 w-4 rounded bg-muted text-foreground flex items-center justify-center font-bold text-3xs">
                                    {String.fromCharCode(65 + optIdx)}
                                  </span>
                                  <span>{opt.content}</span>
                                </div>
                                {viewMode === "correction" && (
                                  <div className="flex items-center gap-1">
                                    {isCorrect && (
                                      <span className="flex items-center gap-1 text-2xs font-bold text-emerald-600 dark:text-emerald-400">
                                        <CheckCircle2 className="h-3.5 w-3.5" /> Bonne réponse
                                      </span>
                                    )}
                                    {isSelected && !isCorrect && (
                                      <span className="flex items-center gap-1 text-2xs font-bold text-rose-600 dark:text-rose-400">
                                        <XCircle className="h-3.5 w-3.5" /> Votre choix
                                      </span>
                                    )}
                                  </div>
                                )}
                              </div>

                              {viewMode === "correction" && (
                                <div className="space-y-1 pt-1 border-t border-border/40 text-2xs">
                                  {opt.explanation && (
                                    <p className="text-muted-foreground">
                                      <span className="font-semibold text-foreground">Explication :</span> {opt.explanation}
                                    </p>
                                  )}
                                  {!opt.is_correct && opt.distractor_rationale && (
                                    <p className="text-muted-foreground italic">
                                      <span className="font-semibold not-italic text-foreground">Piège :</span> {opt.distractor_rationale}
                                    </p>
                                  )}
                                  {!opt.is_correct && opt.misconception_type && (
                                    <span className="inline-block px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-700 dark:text-amber-300 font-mono">
                                      {opt.misconception_type}
                                    </span>
                                  )}
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* =========================================================================
              7. ORDERING SIMULATOR
             ========================================================================= */}
          {!isGapFill && effectiveType === "ordering" && (
            <div className="p-4 rounded-xl border border-border/80 bg-muted/10 space-y-3">
              <span className="text-xs font-semibold text-foreground">
                Ordre séquentiel chronologique attendu :
              </span>
              <div className="space-y-2">
                {options.map((opt, idx) => (
                  <div
                    key={idx}
                    className={`p-2.5 rounded-lg border text-xs flex items-center gap-3 ${
                      viewMode === "correction"
                        ? "border-emerald-500/40 bg-emerald-500/10 font-semibold"
                        : "border-border bg-card"
                    }`}
                  >
                    <span className="h-5 w-5 rounded bg-muted text-foreground flex items-center justify-center font-mono font-bold text-2xs shrink-0">
                      {idx + 1}
                    </span>
                    <span>{opt.content}</span>
                    {viewMode === "correction" && (
                      <CheckCircle2 className="h-4 w-4 text-emerald-600 ml-auto shrink-0" />
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Didactic Global Explanation Box (Only shown in Correction Mode) */}
          {viewMode === "correction" && question.explanation && (
            <div className="p-4 rounded-xl border border-primary/30 bg-primary/5 space-y-2 animate-in fade-in">
              <div className="flex items-center gap-2 font-bold text-xs text-primary">
                <HelpCircle className="h-4 w-4" />
                Explication pédagogique & Justification didactique globale :
              </div>
              <p className="text-xs text-foreground leading-relaxed">
                {question.explanation}
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
