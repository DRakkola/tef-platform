import React, { useEffect, useRef, useState } from "react"
import { useNavigate, useParams } from "react-router-dom"
import { Award, ArrowRight, Clock, Lock } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { ErrorState } from "@/components/common/ErrorState"
import { AnswerGroup } from "./components/AnswerGroup"
import { useDiagnosticAttempt } from "./useDiagnosticAttempt"

export const DiagnosticReadingPage: React.FC = () => {
  const { attemptId } = useParams<{ attemptId: string }>()
  const navigate = useNavigate()
  const {
    question,
    orderIndex,
    progress,
    finished,
    isLoading,
    isSubmittingAnswer,
    isSubmitting,
    completion,
    resultsLocked,
    error,
    answerQuestion,
    submitDiagnostic,
  } = useDiagnosticAttempt(attemptId)

  const [selected, setSelected] = useState<string | null>(null)
  const submitStartedRef = useRef(false)

  // Once the adaptive engine reports completion, submit for locked grading.
  useEffect(() => {
    if (finished && !submitStartedRef.current && !completion) {
      submitStartedRef.current = true
      void submitDiagnostic()
    }
  }, [finished, completion, submitDiagnostic])

  if (isLoading && !question && !finished) {
    return (
      <div className="min-h-screen bg-background text-foreground flex items-center justify-center p-6">
        <div className="flex flex-col items-center gap-3 text-center">
          <div className="size-8 border-2 border-primary border-t-transparent rounded-full animate-spin" />
          <p className="text-sm text-muted-foreground font-medium">
            Chargement du diagnostic de lecture...
          </p>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="min-h-screen bg-background text-foreground flex items-center justify-center p-6">
        <ErrorState
          title="Erreur"
          description={error}
          actionLabel="Retour au tableau de bord"
          onAction={() => navigate("/dashboard")}
          onRetry={() => window.location.reload()}
        />
      </div>
    )
  }

  if (finished && !completion) {
    return (
      <div className="min-h-screen bg-background text-foreground flex items-center justify-center p-6">
        <div className="flex flex-col items-center gap-3 text-center">
          <div className="size-8 border-2 border-primary border-t-transparent rounded-full animate-spin" />
          <p className="text-sm text-muted-foreground font-medium">
            Finalisation de votre diagnostic...
          </p>
        </div>
      </div>
    )
  }

  if (completion) {
    const locked = resultsLocked || completion.results_require_account
    const resultsPath = attemptId ? `/diagnostic/${attemptId}/results` : "/dashboard"
    return (
      <div className="min-h-screen bg-background text-foreground flex items-center justify-center p-6">
        <Card className="max-w-md w-full border-border/80 bg-card shadow-lg text-center p-6 space-y-4">
          <div className="size-12 rounded-2xl bg-primary/10 text-primary flex items-center justify-center mx-auto">
            {locked ? <Lock className="size-6" /> : <Award className="size-6" />}
          </div>
          <CardHeader className="p-0 space-y-1">
            <CardTitle className="text-lg font-bold text-foreground">
              Diagnostic de niveau - Lecture terminé
            </CardTitle>
            <p className="text-xs text-muted-foreground leading-relaxed">
              {locked
                ? "Votre diagnostic est terminé. Créez un compte pour débloquer votre niveau estimé et vos résultats détaillés."
                : "Votre niveau estimé est prêt. Consultez vos résultats pour le détail."}
            </p>
          </CardHeader>
          <CardContent className="p-0 pt-2">
            <Button
              onClick={() => navigate(resultsPath)}
              className="w-full cursor-pointer font-semibold text-xs gap-1.5 h-10 shadow-xs"
            >
              <span>Voir le résultat</span>
              <ArrowRight className="size-3.5" />
            </Button>
          </CardContent>
        </Card>
      </div>
    )
  }

  if (!question) {
    return (
      <div className="min-h-screen bg-background text-foreground flex items-center justify-center p-6">
        <ErrorState
          title="Question indisponible"
          description="Impossible de charger la question du diagnostic."
          actionLabel="Retour au tableau de bord"
          onAction={() => navigate("/dashboard")}
        />
      </div>
    )
  }

  const handleSubmit = async () => {
    if (!selected || !question) return
    await answerQuestion(question.id, selected)
  }

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col font-sans antialiased">
      <header className="border-b border-border/70 bg-card/80 backdrop-blur supports-[backdrop-filter]:bg-card/60">
        <div className="max-w-4xl mx-auto px-4 py-3 flex items-center justify-between">
          <div>
            <p className="text-sm font-semibold">Diagnostic de niveau - Lecture</p>
            <p className="text-xs text-muted-foreground">
              Question {typeof orderIndex === "number" ? orderIndex + 1 : "-"}
              {progress
                ? ` / ${progress.min_items}-${progress.max_items}`
                : ""}
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <Clock className="size-3.5" />
            <span>Non chronométré</span>
          </div>
        </div>
      </header>
      <main className="flex-1 max-w-4xl mx-auto w-full px-4 py-6">
        <Card className="border-border/80 shadow-sm">
          <CardHeader>
            <CardTitle className="text-base leading-relaxed whitespace-pre-wrap">
              {question.prompt}
            </CardTitle>
            {question.instructions ? (
              <p className="text-xs text-muted-foreground whitespace-pre-wrap">{question.instructions}</p>
            ) : null}
          </CardHeader>
          <CardContent className="space-y-4">
            <AnswerGroup
              key={question.id}
              questionId={question.id}
              prompt={question.prompt}
              options={question.options}
              selectedOptionId={selected}
              onSelect={setSelected}
              disabled={isSubmittingAnswer || isSubmitting}
            />
            <div className="flex justify-end">
              <Button
                onClick={handleSubmit}
                disabled={!selected || isSubmittingAnswer || isSubmitting}
                className="gap-1.5"
              >
                {isSubmittingAnswer ? "Envoi..." : "Valider et continuer"}
                <ArrowRight className="size-3.5" />
              </Button>
            </div>
          </CardContent>
        </Card>
      </main>
    </div>
  )
}
