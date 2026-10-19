import React from "react";
import { Plus, Trash2, CheckCircle2, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { QuestionOption } from "../types";

interface ShortTextEditorProps {
  metadata: Record<string, any>;
  options?: QuestionOption[];
  onChange: (metadata: Record<string, any>, synthesizedOptions?: QuestionOption[]) => void;
  disabled?: boolean;
}

export const ShortTextEditor: React.FC<ShortTextEditorProps> = ({
  metadata,
  onChange,
  disabled = false,
}) => {
  const acceptedAnswers: string[] = Array.isArray(metadata.accepted_answers) && metadata.accepted_answers.length > 0
    ? metadata.accepted_answers
    : [""];

  const ignoreCase: boolean = metadata.ignore_case !== false;
  const ignoreAccents: boolean = metadata.ignore_accents !== false;
  const trimWhitespace: boolean = metadata.trim_whitespace !== false;
  const useRegex: boolean = !!metadata.use_regex;

  const commitChanges = (
    nextAnswers: string[],
    flags: { ignoreCase?: boolean; ignoreAccents?: boolean; trimWhitespace?: boolean; useRegex?: boolean } = {}
  ) => {
    const updatedMeta = {
      ...metadata,
      accepted_answers: nextAnswers,
      ignore_case: flags.ignoreCase !== undefined ? flags.ignoreCase : ignoreCase,
      ignore_accents: flags.ignoreAccents !== undefined ? flags.ignoreAccents : ignoreAccents,
      trim_whitespace: flags.trimWhitespace !== undefined ? flags.trimWhitespace : trimWhitespace,
      use_regex: flags.useRegex !== undefined ? flags.useRegex : useRegex,
    };

    // Synthesize options for database constraints and legacy engine compatibility
    const synthesized: QuestionOption[] = nextAnswers
      .filter((ans) => ans.trim().length > 0)
      .map((ans, idx) => ({
        content: ans.trim(),
        is_correct: true,
        order_index: idx,
        explanation: idx === 0 ? "Réponse principale canonique" : "Variante orthographique acceptée",
      }));

    onChange(updatedMeta, synthesized.length > 0 ? synthesized : undefined);
  };

  const handleAddAnswer = () => {
    commitChanges([...acceptedAnswers, ""]);
  };

  const handleRemoveAnswer = (index: number) => {
    if (acceptedAnswers.length <= 1) return;
    const next = acceptedAnswers.filter((_, i) => i !== index);
    commitChanges(next);
  };

  const handleAnswerChange = (index: number, val: string) => {
    const next = acceptedAnswers.map((ans, i) => (i === index ? val : ans));
    commitChanges(next);
  };

  return (
    <div className="space-y-5">
      {/* Header & Description */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-border/60 pb-3">
        <div>
          <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            Réponses courtes tolérées ({acceptedAnswers.length})
          </h4>
          <p className="text-2xs text-muted-foreground">
            Spécifiez la réponse exacte attendue ainsi que toute variante synonyme ou abréviation acceptée.
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={handleAddAnswer}
          disabled={disabled}
          className="h-7 text-xs gap-1 font-semibold"
        >
          <Plus className="h-3 w-3" /> Ajouter une variante acceptée
        </Button>
      </div>

      {/* Answers List */}
      <div className="space-y-2.5">
        {acceptedAnswers.map((ans, idx) => (
          <div
            key={idx}
            className="flex items-center gap-2.5 p-2.5 rounded-xl border border-border bg-background text-xs"
          >
            <div className="flex items-center gap-2 shrink-0">
              <span className={`h-6 px-2 rounded font-mono font-bold text-2xs flex items-center justify-center ${
                idx === 0
                  ? "bg-emerald-600/15 text-emerald-700 dark:text-emerald-300"
                  : "bg-muted text-muted-foreground"
              }`}>
                {idx === 0 ? "★ Principale" : `#${idx + 1}`}
              </span>
            </div>

            <Input
              value={ans}
              onChange={(e) => handleAnswerChange(idx, e.target.value)}
              placeholder={idx === 0 ? "ex: transport en commun" : "ex: transports publics"}
              disabled={disabled}
              className="h-8 text-xs flex-1 font-medium"
            />

            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => handleRemoveAnswer(idx)}
              disabled={disabled || acceptedAnswers.length <= 1}
              className="h-8 w-8 p-0 text-muted-foreground hover:text-rose-600 hover:bg-rose-500/10"
              title="Supprimer la variante"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </Button>
          </div>
        ))}
      </div>

      {/* Matching Tolerance Options */}
      <div className="p-3.5 rounded-xl border border-border/80 bg-muted/20 space-y-2.5">
        <div className="flex items-center gap-1.5 text-xs font-bold text-foreground">
          <ShieldCheck className="h-3.5 w-3.5 text-primary" />
          Règles de tolérance et normalisation lors de l'évaluation
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1 text-xs">
          <label className="flex items-center gap-2 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={ignoreCase}
              onChange={(e) => commitChanges(acceptedAnswers, { ignoreCase: e.target.checked })}
              disabled={disabled}
              className="rounded border-border text-primary focus:ring-primary h-4 w-4"
            />
            <span className="text-xs text-foreground">
              Ignorer la casse (A = a)
            </span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={ignoreAccents}
              onChange={(e) => commitChanges(acceptedAnswers, { ignoreAccents: e.target.checked })}
              disabled={disabled}
              className="rounded border-border text-primary focus:ring-primary h-4 w-4"
            />
            <span className="text-xs text-foreground">
              Tolérer les accents (é = e, à = a)
            </span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={trimWhitespace}
              onChange={(e) => commitChanges(acceptedAnswers, { trimWhitespace: e.target.checked })}
              disabled={disabled}
              className="rounded border-border text-primary focus:ring-primary h-4 w-4"
            />
            <span className="text-xs text-foreground">
              Nettoyer les espaces superflus
            </span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={useRegex}
              onChange={(e) => commitChanges(acceptedAnswers, { useRegex: e.target.checked })}
              disabled={disabled}
              className="rounded border-border text-primary focus:ring-primary h-4 w-4"
            />
            <span className="text-xs text-foreground">
              Interpréter comme expression régulière (Regex)
            </span>
          </label>
        </div>
      </div>
    </div>
  );
};
