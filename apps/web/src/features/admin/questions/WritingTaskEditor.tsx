import React from "react";
import { Plus, Trash2, PenTool, Sparkles, Clock, FileText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { QuestionOption } from "../types";

export interface RubricCriterion {
  id: string;
  name: string;
  max_points: number;
  description: string;
}

interface WritingTaskEditorProps {
  metadata: Record<string, any>;
  options?: QuestionOption[];
  onChange: (metadata: Record<string, any>, synthesizedOptions?: QuestionOption[]) => void;
  disabled?: boolean;
}

const TEF_WRITING_PRESETS = [
  {
    key: "tef_section_a",
    title: "TEF Section A : Fait divers (80 - 120 mots)",
    description: "Écrire la suite d'un article de presse au passé",
    min_words: 80,
    max_words: 120,
    time_limit_minutes: 20,
    criteria: [
      {
        id: "c1",
        name: "Respect de la consigne et du format",
        max_points: 2.5,
        description: "Rédige la suite directe d'un fait divers en respectant la situation et les faits amorcés.",
      },
      {
        id: "c2",
        name: "Narration au passé & cohérence temporelle",
        max_points: 2.5,
        description: "Maîtrise du passé composé et de l'imparfait, enchaînement logique et chronologique.",
      },
      {
        id: "c3",
        name: "Lexique thématique & précision",
        max_points: 2.5,
        description: "Vocabulaire adapté au fait divers (circonstances, conséquences, réactions, secours).",
      },
      {
        id: "c4",
        name: "Correction morphosyntaxique & ponctuation",
        max_points: 2.5,
        description: "Accords grammaticaux, structures de phrases, orthographe et ponctuation soignées.",
      },
    ],
  },
  {
    key: "tef_section_b",
    title: "TEF Section B : Lettre d'argumentation (200 - 250 mots)",
    description: "Prendre position et convaincre dans un journal ou forum",
    min_words: 200,
    max_words: 250,
    time_limit_minutes: 40,
    criteria: [
      {
        id: "c1",
        name: "Prise de position & clarté du point de vue",
        max_points: 2.5,
        description: "Exprime une opinion ferme et nuancée dès l'introduction en réponse directe au sujet.",
      },
      {
        id: "c2",
        name: "Qualité de l'argumentation & exemples",
        max_points: 2.5,
        description: "Développe au moins 3 arguments distincts illustrés par des exemples pertinents.",
      },
      {
        id: "c3",
        name: "Cohérence textuelle & connecteurs logiques",
        max_points: 2.5,
        description: "Organisation rigoureuse en paragraphes, articulation fluide par des connecteurs logiques.",
      },
      {
        id: "c4",
        name: "Richesse lexicale & maîtrise syntaxique",
        max_points: 2.5,
        description: "Vocabulaire formel étendu, phrases complexes, maîtrise des modes (subjonctif, conditionnel).",
      },
    ],
  },
];

export const WritingTaskEditor: React.FC<WritingTaskEditorProps> = ({
  metadata,
  onChange,
  disabled = false,
}) => {
  const minWords = metadata.min_words ?? 80;
  const maxWords = metadata.max_words ?? 120;
  const timeLimit = metadata.time_limit_minutes ?? 20;
  const sampleResponse = metadata.sample_response || "";

  const criteria: RubricCriterion[] = Array.isArray(metadata.rubric) && metadata.rubric.length > 0
    ? metadata.rubric
    : Array.isArray(metadata.criteria) && metadata.criteria.length > 0
    ? metadata.criteria
    : TEF_WRITING_PRESETS[0].criteria;

  const commitChanges = (partial: Record<string, any>) => {
    const updatedMeta = {
      ...metadata,
      min_words: minWords,
      max_words: maxWords,
      time_limit_minutes: timeLimit,
      rubric: criteria,
      criteria,
      sample_response: sampleResponse,
      ...partial,
    };

    // Synthesize option for database constraints and legacy compatibility
    const synthesized: QuestionOption[] = [
      {
        content: `Production écrite (${updatedMeta.min_words || 80}-${updatedMeta.max_words || 120} mots)`,
        is_correct: true,
        order_index: 0,
        explanation: "Épreuve évaluée selon la grille de critères officielle du TEF.",
      },
    ];

    onChange(updatedMeta, synthesized);
  };

  const handleApplyPreset = (presetKey: string) => {
    const preset = TEF_WRITING_PRESETS.find((p) => p.key === presetKey);
    if (!preset) return;
    commitChanges({
      min_words: preset.min_words,
      max_words: preset.max_words,
      time_limit_minutes: preset.time_limit_minutes,
      rubric: preset.criteria,
      criteria: preset.criteria,
    });
  };

  const handleAddCriterion = () => {
    const nextIdx = criteria.length + 1;
    const newCrit: RubricCriterion = {
      id: `crit_${Date.now()}_${nextIdx}`,
      name: `Critère ${nextIdx}`,
      max_points: 2.5,
      description: "Description des attentes et descripteurs de performance.",
    };
    commitChanges({ rubric: [...criteria, newCrit], criteria: [...criteria, newCrit] });
  };

  const handleUpdateCriterion = (idx: number, field: keyof RubricCriterion, val: any) => {
    const updated = criteria.map((c, i) => (i === idx ? { ...c, [field]: val } : c));
    commitChanges({ rubric: updated, criteria: updated });
  };

  const handleRemoveCriterion = (idx: number) => {
    if (criteria.length <= 1) return;
    const updated = criteria.filter((_, i) => i !== idx);
    commitChanges({ rubric: updated, criteria: updated });
  };

  const totalPoints = criteria.reduce((sum, c) => sum + (Number(c.max_points) || 0), 0);

  return (
    <div className="space-y-6">
      {/* 1. Official TEF Presets Header */}
      <div className="p-4 rounded-xl border border-primary/20 bg-primary/5 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-primary/20 pb-2.5">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-primary" />
            <span className="text-xs font-bold text-foreground">
              Modèles officiels TEF Expression Écrite
            </span>
          </div>
          <span className="text-3xs font-mono text-muted-foreground uppercase font-bold">
            Format CCI Paris
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          {TEF_WRITING_PRESETS.map((preset) => (
            <div
              key={preset.key}
              onClick={() => !disabled && handleApplyPreset(preset.key)}
              className="p-3 rounded-lg border border-border/80 bg-card hover:border-primary/50 cursor-pointer transition space-y-1.5"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-foreground">{preset.title}</span>
                <span className="text-3xs px-2 py-0.5 rounded-full bg-primary/10 text-primary font-semibold">
                  {preset.time_limit_minutes} min
                </span>
              </div>
              <p className="text-2xs text-muted-foreground">{preset.description}</p>
              <div className="text-3xs text-primary font-semibold flex items-center gap-1 pt-1">
                Appliquer ce format officiel →
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* 2. Volume & Duration Constraints */}
      <div className="p-4 rounded-xl border border-border/80 bg-card space-y-3">
        <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5 border-b border-border/60 pb-2">
          <Clock className="h-4 w-4 text-primary" />
          Contraintes d'écriture et limites de mots
        </h4>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="space-y-1.5">
            <Label className="text-2xs font-semibold text-foreground">
              Nombre minimum de mots
            </Label>
            <Input
              type="number"
              min={10}
              max={1000}
              value={minWords}
              onChange={(e) => commitChanges({ min_words: parseInt(e.target.value, 10) || 0 })}
              disabled={disabled}
              className="h-8 text-xs font-semibold"
            />
            <span className="text-3xs text-muted-foreground">ex: 80 mots (Section A)</span>
          </div>

          <div className="space-y-1.5">
            <Label className="text-2xs font-semibold text-foreground">
              Nombre maximum de mots
            </Label>
            <Input
              type="number"
              min={20}
              max={1500}
              value={maxWords}
              onChange={(e) => commitChanges({ max_words: parseInt(e.target.value, 10) || 0 })}
              disabled={disabled}
              className="h-8 text-xs font-semibold"
            />
            <span className="text-3xs text-muted-foreground">ex: 120 mots (Section A)</span>
          </div>

          <div className="space-y-1.5">
            <Label className="text-2xs font-semibold text-foreground">
              Durée conseillée (minutes)
            </Label>
            <Input
              type="number"
              min={5}
              max={180}
              value={timeLimit}
              onChange={(e) => commitChanges({ time_limit_minutes: parseInt(e.target.value, 10) || 0 })}
              disabled={disabled}
              className="h-8 text-xs font-semibold"
            />
            <span className="text-3xs text-muted-foreground">Affichée comme repère au candidat</span>
          </div>
        </div>
      </div>

      {/* 3. Evaluation Rubric & Criteria Grid */}
      <div className="p-4 rounded-xl border border-border/80 bg-card space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-border/60 pb-2.5">
          <div>
            <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5">
              <PenTool className="h-4 w-4 text-emerald-600" />
              Grille d'évaluation didactique ({criteria.length} critères • Total : {totalPoints} pts)
            </h4>
            <p className="text-2xs text-muted-foreground">
              Critères utilisés par l'évaluateur ou le moteur de correction IA pour noter la production.
            </p>
          </div>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={handleAddCriterion}
            disabled={disabled}
            className="h-7 text-xs gap-1 font-semibold"
          >
            <Plus className="h-3 w-3" /> Ajouter un critère
          </Button>
        </div>

        <div className="space-y-2.5">
          {criteria.map((crit, idx) => (
            <div
              key={crit.id || idx}
              className="p-3 rounded-xl border border-border bg-background space-y-2 text-xs"
            >
              <div className="flex items-center gap-2">
                <span className="h-6 w-6 rounded bg-muted text-foreground flex items-center justify-center font-mono font-bold text-2xs shrink-0">
                  #{idx + 1}
                </span>
                <Input
                  value={crit.name}
                  onChange={(e) => handleUpdateCriterion(idx, "name", e.target.value)}
                  placeholder="Intitulé du critère (ex: Respect de la consigne)"
                  disabled={disabled}
                  className="h-7 text-xs flex-1 font-bold"
                />
                <div className="flex items-center gap-1 shrink-0">
                  <Input
                    type="number"
                    step="0.5"
                    min="0.5"
                    max="20"
                    value={crit.max_points}
                    onChange={(e) =>
                      handleUpdateCriterion(idx, "max_points", parseFloat(e.target.value) || 0)
                    }
                    disabled={disabled}
                    className="h-7 w-16 text-xs text-center font-bold"
                  />
                  <span className="text-3xs font-semibold text-muted-foreground">pts</span>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => handleRemoveCriterion(idx)}
                  disabled={disabled || criteria.length <= 1}
                  className="h-7 w-7 p-0 text-muted-foreground hover:text-rose-600 hover:bg-rose-500/10"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>

              <Input
                value={crit.description}
                onChange={(e) => handleUpdateCriterion(idx, "description", e.target.value)}
                placeholder="Descripteur d'évaluation / attentes précises pour ce critère..."
                disabled={disabled}
                className="h-7 text-2xs text-muted-foreground"
              />
            </div>
          ))}
        </div>
      </div>

      {/* 4. Model Sample Production (Optional) */}
      <div className="p-4 rounded-xl border border-border/80 bg-muted/10 space-y-2.5">
        <div className="flex items-center justify-between">
          <Label className="text-xs font-bold text-foreground flex items-center gap-1.5">
            <FileText className="h-3.5 w-3.5 text-primary" />
            Exemple de production modèle attendue (facultatif)
          </Label>
          <span className="text-3xs text-muted-foreground font-mono">
            {sampleResponse.trim().split(/\s+/).filter(Boolean).length} mots
          </span>
        </div>
        <textarea
          value={sampleResponse}
          onChange={(e) => commitChanges({ sample_response: e.target.value })}
          placeholder="Rédigez ici un texte modèle servant d'étalon didactique pour la correction..."
          disabled={disabled}
          rows={4}
          className="w-full rounded-xl border border-border bg-background p-3 text-xs font-mono leading-relaxed resize-y focus:outline-none focus:ring-1 focus:ring-primary"
        />
      </div>
    </div>
  );
};
