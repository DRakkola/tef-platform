import React from "react";
import { useNavigate } from "react-router-dom";
import {
  Sparkles,
  ArrowRight,
  Clock,
  Layers,
  HelpCircle,
  Compass,
  Headphones,
  BookOpen,
} from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
  CardFooter,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { telemetry } from "@/features/analytics/telemetry";
import type { AssessmentRecommendation } from "./types";

export interface RecommendedAssessmentCardProps {
  recommendation?: AssessmentRecommendation | null;
  isLoading?: boolean;
  onStart?: (recommendation: AssessmentRecommendation) => void;
  onExplore?: () => void;
}

export const RecommendedAssessmentCard: React.FC<
  RecommendedAssessmentCardProps
> = ({ recommendation, isLoading = false, onStart, onExplore }) => {
  const navigate = useNavigate();

  const handleStart = () => {
    if (!recommendation) return;
    telemetry.track("assessment_started", {
      assessmentId: recommendation.assessment_id,
      title: recommendation.title,
    });
    if (onStart) {
      onStart(recommendation);
    } else {
      navigate(`/assessments/${recommendation.assessment_id}`);
    }
  };

  // Fallback state if no recommendation is available
  if (!recommendation && !isLoading) {
    return (
      <Card
        data-testid="recommended-assessment-fallback"
        className="border-dashed border-border/80 bg-muted/20"
      >
        <CardHeader>
          <CardTitle className="text-base font-semibold flex items-center gap-2">
            <Compass className="size-5" />
            Diagnostic de lecture
          </CardTitle>
          <CardDescription>
            Un premier bilan adaptatif de 10 à 15 questions, sans chronomètre,
            pour situer votre compréhension écrite.
          </CardDescription>
        </CardHeader>
        <CardFooter>
          <Button
            variant="outline"
            className="min-h-11"
            onClick={onExplore || (() => navigate("/diagnostic"))}
          >
            Faire le diagnostic
          </Button>
        </CardFooter>
      </Card>
    );
  }

  if (!recommendation) return null;

  const isListening = recommendation.assessment_type === "listening";
  const isReading = recommendation.assessment_type === "reading";
  const TypeIcon = isListening ? Headphones : isReading ? BookOpen : Layers;
  const typeLabel = isListening
    ? "Compréhension orale"
    : isReading
      ? "Compréhension écrite"
      : "Simulation complète";

  const durationMins =
    recommendation.estimated_completion_time_minutes ||
    Math.round(recommendation.duration_seconds / 60);

  return (
    <Card
      data-testid="recommended-assessment-card"
      className="rounded-2xl border-border/50 bg-card shadow-xs"
    >
      <CardContent className="p-5 sm:p-6 space-y-4">
        {/* Header Badges */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Badge
              variant="default"
              className="gap-1.5 bg-primary text-primary-foreground text-xs font-bold shadow-2xs"
            >
              <Sparkles className="size-3" />
              <span>Évaluation recommandée</span>
            </Badge>
            <Badge
              variant="outline"
              className="font-mono text-xs font-semibold"
            >
              Niveau {recommendation.level}
            </Badge>
          </div>

          <div className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
            <TypeIcon className="size-3.5 text-primary" />
            <span>{typeLabel}</span>
          </div>
        </div>

        {/* Title */}
        <div>
          <h2 className="text-lg sm:text-xl font-bold tracking-tight text-foreground">
            {recommendation.title}
          </h2>
        </div>

        {/* Pedagogical Rationale Callout ("Pourquoi maintenant ?") */}
        <div className="p-3.5 rounded-xl bg-muted/40 border border-border/70 space-y-1">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
            <HelpCircle className="size-3.5 text-primary" />
            <span>Pourquoi cette évaluation ?</span>
          </div>
          <p className="text-xs text-muted-foreground leading-relaxed">
            {recommendation.reason}
          </p>
        </div>

        {/* Bottom Actions & Metadata */}
        <div className="pt-2 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-center gap-3.5 text-xs text-muted-foreground">
            <span className="flex items-center gap-1 font-mono tabular-nums">
              <Clock className="size-3.5" />
              {durationMins} min
            </span>
            {recommendation.question_count > 0 && (
              <>
                <span className="text-muted-foreground/60">•</span>
                <span className="flex items-center gap-1 font-mono tabular-nums">
                  <Layers className="size-3.5" />
                  {recommendation.question_count} questions
                </span>
              </>
            )}
            <span className="text-muted-foreground/60">•</span>
            <span>Épreuve chronométrée</span>
          </div>

          <Button
            onClick={handleStart}
            className="cursor-pointer gap-2 font-semibold shadow-xs"
          >
            <span>Commencer l'évaluation</span>
            <ArrowRight className="size-4" />
          </Button>
        </div>
      </CardContent>
    </Card>
  );
};
