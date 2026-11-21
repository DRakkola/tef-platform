import { Link } from "react-router-dom";
import {
  ArrowRight,
  BookOpen,
  Compass,
  Layers,
  ListChecks,
  Clock,
  LockKeyhole,
} from "lucide-react";
import { useAuth } from "@/features/auth";
import { authDestination } from "@/features/auth/authNavigation";
import { PublicBrand } from "@/components/layout/PublicBrand";
import { PublicJourneySteps } from "@/components/layout/PublicJourneySteps";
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
import {
  Accordion,
  AccordionItem,
  AccordionTrigger,
  AccordionContent,
} from "@/components/ui/accordion";

const primaryAction =
  "min-h-11 bg-foreground text-background hover:bg-foreground/90";
const features = [
  {
    icon: Compass,
    title: "Un point de départ clair",
    description:
      "Un diagnostic de lecture pour situer votre niveau estimé, avec des questions qui s’adaptent à vos réponses.",
  },
  {
    icon: ListChecks,
    title: "Des priorités concrètes",
    description:
      "Retrouvez les compétences rencontrées et une première activité pour préciser votre profil.",
  },
  {
    icon: Layers,
    title: "Une préparation qui continue",
    description:
      "Poursuivez avec la pratique, les simulations et les activités de compréhension et d’expression disponibles dans votre espace.",
  },
];
const questions = [
  {
    question: "Dois-je créer un compte avant de commencer ?",
    answer:
      "Non. Vous pouvez passer le diagnostic de lecture sans compte. À la fin, créez un compte gratuit ou connectez-vous pour consulter vos résultats et les conserver.",
  },
  {
    question: "Que mesure ce premier diagnostic ?",
    answer:
      "Il donne un repère préliminaire en compréhension écrite, dans la plage A2–B2. Il ne mesure pas encore la compréhension orale, l’expression écrite ou l’expression orale. Votre profil s’affine ensuite avec la pratique.",
  },
  {
    question: "Est-ce un résultat officiel du TEF ?",
    answer:
      "Non. Le niveau affiché est une estimation indicative interne. Il ne constitue ni un score officiel du TEF ni une certification.",
  },
  {
    question: "Puis-je m’arrêter et reprendre plus tard ?",
    answer:
      "Oui. Vos réponses validées sont sauvegardées. Vous pouvez reprendre pendant 24 heures, depuis le même navigateur si vous n’avez pas encore de compte. Après un diagnostic complet, un nouveau test est possible après sept jours.",
  },
];

export function LandingPage() {
  const { user, isAuthenticated } = useAuth();
  const workspace = user ? authDestination(user, "login", null) : "/dashboard";
  return (
    <div className="min-h-dvh bg-background text-foreground">
      <header className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-5 sm:px-6">
        <PublicBrand />
        <nav
          aria-label="Navigation principale"
          className="flex items-center gap-2 sm:gap-5"
        >
          <Button
            asChild
            variant="ghost"
            className="hidden min-h-11 md:inline-flex"
          >
            <a href="#parcours">Le parcours</a>
          </Button>
          <Button
            asChild
            variant="ghost"
            className="hidden min-h-11 md:inline-flex"
          >
            <a href="#questions">Vos questions</a>
          </Button>
          <Button asChild variant="outline" className="min-h-11">
            <Link to={isAuthenticated ? workspace : "/login"}>
              {isAuthenticated ? "Mon espace" : "Se connecter"}
            </Link>
          </Button>
        </nav>
      </header>
      <main>
        <section
          aria-labelledby="landing-title"
          className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-12 sm:px-6 sm:py-20 lg:grid-cols-2 lg:gap-16"
        >
          <div className="space-y-7">
            <Badge variant="secondary" className="px-3 py-1.5 font-medium">
              Votre préparation au TEF, étape par étape
            </Badge>
            <h1
              id="landing-title"
              className="max-w-xl text-4xl leading-tight font-semibold tracking-tight sm:text-5xl"
            >
              Commencez là où vous en êtes.
            </h1>
            <p className="max-w-lg text-lg leading-relaxed text-muted-foreground">
              Découvrez votre niveau estimé en lecture, comprenez vos premières
              priorités et avancez avec une pratique adaptée.
            </p>
            <div className="flex flex-col items-stretch gap-3 sm:flex-row sm:items-center">
              <Button asChild size="lg" className={`${primaryAction} gap-2`}>
                <Link to={isAuthenticated ? workspace : "/diagnostic"}>
                  {isAuthenticated
                    ? "Reprendre ma préparation"
                    : "Découvrir mon niveau"}
                  <ArrowRight className="size-4" aria-hidden="true" />
                </Link>
              </Button>
              <Button asChild variant="ghost" className="min-h-11">
                <a href="#parcours">Voir comment ça marche</a>
              </Button>
            </div>
            <p className="text-sm leading-relaxed text-muted-foreground">
              10 à 15 questions · Sans chronomètre · Aucun compte pour commencer
            </p>
          </div>
          <Card className="rounded-2xl border-0 shadow-sm">
            <CardHeader className="space-y-4 p-6 sm:p-8">
              <BookOpen className="size-6" aria-hidden="true" />
              <CardDescription>Votre premier repère</CardDescription>
              <CardTitle className="text-2xl font-semibold leading-snug sm:text-2xl">
                Mieux vous situer.
                <br />
                Savoir quoi travailler ensuite.
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-6 px-6 sm:px-8">
              <PublicJourneySteps
                current="diagnostic"
                className="sm:grid-cols-1"
              />
              <dl className="grid grid-cols-2 gap-4 rounded-xl bg-muted/50 p-4">
                <div>
                  <dt className="flex items-center gap-2 text-xs text-muted-foreground">
                    <Clock className="size-3.5" aria-hidden="true" />À votre
                    rythme
                  </dt>
                  <dd className="mt-1 text-sm font-medium">
                    Environ 15 minutes
                  </dd>
                </div>
                <div>
                  <dt className="flex items-center gap-2 text-xs text-muted-foreground">
                    <LockKeyhole className="size-3.5" aria-hidden="true" />
                    Votre compte
                  </dt>
                  <dd className="mt-1 text-sm font-medium">
                    Après le diagnostic
                  </dd>
                </div>
              </dl>
            </CardContent>
            <CardFooter className="px-6 pt-4 pb-6 sm:px-8 sm:pb-8">
              <CardDescription className="text-xs leading-relaxed">
                Une estimation préliminaire en lecture. Les autres compétences
                seront travaillées dans votre préparation.
              </CardDescription>
            </CardFooter>
          </Card>
        </section>
        <section
          aria-labelledby="approach-title"
          className="mx-auto max-w-6xl space-y-8 px-4 py-12 sm:px-6 sm:py-16"
        >
          <div className="max-w-xl space-y-3">
            <h2
              id="approach-title"
              className="text-2xl font-semibold tracking-tight sm:text-3xl"
            >
              Moins d’incertitude. Une prochaine étape.
            </h2>
            <p className="leading-relaxed text-muted-foreground">
              Votre préparation commence par un repère utile, puis se construit
              avec vos réponses et vos exercices.
            </p>
          </div>
          <div className="grid gap-5 md:grid-cols-3">
            {features.map(({ icon: Icon, title, description }) => (
              <Card key={title} className="border-0 shadow-none">
                <CardHeader>
                  <Icon className="mb-3 size-5" aria-hidden="true" />
                  <CardTitle className="text-lg font-medium">{title}</CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-sm leading-relaxed text-muted-foreground">
                    {description}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>
        </section>
        <section
          id="parcours"
          aria-labelledby="journey-title"
          className="mx-auto max-w-6xl scroll-mt-8 space-y-8 px-4 py-12 sm:px-6 sm:py-16"
        >
          <div className="max-w-xl space-y-3">
            <h2
              id="journey-title"
              className="text-2xl font-semibold tracking-tight sm:text-3xl"
            >
              Du premier test à votre première séance.
            </h2>
            <p className="leading-relaxed text-muted-foreground">
              Commencez sans compte. Retrouvez ensuite votre diagnostic dans un
              espace qui suit votre progression.
            </p>
          </div>
          <PublicJourneySteps current="diagnostic" />
          <Button asChild className={`${primaryAction} gap-2`}>
            <Link to="/diagnostic">
              Commencer mon diagnostic
              <ArrowRight className="size-4" aria-hidden="true" />
            </Link>
          </Button>
        </section>
        <section
          id="questions"
          aria-labelledby="questions-title"
          className="mx-auto max-w-3xl scroll-mt-8 space-y-6 px-4 py-12 sm:px-6 sm:py-16"
        >
          <h2
            id="questions-title"
            className="text-2xl font-semibold tracking-tight sm:text-3xl"
          >
            Avant de commencer.
          </h2>
          <Accordion type="single" collapsible>
            {questions.map(({ question, answer }, index) => (
              <AccordionItem key={question} value={`question-${index}`}>
                <AccordionTrigger className="min-h-11 text-left text-base font-medium">
                  {question}
                </AccordionTrigger>
                <AccordionContent className="text-sm leading-relaxed text-muted-foreground">
                  {answer}
                </AccordionContent>
              </AccordionItem>
            ))}
          </Accordion>
        </section>
        <section
          aria-labelledby="start-title"
          className="mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16"
        >
          <Card className="border-0 bg-muted/50 shadow-none">
            <CardHeader className="items-center text-center">
              <CardTitle id="start-title" className="text-2xl font-semibold">
                Votre prochain pas peut être simple.
              </CardTitle>
              <CardDescription className="max-w-lg text-base leading-relaxed">
                Prenez un premier repère en lecture. Votre préparation se
                construit à partir de là.
              </CardDescription>
            </CardHeader>
            <CardFooter className="flex flex-col justify-center gap-3 sm:flex-row">
              <Button asChild className={primaryAction}>
                <Link to="/diagnostic">Découvrir mon niveau</Link>
              </Button>
              <Button asChild variant="ghost" className="min-h-11">
                <Link to={isAuthenticated ? workspace : "/register"}>
                  {isAuthenticated
                    ? "Retrouver mon espace"
                    : "Créer un compte d’abord"}
                </Link>
              </Button>
            </CardFooter>
          </Card>
        </section>
      </main>
      <footer className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-8 text-xs leading-relaxed text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <span>TEF Préparation</span>
        <span>
          Les niveaux affichés sont des estimations internes, sans valeur de
          certification officielle.
        </span>
      </footer>
    </div>
  );
}
