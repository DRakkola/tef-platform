import React from "react";
import { Plus, Trash2, Mic, Sparkles, Clock, Users, MessageSquare } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { QuestionOption } from "../types";
import type { RubricCriterion } from "./WritingTaskEditor";

interface SpeakingTaskEditorProps {
  metadata: Record<string, any>;
  options?: QuestionOption[];
  onChange: (metadata: Record<string, any>, synthesizedOptions?: QuestionOption[]) => void;
  disabled?: boolean;
}

const TEF_SPEAKING_PRESETS = [
  {
    key: "tef_oral_section_a",
    title: "TEF Section A : Collecte d'informations (10 questions)",
    description: "Échange formel basé sur une annonce (1 min prep • 5 min oral)",
    prep_time_seconds: 60,
    interview_time_seconds: 300,
    candidate_objective: "Posez au moins 10 questions précises et variées pour obtenir des renseignements sur cette offre.",
    examiner_role: "Professionnel / Réceptionniste / Vendeur",
    examiner_instructions: "Répondez courtoisement et brièvement. Ne donnez les précisions que si le candidat pose la question.",
    criteria: [
      {
        id: "c1",
        name: "Capacité à poser des questions variées & pertinentes",
        max_points: 2.5,
        description: "Formule au moins 10 questions ciblées avec diversification des structures (inversion, est-ce que, intonation).",
      },
      {
        id: "c2",
        name: "Aisance, débit & fluidité de l'interaction",
        max_points: 2.5,
        description: "Prend la parole spontanément, maintient un débit naturel, interagit sans hésitation excessive.",
      },
      {
        id: "c3",
        name: "Maîtrise phonétique, intonation & prononciation",
        max_points: 2.5,
        description: "Prononciation claire, intonation interrogative juste, intelligibilité immédiate pour l'examinateur.",
      },
      {
        id: "c4",
        name: "Correction morphosyntaxique & registre formel",
        max_points: 2.5,
        description: "Formules de politesse formelles ('vous'), concordance des temps, structures syntaxiques correctes.",
      },
    ],
  },
  {
    key: "tef_oral_section_b",
    title: "TEF Section B : Convaincre un proche (Argumentation)",
    description: "Discussion informelle avec un ami sceptique (3 min prep • 10 min oral)",
    prep_time_seconds: 180,
    interview_time_seconds: 600,
    candidate_objective: "Présentez le document à votre ami(e) et convainquez-le(la) de participer avec vous.",
    examiner_role: "Ami(e) ou collègue sceptique et réticent(e)",
    examiner_instructions: "Soulevez des doutes systématiques ('C'est trop cher', 'Je n'ai pas le temps', 'C'est risqué'). Ne cédez qu'en fin d'entretien si les arguments sont convaincants.",
    criteria: [
      {
        id: "c1",
        name: "Force de persuasion & variété des arguments",
        max_points: 2.5,
        description: "Développe une argumentation vivante, personnalisée, avec des arguments solides et des exemples engageants.",
      },
      {
        id: "c2",
        name: "Réfutation des objections & réactivité",
        max_points: 2.5,
        description: "Écoute attentivement les réticences de l'ami, y répond avec diplomatie et apporte des solutions concrètes.",
      },
      {
        id: "c3",
        name: "Organisation du discours & formules de relance",
        max_points: 2.5,
        description: "Articule logiquement son propos oral avec des transitions naturelles et des relances persuasives.",
      },
      {
        id: "c4",
        name: "Richesse lexicale & registre familier/courant adapté",
        max_points: 2.5,
        description: "Emploie le tutoiement ('tu'), expressions orales courantes et spontanées sans familiarité vulgaire.",
      },
    ],
  },
];

export const SpeakingTaskEditor: React.FC<SpeakingTaskEditorProps> = ({
  metadata,
  onChange,
  disabled = false,
}) => {
  const prepTime = metadata.prep_time_seconds ?? 60;
  const interviewTime = metadata.interview_time_seconds ?? metadata.record_time_seconds ?? 300;
  const candidateObjective = metadata.candidate_objective || "Posez vos questions ou défendez votre point de vue auprès de l'examinateur.";
  const examinerRole = metadata.examiner_role || "Examinateur / Interlocuteur TEF";
  const examinerInstructions = metadata.examiner_instructions || "Conduire l'entretien selon le protocole officiel.";
  const sampleResponse = metadata.sample_response || "";

  const criteria: RubricCriterion[] = Array.isArray(metadata.rubric) && metadata.rubric.length > 0
    ? metadata.rubric
    : Array.isArray(metadata.criteria) && metadata.criteria.length > 0
    ? metadata.criteria
    : TEF_SPEAKING_PRESETS[0].criteria;

  const commitChanges = (partial: Record<string, any>) => {
    const updatedMeta = {
      ...metadata,
      prep_time_seconds: prepTime,
      interview_time_seconds: interviewTime,
      record_time_seconds: interviewTime, // backward compatibility
      candidate_objective: candidateObjective,
      examiner_role: examinerRole,
      examiner_instructions: examinerInstructions,
      rubric: criteria,
      criteria,
      sample_response: sampleResponse,
      ...partial,
    };

    // Synthesize option for database constraints and legacy compatibility
    const synthesized: QuestionOption[] = [
      {
        content: `Épreuve orale (${Math.round((updatedMeta.prep_time_seconds || 60) / 60)} min prép / ${Math.round((updatedMeta.interview_time_seconds || 300) / 60)} min échange)`,
        is_correct: true,
        order_index: 0,
        explanation: "Épreuve d'expression orale évaluée selon la grille officielle du TEF.",
      },
    ];

    onChange(updatedMeta, synthesized);
  };

  const handleApplyPreset = (presetKey: string) => {
    const preset = TEF_SPEAKING_PRESETS.find((p) => p.key === presetKey);
    if (!preset) return;
    commitChanges({
      task_section: preset.key,
      prep_time_seconds: preset.prep_time_seconds,
      interview_time_seconds: preset.interview_time_seconds,
      record_time_seconds: preset.interview_time_seconds,
      candidate_objective: preset.candidate_objective,
      examiner_role: preset.examiner_role,
      examiner_instructions: preset.examiner_instructions,
      rubric: preset.criteria,
      criteria: preset.criteria,
    });
  };

  const handleAddCriterion = () => {
    const nextIdx = criteria.length + 1;
    const newCrit: RubricCriterion = {
      id: `crit_${Date.now()}_${nextIdx}`,
      name: `Critère oral ${nextIdx}`,
      max_points: 2.5,
      description: "Descripteur de compétence orale pour l'évaluation.",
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
      {/* 1. Official TEF Presets */}
      <div className="p-4 rounded-xl border border-primary/20 bg-primary/5 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-primary/20 pb-2.5">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-primary" />
            <span className="text-xs font-bold text-foreground">
              Modèles officiels TEF Expression Orale
            </span>
          </div>
          <span className="text-3xs font-mono text-muted-foreground uppercase font-bold">
            CCI Paris • Épreuve avec examinateur
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          {TEF_SPEAKING_PRESETS.map((preset) => (
            <div
              key={preset.key}
              onClick={() => !disabled && handleApplyPreset(preset.key)}
              className="p-3 rounded-lg border border-border/80 bg-card hover:border-primary/50 cursor-pointer transition space-y-1.5"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-foreground">{preset.title}</span>
                <span className="text-3xs px-2 py-0.5 rounded-full bg-primary/10 text-primary font-semibold">
                  {Math.round(preset.interview_time_seconds / 60)} min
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

      {/* 2. Roleplay Scenario & Briefing */}
      <div className="p-4 rounded-xl border border-border/80 bg-card space-y-3">
        <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5 border-b border-border/60 pb-2">
          <Users className="h-4 w-4 text-primary" />
          Scénario du jeu de rôle & Instructions de l'examinateur
        </h4>

        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label className="text-2xs font-semibold text-foreground">
              Mission / Consigne donnée au candidat
            </Label>
            <Input
              value={candidateObjective}
              onChange={(e) => commitChanges({ candidate_objective: e.target.value })}
              placeholder="ex: Vous téléphonez pour poser au moins 10 questions sur cette annonce..."
              disabled={disabled}
              className="h-8 text-xs font-medium"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label className="text-2xs font-semibold text-foreground">
                Rôle de l'examinateur (persona)
              </Label>
              <Input
                value={examinerRole}
                onChange={(e) => commitChanges({ examiner_role: e.target.value })}
                placeholder="ex: Réceptionniste de l'hôtel"
                disabled={disabled}
                className="h-8 text-xs font-medium"
              />
            </div>

            <div className="space-y-1.5">
              <Label className="text-2xs font-semibold text-foreground">
                Comportement attendu de l'examinateur
              </Label>
              <Input
                value={examinerInstructions}
                onChange={(e) => commitChanges({ examiner_instructions: e.target.value })}
                placeholder="ex: Soulever des objections sur le coût..."
                disabled={disabled}
                className="h-8 text-xs font-medium"
              />
            </div>
          </div>
        </div>
      </div>

      {/* 3. Official Timers */}
      <div className="p-4 rounded-xl border border-border/80 bg-card space-y-3">
        <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5 border-b border-border/60 pb-2">
          <Clock className="h-4 w-4 text-primary" />
          Paramètres temporels officiels
        </h4>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <Label className="text-2xs font-semibold text-foreground">
              Temps de préparation (secondes)
            </Label>
            <Input
              type="number"
              min={10}
              max={600}
              step={10}
              value={prepTime}
              onChange={(e) => commitChanges({ prep_time_seconds: parseInt(e.target.value, 10) || 0 })}
              disabled={disabled}
              className="h-8 text-xs font-semibold"
            />
            <span className="text-3xs text-muted-foreground">
              {Math.round(prepTime / 60)} min • Compte à rebours avant le début de l'oral
            </span>
          </div>

          <div className="space-y-1.5">
            <Label className="text-2xs font-semibold text-foreground">
              Durée de l'échange avec l'examinateur (secondes)
            </Label>
            <Input
              type="number"
              min={30}
              max={1800}
              step={30}
              value={interviewTime}
              onChange={(e) => {
                const val = parseInt(e.target.value, 10) || 0;
                commitChanges({ interview_time_seconds: val, record_time_seconds: val });
              }}
              disabled={disabled}
              className="h-8 text-xs font-semibold"
            />
            <span className="text-3xs text-muted-foreground">
              {Math.round(interviewTime / 60)} min • Durée officielle de l'épreuve
            </span>
          </div>
        </div>
      </div>

      {/* 4. Oral Evaluation Rubric Grid */}
      <div className="p-4 rounded-xl border border-border/80 bg-card space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-border/60 pb-2.5">
          <div>
            <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5">
              <Mic className="h-4 w-4 text-emerald-600" />
              Grille d'évaluation orale ({criteria.length} critères • Total : {totalPoints} pts)
            </h4>
            <p className="text-2xs text-muted-foreground">
              Grille utilisée par l'examinateur enseignant ou l'IA pour évaluer la prestation.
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
                  placeholder="Intitulé du critère (ex: Aisance et fluidité)"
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
                placeholder="Descripteur d'évaluation / critères de réussite..."
                disabled={disabled}
                className="h-7 text-2xs text-muted-foreground"
              />
            </div>
          ))}
        </div>
      </div>

      {/* 5. Interlocutor Guidance / Model Questions */}
      <div className="p-4 rounded-xl border border-border/80 bg-muted/10 space-y-2.5">
        <div className="flex items-center justify-between">
          <Label className="text-xs font-bold text-foreground flex items-center gap-1.5">
            <MessageSquare className="h-3.5 w-3.5 text-primary" />
            Points clés / Questions types attendues (facultatif)
          </Label>
        </div>
        <textarea
          value={sampleResponse}
          onChange={(e) => commitChanges({ sample_response: e.target.value })}
          placeholder="Notez ici les questions indispensables attendues (ex: tarifs, horaires, caution) ou les arguments clés..."
          disabled={disabled}
          rows={3}
          className="w-full rounded-xl border border-border bg-background p-3 text-xs font-mono leading-relaxed resize-y focus:outline-none focus:ring-1 focus:ring-primary"
        />
      </div>
    </div>
  );
};
