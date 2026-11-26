import { Link } from "react-router-dom";
import {
  AudioLines,
  BookOpen,
  Check,
  Compass,
  ListChecks,
  Menu,
  PenLine,
  Sparkles,
  Target,
  Users,
} from "lucide-react";
import { useAuth } from "@/features/auth";
import { authDestination } from "@/features/auth/authNavigation";
import { PublicBrand } from "@/components/layout/PublicBrand";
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
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { LandingPreview, ProgressPreview } from "./LandingPreview";
import { modalities, questions } from "./landingContent";
import "./landing.css";

const primaryAction =
  "landing-primary min-h-12 rounded-lg px-6 text-base font-medium shadow-none";
const navLinks = [
  { href: "#parcours", label: "Comment ça marche" },
  { href: "#preparation", label: "La préparation" },
  { href: "#questions", label: "Vos questions" },
];

function HeroDecoration() {
  return (
    <div className="landing-hero-decoration" aria-hidden="true">
      <span className="landing-note note-yellow" />
      <span className="landing-note note-pink" />
      <span className="landing-note note-blue" />
      <svg
        className="landing-orbit orbit-left"
        viewBox="0 0 200 200"
        fill="none"
      >
        {[0, 1, 2, 3, 4, 5].map((line) => (
          <ellipse
            key={line}
            cx="100"
            cy="100"
            rx={30 + line * 10}
            ry="85"
            transform={`rotate(${line * 12} 100 100)`}
            stroke="currentColor"
            strokeWidth="0.8"
          />
        ))}
      </svg>
      <svg
        className="landing-orbit orbit-right"
        viewBox="0 0 200 200"
        fill="none"
      >
        {[0, 1, 2, 3, 4, 5].map((line) => (
          <ellipse
            key={line}
            cx="100"
            cy="100"
            rx={25 + line * 10}
            ry="80"
            transform={`rotate(${line * -10} 100 100)`}
            stroke="currentColor"
            strokeWidth="0.8"
          />
        ))}
      </svg>
    </div>
  );
}

export function LandingPage() {
  const { user, isAuthenticated } = useAuth();
  const workspace = user ? authDestination(user, "login", null) : "/dashboard";
  const startPath = isAuthenticated ? workspace : "/diagnostic";
  const startLabel = isAuthenticated
    ? "Reprendre ma préparation"
    : "Commencer mon diagnostic";

  return (
    <div className="tef-landing min-h-dvh bg-background text-foreground">
      <a href="#contenu" className="landing-skip">
        Aller au contenu
      </a>
      <header className="landing-header">
        <div className="landing-container flex min-h-18 items-center justify-between gap-3">
          <PublicBrand />
          <nav
            aria-label="Navigation principale"
            className="flex items-center gap-1 lg:gap-3"
          >
            {navLinks.map(({ href, label }) => (
              <Button
                key={href}
                asChild
                variant="ghost"
                className="hidden min-h-11 rounded-lg text-sm lg:inline-flex"
              >
                <a href={href}>{label}</a>
              </Button>
            ))}
            <Button
              asChild
              variant="ghost"
              className="landing-login min-h-11 rounded-lg px-2 text-sm sm:px-3"
            >
              <Link to={isAuthenticated ? workspace : "/login"}>
                {isAuthenticated ? "Mon espace" : "Se connecter"}
              </Link>
            </Button>
            <Button
              asChild
              className={`${primaryAction} hidden min-h-11 px-4 text-sm sm:inline-flex`}
            >
              <Link to={startPath}>
                {isAuthenticated ? "Continuer" : "Commencer"}
              </Link>
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="size-11 rounded-lg lg:hidden"
                  aria-label="Ouvrir le menu"
                >
                  <Menu className="size-5" aria-hidden="true" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent
                align="end"
                className="landing-navigation-menu min-w-56"
              >
                {navLinks.map(({ href, label }) => (
                  <DropdownMenuItem key={href} asChild className="min-h-11">
                    <a href={href}>{label}</a>
                  </DropdownMenuItem>
                ))}
                <DropdownMenuItem asChild className="min-h-11">
                  <Link to={isAuthenticated ? workspace : "/login"}>
                    {isAuthenticated ? "Mon espace" : "Se connecter"}
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem asChild className="min-h-11">
                  <Link to={startPath}>{startLabel}</Link>
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </nav>
        </div>
      </header>

      <main id="contenu" tabIndex={-1}>
        <section aria-labelledby="landing-title" className="landing-hero">
          <HeroDecoration />
          <div className="landing-container relative z-10 flex flex-col items-center text-center">
            <Badge
              variant="outline"
              className="landing-hero-badge gap-2 rounded-full px-3 py-1.5 text-sm font-normal"
            >
              <Compass className="size-4" aria-hidden="true" />
              Votre préparation au TEF, étape par étape
            </Badge>
            <h1
              id="landing-title"
              className="landing-headline mt-7 font-semibold"
            >
              Un objectif TEF.
              <br />
              Un plan clair pour avancer.
            </h1>
            <p className="landing-hero-description mt-6 max-w-2xl text-lg leading-relaxed">
              Situez votre niveau estimé en lecture, comprenez vos points à
              renforcer et faites de chaque séance une prochaine étape.
            </p>
            <div className="mt-8 flex w-full flex-col justify-center gap-3 sm:w-auto sm:flex-row">
              <Button asChild size="lg" className={primaryAction}>
                <Link to={startPath}>{startLabel}</Link>
              </Button>
              <Button
                asChild
                variant="outline"
                size="lg"
                className="landing-hero-secondary min-h-12 rounded-lg px-6 text-base font-medium"
              >
                <a href="#parcours">Voir comment ça marche</a>
              </Button>
            </div>
            <p className="landing-hero-meta mt-5 text-sm">
              Environ 15 minutes · Sans chronomètre · Aucun compte pour
              commencer
            </p>
            <p className="landing-hero-meta mt-2 max-w-xl text-xs leading-relaxed">
              Diagnostic de lecture uniquement. Créez ensuite un compte ou
              connectez-vous pour consulter et conserver vos résultats.
            </p>
          </div>
        </section>

        <div className="landing-container landing-workspace-wrap relative z-10">
          <LandingPreview />
        </div>

        <section
          id="parcours"
          aria-labelledby="journey-title"
          className="landing-section landing-container scroll-mt-24"
        >
          <div className="landing-section-heading">
            <p className="landing-eyebrow">UNE MÉTHODE, UN CAP</p>
            <h2 id="journey-title" className="landing-title">
              Savoir où vous en êtes.
              <br />
              Et quoi faire ensuite.
            </h2>
            <p className="landing-description">
              Votre préparation commence par un repère. Elle se construit
              ensuite avec vous.
            </p>
          </div>
          <div className="mt-10 grid gap-8 md:grid-cols-3 md:gap-10">
            {[
              {
                icon: Compass,
                title: "Faites le point",
                text: "Un diagnostic adaptatif en lecture situe votre niveau estimé et fait ressortir vos premières priorités.",
                tint: "sky",
              },
              {
                icon: Target,
                title: "Choisissez votre cap",
                text: "Définissez votre niveau cible, votre date d’examen et le temps que vous souhaitez consacrer à vos séances.",
                tint: "peach",
              },
              {
                icon: ListChecks,
                title: "Avancez à votre rythme",
                text: "Suivez votre plan quotidien, revenez sur vos erreurs et ajustez votre pratique au fil de vos progrès.",
                tint: "mint",
              },
            ].map(({ icon: Icon, title, text, tint }) => (
              <Card
                key={title}
                className="rounded-xl border-0 bg-transparent shadow-none"
              >
                <CardHeader className="gap-4 p-0">
                  <span
                    className={`landing-tint-${tint} flex size-12 items-center justify-center rounded-lg`}
                  >
                    <Icon className="size-6" aria-hidden="true" />
                  </span>
                  <CardTitle className="text-xl font-semibold leading-snug">
                    {title}
                  </CardTitle>
                </CardHeader>
                <CardContent className="px-0 pt-3 sm:px-0 sm:pt-3">
                  <CardDescription className="text-base">
                    {text}
                  </CardDescription>
                </CardContent>
              </Card>
            ))}
          </div>
        </section>

        <section
          aria-labelledby="daily-title"
          className="landing-container pb-16 sm:pb-24"
        >
          <Card className="landing-daily-banner rounded-xl border-0 shadow-none">
            <div className="grid items-center gap-6 lg:grid-cols-2">
              <CardHeader className="gap-4 p-6 sm:p-10">
                <CardDescription className="landing-eyebrow m-0 text-inherit">
                  VOTRE TEMPS COMPTE
                </CardDescription>
                <CardTitle id="daily-title" className="landing-title">
                  15 minutes ou une heure.
                  <br />
                  Gardez le fil.
                </CardTitle>
                <CardDescription className="max-w-lg text-base text-inherit">
                  Des activités adaptées à vos priorités et à votre temps
                  disponible. Vous ouvrez votre espace, vous savez par où
                  commencer.
                </CardDescription>
              </CardHeader>
              <CardContent className="px-6 pb-6 sm:px-10 sm:pb-10 lg:py-10">
                <div className="landing-daily-note">
                  <ListChecks className="size-6" aria-hidden="true" />
                  <p className="mt-4 text-xl font-semibold">
                    Aujourd’hui, je travaille
                    <br />
                    ce qui me fait avancer.
                  </p>
                  <p className="mt-3 text-sm leading-relaxed text-muted-foreground">
                    Pratique ciblée, révisions espacées, suivi des compétences :
                    une routine qui a du sens.
                  </p>
                </div>
              </CardContent>
            </div>
          </Card>
        </section>

        <section
          id="preparation"
          aria-labelledby="practice-title"
          className="landing-section landing-container scroll-mt-24 pt-0"
        >
          <div className="landing-section-heading">
            <p className="landing-eyebrow">VOTRE PRÉPARATION</p>
            <h2 id="practice-title" className="landing-title">
              Quatre compétences.
              <br />
              Un même objectif.
            </h2>
            <p className="landing-description">
              Après le diagnostic de lecture, poursuivez votre préparation avec
              des activités de compréhension et d’expression.
            </p>
          </div>
          <div className="mt-10 grid gap-5 md:grid-cols-2">
            {modalities.map(
              ({
                id,
                icon: Icon,
                name,
                tint,
                title,
                description,
                example,
                prompt,
                insight,
                tags,
              }) => (
                <Card
                  key={id}
                  className={`landing-skill-card landing-tint-${tint} overflow-hidden rounded-xl border-0 shadow-none`}
                >
                  <CardHeader className="gap-4 p-6 pb-5 sm:p-8 sm:pb-5">
                    <div className="flex items-center gap-2.5 text-sm font-medium">
                      <Icon className="size-5" aria-hidden="true" />
                      {name}
                    </div>
                    <CardTitle className="text-2xl font-semibold leading-tight tracking-tight sm:text-3xl">
                      {title}
                    </CardTitle>
                    <CardDescription className="text-base text-inherit">
                      {description}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="px-6 sm:px-8">
                    <Card className="landing-exercise-example rounded-lg border-black/5 bg-white/85 shadow-none">
                      <CardHeader className="gap-3 p-4 sm:p-5">
                        <CardDescription className="text-xs">
                          Exemple · {example}
                        </CardDescription>
                        <CardTitle className="text-base font-medium leading-relaxed">
                          {prompt}
                        </CardTitle>
                      </CardHeader>
                      <CardFooter className="px-4 pb-4 sm:px-5 sm:pb-5">
                        <CardDescription className="text-sm">
                          <Check
                            className="mr-1 inline size-4 align-text-bottom"
                            aria-hidden="true"
                          />
                          {insight}
                        </CardDescription>
                      </CardFooter>
                    </Card>
                  </CardContent>
                  <CardFooter className="flex-wrap gap-2 px-6 pb-6 sm:px-8 sm:pb-8">
                    {tags.map((tag) => (
                      <Badge
                        key={tag}
                        variant="outline"
                        className="rounded-sm border-black/10 bg-white/30 px-2 py-1 font-normal text-inherit"
                      >
                        {tag}
                      </Badge>
                    ))}
                  </CardFooter>
                </Card>
              ),
            )}
          </div>
          <p className="mt-4 text-sm text-muted-foreground">
            Exemples illustratifs d’entraînement. Le diagnostic initial évalue
            uniquement la lecture.
          </p>
        </section>

        <section
          aria-labelledby="progress-title"
          className="landing-section landing-progress-section"
        >
          <div className="landing-container grid items-center gap-10 lg:grid-cols-2 lg:gap-20">
            <div>
              <p className="landing-eyebrow">COMPRENDRE POUR PROGRESSER</p>
              <h2 id="progress-title" className="landing-title">
                Bien plus qu’une
                <br />
                bonne réponse.
              </h2>
              <p className="landing-description">
                Comprenez ce qui vous a échappé, retrouvez vos corrections et
                revenez sur les points difficiles avec des révisions espacées.
              </p>
              <ul className="mt-6 space-y-4 text-base">
                {[
                  "Des explications pour comprendre vos erreurs",
                  "Des révisions pour consolider vos acquis",
                  "Un suivi par compétence pour voir où vous en êtes",
                ].map((text) => (
                  <li key={text} className="flex items-start gap-3">
                    <Check
                      className="mt-1 size-4 shrink-0"
                      aria-hidden="true"
                    />
                    {text}
                  </li>
                ))}
              </ul>
            </div>
            <ProgressPreview />
          </div>
        </section>

        <section
          aria-labelledby="support-title"
          className="landing-section landing-container"
        >
          <div className="grid items-center gap-10 lg:grid-cols-2 lg:gap-20">
            <div>
              <p className="landing-eyebrow">BIEN ACCOMPAGNÉ</p>
              <h2 id="support-title" className="landing-title">
                De la pratique.
                <br />
                Des échanges.
                <br />
                Des retours utiles.
              </h2>
              <p className="landing-description">
                Travaillez en autonomie et enrichissez votre préparation avec un
                accompagnement adapté.
              </p>
              <p className="mt-5 flex items-start gap-3 text-base leading-relaxed text-muted-foreground">
                <Users className="mt-1 size-5 shrink-0" aria-hidden="true" />
                Pratique orale anonyme entre apprenants, séances avec un
                enseignant et corrections de textes, selon les disponibilités.
              </p>
            </div>
            <Card className="landing-ai-card rounded-xl border-0 shadow-none">
              <CardHeader className="gap-4 p-6 sm:p-8">
                <Sparkles className="size-6" aria-hidden="true" />
                <CardTitle className="text-2xl font-semibold leading-tight">
                  L’IA, un appui
                  <br />
                  dans votre préparation.
                </CardTitle>
                <CardDescription className="text-base text-inherit">
                  Des retours sur vos textes et un interlocuteur IA pour vos
                  mises en situation orales vous aident à prolonger
                  l’entraînement.
                </CardDescription>
              </CardHeader>
              <CardContent className="px-6 sm:px-8">
                <div className="flex flex-wrap gap-x-5 gap-y-3 text-sm">
                  <span className="flex items-center gap-2">
                    <PenLine className="size-4" aria-hidden="true" />
                    Retours sur l’écrit
                  </span>
                  <span className="flex items-center gap-2">
                    <AudioLines className="size-4" aria-hidden="true" />
                    Entraînement oral
                  </span>
                </div>
              </CardContent>
              <CardFooter className="px-6 pb-6 sm:px-8 sm:pb-8">
                <CardDescription className="text-xs text-inherit">
                  Fonctionnalités selon disponibilité et formule. Les retours
                  sont pédagogiques et ne constituent pas une évaluation
                  officielle.
                </CardDescription>
              </CardFooter>
            </Card>
          </div>
        </section>

        <section
          id="questions"
          aria-labelledby="questions-title"
          className="landing-section landing-container scroll-mt-24 pt-0"
        >
          <div className="grid gap-8 lg:grid-cols-3 lg:gap-16">
            <div>
              <p className="landing-eyebrow">VOS QUESTIONS</p>
              <h2 id="questions-title" className="landing-title">
                Avant de
                <br />
                vous lancer.
              </h2>
              <p className="landing-description">
                Quelques repères pour commencer sereinement.
              </p>
            </div>
            <Accordion type="single" collapsible className="lg:col-span-2">
              {questions.map(({ question, answer }, index) => (
                <AccordionItem key={question} value={`question-${index}`}>
                  <AccordionTrigger className="min-h-14 py-5 text-left text-base font-medium hover:text-foreground">
                    {question}
                  </AccordionTrigger>
                  <AccordionContent className="text-base leading-relaxed text-muted-foreground">
                    {answer}
                  </AccordionContent>
                </AccordionItem>
              ))}
            </Accordion>
          </div>
        </section>

        <section
          aria-labelledby="start-title"
          className="landing-container pb-16 sm:pb-24"
        >
          <Card className="landing-final rounded-xl border-0 shadow-none">
            <CardHeader className="items-center gap-5 px-6 pt-12 text-center sm:px-12 sm:pt-16">
              <BookOpen className="size-8" aria-hidden="true" />
              <CardTitle id="start-title" className="landing-title">
                Votre objectif commence
                <br />
                par un premier repère.
              </CardTitle>
              <CardDescription className="max-w-lg text-base">
                Prenez le temps de vous situer en lecture.
                <br />
                Construisons la suite à partir de là.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col items-center gap-3 px-6">
              <Button asChild size="lg" className={primaryAction}>
                <Link to={startPath}>{startLabel}</Link>
              </Button>
              <Button
                asChild
                variant="ghost"
                className="min-h-11 rounded-lg text-sm"
              >
                <Link to={isAuthenticated ? workspace : "/register"}>
                  {isAuthenticated
                    ? "Retrouver mon espace"
                    : "Créer un compte d’abord"}
                </Link>
              </Button>
            </CardContent>
            <CardFooter className="justify-center px-6 pb-10 text-center sm:pb-12">
              <CardDescription className="text-xs">
                Environ 15 minutes · Sans chronomètre · Aucun compte pour
                commencer
              </CardDescription>
            </CardFooter>
          </Card>
        </section>
      </main>

      <footer className="landing-footer">
        <div className="landing-container">
          <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
            <PublicBrand />
            <nav
              aria-label="Navigation de pied de page"
              className="flex flex-wrap gap-2"
            >
              <Button
                asChild
                variant="ghost"
                className="min-h-11 rounded-lg text-sm"
              >
                <a href="#preparation">La préparation</a>
              </Button>
              <Button
                asChild
                variant="ghost"
                className="min-h-11 rounded-lg text-sm"
              >
                <a href="#questions">Vos questions</a>
              </Button>
              <Button
                asChild
                variant="ghost"
                className="min-h-11 rounded-lg text-sm"
              >
                <Link to="/pricing">Les formules</Link>
              </Button>
            </nav>
          </div>
          <p className="mt-6 max-w-3xl text-xs leading-relaxed text-muted-foreground">
            Les niveaux et la préparation affichés sont des estimations
            pédagogiques internes, sans valeur de certification officielle et
            sans garantie de résultat au TEF.
          </p>
        </div>
      </footer>
    </div>
  );
}
