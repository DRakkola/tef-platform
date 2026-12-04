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
import { useJourney, dateLabel } from "./api";
const names: Record<string, string> = {
  exercises: "Questions de pratique",
  mock_tests: "Simulations",
  ai_writing: "Correction écrite",
  ai_speaking: "Évaluation orale",
  ai_oral_practice: "Pratique orale avec l’IA",
};
export function LearningAccessPanel() {
  const query = useJourney();
  return (
    <Card>
      <CardHeader>
        <CardTitle>Votre allocation d’apprentissage</CardTitle>
        <CardDescription>
          Résultats, corrections et progression restent accessibles.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4 sm:grid-cols-2">
        {query.data?.access.map((item) => (
          <div key={item.feature} className="space-y-1 text-sm">
            <p className="font-medium">{names[item.feature]}</p>
            <p>
              {!item.enabled
                ? "Service indisponible"
                : item.unlimited
                  ? "Accès illimité"
                  : item.remaining
                    ? item.feature === "ai_oral_practice"
                      ? `${Math.floor(item.remaining / 60)} min ${item.remaining % 60} s restantes`
                      : `${item.remaining} utilisations incluses restantes`
                    : item.credit_cost
                      ? `${item.credit_cost} crédit(s), à confirmer avant utilisation`
                      : "Allocation épuisée"}
            </p>
            {item.reset_at && (
              <p className="text-xs text-muted-foreground">
                Prochaine remise à zéro · {dateLabel(item.reset_at)} ·{" "}
                {item.timezone}
              </p>
            )}
          </div>
        ))}
        {query.isError && (
          <p className="text-sm text-muted-foreground">
            L’allocation n’a pas pu être vérifiée. Réessayez avant de démarrer
            une activité payante.
          </p>
        )}
      </CardContent>
      <CardFooter className="flex flex-wrap gap-3">
        <Button asChild variant="outline" className="min-h-11">
          <Link to="/pricing">Comparer les formules</Link>
        </Button>
        <Button asChild variant="outline" className="min-h-11">
          <Link to="/referrals">Mon parrainage</Link>
        </Button>
      </CardFooter>
    </Card>
  );
}
