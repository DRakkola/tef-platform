import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { apiClient } from "@/core/api";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { ErrorState } from "@/components/common/ErrorState";
import {
  keys,
  getTracking,
  getVersions,
  attemptStatuses,
  dateLabel,
} from "./api";
import { Pager, Search, FilterSelect } from "./Shared";

const resultSchema = z.object({
  score: z.object({
    percentage: z.number(),
    estimated_level: z.string().nullable(),
  }),
  disclaimer: z.string(),
  mistakes: z.array(
    z.object({
      question_id: z.string(),
      prompt: z.string(),
      user_answer: z.string().nullable(),
      correct_answer: z.string().nullable(),
      explanation: z.string().nullable(),
    }),
  ),
});
function AttemptResults({ id }: { id: string }) {
  const results = useQuery({
    queryKey: [...keys, "attempt-result", id],
    queryFn: async () =>
      resultSchema.parse(
        await apiClient(`/attempts/${id}/results`, { credentials: "include" }),
      ),
    retry: false,
  });
  return (
    <>
      <SheetHeader>
        <SheetTitle>Résultats de la tentative</SheetTitle>
        <SheetDescription>
          Résultat enregistré par le moteur d’évaluation.
        </SheetDescription>
      </SheetHeader>
      <div className="space-y-5 p-4 sm:p-6">
        {results.isPending ? (
          <Skeleton className="h-60" />
        ) : results.isError ? (
          <ErrorState
            title="Résultats indisponibles"
            description="Le résultat ne peut pas être chargé pour le moment."
            onRetry={() => void results.refetch()}
          />
        ) : (
          results.data && (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>
                    {Math.round(results.data.score.percentage)} %
                  </CardTitle>
                  <CardDescription>
                    {results.data.score.estimated_level
                      ? `Niveau estimé : ${results.data.score.estimated_level}`
                      : "Niveau non estimé"}
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <p className="text-xs text-muted-foreground">
                    {results.data.disclaimer}
                  </p>
                </CardContent>
              </Card>
              <h2 className="text-lg font-medium">Réponses à travailler</h2>
              {results.data.mistakes.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  Aucune erreur enregistrée.
                </p>
              ) : (
                results.data.mistakes.map((mistake) => (
                  <Card key={mistake.question_id}>
                    <CardHeader>
                      <CardTitle className="text-base font-medium">
                        {mistake.prompt}
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-2 text-sm">
                      <p>
                        Réponse donnée : {mistake.user_answer || "Non répondue"}
                      </p>
                      <p>Réponse attendue : {mistake.correct_answer}</p>
                      <p className="text-muted-foreground">
                        {mistake.explanation}
                      </p>
                    </CardContent>
                  </Card>
                ))
              )}
            </>
          )
        )}
      </div>
    </>
  );
}

export function AssessmentTracking({ id }: { id: string }) {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [resultId, setResultId] = useState<string | null>(null);
  const tracking = useQuery({
    queryKey: [...keys, id, "tracking", q, status, page],
    queryFn: () => getTracking(id, q, status, page),
    retry: false,
    refetchInterval: 15000,
  });
  return (
    <Card className="border-0 shadow-sm">
      <CardHeader>
        <CardTitle>Suivi des tentatives</CardTitle>
        <CardDescription>
          État calculé selon l’heure du serveur. Actualisation toutes les 15
          secondes.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row">
          <Search
            value={q}
            label="Rechercher un courriel"
            onSearch={(value) => {
              setQ(value);
              setPage(1);
            }}
          />
          <FilterSelect
            label="État de la tentative"
            value={status}
            options={attemptStatuses}
            onChange={(value) => {
              setStatus(value);
              setPage(1);
            }}
          />
          <Button
            variant="outline"
            className="min-h-11"
            onClick={() => void tracking.refetch()}
          >
            Actualiser
          </Button>
        </div>
        {tracking.isPending ? (
          <Skeleton className="h-64" />
        ) : tracking.isError ? (
          <ErrorState
            title="Suivi indisponible"
            description="Les tentatives ne peuvent pas être chargées."
            onRetry={() => void tracking.refetch()}
          />
        ) : tracking.data?.items.length === 0 ? (
          <p className="py-8 text-center text-sm text-muted-foreground">
            Aucune tentative pour ces filtres.
          </p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Compte</TableHead>
                <TableHead>État</TableHead>
                <TableHead>Réponses</TableHead>
                <TableHead>Début / échéance</TableHead>
                <TableHead>Résultat</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {tracking.data?.items.map((attempt) => (
                <TableRow key={attempt.id}>
                  <TableCell className="text-sm">
                    {attempt.learner_email || "Compte non disponible"}
                    <p className="mt-1 text-xs text-muted-foreground">
                      Version {attempt.version}
                    </p>
                  </TableCell>
                  <TableCell>
                    <Badge variant="secondary">
                      {attemptStatuses[attempt.status] || attempt.status}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    {attempt.answered_count} / {attempt.question_count}
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">
                    {dateLabel(attempt.started_at)}
                    <br />
                    Échéance : {dateLabel(attempt.expires_at)}
                  </TableCell>
                  <TableCell>
                    {attempt.score_percentage !== null ? (
                      <>
                        <Button
                          variant="link"
                          className="min-h-11 px-0"
                          onClick={() => setResultId(attempt.id)}
                        >
                          {Math.round(attempt.score_percentage)} % · Voir les
                          résultats
                        </Button>
                        {attempt.estimated_level && (
                          <p className="text-xs text-muted-foreground">
                            Niveau estimé : {attempt.estimated_level}
                          </p>
                        )}
                      </>
                    ) : (
                      <span className="text-xs text-muted-foreground">
                        Pas de note enregistrée
                      </span>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
        {tracking.data && (
          <Pager page={page} total={tracking.data.total} onChange={setPage} />
        )}
      </CardContent>
      <Sheet
        open={Boolean(resultId)}
        onOpenChange={(open) => {
          if (!open) setResultId(null);
        }}
      >
        <SheetContent
          side="bottom"
          className="mx-auto max-h-[92dvh] max-w-4xl overflow-auto rounded-t-2xl"
        >
          {resultId && <AttemptResults id={resultId} />}
        </SheetContent>
      </Sheet>
    </Card>
  );
}

export function AssessmentVersions({ id }: { id: string }) {
  const [page, setPage] = useState(1);
  const versions = useQuery({
    queryKey: [...keys, id, "versions", page],
    queryFn: () => getVersions(id, page),
    retry: false,
  });
  return (
    <Card className="border-0 shadow-sm">
      <CardHeader>
        <CardTitle>Historique des publications</CardTitle>
        <CardDescription>
          Les publications et les versions sources sont conservées. Un nouveau
          brouillon possède son propre identifiant.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {versions.isPending ? (
          <Skeleton className="h-48" />
        ) : versions.isError ? (
          <ErrorState
            title="Historique indisponible"
            onRetry={() => void versions.refetch()}
          />
        ) : versions.data?.items.length === 0 ? (
          <p className="py-6 text-sm text-muted-foreground">
            Aucune publication enregistrée.
          </p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Version</TableHead>
                <TableHead>Publication</TableHead>
                <TableHead>Contenu figé</TableHead>
                <TableHead>Ouvrir</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {versions.data?.items.map((version) => (
                <TableRow key={version.id}>
                  <TableCell>
                    <Badge variant="secondary">v{version.version}</Badge>
                  </TableCell>
                  <TableCell>
                    <p className="text-sm font-medium">{version.title}</p>
                    <p className="text-xs text-muted-foreground">
                      {dateLabel(version.created_at)}
                    </p>
                  </TableCell>
                  <TableCell className="text-xs">
                    {version.section_count} section(s) ·{" "}
                    {version.question_count} question(s)
                  </TableCell>
                  <TableCell>
                    <Button asChild variant="outline" className="min-h-11">
                      <Link
                        to={`/admin/assessments/${version.assessment_id}?tab=tracking`}
                      >
                        Voir le suivi
                      </Link>
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
        {versions.data && (
          <Pager page={page} total={versions.data.total} onChange={setPage} />
        )}
      </CardContent>
    </Card>
  );
}
