import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import {
  request,
  reviewsSchema,
  mutate,
  useRefreshLearning,
  dateLabel,
} from "./api";
import { Frame, Pending, Failure, Pager } from "./Shared";
export function ReviewPage() {
  const [page, setPage] = useState(1);
  const refresh = useRefreshLearning();
  const query = useQuery({
    queryKey: ["learning", "reviews", page],
    queryFn: () =>
      request(reviewsSchema, `/students/me/reviews?page=${page}&page_size=20`),
    retry: false,
  });
  const viewed = useMutation({
    mutationFn: (id: string) =>
      mutate(`/students/me/reviews/${id}/outcomes`, {
        request_key: crypto.randomUUID(),
        outcome: "viewed",
      }),
    onSuccess: refresh,
  });
  return (
    <Frame
      title="Revoir mes erreurs"
      description="Comprendre une correction, puis vérifier sa compréhension sur une nouvelle tentative."
    >
      {query.isPending ? (
        <Pending />
      ) : query.isError || !query.data ? (
        <Failure retry={() => void query.refetch()} />
      ) : (
        <>
          {query.data.items.length === 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Aucune révision pour le moment</CardTitle>
                <CardDescription>
                  Les erreurs de vos prochaines activités alimenteront ce
                  carnet.
                </CardDescription>
              </CardHeader>
              <CardFooter>
                <Button asChild variant="outline" className="min-h-11">
                  <Link to="/practice">Pratiquer</Link>
                </Button>
              </CardFooter>
            </Card>
          )}
          {query.data.items.map((item) => (
            <Card key={item.id}>
              <CardHeader>
                <CardTitle className="text-lg">
                  Une correction à revoir
                </CardTitle>
                <CardDescription>
                  {item.next_review_at
                    ? `Prochaine révision : ${dateLabel(item.next_review_at)}`
                    : "À revoir"}{" "}
                  · intervalle de {item.interval_days} jours
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <p>Votre réponse : {item.user_answer || "—"}</p>
                <p>Réponse attendue : {item.correct_answer || "—"}</p>
                <p className="text-sm text-muted-foreground">
                  {item.explanation}
                </p>
              </CardContent>
              <CardFooter className="flex flex-wrap gap-3">
                <Button
                  variant="outline"
                  className="min-h-11"
                  disabled={viewed.isPending}
                  onClick={() => viewed.mutate(item.id)}
                >
                  J’ai consulté la correction
                </Button>
                {item.practice_path && (
                  <Button asChild className="min-h-11">
                    <Link to={item.practice_path}>Essayer à nouveau</Link>
                  </Button>
                )}
              </CardFooter>
            </Card>
          ))}
          {viewed.isSuccess && (
            <p role="status" className="text-sm text-muted-foreground">
              Révision enregistrée. La consultation seule ne modifie pas votre
              niveau estimé.
            </p>
          )}
          {viewed.isError && (
            <Failure
              retry={() => viewed.reset()}
              message="La révision n’a pas pu être enregistrée. Réessayez."
            />
          )}
          <Pager page={page} total={query.data.total} onPage={setPage} />
        </>
      )}
    </Frame>
  );
}
