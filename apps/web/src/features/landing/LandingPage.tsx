import { Link } from "react-router-dom";
import {
  ArrowRight,
  AudioLines,
  Check,
  Compass,
  ListChecks,
  Menu,
  MessageSquare,
  Target,
  TrendingUp,
} from "lucide-react";
import { useAuth } from "@/features/auth";
import { authDestination, authPath } from "@/features/auth/authNavigation";
import { PublicBrand } from "@/components/layout/PublicBrand";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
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
import {
  InstructorPreview,
  ListeningPreview,
  PlanPreview,
  ProgressPreview,
} from "./LandingPreview";
import { modalities, questions } from "./landingContent";
import "./landing.css";

const navLinks = [
  { href: "#preparation", label: "La pratique" },
  { href: "#coach-ia", label: "Coach IA" },
  { href: "#parcours", label: "Comment ça marche" },
];

const steps = [
  { icon: Compass, label: "Situez votre niveau en lecture" },
  { icon: Target, label: "Choisissez votre objectif" },
  { icon: ListChecks, label: "Pratiquez à votre rythme" },
];

const instructorFeatures = [
  { icon: MessageSquare, label: "Mises en situation inspirées du TEF" },
  { icon: AudioLines, label: "Conversations en français" },
  { icon: TrendingUp, label: "Retours pour orienter votre pratique" },
];

export function LandingPage() {
  const { user, isAuthenticated } = useAuth();
  const workspace = user ? authDestination(user, "login", null) : "/dashboard";
  const startPath = isAuthenticated ? workspace : "/diagnostic";
  const startLabel = isAuthenticated
    ? "Reprendre ma préparation"
    : "Commencer mon diagnostic";
  const accountPath = isAuthenticated ? workspace : "/login";
  const accountLabel = isAuthenticated ? "Mon espace" : "Se connecter";
  const speakingPath = isAuthenticated
    ? "/speaking"
    : authPath("login", "/speaking");

  return (
    <div className="tef-landing min-h-dvh bg-background text-foreground">
      <a href="#contenu" className="landing-skip">
        Aller au contenu
      </a>
      <header className="landing-header">
        <div className="landing-container flex items-center justify-between gap-3">
          <div className="landing-brand">
            <PublicBrand />
          </div>
          <nav
            aria-label="Navigation principale"
            className="hidden gap-1 lg:flex"
          >
            {navLinks.map(({ href, label }) => (
              <Button
                key={href}
                asChild
                variant="ghost"
                className="min-h-11 rounded-full px-4"
              >
                <a href={href}>{label}</a>
              </Button>
            ))}
          </nav>
          <div className="hidden items-center gap-2 lg:flex">
            <Button
              asChild
              variant="ghost"
              className="min-h-11 rounded-full px-4"
            >
              <Link to={accountPath}>{accountLabel}</Link>
            </Button>
            <Button
              asChild
              className="landing-primary min-h-11 rounded-full px-5"
            >
              <Link to={startPath}>
                {isAuthenticated ? "Continuer" : "Commencer gratuitement"}
              </Link>
            </Button>
          </div>
          <div className="lg:hidden">
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="size-11"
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
                  <Link to={accountPath}>{accountLabel}</Link>
                </DropdownMenuItem>
                <DropdownMenuItem
                  asChild
                  className="min-h-11 font-bold text-primary-text"
                >
                  <Link to={startPath}>{startLabel}</Link>
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
      </header>

      <main id="contenu" tabIndex={-1}>
        <section aria-labelledby="landing-title" className="landing-hero">
          <div className="landing-container landing-hero-grid">
            <div className="min-w-0">
              <Badge
                variant="accent"
                size="lg"
                className="inline-flex font-bold tracking-wide uppercase"
              >
                Préparation au TEF Canada
              </Badge>
              <h1 id="landing-title" className="text-display mt-5 uppercase">
                Un objectif TEF.{" "}
                <span className="landing-headline-accent block">
                  Un plan clair pour avancer.
                </span>
              </h1>
              <p className="mx-auto mt-5 max-w-lg text-lg text-muted-foreground sm:text-xl lg:mx-0">
                Situez votre niveau estimé en lecture, puis pratiquez les quatre
                compétences à votre rythme.
              </p>
              <div className="mt-7 flex flex-col flex-wrap justify-center gap-3 sm:flex-row lg:justify-start">
                <Button
                  asChild
                  size="xl"
                  className="landing-primary rounded-full px-6"
                >
                  <Link to={startPath}>
                    {startLabel}
                    <ArrowRight aria-hidden="true" />
                  </Link>
                </Button>
                <Button
                  asChild
                  variant="outline"
                  size="xl"
                  className="rounded-full border-input bg-card px-6"
                >
                  <a href="#preparation">Explorer la pratique</a>
                </Button>
              </div>
              {!isAuthenticated && (
                <p className="mx-auto mt-4 max-w-md text-sm text-muted-foreground lg:mx-0">
                  Diagnostic de lecture · Environ 15 minutes · Sans compte pour
                  commencer. Un compte gratuit permet de consulter et de
                  conserver vos résultats.
                </p>
              )}
            </div>
            <ListeningPreview />
          </div>
        </section>

        <section
          id="preparation"
          aria-labelledby="practice-title"
          className="landing-section border-y bg-surface-muted"
        >
          <div className="landing-container">
            <ol
              id="parcours"
              aria-label="Comment ça marche"
              className="mb-10 flex flex-wrap justify-center gap-3 sm:mb-14"
            >
              {steps.map(({ icon: Icon, label }) => (
                <li
                  key={label}
                  className="flex items-center gap-2 rounded-full border bg-card px-4 py-2 text-sm font-semibold shadow-2xs"
                >
                  <Icon
                    className="size-4 shrink-0 text-primary-text"
                    aria-hidden="true"
                  />
                  {label}
                </li>
              ))}
            </ol>
            <div className="landing-section-heading">
              <h2 id="practice-title" className="landing-title">
                Pratiquez chaque compétence.
              </h2>
              <p className="landing-description">
                Des exercices de compréhension et d’expression pour le TEF
                Canada.
              </p>
            </div>
            <div className="mt-8 grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
              {modalities.map(
                ({
                  id,
                  icon: Icon,
                  name,
                  description,
                  example,
                  prompt,
                  insight,
                }) => (
                  <Card
                    key={id}
                    className="flex flex-col rounded-3xl shadow-sm"
                  >
                    <CardHeader className="gap-3 p-5">
                      <span className="flex size-11 items-center justify-center rounded-xl bg-accent text-accent-foreground">
                        <Icon className="size-5" aria-hidden="true" />
                      </span>
                      <CardTitle className="text-lg leading-tight">
                        {name}
                      </CardTitle>
                      <CardDescription>{description}</CardDescription>
                    </CardHeader>
                    <CardContent className="flex grow flex-col px-5 pb-5 sm:px-5 sm:pb-5">
                      <div className="grow rounded-2xl border bg-surface-muted p-4 text-sm">
                        <p className="text-xs font-bold text-primary-text">
                          {example}
                        </p>
                        <p className="mt-2 leading-snug">{prompt}</p>
                        <p className="mt-3 flex items-start gap-2 font-medium text-muted-foreground">
                          <Check
                            className="mt-0.5 size-4 shrink-0 text-primary-text"
                            aria-hidden="true"
                          />
                          {insight}
                        </p>
                      </div>
                    </CardContent>
                  </Card>
                ),
              )}
            </div>
            <p className="mt-5 text-center text-sm text-muted-foreground">
              Exemples d’entraînement. Le diagnostic initial évalue la
              compréhension écrite.
            </p>
            <PlanPreview />
          </div>
        </section>

        <section
          id="coach-ia"
          aria-labelledby="support-title"
          className="landing-section landing-instructor"
        >
          <div className="landing-container grid items-center gap-8 lg:grid-cols-[5fr_7fr] lg:gap-12">
            <div>
              <h2 id="support-title" className="landing-title">
                Entraînez votre oral avec le coach IA.
              </h2>
              <p className="landing-description">
                Pratiquez la prise de parole et l’argumentation avant l’examen.
              </p>
              <ul className="mt-6 space-y-3">
                {instructorFeatures.map(({ icon: Icon, label }) => (
                  <li
                    key={label}
                    className="landing-instructor-item flex items-center gap-3 rounded-2xl px-3 py-2 text-sm font-semibold"
                  >
                    <span className="landing-primary flex size-9 shrink-0 items-center justify-center rounded-xl">
                      <Icon className="size-4" aria-hidden="true" />
                    </span>
                    {label}
                  </li>
                ))}
              </ul>
              {(!user || user.role === "student") && (
                <Button
                  asChild
                  size="xl"
                  className="landing-primary mt-6 rounded-full"
                >
                  <Link to={speakingPath}>
                    Découvrir l’entraînement oral
                    <ArrowRight aria-hidden="true" />
                  </Link>
                </Button>
              )}
              <p className="landing-feature-muted mt-4 text-sm">
                Accès selon la formule et la disponibilité. Les retours du coach
                sont pédagogiques.
              </p>
            </div>
            <InstructorPreview />
          </div>
        </section>

        <section
          id="progres"
          aria-labelledby="progress-title"
          className="landing-section"
        >
          <div className="landing-container">
            <div className="landing-section-heading">
              <h2 id="progress-title" className="landing-title">
                Suivez vos progrès.
              </h2>
              <p className="landing-description">
                Repérez vos points forts et les compétences à renforcer pour
                orienter vos prochaines séances.
              </p>
            </div>
            <ProgressPreview />
          </div>
        </section>

        <section
          id="questions"
          aria-labelledby="questions-title"
          className="landing-section border-t bg-surface-muted"
        >
          <div className="landing-container grid gap-6 lg:grid-cols-[1fr_2fr] lg:gap-16">
            <h2 id="questions-title" className="landing-title">
              Vos questions.
            </h2>
            <Accordion
              type="single"
              collapsible
              className="rounded-3xl border bg-card px-5 sm:px-7"
            >
              {questions.map(({ question, answer }, index) => (
                <AccordionItem key={question} value={`question-${index}`}>
                  <AccordionTrigger className="min-h-14 py-5 text-left text-base font-bold">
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
          className="landing-section landing-final text-center"
        >
          <div className="landing-container">
            <h2 id="start-title" className="landing-title">
              Votre préparation commence ici.
            </h2>
            <p className="landing-description mx-auto max-w-xl">
              {isAuthenticated
                ? "Retrouvez les prochaines étapes de votre préparation."
                : "Faites le point sur votre compréhension écrite avec le diagnostic gratuit."}
            </p>
            <div className="mt-6 flex flex-col flex-wrap items-center justify-center gap-3 sm:flex-row">
              <Button
                asChild
                size="xl"
                className="landing-final-primary rounded-full"
              >
                <Link to={startPath}>
                  {startLabel}
                  <ArrowRight aria-hidden="true" />
                </Link>
              </Button>
              {!isAuthenticated && (
                <Button
                  asChild
                  variant="outline"
                  size="xl"
                  className="landing-final-secondary rounded-full"
                >
                  <Link to="/register">Créer un compte</Link>
                </Button>
              )}
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t py-6">
        <div className="landing-container">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="landing-brand">
              <PublicBrand />
            </div>
            <nav
              aria-label="Navigation de pied de page"
              className="flex flex-wrap gap-1"
            >
              <Button asChild variant="ghost" className="min-h-11 rounded-full">
                <a href="#preparation">La pratique</a>
              </Button>
              <Button asChild variant="ghost" className="min-h-11 rounded-full">
                <a href="#questions">Vos questions</a>
              </Button>
              <Button asChild variant="ghost" className="min-h-11 rounded-full">
                <Link to="/pricing">Les formules</Link>
              </Button>
            </nav>
          </div>
          <p className="mt-3 max-w-3xl text-xs leading-relaxed text-muted-foreground">
            Les niveaux affichés sont des estimations pédagogiques internes,
            sans valeur de certification officielle ni garantie de résultat à
            l’examen.
          </p>
        </div>
      </footer>
    </div>
  );
}
