import { Link } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardFooter,
} from "@/components/ui/card";
import { useJourney, useRefreshLearning, mutate, modalityLabels } from "./api";
import { Frame, Pending, Failure } from "./Shared";
export function LearningRecommendationsPage() {
  const query = useJourney();
  const refresh = useRefreshLearning();
  const adjust = useMutation({
    mutationFn: ({ id, action }: { id: string; action: string }) =>
      mutate(`/students/me/daily-plan/tasks/${id}/${action}`),
    onSuccess: refresh,
  });
  return (
    <Frame
      title="Mes prochaines activités"
      description="Les mêmes priorités que votre plan du jour, avec la liberté de choisir une autre activité."
    >
      {query.isPending ? (
        <Pending />
      ) : query.isError || !query.data ? (
        <Failure retry={() => void query.refetch()} />
      ) : (
        <>
          {query.data.next_action && (
            <Card>
              <CardHeader>
                <CardDescription>Priorité actuelle</CardDescription>
                <CardTitle>{query.data.next_action.title}</CardTitle>
                <CardDescription>
                  {query.data.next_action.reason}
                </CardDescription>
              </CardHeader>
              <CardFooter>
                <Button asChild className="min-h-11">
                  <Link to={query.data.next_action.path}>Continuer</Link>
                </Button>
              </CardFooter>
            </Card>
          )}
          {query.data.plan.tasks
            .filter((task) => !task.is_completed)
            .map((task) => (
              <Card key={task.id}>
                <CardHeader>
                  <CardTitle>{task.title}</CardTitle>
                  <CardDescription>
                    {task.description} ·{" "}
                    {modalityLabels[task.modality] || task.modality} ·{" "}
                    {task.estimated_minutes} min
                  </CardDescription>
                </CardHeader>
                <CardFooter className="flex flex-wrap gap-3">
                  <Button asChild className="min-h-11">
                    <Link to={task.path}>Pratiquer</Link>
                  </Button>
                  {task.status === "pending" && (
                    <>
                      <Button
                        variant="outline"
                        className="min-h-11"
                        disabled={
                          adjust.isPending || task.task_type !== "exercise"
                        }
                        onClick={() =>
                          adjust.mutate({ id: task.id, action: "replace" })
                        }
                      >
                        Autre activité
                      </Button>
                      <Button
                        variant="ghost"
                        className="min-h-11"
                        disabled={adjust.isPending}
                        onClick={() =>
                          adjust.mutate({ id: task.id, action: "dismiss" })
                        }
                      >
                        Plus tard
                      </Button>
                    </>
                  )}
                </CardFooter>
              </Card>
            ))}
          {query.data.plan.tasks.every((task) => task.is_completed) && (
            <p className="text-sm text-muted-foreground">
              Votre plan est terminé ou aucune activité adaptée n’est
              disponible. Vous pouvez explorer la pratique.
            </p>
          )}
          {adjust.isError && (
            <Failure
              retry={() => adjust.reset()}
              message={adjust.error.message}
            />
          )}
        </>
      )}
    </Frame>
  );
}
