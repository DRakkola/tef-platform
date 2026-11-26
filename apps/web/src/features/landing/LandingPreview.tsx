import { useState } from "react";
import {
  BookOpen,
  Check,
  Clock3,
  Headphones,
  LayoutDashboard,
  ListChecks,
  RotateCcw,
  Target,
  TrendingUp,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const plans = {
  "15": [
    {
      icon: BookOpen,
      title: "Repérer les informations clés",
      type: "Lecture ciblée",
      minutes: 10,
      tint: "sky",
    },
    {
      icon: RotateCcw,
      title: "Revenir sur une erreur",
      type: "Révision",
      minutes: 5,
      tint: "lavender",
    },
  ],
  "30": [
    {
      icon: BookOpen,
      title: "Comprendre les implicites",
      type: "Lecture ciblée",
      minutes: 10,
      tint: "sky",
    },
    {
      icon: Headphones,
      title: "Retrouver le détail décisif",
      type: "Compréhension orale",
      minutes: 15,
      tint: "peach",
    },
    {
      icon: RotateCcw,
      title: "Revenir sur une erreur",
      type: "Révision",
      minutes: 5,
      tint: "lavender",
    },
  ],
  "45": [
    {
      icon: BookOpen,
      title: "Comprendre les implicites",
      type: "Lecture ciblée",
      minutes: 20,
      tint: "sky",
    },
    {
      icon: Headphones,
      title: "Retrouver le détail décisif",
      type: "Compréhension orale",
      minutes: 15,
      tint: "peach",
    },
    {
      icon: RotateCcw,
      title: "Consolider vos acquis",
      type: "Révision",
      minutes: 10,
      tint: "lavender",
    },
  ],
};
type Budget = keyof typeof plans;

export function LandingPreview() {
  const [budget, setBudget] = useState<Budget>("30");
  return (
    <figure
      className="landing-workspace m-0"
      aria-label="Exemple interactif d’un plan quotidien"
    >
      <div className="landing-workspace-top">
        <span className="flex items-center gap-2">
          <BookOpen className="size-4" aria-hidden="true" />
          TEF Préparation
        </span>
        <span className="landing-example-label">Aperçu illustratif</span>
      </div>
      <div className="landing-workspace-body">
        <aside
          className="landing-workspace-sidebar"
          aria-label="Aperçu des rubriques, non interactif"
        >
          <span className="landing-workspace-nav active">
            <LayoutDashboard className="size-4" aria-hidden="true" />
            Aujourd’hui
          </span>
          <span className="landing-workspace-nav">
            <ListChecks className="size-4" aria-hidden="true" />
            Ma pratique
          </span>
          <span className="landing-workspace-nav">
            <TrendingUp className="size-4" aria-hidden="true" />
            Mes progrès
          </span>
          <div className="landing-sidebar-goal">
            <Target className="size-5" aria-hidden="true" />
            <p className="mt-3 text-sm font-semibold">
              Un cap, à votre rythme.
            </p>
            <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
              Votre objectif guide les prochaines étapes.
            </p>
          </div>
        </aside>
        <Card className="min-w-0 flex-1 rounded-none border-0 shadow-none">
          <CardHeader className="gap-2 p-5 sm:p-8">
            <CardDescription>VOTRE PLAN QUOTIDIEN</CardDescription>
            <CardTitle className="text-2xl font-semibold sm:text-3xl">
              Aujourd’hui, on avance.
            </CardTitle>
            <CardDescription className="text-sm sm:text-base">
              Un peu de pratique. Une priorité à la fois.
            </CardDescription>
          </CardHeader>
          <CardContent className="px-5 sm:px-8">
            <Tabs
              value={budget}
              onValueChange={(value) => setBudget(value as Budget)}
            >
              <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm font-medium">
                  Combien de temps avez-vous ?
                </p>
                <TabsList
                  aria-label="Temps disponible dans cet exemple"
                  className="h-auto gap-1 bg-transparent p-0"
                >
                  {(["15", "30", "45"] as const).map((minutes) => (
                    <TabsTrigger
                      key={minutes}
                      value={minutes}
                      className="landing-budget-tab min-h-11 rounded-full border px-4 text-sm"
                    >
                      {minutes} min
                    </TabsTrigger>
                  ))}
                </TabsList>
              </div>
              {Object.entries(plans).map(([minutes, tasks]) => (
                <TabsContent key={minutes} value={minutes} className="m-0">
                  <div
                    className="grid gap-3 sm:grid-cols-3"
                    aria-label={`Plan illustratif de ${minutes} minutes`}
                  >
                    {tasks.map(
                      ({
                        icon: Icon,
                        title,
                        type,
                        minutes: duration,
                        tint,
                      }) => (
                        <Card
                          key={title}
                          className={`landing-tint-${tint} border-0 shadow-none`}
                        >
                          <CardHeader className="gap-3 p-4">
                            <div className="flex items-center justify-between">
                              <Icon className="size-5" aria-hidden="true" />
                              <span className="text-xs">{duration} min</span>
                            </div>
                            <CardDescription className="text-xs text-inherit">
                              {type}
                            </CardDescription>
                            <CardTitle className="text-base font-semibold leading-snug">
                              {title}
                            </CardTitle>
                          </CardHeader>
                          <CardFooter className="px-4 pb-4">
                            <Badge
                              variant="outline"
                              className="rounded-sm border-black/10 bg-white/50 text-xs font-normal"
                            >
                              {type === "Révision"
                                ? "Pour consolider"
                                : "Pour progresser"}
                            </Badge>
                          </CardFooter>
                        </Card>
                      ),
                    )}
                  </div>
                </TabsContent>
              ))}
            </Tabs>
          </CardContent>
          <CardFooter className="flex-wrap justify-between gap-3 px-5 pb-6 sm:px-8">
            <span className="flex items-center gap-2 text-xs text-muted-foreground">
              <Check className="size-4" aria-hidden="true" />
              Des activités liées à vos points à renforcer
            </span>
            <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <Clock3 className="size-3.5" aria-hidden="true" />
              {budget} minutes, pour vous
            </span>
          </CardFooter>
        </Card>
      </div>
      <figcaption className="landing-workspace-caption">
        Exemple illustratif. Votre plan dépend de votre profil et des activités
        disponibles.
      </figcaption>
    </figure>
  );
}

export function ProgressPreview() {
  return (
    <Card className="landing-progress-card border-0 bg-white shadow-none">
      <CardHeader>
        <CardDescription>Exemple de profil · Lecture</CardDescription>
        <CardTitle className="text-xl font-semibold">
          Vos compétences, plus en détail.
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-5">
        {[
          { name: "Repérer une information", value: 80, label: "Point fort" },
          {
            name: "Comprendre les implicites",
            value: 45,
            label: "À renforcer",
          },
          {
            name: "Vocabulaire en contexte",
            value: 65,
            label: "En progression",
          },
        ].map(({ name, value, label }) => (
          <div key={name} className="space-y-2.5">
            <div className="flex flex-wrap justify-between gap-1 text-sm">
              <span className="font-medium">{name}</span>
              <span className="text-muted-foreground">{label}</span>
            </div>
            <Progress
              value={value}
              aria-valuenow={value}
              aria-valuetext={`${value} %, exemple illustratif de maîtrise estimée`}
              aria-label={`${name} : exemple de maîtrise estimée`}
              className="h-2"
              indicatorClassName="bg-primary motion-reduce:transition-none"
            />
          </div>
        ))}
      </CardContent>
      <CardFooter>
        <CardDescription className="text-xs">
          Données illustratives. Estimation indicative interne, sans valeur de
          certification officielle.
        </CardDescription>
      </CardFooter>
    </Card>
  );
}
