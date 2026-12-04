import { useDeferredValue, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Frame } from "./Shared";
import { request } from "./api";

const estimate = z.object({
  estimated_cefr: z.string(),
  estimated_nclc: z.string(),
  disclaimer: z.string(),
});

export function ScoreSimulator() {
  const [score, setScore] = useState(70);
  const deferredScore = useDeferredValue(score);
  const result = useQuery({
    queryKey: ["learning", "score-simulator", deferredScore],
    queryFn: () =>
      request(estimate, `/students/me/score-simulator?score=${deferredScore}`),
    placeholderData: (previous) => previous,
    retry: false,
  });

  return (
    <Frame
      title="Simulateur de niveau"
      description="Explorez la correspondance entre un résultat d’entraînement et un niveau estimé."
    >
      <Card className="max-w-xl rounded-3xl">
        <CardHeader>
          <CardTitle>Niveaux NCLC et CECRL estimés</CardTitle>
          <CardDescription>Inclus dans VIP Examen</CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          {result.isError ? (
            <Alert>
              <AlertTitle>Simulateur indisponible</AlertTitle>
              <AlertDescription>
                Vérifiez votre abonnement VIP Examen ou réessayez.
                <Button asChild variant="link" className="min-h-11 px-0">
                  <Link to="/pricing">Voir les formules</Link>
                </Button>
              </AlertDescription>
            </Alert>
          ) : (
            <>
              <div className="space-y-3">
                <Label htmlFor="practice-score">
                  Résultat d’entraînement · {score} %
                </Label>
                <Input
                  id="practice-score"
                  type="range"
                  className="h-11 cursor-pointer accent-primary"
                  min={0}
                  max={100}
                  step={1}
                  value={score}
                  onChange={(event) =>
                    setScore(event.currentTarget.valueAsNumber)
                  }
                />
              </div>
              <div
                aria-live="polite"
                aria-busy={result.isFetching}
                className="space-y-2"
              >
                {result.data ? (
                  <>
                    <p className="text-xl font-bold">
                      {result.data.estimated_nclc} ·{" "}
                      {result.data.estimated_cefr}
                    </p>
                    <p className="text-sm text-muted-foreground">
                      {result.data.disclaimer}
                    </p>
                  </>
                ) : (
                  <p className="text-sm text-muted-foreground">
                    Calcul de l’estimation…
                  </p>
                )}
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </Frame>
  );
}
