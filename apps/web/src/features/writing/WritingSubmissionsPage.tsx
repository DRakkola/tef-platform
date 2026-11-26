import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { BookOpen, Clock3, FileText, PenLine } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Frame, Pending, Failure } from "@/features/learning/Shared";
import { request } from "@/features/learning/api";

const tasksSchema = z.array(
  z.object({
    id: z.string().uuid(),
    title: z.string(),
    task_type: z.enum(["section_a", "section_b"]),
    min_words: z.number(),
    max_words: z.number(),
    duration_minutes: z.number(),
    target_level: z.string(),
  }),
);
const pageSize = 20;

export function WritingSubmissionsPage() {
  const [page, setPage] = useState(1);
  const tasks = useQuery({
    queryKey: ["writing", "tasks", page],
    queryFn: () =>
      request(tasksSchema, `/writing/tasks?page=${page}&page_size=${pageSize}`),
    retry: false,
  });
  return (
    <Frame
      title="Atelier d’écriture"
      description="Un sujet, des idées à construire et un espace pour leur donner forme."
    >
      <Card className="student-tint student-tint-writing border-0">
        <CardHeader>
          <PenLine className="mb-3 size-7" aria-hidden="true" />
          <CardTitle className="text-2xl">
            Écrivez avec un objectif clair.
          </CardTitle>
          <CardDescription className="text-base">
            Choisissez un sujet publié. Retrouvez les consignes, un compteur de
            mots et la sauvegarde de votre brouillon dans l’espace d’écriture.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-4 text-sm">
            <span className="flex items-center gap-2">
              <Clock3 className="size-4" aria-hidden="true" />
              Entraînement chronométré
            </span>
            <span className="flex items-center gap-2">
              <FileText className="size-4" aria-hidden="true" />
              Brouillon sauvegardé
            </span>
          </div>
        </CardContent>
        <CardFooter>
          <Button asChild variant="outline">
            <Link to="/progress?modality=writing">
              <BookOpen className="size-4" aria-hidden="true" />
              Retrouver mes activités et retours
            </Link>
          </Button>
        </CardFooter>
      </Card>
      <section aria-labelledby="writing-tasks-title" className="space-y-5">
        <div>
          <h2 id="writing-tasks-title" className="text-xl font-semibold">
            Choisir un sujet
          </h2>
          <p className="mt-2 text-sm text-muted-foreground">
            L’ouverture d’un sujet démarre ou reprend une tentative
            chronométrée. Choisissez un moment où vous êtes prêt à écrire.
          </p>
        </div>
        {tasks.isPending ? (
          <Pending />
        ) : tasks.isError || !tasks.data ? (
          <Failure
            retry={() => void tasks.refetch()}
            message="Les sujets d’écriture n’ont pas pu être chargés."
          />
        ) : (
          <>
            {tasks.data.length === 0 ? (
              <Card>
                <CardHeader>
                  <CardTitle>
                    {page === 1
                      ? "Aucun sujet disponible pour le moment"
                      : "Aucun autre sujet sur cette page"}
                  </CardTitle>
                  <CardDescription>
                    Les sujets publiés apparaîtront ici. Vos activités déjà
                    enregistrées restent accessibles dans votre progression.
                  </CardDescription>
                </CardHeader>
                <CardFooter>
                  <Button asChild variant="outline">
                    <Link to="/practice">Explorer la pratique</Link>
                  </Button>
                </CardFooter>
              </Card>
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {tasks.data.map((task) => (
                  <Card key={task.id}>
                    <CardHeader>
                      <div className="mb-3 flex flex-wrap gap-2">
                        <Badge variant="outline">
                          {task.task_type === "section_a"
                            ? "Section A"
                            : "Section B"}
                        </Badge>
                        <Badge variant="secondary">
                          Objectif {task.target_level}
                        </Badge>
                      </div>
                      <CardTitle className="text-lg">{task.title}</CardTitle>
                      <CardDescription>
                        {task.min_words} à {task.max_words} mots ·{" "}
                        {task.duration_minutes} minutes
                      </CardDescription>
                    </CardHeader>
                    <CardFooter>
                      <Button asChild>
                        <Link to={`/writing/tasks/${task.id}`}>
                          Ouvrir l’espace d’écriture
                        </Link>
                      </Button>
                    </CardFooter>
                  </Card>
                ))}
              </div>
            )}
            {(page > 1 || tasks.data.length === pageSize) && (
              <nav
                aria-label="Pagination des sujets"
                className="flex flex-wrap items-center justify-between gap-3"
              >
                <Button
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((value) => value - 1)}
                >
                  Précédent
                </Button>
                <span className="text-sm">Page {page}</span>
                <Button
                  variant="outline"
                  disabled={tasks.data.length < pageSize}
                  onClick={() => setPage((value) => value + 1)}
                >
                  Suivant
                </Button>
              </nav>
            )}
          </>
        )}
      </section>
      <p className="student-surface-note">
        Les retours sur vos productions sont pédagogiques. Les niveaux
        éventuellement affichés sont des estimations, sans valeur de
        certification officielle.
      </p>
    </Frame>
  );
}
