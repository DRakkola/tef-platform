import React from "react";
import { X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet";
import { cn } from "@/lib/utils";
import type { ActiveQuestionItem } from "../types";

export interface QuestionNavigatorProps {
  allQuestions: ActiveQuestionItem[];
  activeQuestionIndex: number;
  answersMap: Record<string, any>;
  flaggedQuestions?: Set<string>;
  onSelectQuestion: (index: number) => void;
  isOpen?: boolean;
  onClose?: () => void;
  mode?: "inline" | "drawer";
  linearNavigation?: boolean;
  className?: string;
}

export const QuestionNavigator: React.FC<QuestionNavigatorProps> = ({
  allQuestions,
  activeQuestionIndex,
  answersMap,
  flaggedQuestions,
  onSelectQuestion,
  isOpen = false,
  onClose,
  mode = "inline",
  linearNavigation = false,
  className,
}) => {
  const answeredCount = Object.keys(answersMap).length;
  const total = allQuestions.length;
  const progressPercent =
    total > 0 ? Math.round((answeredCount / total) * 100) : 0;

  const content = (
    <Card className="border-border/80 bg-card shadow-xs h-full flex flex-col">
      <CardHeader className="pb-3 border-b border-border/60">
        <div className="flex items-center justify-between">
          <CardTitle className="text-xs font-bold text-foreground uppercase tracking-wider">
            Grille des questions
          </CardTitle>
          {onClose && (
            <Button
              type="button"
              onClick={onClose}
              variant="ghost"
              size="sm"
              className="text-muted-foreground p-1 h-7 w-7 cursor-pointer"
              aria-label="Fermer la grille"
            >
              <X className="size-4" />
            </Button>
          )}
        </div>
      </CardHeader>

      <CardContent className="space-y-4 pt-4 flex-1 overflow-y-auto">
        {/* Progress metrics */}
        <div className="space-y-1.5">
          <div className="flex justify-between text-xs text-muted-foreground">
            <span>Progression</span>
            <span className="font-semibold text-foreground font-mono">
              {answeredCount} / {total} ({progressPercent}%)
            </span>
          </div>
          <Progress
            value={progressPercent}
            aria-label="Progression des réponses"
          />
        </div>

        {/* Legend */}
        <div className="grid grid-cols-2 gap-2 text-[11px] text-muted-foreground py-2 border-y border-border/60">
          <div className="flex items-center gap-1.5">
            <div className="size-2.5 rounded-md bg-primary" />
            <span>Répondue</span>
          </div>
          <div className="flex items-center gap-1.5">
            <div className="size-2.5 rounded-md border border-border bg-muted/60" />
            <span>Non répondue</span>
          </div>
          <div className="flex items-center gap-1.5">
            <div className="size-2.5 rounded-md ring-2 ring-primary border border-background bg-primary/20" />
            <span>Question active</span>
          </div>
          <div className="flex items-center gap-1.5">
            <div className="size-2.5 rounded-md bg-amber-500" />
            <span>Marquée</span>
          </div>
        </div>

        {/* Numbered Palette Grid */}
        <div
          role="navigation"
          aria-label="Navigation des questions"
          className="grid grid-cols-5 gap-2 pr-1"
        >
          {allQuestions.map((item, idx) => {
            const isAnswered = answersMap[item.question.id] !== undefined;
            const isCurrent = idx === activeQuestionIndex;
            const isFlagged = flaggedQuestions?.has(item.question.id);

            const accessibleLabel = `Question ${idx + 1}, ${
              isAnswered ? "répondue" : "non répondue"
            }${isFlagged ? ", marquée pour relecture" : ""}${isCurrent ? ", active" : ""}`;

            return (
              <Button
                variant="outline"
                disabled={linearNavigation && idx !== activeQuestionIndex}
                key={item.question.id}
                type="button"
                onClick={() => {
                  onSelectQuestion(idx);
                  if (onClose) onClose();
                }}
                aria-label={accessibleLabel}
                aria-current={isCurrent ? "true" : undefined}
                className={cn(
                  "relative min-h-11 rounded-lg border text-xs font-semibold flex items-center justify-center transition-all cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-primary",
                  isAnswered
                    ? "border-primary bg-primary text-primary-foreground shadow-2xs font-bold"
                    : "border-border/80 bg-muted/40 text-muted-foreground hover:bg-muted hover:text-foreground",
                  isCurrent &&
                    "ring-2 ring-primary ring-offset-2 ring-offset-background font-black",
                  isFlagged && "border-amber-500 font-bold",
                )}
              >
                {idx + 1}
                {isFlagged && (
                  <span className="absolute -top-1 -right-1 size-2.5 rounded-full bg-amber-500 border border-card" />
                )}
              </Button>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );

  if (mode === "drawer") {
    return (
      <Sheet
        open={isOpen}
        onOpenChange={(value) => {
          if (!value) onClose?.();
        }}
      >
        <SheetContent
          side="bottom"
          className="max-h-[85dvh] overflow-y-auto rounded-t-2xl"
        >
          <SheetHeader>
            <SheetTitle>Grille des questions</SheetTitle>
            <SheetDescription>
              {linearNavigation
                ? "Avancez dans l’ordre depuis la question en cours."
                : "Choisissez une question à consulter."}
            </SheetDescription>
          </SheetHeader>
          {content}
        </SheetContent>
      </Sheet>
    );
  }
  return <div className={cn("w-full h-full", className)}>{content}</div>;
};
