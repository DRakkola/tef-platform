import React from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { HelpCircle } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from "@/components/ui/select";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { QuestionStimulusEditor } from "./QuestionStimulusEditor";
import { SharedQuestionDocument } from "../bank/QuestionBankContext";
import type { BankStimulus } from "../bank/contracts";
import { QuestionResponseEditor } from "./QuestionResponseEditor";
import type { OptionImageUpdate } from "./QuestionOptionImageField";
import { QuestionExplanationEditor } from "./QuestionExplanationEditor";
import type { QuestionItem, QuestionOption, QuestionResponseType } from "../../types";

interface QuestionMainEditorTabProps {
  question: Partial<QuestionItem>;
  onPatch: (patch: Partial<QuestionItem>) => void;
  disabled?: boolean;
  onSharedDocumentSaved?: (doc: BankStimulus) => void;
  onOptionImageChange?: (index: number, id: string | undefined, update: OptionImageUpdate) => void;
  optionUploadPending?: boolean;
  onOptionUploadChange?: (busy: boolean) => void;
}

export const QuestionMainEditorTab: React.FC<QuestionMainEditorTabProps> = ({
  question,
  onPatch,
  disabled = false,
  onSharedDocumentSaved,
  onOptionImageChange,
  optionUploadPending,
  onOptionUploadChange,
}) => {
  const effectiveType =
    question.response_type ||
    (Array.isArray(question.scoring_payload?.gaps) && question.scoring_payload.gaps.length > 0 ? "gap_fill" : null) ||
    (Array.isArray(question.options) && question.options.some((o) => /^\[\d+\]\s*/.test(o.content)) ? "gap_fill" : null) ||
    (question.question_type === "text_input" ? "gap_fill" : question.question_type) ||
    "single_choice";
  const options = question.options || [];

  const correctSummary = options
    .filter((o) => o.is_correct)
    .map((o) => o.content)
    .join(", ");

  const rawStimulus: any = question.stimulus || {};
  const stimTitle = (question as any).stimulus_title || rawStimulus.title;
  const stimText = question.stimulus_text || rawStimulus.content_text || rawStimulus.content || "";
  const modalityStr = (question as any).modality || rawStimulus.modality || "reading";

  return (
    <div className="space-y-6">
      {(modalityStr === "listening" || question.task_type?.modality === "listening") && <Button asChild variant="outline" className="min-h-11"><Link to={`/admin/media?tab=listening${question.stimulus_id ? `&stimulus=${question.stimulus_id}` : ""}`}>Modifier le transcript et générer l’audio</Link></Button>}
      {/* 1. Document support (Stimulus) */}
      {question.stimulus?.id && question.stimulus.version ? <SharedQuestionDocument disabled={disabled} question={question} onSaved={doc => onSharedDocumentSaved?.(doc)} /> : <QuestionStimulusEditor
        stimulusTitle={stimTitle}
        stimulusText={stimText}
        mediaUrl={question.media_url || question.audio_url}
        modality={modalityStr}
        onUpdate={(patch) => {
          const nextText = patch.stimulus_text !== undefined ? patch.stimulus_text : stimText;
          const nextTitle = patch.stimulus_title !== undefined ? patch.stimulus_title : stimTitle;
          onPatch({
            ...patch,
            stimulus_text: nextText,
            stimulus: {
              ...(question.stimulus || {}),
              id: rawStimulus.id,
              title: nextTitle || "",
              content_text: nextText || "",
              content: nextText || "",
              modality: modalityStr,
            } as any,
          });
        }}
        disabled={disabled}
      />}

      {/* 2. Prompt Stem & Question Type */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <HelpCircle className="size-4 text-primary" aria-hidden />
            Consigne &amp; Énoncé de la question
          </CardTitle>
          <CardDescription>Formulez la question posée au candidat.</CardDescription>
        </CardHeader>
        <CardContent className="grid grid-cols-1 gap-4 md:grid-cols-4">
          {/* Prompt text (3 cols) */}
          <div className="md:col-span-3 space-y-1.5">
            <Label htmlFor="question-stem">
              Énoncé de la question *
            </Label>
            <Input
              id="question-stem"
              value={question.prompt || ""}
              onChange={(e) => onPatch({ prompt: e.target.value })}
              placeholder="ex: Quel est l'objectif principal de ce message ?"
              disabled={disabled}
              className="min-h-11"
            />
          </div>

          {/* Response Type (1 col) */}
          <div className="space-y-1.5">
            <Label className="text-xs font-semibold text-foreground">
              Format de réponse
            </Label>
            <Select
              value={effectiveType}
              onValueChange={(value) => {
                const newType = value as QuestionResponseType;
                if (newType === "gap_fill" || newType === "cloze") {
                  const hasGaps = Array.isArray(question.scoring_payload?.gaps) && question.scoring_payload.gaps.length > 0;
                  const defaultGaps = [
                    {
                      gap_id: "1",
                      order_index: 0,
                      cue_text: "",
                      mode: "choices",
                      options: [
                        { content: "", is_correct: true, order_index: 0 },
                        { content: "", is_correct: false, order_index: 1, misconception_type: "contradiction" },
                        { content: "", is_correct: false, order_index: 2, misconception_type: "false_friend" },
                        { content: "", is_correct: false, order_index: 3, misconception_type: "morphosyntax" },
                      ],
                    },
                    {
                      gap_id: "2",
                      order_index: 1,
                      cue_text: "",
                      mode: "choices",
                      options: [
                        { content: "", is_correct: true, order_index: 0 },
                        { content: "", is_correct: false, order_index: 1, misconception_type: "contradiction" },
                        { content: "", is_correct: false, order_index: 2, misconception_type: "literal_interpretation" },
                        { content: "", is_correct: false, order_index: 3, misconception_type: "false_friend" },
                      ],
                    },
                  ];
                  onPatch({
                    response_type: "gap_fill",
                    question_type: "text_input",
                    scoring_payload: hasGaps ? question.scoring_payload : { gaps: defaultGaps },
                  });
                } else if (newType === "single_choice" || newType === "multiple_choice") {
                  onPatch({
                    response_type: newType,
                    question_type: newType,
                  });
                } else if (newType === "matching") {
                  const hasMatching = Boolean(
                    question.scoring_payload?.pairs || question.scoring_payload?.target_pool
                  );
                  onPatch({
                    response_type: "matching",
                    question_type: "text_input",
                    scoring_payload: hasMatching
                      ? question.scoring_payload
                      : {
                          target_pool: [
                            { id: "T1", label: "A", text: "Proposition A" },
                            { id: "T2", label: "B", text: "Proposition B" },
                            { id: "T3", label: "C", text: "Proposition C" },
                            { id: "T4", label: "D", text: "Distracteur D" },
                          ],
                          sources: [
                            { id: "S1", label: "Élément 1", text: "Situation 1", target_id: "T1" },
                            { id: "S2", label: "Élément 2", text: "Situation 2", target_id: "T2" },
                            { id: "S3", label: "Élément 3", text: "Situation 3", target_id: "T3" },
                          ],
                          pairs: [
                            { source_id: "S1", left: "Situation 1", target_id: "T1", right: "Proposition A" },
                            { source_id: "S2", left: "Situation 2", target_id: "T2", right: "Proposition B" },
                            { source_id: "S3", left: "Situation 3", target_id: "T3", right: "Proposition C" },
                          ],
                        },
                  });
                } else if (newType === "short_text") {
                  const hasShortText = Boolean(question.scoring_payload?.accepted_answers);
                  onPatch({
                    response_type: "short_text",
                    question_type: "text_input",
                    scoring_payload: hasShortText
                      ? question.scoring_payload
                      : {
                          accepted_answers: [""],
                          ignore_case: true,
                          ignore_accents: true,
                          trim_whitespace: true,
                        },
                  });
                } else if (newType === "long_text") {
                  const hasLongText = Boolean(question.scoring_payload?.min_words);
                  onPatch({
                    response_type: "long_text",
                    question_type: "text_input",
                    scoring_payload: hasLongText
                      ? question.scoring_payload
                      : {
                          min_words: 80,
                          max_words: 120,
                          time_limit_minutes: 20,
                          rubric: [
                            { id: "c1", name: "Respect de la consigne et du format", max_points: 2.5, description: "Rédige la suite directe du fait divers en respectant les faits amorcés." },
                            { id: "c2", name: "Narration au passé & cohérence", max_points: 2.5, description: "Maîtrise du passé composé et de l'imparfait, enchaînement logique." },
                            { id: "c3", name: "Lexique thématique & précision", max_points: 2.5, description: "Vocabulaire adapté au fait divers." },
                            { id: "c4", name: "Correction morphosyntaxique", max_points: 2.5, description: "Accords grammaticaux, structures de phrases et ponctuation." },
                          ],
                        },
                  });
                } else if (newType === "spoken_response") {
                  const hasSpoken = Boolean(question.scoring_payload?.prep_time_seconds);
                  onPatch({
                    response_type: "spoken_response",
                    question_type: "text_input",
                    scoring_payload: hasSpoken
                      ? question.scoring_payload
                      : {
                          task_section: "tef_oral_section_a",
                          prep_time_seconds: 60,
                          interview_time_seconds: 300,
                          candidate_objective: "Posez au moins 10 questions précises et variées pour obtenir des renseignements sur cette offre.",
                          examiner_role: "Professionnel / Réceptionniste",
                          examiner_instructions: "Répondez de manière courtoise et concise. Ne donnez les précisions que si le candidat pose la question.",
                          rubric: [
                            { id: "c1", name: "Capacité à poser des questions variées & pertinentes", max_points: 2.5, description: "Formule au moins 10 questions diversifiées." },
                            { id: "c2", name: "Aisance & fluidité de l'interaction", max_points: 2.5, description: "Prend la parole spontanément avec un débit naturel." },
                            { id: "c3", name: "Maîtrise phonétique & intonation", max_points: 2.5, description: "Prononciation claire et intonation interrogative juste." },
                            { id: "c4", name: "Correction morphosyntaxique & registre", max_points: 2.5, description: "Formules de politesse formelles ('vous') et syntaxe correcte." },
                          ],
                        },
                  });
                } else {
                  onPatch({
                    response_type: newType,
                    question_type: "text_input",
                  });
                }
              }}
              disabled={disabled || Boolean(question.bank_payload)}
            >
              <SelectTrigger aria-label="Format de réponse" className="min-h-11"><SelectValue /></SelectTrigger>
              <SelectContent>
              <SelectItem value="single_choice">Choix unique (QCM 1/4)</SelectItem>
              <SelectItem value="multiple_choice">Choix multiple</SelectItem>
              <SelectItem value="matching">Appariement (Paires)</SelectItem>
              <SelectItem value="ordering">Ordonnancement</SelectItem>
              <SelectItem value="gap_fill">Texte à trous (Gap fill)</SelectItem>
              <SelectItem value="short_text">Réponse courte</SelectItem>
              <SelectItem value="long_text">Production écrite</SelectItem>
              <SelectItem value="spoken_response">Production orale</SelectItem>
              {effectiveType === "interaction" && <SelectItem value="interaction">Interaction orale</SelectItem>}
              </SelectContent>
            </Select>
          </div>
        </CardContent>
      </Card>

      {/* 3. Response Configuration */}
      {question.bank_payload && !["single_choice", "multiple_choice"].includes(effectiveType) ? <Alert><AlertTitle>Configuration importée conservée</AlertTitle><AlertDescription>Consultez les champs de réponse dans l’aperçu candidat. L’énoncé, l’explication et les documents restent modifiables ici.</AlertDescription></Alert> : <QuestionResponseEditor
        questionId={question.id}
        questionPrompt={question.prompt}
        stimulusText={stimText}
        responseType={effectiveType}
        options={options}
        question={question}
        onOptionImageChange={onOptionImageChange}
        optionUploadPending={optionUploadPending}
        onOptionUploadChange={onOptionUploadChange}
        scoringPayload={question.scoring_payload}
        onOptionsChange={(newOptions: QuestionOption[]) => onPatch({ options: newOptions })}
        onScoringPayloadChange={(payload) => onPatch({ scoring_payload: payload })}
        disabled={disabled}
      />}

      {/* 4. Didactic Explanation */}
      <QuestionExplanationEditor
        explanation={question.explanation}
        prompt={question.prompt || ""}
        correctAnswersSummary={correctSummary}
        onUpdate={(explanation) => onPatch({ explanation })}
        disabled={disabled}
      />
    </div>
  );
};
