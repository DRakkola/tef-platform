import type { CSSProperties } from "react";
import {
  BookOpen,
  Check,
  Clock3,
  Headphones,
  Mic,
  RotateCcw,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

import {
  ListeningPlaybackPreview,
  SpeakingActivityPreview,
} from "./PracticeMotionPreview";

export function ListeningPreview() {
  return (
    <figure
      className="landing-listening-preview relative mx-auto w-full min-w-0 max-w-xl"
      aria-label="Exemple de simulation de compréhension orale"
    >
      <Card className="landing-example-card rounded-3xl">
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
          <CardDescription className="flex items-center gap-2 text-xs font-bold tracking-wide uppercase">
            <span
              className="size-2 rounded-full bg-primary"
              aria-hidden="true"
            />
            Simulation illustrative
          </CardDescription>
          <Badge className="gap-1.5 border-foreground bg-foreground text-background tabular-nums">
            <Clock3 className="size-3.5" aria-hidden="true" /> 18:42
          </Badge>
        </CardHeader>
        <CardContent className="space-y-3">
          <ListeningPlaybackPreview />
          <ul
            aria-label="Réponses de l’exemple"
            className="space-y-2 text-left text-sm"
          >
            <li className="rounded-xl border px-3 py-2.5 text-muted-foreground">
              A. Le train partira avec vingt minutes de retard.
            </li>
            <li className="flex items-center justify-between gap-2 rounded-xl border border-primary bg-accent px-3 py-2.5 font-bold">
              B. Le départ du quai B est avancé à 14 h 30.
              <Check
                className="size-4 shrink-0 text-primary-text"
                aria-label="Bonne réponse dans l’exemple"
              />
            </li>
          </ul>
        </CardContent>
      </Card>
      <figcaption className="landing-preview-note rounded-2xl border bg-foreground px-4 py-3 text-left text-background">
        <span className="block text-xs font-semibold">
          Exemple de niveau estimé
        </span>
        <span className="block text-2xl font-extrabold">B2</span>
      </figcaption>
    </figure>
  );
}

const plans = [
  {
    minutes: 15,
    tasks: [
      {
        icon: BookOpen,
        title: "Repérer les informations clés",
        type: "Lecture ciblée",
        duration: 10,
      },
      {
        icon: RotateCcw,
        title: "Revenir sur une erreur",
        type: "Révision",
        duration: 5,
      },
    ],
  },
  {
    minutes: 30,
    tasks: [
      {
        icon: BookOpen,
        title: "Comprendre les implicites",
        type: "Lecture ciblée",
        duration: 10,
      },
      {
        icon: Headphones,
        title: "Retrouver le détail décisif",
        type: "Compréhension orale",
        duration: 15,
      },
      {
        icon: RotateCcw,
        title: "Revenir sur une erreur",
        type: "Révision",
        duration: 5,
      },
    ],
  },
  {
    minutes: 45,
    tasks: [
      {
        icon: BookOpen,
        title: "Comprendre les implicites",
        type: "Lecture ciblée",
        duration: 20,
      },
      {
        icon: Headphones,
        title: "Retrouver le détail décisif",
        type: "Compréhension orale",
        duration: 15,
      },
      {
        icon: RotateCcw,
        title: "Consolider vos acquis",
        type: "Révision",
        duration: 10,
      },
    ],
  },
];

export function PlanPreview() {
  return (
    <Card className="mx-auto mt-8 max-w-4xl rounded-3xl">
      <CardHeader className="gap-1">
        <CardTitle className="text-xl">Essayez un plan quotidien</CardTitle>
        <CardDescription>
          Choisissez le temps disponible pour voir un exemple de séance.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Tabs defaultValue="30">
          <TabsList
            aria-label="Temps disponible dans cet exemple"
            className="mb-3 h-auto max-w-full gap-1 rounded-full p-1"
          >
            {plans.map(({ minutes }) => (
              <TabsTrigger
                key={minutes}
                value={String(minutes)}
                className="min-h-11 rounded-full border-0 px-3 sm:px-4"
              >
                {minutes} min
              </TabsTrigger>
            ))}
          </TabsList>
          {plans.map(({ minutes, tasks }) => (
            <TabsContent key={minutes} value={String(minutes)}>
              <ul className="grid gap-2 sm:grid-cols-3">
                {tasks.map(({ icon: Icon, title, type, duration }) => (
                  <li
                    key={title}
                    className="flex items-start gap-2.5 rounded-xl border bg-surface-muted p-3 text-sm"
                  >
                    <Icon
                      className="mt-0.5 size-4 shrink-0 text-primary-text"
                      aria-hidden="true"
                    />
                    <div>
                      <p className="font-bold">{title}</p>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {type} · {duration} min
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            </TabsContent>
          ))}
        </Tabs>
      </CardContent>
    </Card>
  );
}

export function InstructorPreview() {
  return (
    <Card className="landing-instructor-preview rounded-3xl">
      <CardHeader className="flex-row flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="landing-primary flex size-11 shrink-0 items-center justify-center rounded-xl">
            <Mic className="size-5" aria-hidden="true" />
          </span>
          <div>
            <CardTitle className="text-inherit">
              Coach IA · Expression orale
            </CardTitle>
            <CardDescription className="landing-feature-muted mt-1">
              Exemple · Section B
            </CardDescription>
          </div>
        </div>
        <Badge
          variant="outline"
          className="landing-instructor-item text-inherit tabular-nums"
        >
          <Clock3 className="size-3.5" aria-hidden="true" /> 25 min
        </Badge>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <SpeakingActivityPreview />
        <p className="landing-instructor-item mr-5 rounded-2xl p-4 sm:mr-12">
          <span className="landing-feature-muted mb-1 block text-xs font-bold">
            Coach IA
          </span>
          « Pourquoi pensez-vous que le télétravail améliore l’équilibre entre
          vie professionnelle et vie personnelle ? »
        </p>
        <p className="landing-primary ml-5 rounded-2xl p-4 sm:ml-12">
          <span className="mb-1 block text-xs font-bold">Apprenant</span>«
          D’abord, le télétravail réduit le temps de trajet. On peut aussi
          organiser sa journée plus facilement. »
        </p>
      </CardContent>
    </Card>
  );
}

const progress = [
  { name: "Repérer une information", value: 80, label: "Point fort" },
  { name: "Comprendre les implicites", value: 45, label: "À renforcer" },
  { name: "Vocabulaire en contexte", value: 65, label: "En progression" },
];
const history = [48, 53, 65, 61, 74, 80];

export function ProgressPreview() {
  return (
    <figure
      className="mx-auto mt-8 max-w-5xl rounded-3xl border bg-surface-muted p-4 sm:p-7"
      aria-label="Exemple de progression en compréhension écrite"
    >
      <div className="grid gap-4 sm:grid-cols-3">
        {progress.map(({ name, value, label }) => (
          <Card
            key={name}
            className="flex flex-col justify-between rounded-2xl"
          >
            <CardHeader>
              <CardTitle className="leading-tight">{name}</CardTitle>
              <CardDescription>{label}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              <p className="text-2xl font-extrabold text-primary-text tabular-nums">
                {value}
                <span className="text-sm"> %</span>
              </p>
              <Progress
                value={value}
                aria-label={`${name}, exemple de maîtrise estimée`}
                indicatorClassName="motion-reduce:transition-none"
              />
            </CardContent>
          </Card>
        ))}
      </div>
      <Card className="mt-4 rounded-2xl">
        <CardHeader>
          <CardTitle>Évolution en lecture</CardTitle>
          <CardDescription>
            Exemple de maîtrise estimée sur six semaines
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ol
            className="landing-history grid grid-cols-6 gap-2 sm:gap-4"
            aria-label="Maîtrise estimée par semaine"
          >
            {history.map((value, index) => (
              <li
                key={index}
                className="flex min-w-0 flex-col items-center justify-end gap-1.5 text-xs tabular-nums"
              >
                <span className="font-bold text-primary-text">{value} %</span>
                <span
                  className="landing-history-bar w-full max-w-14 rounded-t-lg"
                  style={{ "--bar-height": `${value}%` } as CSSProperties}
                  aria-hidden="true"
                />
                <span className="text-muted-foreground">
                  <span className="sr-only">Semaine </span>
                  <span aria-hidden="true">S</span>
                  {index + 1}
                </span>
              </li>
            ))}
          </ol>
        </CardContent>
      </Card>
      <figcaption className="mt-4 text-sm text-muted-foreground">
        Données illustratives · Estimations pédagogiques internes
      </figcaption>
    </figure>
  );
}
