/**
 * Public adaptive diagnostic landing page (/diagnostic).
 *
 * Describes the diagnostic to anonymous visitors and starts an attempt through
 * the public guest endpoints. Guests receive an HttpOnly session cookie plus a
 * CSRF double-submit cookie; results stay locked until they create an account.
 * No scoring or eligibility logic is duplicated here - the server is the source
 * of truth for both the public overview and the attempt lifecycle.
 */
import React, { useCallback, useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { ArrowRight, BookOpenCheck, CheckCircle2, ListChecks, Sparkles, Timer } from "lucide-react"
import { apiClient } from "@/core/api"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { ErrorState } from "@/components/common/ErrorState"
import { useAuth } from "@/features/auth"

interface DiagnosticOverview {
  assessment_id: string
  title: string
  description?: string | null
  duration_seconds: number
  estimated_completion_time_minutes: number
  min_items: number
  max_items: number
}

interface AttemptDetail {
  id: string
}

export const DiagnosticLandingPage: React.FC = () => {
  const navigate = useNavigate()
  const { isAuthenticated } = useAuth()
  const [overview, setOverview] = useState<DiagnosticOverview | null>(null)
  const [isLoading, setIsLoading] = useState<boolean>(true)
  const [isStarting, setIsStarting] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)

  const loadOverview = useCallback(async () => {
    setIsLoading(true)
    setError(null)
    try {
      const data = await apiClient<DiagnosticOverview>("/guest/diagnostic", {
        credentials: "include",
      })
      setOverview(data)
    } catch (e) {
      setError(e instanceof Error ? e.message : "Impossible de charger le diagnostic.")
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadOverview()
  }, [loadOverview])

  const handleStart = async () => {
    setIsStarting(true)
    setError(null)
    try {
      // 1. Ensure a valid guest session cookie exists (idempotent while valid).
      await apiClient("/guest/session", { method: "POST", credentials: "include" })
      // 2. Create or resume the caller's single in-flight diagnostic attempt.
      const attempt = await apiClient<AttemptDetail>("/guest/diagnostic/attempts", {
        method: "POST",
        credentials: "include",
      })
      navigate(`/diagnostic/${attempt.id}`)
    } catch (e) {
      setError(e instanceof Error ? e.message : "Impossible de démarrer le diagnostic.")
      setIsStarting(false)
    }
  }

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col font-sans antialiased">
      <header className="border-b border-border/70 bg-card/80 backdrop-blur">
        <div className="max-w-5xl mx-auto px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="size-8 rounded-lg bg-primary/10 text-primary flex items-center justify-center">
              <Sparkles className="size-4" />
            </div>
            <span className="text-sm font-semibold">Diagnostic de niveau</span>
          </div>
          {!isAuthenticated && (
            <div className="flex items-center gap-2">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => navigate("/login", { state: { from: { pathname: "/diagnostic" } } })}
                className="cursor-pointer text-xs"
              >
                Se connecter
              </Button>
            </div>
          )}
        </div>
      </header>

      <main className="flex-1 max-w-5xl mx-auto w-full px-4 py-10 space-y-8">
        {isLoading ? (
          <div className="flex items-center justify-center py-24">
            <div className="flex flex-col items-center gap-3 text-center">
              <div className="size-8 border-2 border-primary border-t-transparent rounded-full animate-spin" />
              <p className="text-sm text-muted-foreground font-medium">Chargement du diagnostic...</p>
            </div>
          </div>
        ) : error ? (
          <ErrorState
            title="Diagnostic indisponible"
            description={error}
            actionLabel="Réessayer"
            onRetry={loadOverview}
          />
        ) : (
          <>
            <section className="text-center space-y-3 max-w-2xl mx-auto">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-semibold bg-primary/10 text-primary border border-primary/20">
                <Sparkles className="size-3.5" />
                Adaptation en temps réel
              </div>
              <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight">
                {overview?.title || "Diagnostic de niveau adaptatif"}
              </h1>
              <p className="text-muted-foreground leading-relaxed">
                {overview?.description ||
                  "Évaluez votre niveau estimé en compréhension écrite grâce à un test adaptatif qui ajuste la difficulté à chaque réponse."}
              </p>
            </section>

            <section className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <Card className="border-border/80 bg-card shadow-xs">
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm flex items-center gap-2">
                    <ListChecks className="size-4 text-primary" />
                    Questions adaptatives
                  </CardTitle>
                </CardHeader>
                <CardContent className="text-xs text-muted-foreground">
                  {overview ? `${overview.min_items} à ${overview.max_items} questions` : "10 à 15 questions"}
                  , ajustées à votre niveau.
                </CardContent>
              </Card>
              <Card className="border-border/80 bg-card shadow-xs">
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm flex items-center gap-2">
                    <Timer className="size-4 text-primary" />
                    Non chronométré
                  </CardTitle>
                </CardHeader>
                <CardContent className="text-xs text-muted-foreground">
                  Environ{" "}
                  {overview ? overview.estimated_completion_time_minutes : 15} minutes, à votre rythme.
                </CardContent>
              </Card>
              <Card className="border-border/80 bg-card shadow-xs">
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm flex items-center gap-2">
                    <BookOpenCheck className="size-4 text-primary" />
                    Niveau estimé
                  </CardTitle>
                </CardHeader>
                <CardContent className="text-xs text-muted-foreground">
                  Créez un compte pour débloquer votre niveau estimé et vos recommandations.
                </CardContent>
              </Card>
            </section>

            <Card className="border-border/80 bg-card shadow-sm max-w-2xl mx-auto">
              <CardContent className="p-6 space-y-5">
                <ul className="space-y-2.5">
                  {[
                    "Aucun compte requis pour commencer.",
                    "Progression et réponses sauvegardées côté serveur.",
                    "Vos résultats se débloquent dès la création du compte.",
                  ].map((line) => (
                    <li key={line} className="flex items-start gap-2.5 text-sm text-foreground/90">
                      <CheckCircle2 className="size-4 text-emerald-600 mt-0.5 shrink-0" />
                      <span>{line}</span>
                    </li>
                  ))}
                </ul>
                <Button
                  onClick={handleStart}
                  disabled={isStarting}
                  className="w-full cursor-pointer font-semibold text-sm h-11 gap-2"
                >
                  {isStarting ? "Démarrage..." : "Démarrer le diagnostic"}
                  <ArrowRight className="size-4" />
                </Button>
                <p className="text-[11px] text-muted-foreground/80 text-center leading-relaxed">
                  Estimation indicative interne (hors valeur certificative officielle).
                </p>
              </CardContent>
            </Card>
          </>
        )}
      </main>
    </div>
  )
}
