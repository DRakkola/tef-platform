import { useEffect, useRef, useState } from "react";
import {
  Link,
  useLocation,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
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
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Label } from "@/components/ui/label";
import { telemetry } from "@/features/analytics/telemetry";
import { safeReturnPath } from "@/features/auth/authNavigation";
import { Progress } from "@/components/ui/progress";
import {
  modalityLabels,
  request,
  sessionSchema,
  useJourney,
  useRefreshLearning,
  mediaUrl,
} from "./api";
import { shuffleOptions } from "@/features/exercises/utils/shuffleOptions";
import { Frame, Pending, Failure, PlanCard } from "./Shared";
import { modalityPresentation } from "./presentation";
import { QuickPracticeAction } from "./QuickPracticeAction";
import { QuickPracticeRound } from "./QuickPracticeRound";
import { DrillLibrary } from "./DrillLibrary";
export function PracticeHubPage() {
  const query = useJourney();
  return (
    <Frame
      title="Pratiquer"
      description="Suivez votre plan ou choisissez une compétence à travailler."
    >
      <div><QuickPracticeAction /></div>
      <DrillLibrary />
      {query.isPending ? (
        <Pending />
      ) : query.isError || !query.data ? (
        <Failure retry={() => void query.refetch()} />
      ) : (
        <>
          <PlanCard plan={query.data.plan} />
          <section
            className="grid gap-4 sm:grid-cols-2"
            aria-label="Choisir un entraînement"
          >
            {["reading", "listening", "writing", "speaking"].map((modality) => {
              const Icon = modalityPresentation[modality].icon;
              const comprehension =
                modality === "reading" || modality === "listening";
              return (
                <Card
                  key={modality}
                  className={`student-tint student-tint-${modality} border-0`}
                >
                  <CardHeader>
                    <Icon className="mb-3 size-6" aria-hidden="true" />
                    <CardTitle>{modalityLabels[modality]}</CardTitle>
                    <CardDescription>
                      {comprehension
                        ? "Une courte série de questions publiées, avec correction après chaque réponse."
                        : modality === "writing"
                          ? "Structurez vos idées dans un espace d’écriture, puis retrouvez les retours sur vos productions."
                          : "Entraînez-vous à demander des renseignements, à argumenter et à échanger en français."}
                    </CardDescription>
                  </CardHeader>
                  <CardFooter>
                    <Button asChild className="min-h-11">
                      <Link
                        to={
                          comprehension
                            ? `/practice/start?modality=${modality}`
                            : `/${modality}`
                        }
                      >
                        {comprehension
                          ? "Préparer une session"
                          : modality === "writing"
                            ? "Choisir un sujet"
                            : "Travailler l’oral"}
                      </Link>
                    </Button>
                  </CardFooter>
                </Card>
              );
            })}
          </section>
          <div className="flex flex-wrap gap-3">
            <Button asChild variant="outline" className="min-h-11">
              <Link to="/practice/reviews">Revoir mes erreurs</Link>
            </Button>
            <Button asChild variant="outline" className="min-h-11">
              <Link to="/assessments">Simulations chronométrées</Link>
            </Button>
            <Button asChild variant="ghost" className="min-h-11">
              <Link to="/writing">Travailler l’écriture</Link>
            </Button>
            <Button asChild variant="ghost" className="min-h-11">
              <Link to="/speaking">Travailler l’oral</Link>
            </Button>
          </div>
        </>
      )}
    </Frame>
  );
}
const startSchema = z.object({
  modality: z.enum(["reading", "listening"]).default("reading"),
  exercise: z.string().uuid().optional(),
  skill: z.string().uuid().optional(),
  task: z.string().uuid().optional(),
  review: z.string().uuid().optional(),
});
export function StartPracticePage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const key = useRef(crypto.randomUUID());
  const parsed = startSchema.safeParse(Object.fromEntries(params));
  const mutation = useMutation({
    mutationFn: () => {
      if (!parsed.success) throw new Error("Activité introuvable");
      const data = parsed.data;
      return request(sessionSchema, "/practice-sessions", {
        method: "POST",
        body: JSON.stringify({
          request_key: key.current,
          modality: data.modality,
          exercise_id: data.exercise,
          skill_id: data.skill,
          task_id: data.task,
          review_id: data.review,
          count: 5,
        }),
      });
    },
    onSuccess: (session) =>
      navigate(`/practice/sessions/${session.id}`, { replace: true }),
  });
  return (
    <Frame title="Votre session de pratique">
      <Card>
        <CardHeader>
          <CardTitle>
            {modalityLabels[parsed.success ? parsed.data.modality : "reading"]}
          </CardTitle>
          <CardDescription>
            Jusqu’à 5 questions, selon le contenu publié et votre allocation
            disponible. Vous pourrez reprendre vos réponses et consulter les
            corrections.
          </CardDescription>
        </CardHeader>
        <CardFooter className="flex flex-wrap gap-3">
          <Button
            className="min-h-11"
            disabled={!parsed.success || mutation.isPending}
            onClick={() => mutation.mutate()}
          >
            {mutation.isPending ? "Préparation…" : "Commencer la pratique"}
          </Button>
          <Button asChild variant="outline" className="min-h-11">
            <Link to="/practice">Choisir une autre activité</Link>
          </Button>
        </CardFooter>
      </Card>
      {mutation.isError && (
        <Alert>
          <AlertTitle>Session non démarrée</AlertTitle>
          <AlertDescription>{mutation.error.message}</AlertDescription>
          <Button asChild variant="outline" className="mt-3 min-h-11">
            <Link to="/billing">Voir mon accès</Link>
          </Button>
        </Alert>
      )}
    </Frame>
  );
}
export function PracticeSessionPage() {
  const { id } = useParams();
  return <PracticeSession key={id} id={id} />;
}

function PracticeSession({ id }: { id?: string }) {
  const { state } = useLocation();
  const client = useQueryClient();
  const refresh = useRefreshLearning();
  const heading = useRef<HTMLHeadingElement>(null);
  const moveFocus = useRef(false);
  const [position, setPosition] = useState<number | null>(null);
  const [showSummary, setShowSummary] = useState(false);
  const [choice, setChoice] = useState("");
  const [audioState, setAudioState] = useState<{
    itemId: string;
    status: "ready" | "failed";
  }>();
  const query = useQuery({
    queryKey: ["learning", "session", id],
    queryFn: () => request(sessionSchema, `/practice-sessions/${id}`),
    enabled: Boolean(id),
    retry: false,
  });
  const session = query.data;
  const quick = (session?.mode ?? state?.practiceMode) === "quick";
  const returnPath = safeReturnPath(state?.practiceOrigin) ?? "/dashboard";
  const complete = session?.status === "completed";
  const summary = complete && (showSummary || position === null);
  const comparedSkill = session?.skill_id;
  const progressPath = `/progress?modality=${session?.modality ?? "reading"}${comparedSkill ? `&skill_id=${comparedSkill}` : ""}`;
  const index =
    position ??
    Math.max(0, session?.items.findIndex((item) => !item.answered) ?? 0);
  const item = session?.items[index];
  const storageKey = `tef:practice-choice:${id}:${item?.id}`;
  const displayOptions = item
    ? shuffleOptions(item.question.options, String(item.id)).map((entry) => ({
        ...entry.option,
        original_index: entry.originalIndex,
      }))
    : [];
  const needsAudio = session?.modality === "listening" && !item?.answered;
  const audioReady =
    !needsAudio ||
    (audioState?.itemId === item?.id && audioState?.status === "ready");
  useEffect(() => {
    if (moveFocus.current && heading.current) {
      heading.current.focus();
      moveFocus.current = false;
    }
  }, [index, showSummary]);
  useEffect(() => {
    try {
      setChoice(sessionStorage.getItem(storageKey) || "");
    } catch {
      setChoice("");
    }
  }, [storageKey]);
  const answer = useMutation({
    mutationFn: () =>
      request(sessionSchema, `/practice-sessions/${id}/answers`, {
        method: "POST",
        body: JSON.stringify({
          item_id: item?.id,
          selected_option_index: Number(choice),
        }),
      }),
    onSuccess: (data) => {
      setPosition(index);
      client.setQueryData(["learning", "session", id], data);
      if (quick && !complete && data.status === "completed") {
        telemetry.track("quick_round_completed", {
          questions: data.total_questions,
          correct: data.items.filter((entry) => entry.result?.is_correct).length,
        });
      }
      try {
        sessionStorage.removeItem(storageKey);
      } catch {}
      void refresh();
    },
  });

  function selectAnswer(value: string) {
    setChoice(value);
    try {
      sessionStorage.setItem(storageKey, value);
    } catch {}
  }

  function showQuestion(nextIndex: number) {
    moveFocus.current = true;
    setShowSummary(false);
    setPosition(nextIndex);
    setChoice("");
  }

  if (quick) {
    return (
      <QuickPracticeRound
        session={query.isError ? undefined : session}
        index={index}
        summary={summary}
        loading={query.isPending}
        returnPath={returnPath}
        progressPath={progressPath}
        heading={heading}
        choice={choice}
        saving={answer.isPending}
        saveError={answer.error?.message}
        options={displayOptions}
        onReload={() => void query.refetch()}
        onSelect={selectAnswer}
        onSave={() => answer.mutate()}
        onAdvance={showQuestion}
        onSummary={() => {
          moveFocus.current = true;
          setShowSummary(true);
        }}
      />
    );
  }

  return (
    <Frame
      title={summary ? "Session terminée" : "Votre entraînement"}
      description={
        session
          ? `${modalityLabels[session.modality]} · ${session.answered_count}/${session.total_questions} réponses enregistrées`
          : undefined
      }
    >
      {query.isPending ? (
        <Pending />
      ) : query.isError || !item || !session ? (
        <Failure retry={() => void query.refetch()} />
      ) : (
        <>
          <Progress
            value={(session.answered_count / session.total_questions) * 100}
            aria-label="Questions enregistrées"
          />
          {!summary && <Card key={item.id}>
            <CardHeader>
              <CardDescription>
                Question {index + 1} sur {session.total_questions} ·{" "}
                {item.question.level}{item.is_review ? " · Révision" : ""}
              </CardDescription>
              <CardTitle as="h2" ref={heading} tabIndex={-1}>{item.question.title}</CardTitle>
              {item.question.instructions && (
                <CardDescription>{item.question.instructions}</CardDescription>
              )}
            </CardHeader>
            <CardContent className="space-y-6">
              {item.question.passage_text &&
                (session.modality !== "listening" || item.answered) && (
                  <article
                    aria-label="Document de lecture"
                    className="whitespace-pre-wrap rounded-xl bg-muted/30 p-5 text-base leading-8"
                  >
                    {item.question.passage_text}
                  </article>
                )}
              {item.question.media_url && session.modality === "listening" && (
                <AudioPlayer
                  key={item.id}
                  title="Document sonore"
                  allowSpeed
                  onLoadedData={() =>
                    setAudioState({ itemId: item.id, status: "ready" })
                  }
                  onMediaError={() =>
                    setAudioState({ itemId: item.id, status: "failed" })
                  }
                  preload="auto"
                  src={mediaUrl(item.question.media_url)}
                />
              )}
              {needsAudio && !audioReady && (
                <Alert>
                  <AlertTitle>
                    {audioState?.itemId === item.id &&
                    audioState.status === "failed"
                      ? "Document sonore indisponible"
                      : "Chargement du document sonore"}
                  </AlertTitle>
                  <AlertDescription>
                    Attendez le chargement du document avant de répondre. Vos
                    réponses enregistrées restent disponibles ; vous pouvez
                    revenir à votre plan.
                  </AlertDescription>
                </Alert>
              )}
              <p className="font-medium text-lg">{item.question.prompt}</p>
              {!item.answered ? (
                <RadioGroup
                  value={choice}
                  disabled={answer.isPending || !audioReady}
                  onValueChange={selectAnswer}
                  aria-label="Votre réponse"
                >
                  {displayOptions.map((option) => {
                    const optionIndex = option.original_index ?? option.order_index;
                    return (
                    <Label
                      key={optionIndex}
                      htmlFor={`practice-option-${optionIndex}`}
                      className="flex min-h-14 items-center gap-3 rounded-xl border p-4 cursor-pointer"
                    >
                      <RadioGroupItem
                        id={`practice-option-${optionIndex}`}
                        value={String(optionIndex)}
                      />
                      {option.content}
                    </Label>
                  );
                  })}
                </RadioGroup>
              ) : (
                <Alert>
                  <AlertTitle>
                    {item.result?.is_correct
                      ? "Bonne réponse"
                      : "Une correction à retenir"}
                  </AlertTitle>
                  <AlertDescription>
                    <p>Votre réponse : {item.result?.user_response || "—"}</p>
                    <p>Réponse attendue : {item.result?.correct_answer}</p>
                    <p>{item.result?.explanation}</p>
                    {item.result?.distractor_rationale && (
                      <p>{item.result.distractor_rationale}</p>
                    )}
                  </AlertDescription>
                </Alert>
              )}
              {item.question.skills.length > 0 && (
                <p className="text-sm text-muted-foreground">
                  Compétences associées : {item.question.skills.join(", ")}
                </p>
              )}
            </CardContent>
            <CardFooter className="flex flex-wrap gap-3">
              {!item.answered ? (
                <Button
                  className="min-h-11"
                  disabled={choice === "" || answer.isPending || !audioReady}
                  onClick={() => answer.mutate()}
                >
                  {answer.isPending ? "Enregistrement…" : "Valider ma réponse"}
                </Button>
              ) : index + 1 < session.items.length ? (
                <Button
                  className="min-h-11"
                  onClick={() => showQuestion(index + 1)}
                >
                  Question suivante
                </Button>
              ) : null}
              <Button asChild variant="outline" className="min-h-11">
                <Link to="/dashboard">Enregistrer et revenir plus tard</Link>
              </Button>
            </CardFooter>
          </Card>}
          {answer.isError && (
            <Failure
              retry={() => answer.mutate()}
              message={`La réponse n’a pas été enregistrée. Votre sélection est conservée. ${answer.error?.message ?? ""}`}
            />
          )}
          {complete && (
            <Card className="motion-safe:animate-in motion-safe:fade-in">
              <CardHeader>
                <CardTitle as="h2" ref={heading} tabIndex={-1}>Résultat de la session</CardTitle>
                <CardDescription>{session.items.filter((entry) => entry.result?.is_correct).length} bonnes réponses sur {session.total_questions}</CardDescription>
                <CardDescription>
                  {Array.from(new Set(session.items.flatMap((entry) => entry.question.skills))).join(" · ")}
                </CardDescription>
              </CardHeader>
              <CardFooter className="flex flex-wrap gap-3">
                <Button asChild variant="outline" className="min-h-11">
                  <Link
                    to={`/practice/start?modality=${session.modality}${session.skill_id ? `&skill=${session.skill_id}` : ""}`}
                  >
                    Pratiquer cette compétence
                  </Link>
                </Button>
                <Button asChild variant="outline" className="min-h-11">
                  <Link to={progressPath}>Voir ma progression</Link>
                </Button>
                <Button asChild variant="ghost" className="min-h-11"><Link to="/dashboard">Continuer mon plan</Link></Button>
              </CardFooter>
            </Card>
          )}
          <nav
            aria-label="Revoir les questions"
            className="flex flex-wrap gap-2"
          >
            {session.items.map((entry, i) => (
              <Button
                key={entry.id}
                variant={i === index ? "secondary" : "outline"}
                className="min-h-11 min-w-11"
                onClick={() => showQuestion(i)}
                aria-label={`Question ${i + 1}${entry.answered ? ", enregistrée" : ""}`}
              >
                {i + 1}
              </Button>
            ))}
          </nav>
        </>
      )}
    </Frame>
  );
}
