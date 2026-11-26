import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, RefreshCw } from "lucide-react";
import { AdminLayout } from "../AdminLayout";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet";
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
  listAssessments,
  createAssessment,
  keys,
  types,
  statuses,
  dateLabel,
  listFiltersSchema,
} from "./api";
import { AssessmentForm } from "./AssessmentForm";
import { Pager, Search, FilterSelect } from "./Shared";

export function AssessmentListPage() {
  const navigate = useNavigate();
  const client = useQueryClient();
  const [params, setParams] = useSearchParams();
  const [creating, setCreating] = useState(false);
  const filters = listFiltersSchema.parse({
    q: params.get("q") || "",
    status: params.get("status") || "",
    assessment_type: params.get("type") || "",
    page: params.get("page") || 1,
  });
  const { q, page } = filters;
  const list = useQuery({
    queryKey: [...keys, "list", filters],
    queryFn: () => listAssessments(filters),
    retry: false,
  });
  const create = useMutation({
    mutationFn: createAssessment,
    onSuccess: (row) => {
      void client.invalidateQueries({ queryKey: keys });
      setCreating(false);
      navigate(`/admin/assessments/${row.id}`);
    },
  });
  const change = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next);
  };
  return (
    <AdminLayout headerTitle="Gestion des évaluations">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div className="space-y-2">
          <h1 className="text-2xl font-semibold">Évaluations et simulations</h1>
          <p className="text-sm text-muted-foreground">
            Créez vos épreuves de lecture et d’écoute, préparez leur publication
            et suivez les tentatives.
          </p>
        </div>
        <Button
          className="min-h-11 gap-2 bg-foreground text-background hover:bg-foreground/90"
          onClick={() => {
            create.reset();
            setCreating(true);
          }}
        >
          <Plus className="size-4" />
          Créer une évaluation
        </Button>
      </header>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {["draft", "in_review", "published", "archived"].map((state) => (
          <Card key={state} className="border-0 shadow-sm">
            <CardHeader>
              <CardDescription>{statuses[state]}</CardDescription>
              <CardTitle className="text-2xl sm:text-2xl">
                {list.data ? list.data.status_counts[state] || 0 : "—"}
              </CardTitle>
            </CardHeader>
          </Card>
        ))}
      </div>
      <Card className="border-0 shadow-sm">
        <CardHeader>
          <CardTitle>Votre catalogue</CardTitle>
          <CardDescription>
            Le diagnostic adaptatif dispose de sa propre configuration.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-col flex-wrap gap-3 lg:flex-row">
            <Search
              key={q}
              value={q}
              onSearch={(value) => change("q", value)}
            />
            <FilterSelect
              label="Statut"
              value={filters.status}
              options={statuses}
              onChange={(value) => change("status", value)}
            />
            <FilterSelect
              label="Type"
              value={filters.assessment_type}
              options={types}
              onChange={(value) => change("type", value)}
            />
            <Button
              variant="outline"
              className="min-h-11"
              aria-label="Actualiser la liste"
              onClick={() => void list.refetch()}
            >
              <RefreshCw className="size-4" />
            </Button>
          </div>
          {list.isPending ? (
            <Skeleton
              className="h-60"
              aria-label="Chargement des évaluations"
            />
          ) : list.isError ? (
            <ErrorState
              title="Catalogue indisponible"
              description="La liste ne peut pas être chargée pour le moment."
              onRetry={() => void list.refetch()}
            />
          ) : list.data?.items.length === 0 ? (
            <p className="py-10 text-center text-sm text-muted-foreground">
              Aucune évaluation ne correspond à ces filtres. Créez un brouillon
              ou modifiez votre recherche.
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Évaluation</TableHead>
                  <TableHead>Statut</TableHead>
                  <TableHead>Contenu</TableHead>
                  <TableHead>Tentatives</TableHead>
                  <TableHead>Dernière modification</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.data?.items.map((row) => (
                  <TableRow key={row.id}>
                    <TableCell>
                      <Button
                        asChild
                        variant="link"
                        className="h-auto min-h-11 justify-start whitespace-normal px-0 text-left"
                      >
                        <Link to={`/admin/assessments/${row.id}`}>
                          {row.title}
                        </Link>
                      </Button>
                      <p className="text-xs text-muted-foreground">
                        {types[row.assessment_type]} ·{" "}
                        {Math.round(row.duration_seconds / 60)} min · v
                        {row.version}
                      </p>
                    </TableCell>
                    <TableCell>
                      <Badge variant="secondary">
                        {statuses[row.status] || row.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-xs">
                      {row.section_count} section(s)
                      <br />
                      {row.question_count} question(s)
                    </TableCell>
                    <TableCell>
                      <Button asChild variant="ghost" className="min-h-11">
                        <Link to={`/admin/assessments/${row.id}?tab=tracking`}>
                          {row.attempt_count} · {row.active_attempts} en cours
                        </Link>
                      </Button>
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {dateLabel(row.updated_at)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
          {list.data && (
            <Pager
              page={page}
              total={list.data.total}
              onChange={(value) => change("page", String(value))}
            />
          )}
        </CardContent>
        <CardFooter>
          <Button asChild variant="outline" className="min-h-11">
            <Link to="/admin/diagnostic">Configurer le diagnostic</Link>
          </Button>
        </CardFooter>
      </Card>
      <Sheet open={creating} onOpenChange={setCreating}>
        <SheetContent
          side="bottom"
          className="mx-auto max-h-[92dvh] max-w-3xl overflow-auto rounded-t-2xl"
        >
          <SheetHeader>
            <SheetTitle>Créer une évaluation</SheetTitle>
            <SheetDescription>
              Commencez par un brouillon, puis ajoutez des sections et des
              questions publiées.
            </SheetDescription>
          </SheetHeader>
          <div className="p-4 sm:p-6">
            <AssessmentForm
              onSave={(values) => create.mutateAsync(values)}
              error={create.error?.message}
            />
          </div>
        </SheetContent>
      </Sheet>
    </AdminLayout>
  );
}
