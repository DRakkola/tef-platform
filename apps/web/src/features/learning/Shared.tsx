import type { ReactNode } from "react";
import { CheckCircle2, Clock3, RotateCcw } from "lucide-react";
import { modalityPresentation } from "./presentation";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { StudentLayout } from "@/features/dashboard/StudentLayout";
import { PageShell } from "@/components/layout/PageShell";
import { PageHeader } from "@/components/common/PageHeader";
import type { Plan } from "./api";
export function Frame({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <StudentLayout>
      <PageShell>
        <div className="student-page-content">
          <PageHeader title={title} description={description} />
          {children}
        </div>
      </PageShell>
    </StudentLayout>
  );
}
export function Pending() {
  return (
    <Skeleton
      className="h-64 rounded-2xl"
      aria-label="Chargement de votre parcours"
    />
  );
}
export function Failure({
  retry,
  message = "Vos données n’ont pas pu être chargées.",
}: {
  retry: () => void;
  message?: string;
}) {
  return (
    <Alert>
      <AlertTitle>Chargement indisponible</AlertTitle>
      <AlertDescription>{message}</AlertDescription>
      <Button
        variant="outline"
        className="col-start-2 mt-4 min-h-11 justify-self-start"
        onClick={retry}
      >
        Réessayer
      </Button>
    </Alert>
  );
}
export function PlanCard({ plan }: { plan: Plan }) {
  return (
    <Card className="student-plan">
      <CardHeader>
        <CardTitle>Votre plan du jour</CardTitle>
        <CardDescription>
          {plan.estimated_minutes_total} min prévues · budget de{" "}
          {plan.daily_minutes_available} min · {plan.timezone}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <Progress
          value={plan.completion_percentage}
          aria-valuenow={plan.completion_percentage}
          aria-label="Avancement du plan"
        />
        <p className="text-sm text-muted-foreground">
          {plan.completed_tasks} sur {plan.total_tasks} activités terminées
        </p>
        {plan.unavailable_reason && (
          <p className="text-sm text-muted-foreground">
            {plan.unavailable_reason}
          </p>
        )}
        <div className="student-plan-grid">
          {plan.tasks.map((task) => {
            const presentation =
              modalityPresentation[task.modality] ||
              modalityPresentation.reading;
            const Icon = task.is_completed
              ? CheckCircle2
              : task.task_type === "review"
                ? RotateCcw
                : presentation.icon;
            return (
              <Card
                key={task.id}
                className={`student-tint student-task-card student-tint-${task.task_type === "review" ? "review" : task.modality}`}
              >
                <CardHeader>
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <Icon className="size-5" aria-hidden="true" />
                    <span className="inline-flex items-center gap-1 text-xs">
                      <Clock3 className="size-3.5" aria-hidden="true" />
                      {task.estimated_minutes} min
                    </span>
                  </div>
                  <CardTitle className="text-base">{task.title}</CardTitle>
                  <CardDescription>{task.description}</CardDescription>
                </CardHeader>
                <CardFooter className="flex flex-wrap justify-between gap-3">
                  <Badge variant="outline">
                    {task.estimated_minutes} min ·{" "}
                    {task.is_completed
                      ? "Terminé"
                      : task.status === "started"
                        ? "En cours"
                        : "À faire"}
                  </Badge>
                  <Button asChild variant="outline" className="min-h-11">
                    <Link to={task.path}>
                      {task.is_completed ? "Revoir" : "Continuer"}
                    </Link>
                  </Button>
                </CardFooter>
              </Card>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

export function Pager({
  page,
  total,
  size = 20,
  onPage,
}: {
  page: number;
  total: number;
  size?: number;
  onPage: (page: number) => void;
}) {
  return total > size || page > 1 ? (
    <nav
      aria-label="Pagination"
      className="flex items-center justify-between gap-3"
    >
      <Button
        className="min-h-11"
        variant="outline"
        disabled={page <= 1}
        onClick={() => onPage(page - 1)}
      >
        Précédent
      </Button>
      <span className="text-sm">Page {page}</span>
      <Button
        className="min-h-11"
        variant="outline"
        disabled={page * size >= total}
        onClick={() => onPage(page + 1)}
      >
        Suivant
      </Button>
    </nav>
  ) : null;
}
