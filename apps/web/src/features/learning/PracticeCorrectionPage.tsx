import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AudioPlayer } from "@/components/common/AudioPlayer";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { request, sessionSchema, mediaUrl } from "./api";
import { Frame, Pending, Failure } from "./Shared";
export function PracticeCorrectionPage() {
  const { id } = useParams();
  const query = useQuery({
    queryKey: ["learning", "saved-practice", id],
    queryFn: () =>
      request(sessionSchema.shape.items.element, `/practice-attempts/${id}`),
    retry: false,
  });
  const item = query.data;
  return (
    <Frame
      title="Votre correction sauvegardée"
      description="Consulter un ancien résultat ne consomme aucune question de votre allocation."
    >
      {query.isPending ? (
        <Pending />
      ) : query.isError || !item ? (
        <Failure retry={() => void query.refetch()} />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>{item.question.title}</CardTitle>
            <CardDescription>
              {item.question.level} · Résultat d’entraînement
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {item.question.passage_text && (
              <article className="whitespace-pre-wrap rounded-xl bg-muted/30 p-4 leading-7">
                {item.question.passage_text}
              </article>
            )}
            {item.question.media_url &&
              item.question.modality === "listening" && (
                <AudioPlayer
                  variant="inline"
                  src={mediaUrl(item.question.media_url)}
                  title="Document sonore"
                  allowSpeed
                />
              )}
            <p className="font-medium">{item.question.prompt}</p>
            <p>Votre réponse : {item.result?.user_response || "—"}</p>
            <p>Réponse attendue : {item.result?.correct_answer || "—"}</p>
            <p>{item.result?.explanation}</p>
            {item.result?.distractor_rationale && (
              <p className="text-sm text-muted-foreground">
                {item.result.distractor_rationale}
              </p>
            )}
          </CardContent>
          <CardFooter className="flex flex-wrap gap-3">
            <Button asChild className="min-h-11">
              <Link to="/dashboard">Continuer mon plan</Link>
            </Button>
            <Button asChild variant="outline" className="min-h-11">
              <Link to={`/practice/start?modality=${item.question.modality}`}>
                Un nouvel entraînement
              </Link>
            </Button>
          </CardFooter>
        </Card>
      )}
    </Frame>
  );
}
