import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, RefreshCw } from "lucide-react";
import { AdminLayout } from "../AdminLayout";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from "@/components/ui/table";
import { Skeleton } from "@/components/ui/skeleton";
import { ErrorState } from "@/components/common/ErrorState";
import {
  Sheet,
  SheetTrigger,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetFooter,
  SheetClose,
} from "@/components/ui/sheet";
import {
  getDiagnosticSetup,
  saveDiagnosticDraft,
  publishDiagnostic,
  unpublishDiagnostic,
  setupKey,
  type DiagnosticSetup,
} from "./api";
import { DiagnosticSettingsForm } from "./DiagnosticSettingsForm";

export function AdminDiagnosticPage() {
  const client = useQueryClient();
  const [dirty, setDirty] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const setup = useQuery({
    queryKey: setupKey,
    queryFn: getDiagnosticSetup,
    retry: false,
    refetchOnWindowFocus: false,
  });
  const updated = (data: DiagnosticSetup, message: string) => {
    client.setQueryData(setupKey, data);
    setNotice(message);
  };
  const save = useMutation({
    mutationFn: saveDiagnosticDraft,
    onSuccess: (data) =>
      updated(
        data,
        "Brouillon enregistré. Vérifiez ses paramètres, puis publiez le diagnostic.",
      ),
  });
  const publish = useMutation({
    mutationFn: ({ id, updatedAt }: { id: string; updatedAt: string }) =>
      publishDiagnostic(id, updatedAt),
    onSuccess: (data) =>
      updated(data, "Le diagnostic est publié et accessible aux visiteurs."),
  });
  const unpublish = useMutation({
    mutationFn: unpublishDiagnostic,
    onSuccess: (data) =>
      updated(
        data,
        "Le diagnostic a été retiré de l’accès public. Les tentatives existantes sont conservées.",
      ),
  });
  const data = setup.data;
  const busy = save.isPending || publish.isPending || unpublish.isPending;
  const error = save.error || publish.error || unpublish.error;
  const source = data?.draft || data?.published;
  const defaults = source
    ? {
        title: source.title,
        description: source.description || "",
        min_items: source.adaptive_config.min_items,
        max_items: source.adaptive_config.max_items,
      }
    : data?.defaults;
  const clearFeedback = () => {
    setNotice(null);
    save.reset();
    publish.reset();
    unpublish.reset();
  };

  return (
    <AdminLayout headerTitle="Diagnostic de lecture">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div className="space-y-2">
          <h1 className="text-2xl font-semibold tracking-tight">
            Diagnostic de lecture
          </h1>
          <p className="text-sm leading-relaxed text-muted-foreground">
            Configurez le test d’entrée et sa disponibilité publique, à partir
            de votre banque de questions.
          </p>
        </div>
        <Button
          variant="outline"
          className="min-h-11 gap-2"
          disabled={busy || dirty || setup.isFetching}
          onClick={() => {
            clearFeedback();
            void setup.refetch();
          }}
        >
          <RefreshCw className="size-4" aria-hidden="true" />
          Actualiser
        </Button>
      </header>
      {setup.isPending ? (
        <Skeleton
          className="h-96 rounded-2xl"
          aria-label="Chargement de la configuration"
        />
      ) : setup.isError || !data || !defaults ? (
        <ErrorState
          title="Configuration indisponible"
          description="La configuration du diagnostic ne peut pas être chargée."
          onRetry={() => void setup.refetch()}
        />
      ) : (
        <>
          {notice && (
            <Alert>
              <AlertTitle>Mise à jour enregistrée</AlertTitle>
              <AlertDescription>{notice}</AlertDescription>
            </Alert>
          )}
          {error && (
            <Alert variant="destructive">
              <AlertTitle>La modification n’a pas abouti</AlertTitle>
              <AlertDescription>{error.message}</AlertDescription>
            </Alert>
          )}
          <div className="grid items-start gap-6 lg:grid-cols-3">
            <div className="space-y-6 lg:col-span-2">
              <Card className="rounded-2xl border-0 shadow-sm">
                <CardHeader>
                  <Badge variant="secondary" className="w-fit">
                    {data.published ? "En ligne" : "Non publié"}
                  </Badge>
                  <CardTitle>
                    {data.published
                      ? data.published.title
                      : "Aucun diagnostic public"}
                  </CardTitle>
                  <CardDescription>
                    {data.published
                      ? "Les visiteurs peuvent commencer le diagnostic. Un nouveau brouillon ne remplacera cette version qu’après publication."
                      : "Les visiteurs ne peuvent pas commencer de test pour le moment. Créez un brouillon ci-dessous, vérifiez la banque, puis publiez-le."}
                  </CardDescription>
                </CardHeader>
                {data.published && (
                  <CardFooter>
                    <Button
                      asChild
                      variant="outline"
                      className="min-h-11 gap-2"
                    >
                      <Link
                        to="/diagnostic"
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        Voir la page publique
                        <ArrowUpRight className="size-4" />
                      </Link>
                    </Button>
                  </CardFooter>
                )}
              </Card>
              <DiagnosticSettingsForm
                key={`${source?.id || "new"}:${source?.updated_at || "default"}`}
                defaults={defaults}
                isDraft={Boolean(data.draft)}
                busy={busy}
                onDirtyChange={setDirty}
                onSave={(values) => {
                  clearFeedback();
                  return save.mutateAsync(values);
                }}
              />
              <Card className="rounded-2xl border-0 shadow-sm">
                <CardHeader>
                  <CardTitle>Publication</CardTitle>
                  <CardDescription>
                    {data.draft
                      ? `Brouillon : ${data.draft.title} · ${data.draft.adaptive_config.min_items} à ${data.draft.adaptive_config.max_items} questions.`
                      : "Enregistrez d’abord un brouillon pour préparer une publication."}
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  {dirty && (
                    <p className="text-sm text-muted-foreground">
                      Enregistrez vos modifications avant de publier.
                    </p>
                  )}
                  {data.bank.blocking_reasons.length > 0 && (
                    <Alert variant="destructive">
                      <AlertTitle>La banque doit être complétée</AlertTitle>
                      <AlertDescription>
                        <ul className="space-y-2">
                          {data.bank.blocking_reasons.map((reason) => (
                            <li key={reason}>{reason}</li>
                          ))}
                        </ul>
                      </AlertDescription>
                    </Alert>
                  )}
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    Une nouvelle publication remplace la version publique
                    précédente. Les réponses, résultats et paramètres des
                    tentatives commencées restent conservés.
                  </p>
                </CardContent>
                <CardFooter className="flex flex-wrap gap-3">
                  <Button
                    className="min-h-11 bg-foreground text-background hover:bg-foreground/90"
                    disabled={!data.draft || !data.bank.ready || dirty || busy}
                    onClick={() => {
                      if (data.draft) {
                        clearFeedback();
                        publish.mutate({
                          id: data.draft.id,
                          updatedAt: data.draft.updated_at,
                        });
                      }
                    }}
                  >
                    {publish.isPending
                      ? "Publication…"
                      : "Publier le diagnostic"}
                  </Button>
                  {data.published && (
                    <Sheet>
                      <SheetTrigger asChild>
                        <Button
                          variant="outline"
                          className="min-h-11"
                          disabled={busy || dirty}
                        >
                          Retirer de l’accès public
                        </Button>
                      </SheetTrigger>
                      <SheetContent
                        side="bottom"
                        className="mx-auto max-h-[90dvh] max-w-2xl overflow-auto rounded-t-2xl"
                      >
                        <SheetHeader>
                          <SheetTitle>
                            Retirer le diagnostic public ?
                          </SheetTitle>
                          <SheetDescription>
                            Les visiteurs ne pourront plus commencer de
                            diagnostic. Les tentatives et les résultats déjà
                            enregistrés seront conservés.
                          </SheetDescription>
                        </SheetHeader>
                        <SheetFooter>
                          <SheetClose asChild>
                            <Button variant="outline" className="min-h-11">
                              Conserver en ligne
                            </Button>
                          </SheetClose>
                          <SheetClose asChild>
                            <Button
                              className="min-h-11 bg-foreground text-background hover:bg-foreground/90"
                              onClick={() => {
                                clearFeedback();
                                unpublish.mutate(data.published!.id);
                              }}
                            >
                              Retirer le diagnostic
                            </Button>
                          </SheetClose>
                        </SheetFooter>
                      </SheetContent>
                    </Sheet>
                  )}
                </CardFooter>
              </Card>
            </div>
            <aside className="space-y-6">
              <Card className="rounded-2xl border-0 shadow-sm">
                <CardHeader>
                  <CardTitle>Banque admissible</CardTitle>
                  <CardDescription>
                    {data.bank.eligible_questions} questions publiées
                    disponibles pour le diagnostic.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Niveau</TableHead>
                        <TableHead className="text-right">Questions</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {["A1", "A2", "B1", "B2", "C1", "C2"].map((level) => (
                        <TableRow key={level}>
                          <TableCell>{level}</TableCell>
                          <TableCell className="text-right">
                            {data.bank.questions_by_level[level] || 0}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                  <Badge variant="secondary">
                    {data.bank.ready ? "Banque prête" : "Banque à compléter"}
                  </Badge>
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    Seules les questions de lecture publiées à choix unique,
                    associées à une compétence active et évaluable du
                    référentiel actif, sont retenues. Les niveaux A2, B1 et B2
                    doivent être couverts.
                  </p>
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    Les questions sont sélectionnées automatiquement pendant le
                    test. Vous n’avez pas à créer de sections ni à recopier des
                    questions.
                  </p>
                </CardContent>
                <CardFooter>
                  <Button asChild variant="outline" className="min-h-11">
                    <Link to="/admin/questions">
                      Ouvrir la banque de questions
                    </Link>
                  </Button>
                </CardFooter>
              </Card>
              <Card className="rounded-2xl border-0 shadow-sm">
                <CardHeader>
                  <CardTitle>Règles du parcours</CardTitle>
                </CardHeader>
                <CardContent>
                  <dl className="space-y-4 text-sm">
                    <div>
                      <dt className="font-medium">Reprise de session</dt>
                      <dd className="mt-1 text-muted-foreground">
                        {data.resume_window_hours} heures, sans chronomètre.
                      </dd>
                    </div>
                    <div>
                      <dt className="font-medium">Nouveau diagnostic</dt>
                      <dd className="mt-1 text-muted-foreground">
                        {data.max_completed_attempts} diagnostics complets, avec un nouveau choix de format.
                      </dd>
                    </div>
                    <div>
                      <dt className="font-medium">Résultats</dt>
                      <dd className="mt-1 text-muted-foreground">
                        Compte requis. Estimation préliminaire par compétence, sans
                        valeur de certification officielle.
                      </dd>
                    </div>
                  </dl>
                </CardContent>
              </Card>
            </aside>
          </div>
        </>
      )}
    </AdminLayout>
  );
}
