import { useQuery } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";
import { fetchTaskTypes } from "../../api";
import type { QuestionItem, CognitiveComplexityLevel } from "../../types";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import {
  Collapsible,
  CollapsibleTrigger,
  CollapsibleContent,
} from "@/components/ui/collapsible";
import { BankError } from "../bank/BankFeedback";
import { QuestionBankContext } from "../bank/QuestionBankContext";
import { TefSectionSelect } from "../TefSectionSelect";

const difficulties = [
  "Très facile",
  "Facile",
  "Intermédiaire",
  "Difficile",
  "Très difficile",
];
const complexities = {
  remember: "Mémoriser",
  understand: "Comprendre",
  apply: "Appliquer",
  analyze: "Analyser",
  evaluate: "Évaluer",
  create: "Produire",
};

export function QuestionSettingsTab({
  question,
  onPatch,
  disabled = false,
}: {
  question: Partial<QuestionItem>;
  onPatch: (patch: Partial<QuestionItem>) => void;
  disabled?: boolean;
}) {
  const tasks = useQuery({
    queryKey: ["admin", "task-types"],
    queryFn: () => fetchTaskTypes(),
  });
  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <Card className="rounded-2xl shadow-none">
        <CardHeader>
          <CardTitle className="text-xl">Profil de la question</CardTitle>
          <CardDescription>
            Classez la question pour la retrouver et composer vos exercices. Le
            niveau est une estimation pédagogique.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          <TefSectionSelect value={question.tef_section}
            modality={question.task_type?.modality || question.stimulus?.modality}
            disabled={disabled} onChange={(tef_section) => onPatch({ tef_section })} />
          <div className="space-y-2">
            <Label htmlFor="question-task">Famille de tâche</Label>
            <Select
              value={question.task_type_id || "none"}
              disabled={disabled || tasks.isPending || tasks.isError}
              onValueChange={(value) => {
                const task = tasks.data?.find((t) => t.id === value);
                onPatch({
                  ...(task && question.tef_section && task.modality !==
                    (question.tef_section.startsWith("CE") ? "reading" : "listening")
                    ? { tef_section: null } : {}),
                  task_type_id: task?.id || null,
                  task_type: task
                    ? {
                        id: task.id,
                        code: task.code,
                        name: task.name,
                        modality: task.modality,
                      }
                    : null,
                });
              }}
            >
              <SelectTrigger id="question-task" className="min-h-11 w-full">
                <SelectValue
                  placeholder={
                    tasks.isPending ? "Chargement…" : "Choisir une famille"
                  }
                />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="none">Non classée</SelectItem>
                {tasks.data?.map((task) => (
                  <SelectItem key={task.id} value={task.id}>
                    {task.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {tasks.isError && (
              <BankError
                error={tasks.error}
                onRetry={() => void tasks.refetch()}
              />
            )}
          </div>
          <div className="grid gap-5 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="question-level">Niveau estimé (CECR)</Label>
              <Select
                value={question.target_cefr || question.level || "B1"}
                disabled={disabled}
                onValueChange={(value) => {
                  if (value) onPatch({ target_cefr: value, level: value });
                }}
              >
                <SelectTrigger id="question-level" className="min-h-11 w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {["A1", "A2", "B1", "B2", "C1", "C2"].map((level) => (
                    <SelectItem key={level} value={level}>
                      {level}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="question-difficulty">Difficulté estimée</Label>
              <Select
                value={String(
                  question.difficulty ?? question.item_difficulty ?? 3,
                )}
                disabled={disabled}
                onValueChange={(value) => {
                  if (value)
                    onPatch({
                      difficulty: Number(value),
                      item_difficulty: Number(value),
                    });
                }}
              >
                <SelectTrigger
                  id="question-difficulty"
                  className="min-h-11 w-full"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {difficulties.map((label, i) => (
                    <SelectItem key={label} value={String(i + 1)}>
                      {i + 1} · {label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
        </CardContent>
      </Card>
      <Card className="rounded-2xl shadow-none">
        <CardHeader>
          <CardTitle>Barème de l’exercice</CardTitle>
          <CardDescription>
            Ces points servent à la correction de l’exercice et ne représentent
            pas un score officiel TEF.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="max-w-xs space-y-2">
            <Label htmlFor="question-points">
              Points pour une bonne réponse
            </Label>
            <Input
              id="question-points"
              type="number"
              className="min-h-11"
              min={1}
              max={20}
              value={question.points ?? 1}
              disabled={disabled}
              onChange={(e) =>
                onPatch({
                  points: Math.max(
                    1,
                    Math.min(20, Number(e.target.value) || 1),
                  ),
                })
              }
            />
          </div>
          <Collapsible>
            <CollapsibleTrigger asChild>
              <Button type="button" variant="ghost" className="min-h-11 px-0">
                Paramètres avancés
                <ChevronDown className="size-4" />
              </Button>
            </CollapsibleTrigger>
            <CollapsibleContent className="grid gap-5 pt-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="question-complexity">Opération cognitive</Label>
                <Select
                  value={question.cognitive_complexity || "understand"}
                  disabled={disabled}
                  onValueChange={(value) => {
                    if (value)
                      onPatch({
                        cognitive_complexity: value as CognitiveComplexityLevel,
                      });
                  }}
                >
                  <SelectTrigger
                    id="question-complexity"
                    className="min-h-11 w-full"
                  >
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {Object.entries(complexities).map(([value, label]) => (
                      <SelectItem key={value} value={value}>
                        {label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="question-penalty">
                  Points retirés pour une erreur
                </Label>
                <Input
                  id="question-penalty"
                  type="number"
                  min={0}
                  max={5}
                  className="min-h-11"
                  disabled={disabled}
                  value={question.penalty_points ?? 0}
                  onChange={(e) =>
                    onPatch({
                      penalty_points: Math.max(
                        0,
                        Math.min(5, Number(e.target.value) || 0),
                      ),
                    })
                  }
                />
              </div>
            </CollapsibleContent>
          </Collapsible>
        </CardContent>
      </Card>
      {question.id && question.bank_payload && (
        <QuestionBankContext questionId={question.id} />
      )}
    </div>
  );
}
