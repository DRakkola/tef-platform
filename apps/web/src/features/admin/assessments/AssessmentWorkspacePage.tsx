import { useState } from "react";
import {
  Link,
  Navigate,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { AdminLayout } from "../AdminLayout";
import { ApiError } from "@/core/api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetFooter,
  SheetClose,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { ErrorState } from "@/components/common/ErrorState";
import {
  keys,
  getAssessment,
  saveAssessment,
  assessmentAction,
  validateAssessment,
  types,
  statuses,
  type Validation,
} from "./api";
import { AssessmentForm } from "./AssessmentForm";
import { TemplateEditor } from "./TemplateEditor";
import { AssessmentContent } from "./AssessmentContent";
import { AssessmentTracking, AssessmentVersions } from "./AssessmentTracking";

export function AssessmentWorkspacePage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const client = useQueryClient();
  const [params, setParams] = useSearchParams();
  const [validation, setValidation] = useState<Validation | null>(null);
  const [archiveConfirm, setArchiveConfirm] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [configure, setConfigure] = useState(false);
  const [dirty, setDirty] = useState(false);
  const detail = useQuery({
    queryKey: [...keys, id, "detail"],
    queryFn: () => getAssessment(id!),
    enabled: Boolean(id),
    retry: false,
  });
  const refresh = () => client.invalidateQueries({ queryKey: keys });
  const action = useMutation({
    mutationFn: (value: "publish" | "archive" | "fork" | "review") =>
      assessmentAction(id!, value),
    onSuccess: async (row, value) => {
      setArchiveConfirm(false);
      setValidation(null);
      setNotice(
        value === "publish"
          ? "La version est publiée."
          : value === "archive"
            ? "L’évaluation est archivée. Les tentatives existantes sont conservées."
            : value === "review"
              ? "L’évaluation est envoyée en révision éditoriale."
              : "Un nouveau brouillon a été créé.",
      );
      await refresh();
      if (value === "fork") navigate(`/admin/assessments/${row.id}`);
    },
  });
  const check = useMutation({
    mutationFn: () => validateAssessment(id!),
    onSuccess: setValidation,
  });
  const save = useMutation({
    mutationFn: (values: Parameters<typeof saveAssessment>[1]) =>
      saveAssessment(id!, values),
    onSuccess: async () => {
      setNotice("Paramètres enregistrés.");
      setValidation(null);
      await refresh();
    },
  });
  const row = detail.data;
  const tab = ["content", "settings", "tracking", "versions"].includes(
    params.get("tab") || "",
  )
    ? params.get("tab")!
    : "content";
  if (
    detail.error instanceof ApiError &&
    detail.error.code === "USE_DIAGNOSTIC_SETUP"
  )
    return <Navigate to="/admin/diagnostic" replace />;
  const failure = action.error || check.error;
  return (
    <AdminLayout headerTitle="Gestion d’une évaluation">
      <Button asChild variant="ghost" className="min-h-11 w-fit px-0">
        <Link to="/admin/assessments">Retour à la liste</Link>
      </Button>
      {detail.isPending ? (
        <Skeleton className="h-96" aria-label="Chargement de l’évaluation" />
      ) : detail.isError || !row ? (
        <ErrorState
          title="Évaluation indisponible"
          description="L’évaluation ne peut pas être chargée."
          onRetry={() => void detail.refetch()}
        />
      ) : (
        <>
          <header className="flex flex-col justify-between gap-5 lg:flex-row lg:items-start">
            <div className="space-y-3">
              <div className="flex flex-wrap gap-2">
                <Badge variant="secondary">
                  {statuses[row.status] || row.status}
                </Badge>
                <Badge variant="outline">v{row.version}</Badge>
                <Badge variant="outline">{types[row.assessment_type]}</Badge>
              </div>
              <h1 className="text-h3 font-bold break-words">{row.title}</h1>
              <p className="text-sm text-muted-foreground">
                {configure && !row.template_config
                  ? "Test à composition variable"
                  : [
                      row.section_count +
                        " section" +
                        (row.section_count === 1 ? "" : "s"),
                      row.question_count +
                        " question" +
                        (row.question_count === 1 ? "" : "s"),
                    ].join(" · ")}{" "}
                · {Math.round(row.duration_seconds / 60)} minutes
              </p>
              {row.forked_from_id && (
                <Button asChild variant="link" className="min-h-11 px-0">
                  <Link to={`/admin/assessments/${row.forked_from_id}`}>
                    Ouvrir la version source
                  </Link>
                </Button>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="outline"
                className="min-h-11"
                disabled={
                  check.isPending || action.isPending || dirty || save.isPending
                }
                onClick={() => check.mutate()}
              >
                Vérifier l’évaluation
              </Button>
              {!row.editable && (
                <Button
                  variant="outline"
                  className="min-h-11"
                  disabled={action.isPending || dirty || save.isPending}
                  onClick={() => action.mutate("fork")}
                >
                  Créer une nouvelle version
                </Button>
              )}
              {row.editable && (
                <Button
                  variant="outline"
                  className="min-h-11"
                  disabled={action.isPending || dirty || save.isPending}
                  onClick={() => action.mutate("review")}
                >
                  Soumettre en révision
                </Button>
              )}
              {!row.is_published && row.status !== "archived" && (
                <Button
                  className="min-h-11"
                  disabled={action.isPending || dirty || save.isPending}
                  onClick={() => action.mutate("publish")}
                >
                  Publier
                </Button>
              )}
              {row.status !== "archived" && (
                <Button
                  variant="ghost"
                  className="min-h-11"
                  disabled={action.isPending || dirty || save.isPending}
                  onClick={() => setArchiveConfirm(true)}
                >
                  Archiver
                </Button>
              )}
            </div>
          </header>
          {notice && (
            <Alert>
              <AlertTitle>Mise à jour enregistrée</AlertTitle>
              <AlertDescription>{notice}</AlertDescription>
            </Alert>
          )}
          {dirty && (
            <Alert>
              <AlertTitle>Modifications non enregistrées</AlertTitle>
              <AlertDescription>
                Enregistrez ou annulez vos modifications avant de publier ou de
                changer d’onglet.
              </AlertDescription>
            </Alert>
          )}
          {failure && (
            <Alert variant="destructive">
              <AlertTitle>Action impossible</AlertTitle>
              <AlertDescription>{failure.message}</AlertDescription>
            </Alert>
          )}
          {!row.editable && (
            <Alert>
              <AlertTitle>Version en lecture seule</AlertTitle>
              <AlertDescription>
                Pour modifier le contenu ou les paramètres, créez une nouvelle
                version. Les publications et les tentatives déjà commencées
                seront conservées.
              </AlertDescription>
            </Alert>
          )}
          {validation && (
            <Card className="border-border bg-card shadow-none">
              <CardHeader>
                <CardTitle>
                  {validation.is_valid
                    ? "Évaluation prête à publier"
                    : "Corrections nécessaires"}
                </CardTitle>
                <CardDescription>
                  {row.template_config
                    ? "Le serveur vérifie 100 tirages. Les contenus déjà vus par chaque élève seront exclus au démarrage."
                    : "Contrôles appliqués par le serveur avant publication."}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {validation.errors.length === 0 && (
                  <p className="text-sm">Aucune erreur bloquante.</p>
                )}
                {validation.errors.map((issue, i) => (
                  <p key={`error-${i}`} className="text-sm text-destructive">
                    {issue.message}
                  </p>
                ))}
                {validation.warnings.map((issue, i) => (
                  <p
                    key={`warning-${i}`}
                    className="text-sm text-muted-foreground"
                  >
                    {issue.message}
                  </p>
                ))}
              </CardContent>
            </Card>
          )}
          {row.attempt_count > 0 && (
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              {[
                ["Tentatives", row.attempt_count],
                ["En cours", row.active_attempts],
                ["Remises", row.completed_attempts],
                [
                  "Score moyen des remises",
                  row.average_percentage === null
                    ? "—"
                    : `${Math.round(row.average_percentage)} %`,
                ],
              ].map(([label, value]) => (
                <Card key={label} className="border-border bg-card shadow-none">
                  <CardHeader>
                    <CardDescription>{label}</CardDescription>
                    <CardTitle className="text-2xl sm:text-2xl">
                      {value}
                    </CardTitle>
                  </CardHeader>
                </Card>
              ))}
            </div>
          )}
          <Tabs
            value={tab}
            onValueChange={(value) => {
              if (dirty) return;
              const next = new URLSearchParams(params);
              next.set("tab", value);
              setParams(next);
            }}
          >
            <TabsList className="grid h-auto min-h-11 w-full grid-cols-2 sm:grid-cols-4">
              <TabsTrigger value="content" className="min-h-11">
                Contenu
              </TabsTrigger>
              <TabsTrigger value="settings" className="min-h-11">
                Paramètres
              </TabsTrigger>
              <TabsTrigger value="tracking" className="min-h-11">
                Suivi des tentatives
              </TabsTrigger>
              <TabsTrigger value="versions" className="min-h-11">
                Versions
              </TabsTrigger>
            </TabsList>
            <TabsContent value="content" className="pt-5">
              {row.template_config ||
              (configure && row.editable && !row.section_count) ? (
                <TemplateEditor
                  key={row.id + row.updated_at}
                  row={row}
                  dirty={setDirty}
                  cancel={() => {
                    setConfigure(false);
                    setDirty(false);
                  }}
                  saved={async () => {
                    setValidation(null);
                    setNotice(
                      "Modèle enregistré. Vérifiez la banque avant publication.",
                    );
                    setDirty(false);
                    await refresh();
                  }}
                />
              ) : (
                <div className="space-y-5">
                  {row.editable && !row.section_count && (
                    <Card>
                      <CardHeader>
                        <CardTitle>Test à composition variable</CardTitle>
                        <CardDescription>
                          Définissez le nombre de questions, les niveaux et les
                          compétences. Chaque élève reçoit une sélection de la
                          banque publiée à la première ouverture.
                        </CardDescription>
                      </CardHeader>
                      <CardContent>
                        <Button
                          className="min-h-11"
                          onClick={() => setConfigure(true)}
                        >
                          Configurer un modèle
                        </Button>
                      </CardContent>
                    </Card>
                  )}
                  <AssessmentContent row={row} />
                </div>
              )}
            </TabsContent>
            <TabsContent value="settings" className="pt-5">
              <Card className="border-border bg-card shadow-none">
                <CardHeader>
                  <CardTitle>Paramètres de la version</CardTitle>
                </CardHeader>
                <CardContent>
                  <AssessmentForm
                    key={`${row.id}:${row.updated_at}`}
                    row={row}
                    onSave={(values) => save.mutateAsync(values)}
                    error={save.error?.message}
                    disabled={!row.editable}
                    onDirtyChange={setDirty}
                  />
                </CardContent>
              </Card>
            </TabsContent>
            <TabsContent value="tracking" className="pt-5">
              <AssessmentTracking id={row.id} />
            </TabsContent>
            <TabsContent value="versions" className="pt-5">
              <AssessmentVersions id={row.id} />
            </TabsContent>
          </Tabs>
        </>
      )}
      <Sheet open={archiveConfirm} onOpenChange={setArchiveConfirm}>
        <SheetContent side="bottom" className="mx-auto max-w-2xl rounded-t-2xl">
          <SheetHeader>
            <SheetTitle>Archiver cette évaluation ?</SheetTitle>
            <SheetDescription>
              Elle ne sera plus proposée pour de nouvelles tentatives. Les
              tentatives, notes et publications existantes seront conservées.
            </SheetDescription>
          </SheetHeader>
          <SheetFooter>
            <Button
              className="min-h-11"
              disabled={action.isPending || dirty || save.isPending}
              onClick={() => action.mutate("archive")}
            >
              Confirmer l’archivage
            </Button>
            <SheetClose asChild>
              <Button variant="outline" className="min-h-11">
                Annuler
              </Button>
            </SheetClose>
          </SheetFooter>
        </SheetContent>
      </Sheet>
    </AdminLayout>
  );
}
