import { FocusPicker } from "@/features/speaking/components/PracticeProgress";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { z } from "zod";
import {
  ArrowRight,
  Users,
  GraduationCap,
  Clock3,
  Wallet,
  Mic,
} from "lucide-react";
import { ParticlesOrb } from "@/registry/orbe/particles-orb/particles-orb";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { MicroFeedbackWidget } from "@/features/feedback/MicroFeedbackWidget";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { accessSchema, request } from "./api";
import { formatOralTime } from "./usageLabels";
import { Frame, Pending, Failure } from "./Shared";
export function SpeakingLaunchPage() {
  const [params, setParams] = useSearchParams();
  const evaluation = params.get("mode") === "evaluation";
  const feature = "ai_oral_practice";
  const [page, setPage] = useState(0);
  const history = useQuery({
    queryKey: ["speaking", "history", page],
    queryFn: () =>
      request(
        z.object({
          total: z.number(),
          items: z.array(
            z.object({
              id: z.string(),
              status: z.string(),
              topic: z.string(),
              created_at: z.string(),
            }),
          ),
        }),
        "/speaking/sessions?limit=5&offset=" + page * 5,
      ),
    retry: false,
  });
  const [focus, setFocus] = useState<string[]>();
  const [coach, setCoach] = useState(false);
  const [minutes, setMinutes] = useState("15");
  const catalog = useQuery({
    queryKey: ["speaking", "catalog"],
    queryFn: async () => {
      const schema = z.array(
        z.object({
          id: z.uuid(),
          title: z.string(),
          section: z.enum(["section_a", "section_b", "free"]),
          minutes: z.number(),
          curated: z.boolean().optional(),
          target_level: z.string(),
        }),
      );
      const rows: z.infer<typeof schema> = [];
      while (true) {
        const page = await request(
          schema,
          "/speaking/catalog?limit=100&offset=" + rows.length,
        );
        rows.push(...page);
        if (page.length < 100) return rows;
      }
    },
    retry: false,
  });
  const curated = catalog.data?.some((x) => x.curated) ?? false;
  const scenarioId = evaluation
    ? ""
    : z.string().uuid().catch("").parse(params.get("scenario")) ||
      (curated
        ? (catalog.data?.find((s) => s.section === "free")?.id ?? "")
        : "");
  const choice = catalog.data?.find((s) => s.id === scenarioId);
  const scenario = useQuery({
    queryKey: ["learning", "scenario", scenarioId],
    queryFn: () =>
      request(
        z.object({
          id: z.string(),
          title: z.string(),
          document_title: z.string(),
          document_content: z.string(),
        }),
        `/students/me/speaking-scenarios/${scenarioId}`,
      ),
    enabled: Boolean(scenarioId),
    retry: false,
  });
  const navigate = useNavigate();
  const conversationKey = useRef(crypto.randomUUID());
  const evaluationKey = useRef(crypto.randomUUID());
  const access = useQuery({
    queryKey: ["learning", "access", feature],
    queryFn: () => request(accessSchema, `/students/me/access/${feature}`),
    retry: false,
  });
  const start = useMutation({
    mutationFn: async () => {
      if (evaluation) {
        const exam = await request(
          z.object({ id: z.string().uuid(), session_id: z.string().uuid() }),
          "/speaking/exams",
          {
            method: "POST",
            body: JSON.stringify({
              request_key: evaluationKey.current,
              confirm_credit_spend: false,
            }),
          },
        );
        return { sessionId: exam.session_id, examId: exam.id };
      }
      const session = await request(
        z.object({ id: z.string() }),
        "/speaking/sessions",
        {
          method: "POST",
          body: JSON.stringify({
            scenario_id: scenarioId || undefined,
            session_type: "ai",
            duration_minutes: choice?.minutes ?? Number(minutes),
            coach: coach && (!choice || choice.section === "free"),
            focus: coach && choice?.section === "free" ? focus : undefined,
            topic: "Expression orale — entraînement",
            request_key: conversationKey.current,
            confirm_credit_spend: false,
          }),
        },
      );
      return { sessionId: session.id, examId: null };
    },
    onSuccess: ({ sessionId, examId }) =>
      navigate(
        `/speaking/sessions/${sessionId}?mode=${examId ? "evaluation" : "practice"}`,
        { state: { examId } },
      ),
    onError: () => {
      void access.refetch();
    },
  });
  const decision = access.data;
  const packMinutes = decision?.pack_remaining ?? 0;
  const timeAvailable = (decision?.remaining ?? 0) + packMinutes;
  const mode = evaluation ? "evaluation" : "practice";
  const maxTime = evaluation ? 900 : (choice?.minutes ?? Number(minutes)) * 60;
  const duration =
    !decision?.unlimited && timeAvailable > 0
      ? Math.min(timeAvailable, maxTime)
      : maxTime;
  return (
    <Frame
      title="Expression orale"
      description="Pratiquez le français et recevez un bilan personnalisé."
    >
      <Tabs
        value={mode}
        onValueChange={(value) => {
          const next = new URLSearchParams(params);
          if (value === "evaluation") next.set("mode", "evaluation");
          else next.delete("mode");
          start.reset();
          setParams(next);
        }}
      >
        <TabsList
          aria-label="Mode de pratique"
          className="grid h-auto w-full grid-cols-2"
        >
          <TabsTrigger
            value="practice"
            disabled={start.isPending}
            className="min-h-11 px-1 data-[state=active]:bg-card data-[state=active]:text-primary-text"
          >
            Conversation
          </TabsTrigger>
          <TabsTrigger
            value="evaluation"
            disabled={start.isPending}
            className="min-h-11 px-1 data-[state=active]:bg-card data-[state=active]:text-primary-text"
          >
            Évaluation TEF
          </TabsTrigger>
        </TabsList>
        {["practice", "evaluation"].map((value) => (
          <TabsContent key={value} value={value} className="mt-5">
            {value === mode &&
              (access.isPending ? (
                <Pending />
              ) : access.isError || !decision ? (
                <Failure retry={() => void access.refetch()} />
              ) : (
                <>
                  <Card className="grid overflow-hidden rounded-3xl lg:grid-cols-[minmax(0,1fr)_18rem]">
                    <div
                      aria-hidden="true"
                      className="grid h-24 place-items-center sm:h-36 overflow-hidden bg-surface-muted lg:order-last lg:h-auto lg:border-l"
                    >
                      <div className="-my-[72px] scale-50 sm:-my-12 sm:scale-75 lg:my-0 lg:scale-100">
                        <ParticlesOrb state="listening" size={240} />
                      </div>
                    </div>
                    <div className="min-w-0">
                      <CardHeader className="gap-3">
                        <div className="flex flex-wrap items-center gap-3">
                          <Badge variant="secondary">
                            <Mic className="size-4" aria-hidden="true" />
                            Audio en direct
                          </Badge>
                          <span className="inline-flex items-center gap-1.5 text-sm text-muted-foreground">
                            <Clock3 className="size-4" aria-hidden="true" />
                            {formatOralTime(duration)}
                            {!evaluation && " max."}
                          </span>
                        </div>
                        <CardTitle
                          as="h2"
                          className="text-2xl leading-tight sm:text-2xl"
                        >
                          {evaluation
                            ? "Évaluation orale IA"
                            : scenario.data?.title || "Conversation avec l’IA"}
                        </CardTitle>
                        <CardDescription>
                          {evaluation
                            ? "Demandez des renseignements en section A (5 min), puis défendez une proposition en section B (10 min)."
                            : "Vérifiez votre micro, puis échangez en français avec l’IA."}
                        </CardDescription>
                      </CardHeader>
                      <CardContent className="space-y-4">
                        {!evaluation && (
                          <div className="grid gap-3 sm:grid-cols-2">
                            <div className="space-y-2 sm:col-span-2">
                              <Label htmlFor="topic">Sujet de la séance</Label>
                              <Select
                                value={scenarioId || "free"}
                                onValueChange={(value) => {
                                  const next = new URLSearchParams(params);
                                  if (value === "free") next.delete("scenario");
                                  else next.set("scenario", value);
                                  setParams(next);
                                  conversationKey.current = crypto.randomUUID();
                                }}
                              >
                                <SelectTrigger
                                  id="topic"
                                  className="min-h-11 w-full min-w-0"
                                >
                                  <SelectValue />
                                </SelectTrigger>
                                <SelectContent>
                                  {!curated && (
                                    <SelectItem value="free">
                                      Conversation libre
                                    </SelectItem>
                                  )}
                                  {catalog.data?.map((s) => (
                                    <SelectItem key={s.id} value={s.id}>
                                      {s.section === "section_a"
                                        ? "Section A"
                                        : s.section === "section_b"
                                          ? "Section B"
                                          : "Libre"}{" "}
                                      · {s.title} · {s.target_level}
                                    </SelectItem>
                                  ))}
                                </SelectContent>
                              </Select>
                              {catalog.isError && (
                                <Button
                                  variant="link"
                                  onClick={() => void catalog.refetch()}
                                >
                                  Recharger les sujets
                                </Button>
                              )}
                            </div>
                            {(!scenarioId || choice?.section === "free") && (
                              <div className="space-y-2 sm:col-span-2">
                                <Label htmlFor="style">Accompagnement</Label>
                                <Select
                                  value={coach ? "coach" : "immersion"}
                                  onValueChange={(v) => setCoach(v === "coach")}
                                >
                                  <SelectTrigger
                                    id="style"
                                    className="min-h-11 w-full"
                                  >
                                    <SelectValue />
                                  </SelectTrigger>
                                  <SelectContent>
                                    <SelectItem value="immersion">
                                      Immersion
                                    </SelectItem>
                                    <SelectItem value="coach">
                                      Coach · corrections en direct
                                    </SelectItem>
                                  </SelectContent>
                                </Select>
                              </div>
                            )}
                            {coach && choice?.section === "free" && (
                              <FocusPicker focus={focus} change={setFocus} />
                            )}
                            {!scenarioId && !curated && (
                              <div className="space-y-2">
                                <Label htmlFor="duration">Durée maximale</Label>
                                <Select
                                  value={minutes}
                                  onValueChange={setMinutes}
                                >
                                  <SelectTrigger
                                    id="duration"
                                    className="min-h-11"
                                  >
                                    <SelectValue />
                                  </SelectTrigger>
                                  <SelectContent>
                                    {["5", "10", "15", "20", "25", "30"].map(
                                      (n) => (
                                        <SelectItem key={n} value={n}>
                                          {n} min
                                        </SelectItem>
                                      ),
                                    )}
                                  </SelectContent>
                                </Select>
                              </div>
                            )}
                          </div>
                        )}
                        {scenarioId &&
                          (scenario.isPending ? (
                            <Pending />
                          ) : scenario.isError ? (
                            <Failure
                              message="Le sujet est indisponible."
                              retry={() => void scenario.refetch()}
                            />
                          ) : (
                            <article className="space-y-2 whitespace-pre-wrap rounded-2xl border p-4 text-sm leading-relaxed [overflow-wrap:anywhere]">
                              <h3 className="font-semibold">
                                {scenario.data.document_title}
                              </h3>
                              <p>{scenario.data.document_content}</p>
                            </article>
                          ))}
                        <div className="flex items-start gap-3 rounded-2xl bg-surface-muted p-4 text-sm">
                          <Wallet
                            aria-hidden="true"
                            className="mt-0.5 size-5 shrink-0 text-primary-text"
                          />
                          <div className="space-y-1">
                            {!decision.enabled ? (
                              <p className="text-sm text-muted-foreground">
                                Les séances avec l’IA sont momentanément
                                indisponibles.
                              </p>
                            ) : (
                              <div className="space-y-1 text-sm">
                                <p className="font-semibold">
                                  {decision.unlimited
                                    ? "Temps de conversation illimité"
                                    : timeAvailable
                                      ? `${formatOralTime(timeAvailable)} de conversation disponible`
                                      : "Quota de conversation épuisé"}
                                </p>
                                {packMinutes > 0 && (
                                  <p className="text-muted-foreground">
                                    {`${formatOralTime(decision.remaining ?? 0)} incluses dans votre formule · ${formatOralTime(packMinutes)} dans le Pack Urgence IA.`}
                                  </p>
                                )}
                                <p className="text-muted-foreground">
                                  {decision.allowed
                                    ? "Seul le temps de connexion à l’oral est décompté. Bilan compris."
                                    : decision.reset_at
                                      ? "Consultez la date de renouvellement de votre quota dans Crédits."
                                      : "Consultez les formules pour obtenir plus de temps."}
                                </p>
                              </div>
                            )}

                            <Button
                              asChild
                              variant="link"
                              className="h-auto min-h-11 whitespace-normal p-0 text-left text-primary-text"
                            >
                              <Link to="/billing?section=credits">
                                Voir mes quotas et crédits
                              </Link>
                            </Button>
                          </div>
                        </div>
                        {evaluation &&
                          !decision.unlimited &&
                          timeAvailable < 900 && (
                            <p
                              role="alert"
                              className="text-sm text-destructive"
                            >
                              Il faut 15 minutes disponibles pour une simulation
                              complète.
                            </p>
                          )}
                        {start.isError && (
                          <Failure
                            retry={() => start.reset()}
                            message={start.error.message}
                          />
                        )}
                      </CardContent>
                      <CardFooter>
                        <Button
                          size="xl"
                          className="w-full sm:w-auto"
                          disabled={
                            (evaluation &&
                              !decision.unlimited &&
                              timeAvailable < 900) ||
                            !decision.enabled ||
                            !decision.allowed ||
                            start.isPending ||
                            Boolean(scenarioId && !scenario.data) ||
                            (!evaluation &&
                              (catalog.isPending ||
                                catalog.isError ||
                                (curated && !choice)))
                          }
                          onClick={() => start.mutate()}
                        >
                          {start.isPending
                            ? "Préparation…"
                            : evaluation
                              ? "Préparer mon évaluation"
                              : "Préparer ma session"}
                          <ArrowRight aria-hidden="true" />
                        </Button>
                      </CardFooter>
                    </div>
                  </Card>
                </>
              ))}
          </TabsContent>
        ))}
      </Tabs>
      <section
        aria-label="Autres façons de pratiquer l’oral"
        className="grid gap-4 md:grid-cols-2"
      >
        <Card className="rounded-2xl">
          <CardHeader>
            <Users className="mb-2 size-5" aria-hidden="true" />
            <CardTitle as="h2">Entre apprenants</CardTitle>
            <CardDescription>
              Une conversation audio anonyme pour pratiquer le français avec un
              autre candidat.
            </CardDescription>
          </CardHeader>
          <CardFooter>
            <Button asChild variant="outline" className="min-h-11">
              <Link to="/practice-pool">Trouver un partenaire</Link>
            </Button>
          </CardFooter>
        </Card>
        <Card className="rounded-2xl">
          <CardHeader>
            <GraduationCap className="mb-2 size-5" aria-hidden="true" />
            <CardTitle as="h2">Avec un enseignant</CardTitle>
            <CardDescription>
              Choisissez un professeur et un créneau pour travailler vos
              priorités ensemble.
            </CardDescription>
          </CardHeader>
          <CardFooter>
            <Button asChild variant="outline" className="min-h-11">
              <Link to="/teachers">Réserver avec un enseignant</Link>
            </Button>
          </CardFooter>
        </Card>
      </section>

      {history.data && history.data.total > 0 && (
        <Card>
          <CardHeader>
            <CardTitle as="h2">Mes séances</CardTitle>
            <CardDescription>
              Reprenez une séance ou consultez votre bilan.
            </CardDescription>
          </CardHeader>
          <CardContent className="divide-y">
            {history.data.items.map((s) => (
              <div
                key={s.id}
                className="flex items-center justify-between gap-3 py-3"
              >
                <div className="min-w-0">
                  <p className="break-words font-semibold">{s.topic}</p>
                  <p className="text-sm text-muted-foreground">
                    {new Date(s.created_at).toLocaleDateString("fr-FR")}
                  </p>
                </div>
                <Button asChild variant="outline" className="min-h-11">
                  <Link to={"/speaking/sessions/" + s.id}>
                    {["active", "scheduled"].includes(s.status)
                      ? "Reprendre"
                      : "Voir le bilan"}
                  </Link>
                </Button>
              </div>
            ))}
          </CardContent>
          {history.data.total > 5 && (
            <CardFooter className="gap-2">
              <Button
                variant="outline"
                disabled={!page}
                onClick={() => setPage(page - 1)}
              >
                Précédent
              </Button>
              <Button
                variant="outline"
                disabled={(page + 1) * 5 >= history.data.total}
                onClick={() => setPage(page + 1)}
              >
                Suivant
              </Button>
            </CardFooter>
          )}
        </Card>
      )}
      <div className="flex justify-end">
        <MicroFeedbackWidget inline />
      </div>
    </Frame>
  );
}
