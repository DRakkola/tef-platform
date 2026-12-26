import React, { useContext, useMemo, useRef, useState } from "react";
import { useParams, useNavigate, useLocation, Link } from "react-router-dom";
import {
  QueryClient,
  QueryClientProvider,
  QueryClientContext,
  useQuery,
} from "@tanstack/react-query";
import {
  ChevronRight,
  Headphones,
  BookOpen,
  Layers,
  Sparkles,
  HelpCircle,
  Award,
} from "lucide-react";
import { PageShell } from "@/components/layout/PageShell";
import { StudentLayout } from "@/features/dashboard/StudentLayout";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetFooter,
  SheetClose,
} from "@/components/ui/sheet";
import {
  Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { useIsMobile } from "@/hooks/use-mobile";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader,CardTitle,CardDescription } from "@/components/ui/card";
import { ErrorState } from "@/components/common/ErrorState";
import { AssessmentSummary } from "./AssessmentSummary";
import { AssessmentOverview } from "./AssessmentOverview";
import { SimulationCost, simulationQuoteSchema } from "@/features/learning/SimulationAccess";
import { request } from "@/features/learning/api";
import { Failure, Pending } from "@/features/learning/Shared";
import { AssessmentSections } from "./AssessmentSections";

import { AssessmentRules } from "./AssessmentRules";
import { AssessmentHistoryPreview } from "./AssessmentHistoryPreview";
import { AssessmentPrimaryAction } from "./AssessmentPrimaryAction";
import { AssessmentDetailsSkeleton } from "./AssessmentDetailsSkeleton";
import {
  useAssessmentDetail,
  AuthRequiredError,
  AssessmentNotFoundError,
} from "./useAssessmentDetail";

export interface AssessmentDetailPageProps {
  assessmentId?: string;
}

const AssessmentDetailPageInner: React.FC<AssessmentDetailPageProps> = ({
  assessmentId: propId,
}) => {
  const [confirmStart, setConfirmStart] = useState(false);
  const mobile = useIsMobile();
  const confirmTrigger = useRef<HTMLElement | null>(null);
  const params = useParams<{ id: string }>();
  const location = useLocation();
  const navigate = useNavigate();
  const [Confirm, ConfirmContent, ConfirmHeader, ConfirmTitle, ConfirmDescription, ConfirmFooter, ConfirmClose] = mobile
    ? [Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription, SheetFooter, SheetClose] as const
    : [Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter, DialogClose] as const;

  const openConfirm = () => {
    confirmTrigger.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setConfirmStart(true);
  };

  const assessmentId = useMemo(() => {
    if (propId) return propId;
    if (params.id) return params.id;
    const match = location.pathname.match(/\/assessments\/([^/?#]+)/);
    return match ? match[1] : undefined;
  }, [propId, params.id, location.pathname]);

  const {
    assessment,
    activeAttempt,
    lastAttempt,
    recommendation,
    totalQuestions,
    isLoading,
    isStarting,
    startBlocked,
    actionError,
    isNotFoundError,
    isAuthError,
    error,
    refetch,
    startAttempt,
  } = useAssessmentDetail(assessmentId);

  const access = useQuery({
    queryKey: ["assessments", assessmentId, "simulation-access"],
    queryFn: () => request(simulationQuoteSchema, `/assessments/${assessmentId}/access`),
    enabled: confirmStart && Boolean(assessmentId),
    staleTime: 0,
    retry: false,
  });

  const handleStart = async () => {
    if (!access.data?.allowed || !access.data.quote_key) return;
    try {
      const attempt = await startAttempt(access.data.quote_key);
      navigate(`/attempts/${attempt.id}`);
    } catch {
      void access.refetch();
    }
  };

  const handleResume = (attemptId: string) => {
    navigate(`/attempts/${attemptId}`);
  };

  const isAuth =
    isAuthError ||
    error instanceof AuthRequiredError ||
    (error as any)?.name === "AuthRequiredError" ||
    (error as any)?.message === "AUTH_REQUIRED";

  const isNotFound =
    isNotFoundError ||
    error instanceof AssessmentNotFoundError ||
    (error as any)?.name === "AssessmentNotFoundError" ||
    (error as any)?.message?.includes("introuvable");

  // Handle Authentication Session Expiration
  if (isAuth) {
    return (
      <StudentLayout>
        <PageShell maxWidth="default">
          <ErrorState
            title="Session expirée"
            description="Votre session a expiré ou une authentification est requise pour accéder aux détails de cette épreuve."
            actionLabel="Se reconnecter"
            onAction={() => {
              try {
                localStorage.removeItem("auth_token");
              } catch {
                // Ignore sandbox error
              }
              navigate("/login");
            }}
          />
        </PageShell>
      </StudentLayout>
    );
  }

  // Handle Not Found Error
  if (isNotFound || (!isLoading && !assessment && !isAuth && !error)) {
    return (
      <StudentLayout>
        <PageShell maxWidth="default">
          <ErrorState
            title="Cette évaluation n'est plus disponible"
            description="L'épreuve demandée est introuvable ou a été archivée."
            actionLabel="Retour aux simulations"
            onAction={() => navigate("/assessments")}
          />
        </PageShell>
      </StudentLayout>
    );
  }

  // Handle Generic Error
  if (error && !assessment) {
    return (
      <StudentLayout>
        <PageShell maxWidth="default">
          <ErrorState
            title="Impossible de charger cette évaluation"
            description={
              (error as any)?.message ||
              "Une erreur est survenue lors de la récupération des détails de l'épreuve."
            }
            actionLabel="Réessayer"
            onRetry={refetch}
          />
        </PageShell>
      </StudentLayout>
    );
  }

  if (isLoading || !assessment) {
    return (
      <StudentLayout>
        <PageShell maxWidth="default">
          <AssessmentDetailsSkeleton />
        </PageShell>
      </StudentLayout>
    );
  }

  const isListening = assessment.assessment_type === "listening";
  const isReading = assessment.assessment_type === "reading";
  const TypeIcon = isListening ? Headphones : isReading ? BookOpen : Layers;
  const typeLabel = isListening
    ? "Compréhension orale"
    : isReading
      ? "Compréhension écrite"
      : "Test blanc CE + CO";

  return (
    <StudentLayout>
      <PageShell maxWidth="default">
        <div className="space-y-8">
          {/* Header & Breadcrumb Trail */}
          <div className="space-y-4 pb-6 border-b border-border/60">
            <nav
              aria-label="Fil d'Ariane"
              className="flex items-center gap-1.5 text-xs text-muted-foreground"
            >
              <Link
                to="/dashboard"
                className="hover:text-foreground transition-colors"
              >
                Accueil
              </Link>
              <ChevronRight className="size-3.5 text-muted-foreground/60 shrink-0" />
              <Link
                to="/assessments"
                className="hover:text-foreground transition-colors"
              >
                Simulations TEF
              </Link>
              <ChevronRight className="size-3.5 text-muted-foreground/60 shrink-0" />
              <span className="font-medium text-foreground">
                Consigne de l'épreuve
              </span>
            </nav>

            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <Badge
                  variant={
                    isListening
                      ? "default"
                      : isReading
                        ? "secondary"
                        : "outline"
                  }
                  size="sm"
                  className="gap-1.5 text-xs font-semibold"
                >
                  <TypeIcon className="size-3.5" />
                  <span>{assessment.planned_question_count ? "Test d’entraînement · " + (isListening ? "Écoute" : isReading ? "Lecture" : "Lecture et écoute") : typeLabel}</span>
                </Badge>

                <Badge
                  variant="outline"
                  size="sm"
                  className="font-mono text-xs font-semibold"
                >
                  <Award className="size-3.5 text-primary" />
                  <span>Niveau {assessment.level || "Non précisé"}</span>
                </Badge>

                {assessment.pass_percentage && (
                  <Badge
                    variant="outline"
                    size="sm"
                    className="font-mono text-[11px] text-muted-foreground"
                  >
                    Seuil de validation :{" "}
                    {Math.round(assessment.pass_percentage)}%
                  </Badge>
                )}
              </div>

              <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
                {assessment.title}
              </h1>

              <p className="text-sm text-muted-foreground max-w-3xl leading-relaxed">
                {assessment.description ||
                  "Entraînement chronométré à la compréhension écrite et orale."}
              </p>
            </div>
          </div>

          {/* Contextual Pedagogical Rationale (if recommended) */}
          {recommendation && (
            <Card className="border-primary/40 bg-gradient-to-r from-primary/10 via-card to-card shadow-2xs">
              <CardContent className="p-4 sm:p-5 flex items-start gap-3.5">
                <div className="size-8 rounded-lg bg-primary text-primary-foreground flex items-center justify-center shrink-0 mt-0.5 shadow-2xs">
                  <Sparkles className="size-4" />
                </div>
                <div className="space-y-1">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-primary flex items-center gap-1.5">
                    <HelpCircle className="size-3.5" />
                    <span>
                      Pourquoi cette évaluation vous est recommandée ?
                    </span>
                  </h4>
                  <p className="text-xs text-foreground/80 leading-relaxed">
                    {recommendation.reason}
                  </p>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Summary Metadata Row */}
          <AssessmentSummary
            assessment={assessment}
            totalQuestions={totalQuestions}
          />

          {/* Main 2-Column Layout on Desktop, 1-Column with Top CTA on Mobile */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8 items-start">
            {/* Main Column: Details, Sections, Skills, Rules */}
            <div className="lg:col-span-2 space-y-6 order-2 lg:order-1">
              {assessment.planned_question_count ? (
                <Card><CardHeader><CardTitle>Un test à composition variable</CardTitle>
                <CardDescription>Les questions sont sélectionnées au démarrage en tenant compte des documents déjà vus. Vous retrouverez la même sélection si vous reprenez ce test. Le résultat porte sur cette sélection et ne constitue pas une certification TEF.</CardDescription>
                </CardHeader></Card>
              ) : <AssessmentOverview assessment={assessment} />}

              <AssessmentSections
                sections={assessment.sections}
                assessmentType={assessment.assessment_type}
              />

              <AssessmentRules assessment={assessment} />
            </div>

            {/* Sidebar Column: CTA & History Preview (order-1 on mobile, order-2 on desktop) */}
            <div className="lg:col-span-1 space-y-6 order-1 lg:order-2 lg:sticky lg:top-20">
              <AssessmentPrimaryAction
                assessment={assessment}
                activeAttempt={activeAttempt}
                lastAttempt={lastAttempt}
                isStarting={isStarting || startBlocked}
                actionError={
                  actionError ||
                  (startBlocked
                    ? "Impossible de vérifier votre session en cours. Réessayez."
                    : null)
                }
                onStart={openConfirm}
                onResume={handleResume}
              />

              <AssessmentHistoryPreview lastAttempt={lastAttempt} />
            </div>
          </div>
        </div>
        <Confirm
          open={confirmStart}
          onOpenChange={(value) => {
            if (!isStarting) setConfirmStart(value);
          }}
        >
          <ConfirmContent
            {...(mobile ? { side: "bottom" as const } : {})}
            className={mobile ? "mx-auto max-h-[90dvh] max-w-xl overflow-y-auto rounded-t-2xl" : "max-h-[90dvh] overflow-y-auto"}
            onCloseAutoFocus={(event) => {
              if (confirmTrigger.current?.isConnected) {
                event.preventDefault();
                confirmTrigger.current.focus();
              }
            }}
          >
            <ConfirmHeader>
              <ConfirmTitle>Prêt à commencer ?</ConfirmTitle>
              <ConfirmDescription>
                Vous disposerez de {Math.ceil(assessment.duration_seconds / 60)}{" "}
                minutes pour répondre à {totalQuestions} questions. Le temps
                continue si vous quittez la page.
              </ConfirmDescription>
            </ConfirmHeader>
            <div className={mobile ? "px-4 space-y-3 text-sm text-muted-foreground" : "space-y-3 text-sm text-muted-foreground"}>
              <p>
                {assessment.navigation_policy === "linear"
                  ? "Avancez dans l’ordre : vous ne pourrez pas revenir aux questions précédentes."
                  : "Vous pourrez naviguer librement et modifier vos réponses avant de soumettre."}
              </p>
              {(assessment.assessment_type === "listening" ||
                assessment.assessment_type === "mixed") && (
                <p>Vérifiez votre son et préparez votre casque.</p>
              )}
              <p>
                Vos réponses sont enregistrées au fil du test. Les résultats
                restent des estimations d’entraînement.
              </p>
              {access.isPending ? <Pending /> : access.isError ? (
                <Failure retry={() => void access.refetch()} />
              ) : <SimulationCost quote={access.data} />}
              {actionError && (
                <p role="alert" className="text-destructive">
                  {actionError}
                </p>
              )}
            </div>
            <ConfirmFooter>
              <Button
                className="min-h-11"
                disabled={isStarting || !access.data?.allowed || access.isFetching}
                onClick={handleStart}
              >
                {isStarting ? "Démarrage…" : "Démarrer le chronomètre"}
              </Button>
              <ConfirmClose asChild>
                <Button
                  variant="outline"
                  className="min-h-11"
                  disabled={isStarting}
                >
                  Pas maintenant
                </Button>
              </ConfirmClose>
            </ConfirmFooter>
          </ConfirmContent>
        </Confirm>
      </PageShell>
    </StudentLayout>
  );
};

export const AssessmentDetailPage: React.FC<AssessmentDetailPageProps> = (
  props,
) => {
  const existingClient = useContext(QueryClientContext);

  const fallbackClient = useMemo(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            retry: false,
            staleTime: 60 * 1000,
          },
        },
      }),
    [],
  );

  if (!existingClient) {
    return (
      <QueryClientProvider client={fallbackClient}>
        <AssessmentDetailPageInner {...props} />
      </QueryClientProvider>
    );
  }

  return <AssessmentDetailPageInner {...props} />;
};
