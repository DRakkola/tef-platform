import { useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Zap } from "lucide-react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { telemetry } from "@/features/analytics/telemetry";
import { quickStatusSchema, request, sessionSchema } from "./api";

export function QuickPracticeAction({ compact = false, again = false }: { compact?: boolean; again?: boolean }) {
  const navigate = useNavigate();
  const location = useLocation();
  const client = useQueryClient();
  const key = useRef<string | null>(null);
  const status = useQuery({
    queryKey: ["learning", "quick-status"],
    queryFn: () => request(quickStatusSchema, "/practice-sessions/quick"),
    enabled: !compact && !again,
    staleTime: 10_000,
    retry: false,
  });
  const launch = useMutation({
    mutationFn: () => {
      key.current ??= crypto.randomUUID();
      return request(sessionSchema, "/practice-sessions/quick", {
        method: "POST",
        body: JSON.stringify({ request_key: key.current }),
      });
    },
    onSuccess: (session) => {
      key.current = null;
      client.setQueryData(["learning", "session", session.id], session);
      void client.invalidateQueries({ queryKey: ["learning", "quick-status"] });
      telemetry.track(session.answered_count ? "quick_round_resumed" : "quick_round_opened", {
        questions: session.total_questions,
      });
      navigate(`/practice/sessions/${session.id}`, {
        state: {
          practiceMode: "quick",
          practiceOrigin: again ? location.state?.practiceOrigin : location.pathname + location.search,
        },
      });
    },
  });
  const label = launch.isPending
    ? "Ouverture…"
    : compact
      ? "Rapide"
      : again
        ? "Encore une série"
      : status.data
        ? `Reprendre · ${status.data.answered_count}/${status.data.total_questions}`
        : "Pratique rapide · ~1 min";
  return (
    <>
      {launch.isError && (
        <Alert variant="destructive" className={compact ? "absolute inset-x-2 bottom-full mb-2 shadow-md" : "mb-2"}>
          <AlertTitle>Pratique rapide indisponible</AlertTitle>
          <AlertDescription>
            {launch.error.message}{" "}
            <Link className="underline" to="/practice/reviews">Revoir mes corrections</Link>
          </AlertDescription>
        </Alert>
      )}
      <Button
        type="button"
        variant={compact ? "ghost" : "outline"}
        className={compact ? "h-12 w-full flex-col gap-0.5 px-1 text-xs text-primary" : again ? "min-h-12 w-full" : "min-h-11"}
        onClick={() => launch.mutate()}
        disabled={launch.isPending}
      >
        <Zap className="size-4" aria-hidden="true" />
        {label}
      </Button>
    </>
  );
}
