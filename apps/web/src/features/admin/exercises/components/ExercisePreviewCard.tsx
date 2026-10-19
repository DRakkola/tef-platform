import React from "react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { CheckCircle2, XCircle, Info, BookOpen } from "lucide-react";

export interface PreviewOption {
  content: string;
  is_correct: boolean;
  rationale?: string | null;
}

export interface ExercisePreviewCardProps {
  title?: string;
  prompt: string;
  category?: string;
  level?: string;
  difficulty?: number;
  points?: number;
  instructions?: string;
  passage_text?: string | null;
  explanation?: string | null;
  options: PreviewOption[];
  showAdminSolution?: boolean;
  subskill?: string | null;
}

export const ExercisePreviewCard: React.FC<ExercisePreviewCardProps> = ({
  title,
  prompt,
  category = "grammar",
  level = "B2",
  difficulty = 3,
  points = 5,
  instructions,
  passage_text,
  explanation,
  options,
  showAdminSolution = true,
  subskill,
}) => {
  return (
    <Card className="border shadow-sm bg-card">
      <CardHeader className="pb-3 border-b">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Badge variant="outline" className="font-semibold uppercase tracking-wider text-xs">
              {level}
            </Badge>
            <Badge variant="secondary" className="text-xs capitalize">
              {category}
            </Badge>
            {subskill && (
              <Badge variant="outline" className="text-xs bg-primary/10 text-primary border-primary/20 font-mono">
                {subskill}
              </Badge>
            )}
            <span className="text-xs text-muted-foreground">
              Difficulté {difficulty}/5 • {points} pts
            </span>
          </div>
          {showAdminSolution && (
            <Badge className="bg-primary/10 text-primary border-primary/20 text-xs">
              Aperçu Formateur / Clé de correction
            </Badge>
          )}
        </div>
        {title && <CardTitle className="text-base font-medium mt-1">{title}</CardTitle>}
      </CardHeader>

      <CardContent className="space-y-4 pt-4">
        {instructions && (
          <div className="text-xs font-medium text-muted-foreground italic flex items-center gap-1.5">
            <Info className="w-3.5 h-3.5 text-blue-500" />
            <span>{instructions}</span>
          </div>
        )}

        {passage_text && passage_text.trim() && (
          <div className="p-3.5 bg-muted/40 rounded-md border text-sm leading-relaxed border-border/60">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground mb-1.5 uppercase tracking-wide">
              <BookOpen className="w-3.5 h-3.5" />
              <span>Texte support</span>
            </div>
            <p className="whitespace-pre-wrap">{passage_text}</p>
          </div>
        )}

        <div className="text-sm font-semibold text-foreground">
          {prompt}
        </div>

        {/* Options list */}
        <div className="space-y-2.5 pt-1">
          {options.map((opt, idx) => {
            const isCorrect = opt.is_correct;
            return (
              <div
                key={idx}
                className={`p-3 rounded-lg border text-sm transition-all ${
                  showAdminSolution && isCorrect
                    ? "border-emerald-500/50 bg-emerald-50/50 dark:bg-emerald-950/20"
                    : "border-border hover:border-border/80 bg-background"
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <div
                      className={`w-4 h-4 rounded-full border flex items-center justify-center shrink-0 ${
                        showAdminSolution && isCorrect
                          ? "border-emerald-600 bg-emerald-600 text-white"
                          : "border-muted-foreground/40"
                      }`}
                    >
                      {showAdminSolution && isCorrect && <span className="text-[10px]">✓</span>}
                    </div>
                    <span className={showAdminSolution && isCorrect ? "font-medium text-emerald-900 dark:text-emerald-200" : ""}>
                      {opt.content || <span className="text-muted-foreground italic">Option vide</span>}
                    </span>
                  </div>

                  {showAdminSolution && (
                    <div className="shrink-0 flex items-center gap-1 text-xs">
                      {isCorrect ? (
                        <span className="flex items-center gap-1 text-emerald-600 dark:text-emerald-400 font-medium">
                          <CheckCircle2 className="w-3.5 h-3.5" /> Correcte
                        </span>
                      ) : (
                        <span className="flex items-center gap-1 text-muted-foreground/60">
                          <XCircle className="w-3.5 h-3.5" /> Distracteur
                        </span>
                      )}
                    </div>
                  )}
                </div>

                {showAdminSolution && opt.rationale && (
                  <div className="mt-2 text-xs text-muted-foreground pl-6.5 pt-1.5 border-t border-dashed border-border/40">
                    <span className="font-semibold text-foreground/80">Justification : </span>
                    {opt.rationale}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Pedagogical Explanation */}
        {explanation && explanation.trim() && (
          <div className="mt-3 p-3 bg-blue-50/50 dark:bg-blue-950/20 rounded-md border border-blue-200 dark:border-blue-800 text-xs text-blue-900 dark:text-blue-200">
            <span className="font-semibold block mb-0.5">Explication globale :</span>
            <p className="whitespace-pre-wrap">{explanation}</p>
          </div>
        )}
      </CardContent>
    </Card>
  );
};
