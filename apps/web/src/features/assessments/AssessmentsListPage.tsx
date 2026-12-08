import React, { useState, useContext, useMemo } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  QueryClient,
  QueryClientProvider,
  QueryClientContext,
} from "@tanstack/react-query";
import { PageShell } from "@/components/layout/PageShell";
import { StudentLayout } from "@/features/dashboard/StudentLayout";
import { ErrorState } from "@/components/common/ErrorState";
import { AssessmentLibraryHeader } from "./AssessmentLibraryHeader";
import { ActiveAttemptCard } from "./ActiveAttemptCard";
import { RecommendedAssessmentCard } from "./RecommendedAssessmentCard";
import { Button } from "@/components/ui/button";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { AssessmentSection } from "./AssessmentSection";
import { AssessmentHistory } from "./AssessmentHistory";
import { AssessmentLibrarySkeleton } from "./AssessmentLibrarySkeleton";
import {
  useAssessmentLibrary,
  AuthRequiredError,
} from "./useAssessmentLibrary";
import type { AssessmentFiltersState } from "./types";

const AssessmentsListPageInner: React.FC = () => {
  const navigate = useNavigate();
  const [search] = useSearchParams();

  const [page, setPage] = useState(1);
  const [historyPage, setHistoryPage] = useState(1);
  const [filters, updateFilters] = useState<AssessmentFiltersState>({
    type: search.get("type") === "mixed" ? "mixed" : "all",
    level: "all",
    duration: "all",
    search: "",
  });

  const setFilters = (value: AssessmentFiltersState) => {
    updateFilters(value);
    setPage(1);
  };

  const {
    total,
    historyError,
    activeAttemptError,
    assessments,
    recommendation,
    activeAttempt,
    history,
    isLoading,
    isRefreshing,
    isHistoryLoading,
    isRecommendationLoading,
    isError,
    error,
    refetch,
  } = useAssessmentLibrary(filters, page, historyPage);

  const resetFilters = () => {
    setFilters({
      type: "all",
      level: "all",
      duration: "all",
      search: "",
    });
  };

  // Handle Authentication Session Expiration
  if (
    error instanceof AuthRequiredError ||
    (error as any)?.message === "AUTH_REQUIRED"
  ) {
    return (
      <StudentLayout>
        <PageShell maxWidth="default">
          <ErrorState
            title="Session expirée"
            description="Votre session a expiré ou une authentification est requise pour accéder aux simulations d'examen."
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

  return (
    <StudentLayout>
      <PageShell maxWidth="default">
        {isLoading ? (
          <div data-testid="assessments-loading-container">
            <p className="sr-only">Chargement des épreuves disponibles...</p>
            <AssessmentLibrarySkeleton />
          </div>
        ) : isError && assessments.length === 0 ? (
          <ErrorState
            title="Impossible de charger les épreuves"
            description={
              (error as any)?.message ||
              "Une erreur est survenue lors du chargement des simulations disponibles."
            }
            actionLabel="Réessayer"
            onRetry={refetch}
          />
        ) : (
          <div className="space-y-10 sm:space-y-12">
            {/* 1. Page Header */}
            <AssessmentLibraryHeader totalAssessments={total} />
            <Button asChild variant="outline" className="min-h-11">
              <Link to="/simulations/full">Simulation TEF complète</Link>
            </Button>

            {/* 2. Active in-progress timed attempt banner */}
            {activeAttempt && <ActiveAttemptCard attempt={activeAttempt} />}

            {/* 3. Personalized Recommended Assessment Hero Card */}
            <RecommendedAssessmentCard
              recommendation={recommendation}
              isLoading={isRecommendationLoading}
            />

            {activeAttemptError && (
              <Alert>
                <AlertTitle>Reprise indisponible</AlertTitle>
                <AlertDescription>
                  Impossible de vérifier vos sessions en cours. Réessayez avant
                  de démarrer une nouvelle épreuve.
                </AlertDescription>
                <Button
                  variant="outline"
                  onClick={refetch}
                  className="min-h-11 mt-3"
                >
                  Réessayer
                </Button>
              </Alert>
            )}

            {/* 5. Complete Simulations Catalog Grid + Interactive Filters */}
            {isRefreshing && (
              <p role="status" className="text-sm text-muted-foreground">
                Actualisation des simulations…
              </p>
            )}
            <AssessmentSection
              assessments={assessments}
              serverTotal={total}
              activeAssessmentId={activeAttempt?.assessment_id}
              filters={filters}
              onFilterChange={setFilters}
              onResetFilters={resetFilters}
              activeAttemptId={activeAttempt?.id}
              history={history}
            />

            {total > 12 && (
              <nav
                aria-label="Pages des simulations"
                className="flex items-center justify-between gap-3"
              >
                <Button
                  variant="outline"
                  className="min-h-11"
                  disabled={isRefreshing || page <= 1}
                  onClick={() => setPage(page - 1)}
                >
                  Précédent
                </Button>
                <span className="text-sm text-muted-foreground">
                  Page {page} sur {Math.ceil(total / 12)}
                </span>
                <Button
                  variant="outline"
                  className="min-h-11"
                  disabled={isRefreshing || page * 12 >= total}
                  onClick={() => setPage(page + 1)}
                >
                  Suivant
                </Button>
              </nav>
            )}

            {/* 6. Assessment History Table / Card Feed */}
            {historyError ? (
              <Alert>
                <AlertTitle>Historique indisponible</AlertTitle>
                <AlertDescription>
                  Vos résultats n’ont pas pu être chargés.
                </AlertDescription>
                <Button
                  variant="outline"
                  className="min-h-11 mt-3"
                  onClick={refetch}
                >
                  Réessayer
                </Button>
              </Alert>
            ) : (
              <AssessmentHistory
                history={history}
                isLoading={isHistoryLoading}
                onStartFirst={() => {
                  if (recommendation) {
                    navigate(`/assessments/${recommendation.assessment_id}`);
                  } else if (assessments.length > 0) {
                    navigate(`/assessments/${assessments[0].id}`);
                  }
                }}
              />
            )}
            {(historyPage > 1 || history.length === 10) && (
              <nav
                aria-label="Pages de l’historique"
                className="flex items-center justify-between gap-3"
              >
                <Button
                  variant="outline"
                  className="min-h-11"
                  disabled={historyPage <= 1}
                  onClick={() => setHistoryPage(historyPage - 1)}
                >
                  Historique précédent
                </Button>
                <span className="text-sm text-muted-foreground">
                  Page {historyPage}
                </span>
                <Button
                  variant="outline"
                  className="min-h-11"
                  disabled={history.length < 10}
                  onClick={() => setHistoryPage(historyPage + 1)}
                >
                  Historique suivant
                </Button>
              </nav>
            )}
          </div>
        )}
      </PageShell>
    </StudentLayout>
  );
};

export const AssessmentsListPage: React.FC = () => {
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
        <AssessmentsListPageInner />
      </QueryClientProvider>
    );
  }

  return <AssessmentsListPageInner />;
};
