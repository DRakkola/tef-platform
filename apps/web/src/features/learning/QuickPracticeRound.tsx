import type { Ref } from "react";
import { ArrowRight, BookOpen, Check, X } from "lucide-react";
import { Link } from "react-router-dom";
import type { z } from "zod";
import { FocusedPracticeShell } from "@/components/layout/FocusedPracticeShell";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { cn } from "@/lib/utils";
import { modalityLabels, type sessionSchema } from "./api";
import { QuickPracticeAction } from "./QuickPracticeAction";
import { QuickAnswerFeedback } from "./QuickAnswerFeedback";
import { Failure, Pending } from "./Shared";

interface QuickPracticeRoundProps {
  session?: z.infer<typeof sessionSchema>;
  index: number;
  summary: boolean;
  loading: boolean;
  returnPath: string;
  progressPath: string;
  heading: Ref<HTMLHeadingElement>;
  choice: string;
  saving: boolean;
  saveError?: string;
  options?: Array<{ content: string; order_index: number; original_index?: number }>;
  onReload: () => void;
  onSelect: (choice: string) => void;
  onSave: () => void;
  onAdvance: (index: number) => void;
  onSummary: () => void;
}

export function QuickPracticeRound({
  session,
  index,
  summary,
  loading,
  returnPath,
  progressPath,
  heading,
  choice,
  saving,
  saveError,
  options,
  onReload,
  onSelect,
  onSave,
  onAdvance,
  onSummary,
}: QuickPracticeRoundProps) {
  const item = session?.items[index];
  const total = session?.total_questions ?? 0;
  const answered = session?.answered_count ?? 0;
  const completed = session?.status === "completed";
  const question = item?.question;
  const result = item?.result;
  const correct = summary
    ? (session?.items.filter((entry) => entry.result?.is_correct).length ?? 0)
    : 0;
  const score = total ? Math.round((100 * correct) / total) : 0;
  const skills = summary
    ? Array.from(
        new Set(session?.items.flatMap((entry) => entry.question.skills)),
      )
    : [];

  return (
    <FocusedPracticeShell
      title="Pratique rapide"
      exitHref={returnPath}
      headerClassName="max-w-xl sm:px-6"
      className="max-w-xl py-4 pb-[max(2rem,env(safe-area-inset-bottom))] sm:pt-8"
    >
      {loading ? (
        <Pending />
      ) : !session || !item || !question ? (
        <Failure
          retry={onReload}
          message="La série n’a pas pu être chargée. Réessayez pour retrouver votre progression."
        />
      ) : summary ? (
        <Card
          variant="outline"
          className="rounded-3xl bg-card motion-safe:animate-in motion-safe:fade-in"
        >
          <CardHeader className="items-center gap-4 pt-8 text-center sm:pt-10">
            <div
              role="img"
              aria-label={`${score} % de bonnes réponses`}
              className="grid size-32 place-items-stretch rounded-full border border-border/60 p-2 sm:size-36"
              style={{
                background: `conic-gradient(var(--primary) ${score}%, var(--accent) 0)`,
              }}
            >
              <span
                aria-hidden="true"
                className="grid place-items-center rounded-full bg-card text-h2 tabular-nums text-primary-text"
              >
                {score} %
              </span>
            </div>
            <CardTitle
              as="h2"
              ref={heading}
              tabIndex={-1}
              className="text-h2 scroll-mt-24 rounded-sm focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ring"
            >
              Série terminée
            </CardTitle>
            <CardDescription className="text-base tabular-nums">
              {correct} {correct === 1 ? "bonne réponse" : "bonnes réponses"}{" "}
              sur {total}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            {skills.length > 0 && (
              <div className="rounded-2xl border border-border bg-muted/40 p-4">
                <p className="flex items-center gap-2 text-sm font-semibold">
                  <BookOpen
                    className="size-4 shrink-0 text-primary-text"
                    aria-hidden="true"
                  />
                  {skills.length === 1
                    ? "Compétence travaillée"
                    : "Compétences travaillées"}
                </p>
                <ul className="mt-2 space-y-1 text-sm leading-relaxed text-muted-foreground">
                  {skills.map((skill) => (
                    <li key={skill}>{skill}</li>
                  ))}
                </ul>
              </div>
            )}
            <nav
              aria-labelledby="quick-review-title"
              className="space-y-2 text-center"
            >
              <p
                id="quick-review-title"
                className="text-sm font-medium text-muted-foreground"
              >
                Revoir les réponses
              </p>
              <div className="flex flex-wrap justify-center gap-2">
                {session.items.map((entry, i) => {
                  const Icon = entry.result?.is_correct ? Check : X;
                  return (
                    <Button
                      key={entry.id}
                      variant="outline"
                      className="min-h-11 min-w-11 tabular-nums"
                      onClick={() => onAdvance(i)}
                      aria-label={`Revoir la question ${i + 1} · ${entry.result?.is_correct ? "bonne réponse" : "à revoir"}`}
                    >
                      <Icon
                        className={
                          entry.result?.is_correct
                            ? "text-success"
                            : "text-muted-foreground"
                        }
                        aria-hidden="true"
                      />
                      {i + 1}
                    </Button>
                  );
                })}
              </div>
            </nav>
          </CardContent>
          <CardFooter className="grid gap-3">
            <Button asChild className="min-h-12 w-full">
              <Link to={progressPath}>
                Voir ma progression <ArrowRight aria-hidden="true" />
              </Link>
            </Button>
            <QuickPracticeAction again />
          </CardFooter>
        </Card>
      ) : (
        <div className="space-y-5">
          <Card
            variant="outline"
            className="relative overflow-hidden rounded-3xl border-transparent [background:var(--feature-gradient)] text-(--feature-foreground)"
          >
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -end-12 -top-20 size-60 rounded-full border border-white/12 ring-32 ring-white/5"
            />
            <CardHeader className="relative flex-row items-center justify-between gap-4 px-4 py-5 sm:px-6 sm:py-6">
              <div className="min-w-0 space-y-2">
                <CardDescription className="text-xs font-medium text-(--feature-muted-foreground)">
                  {modalityLabels[session.modality]} · {question.level}
                  {item.is_review ? " · Révision" : ""}
                </CardDescription>
                <CardTitle
                  as="h2"
                  ref={heading}
                  tabIndex={-1}
                  className="scroll-mt-24 break-words text-lg leading-snug text-(--feature-foreground) sm:text-xl"
                >
                  {question.title}
                </CardTitle>
              </div>
              <img
                src="/brand/mark.png"
                alt=""
                width={64}
                height={64}
                className="size-10 shrink-0 rounded-lg bg-(--feature-foreground) p-1.5 sm:size-12"
              />
            </CardHeader>
          </Card>

          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-0.5 text-xs tabular-nums">
              <span className="font-semibold">
                Question {index + 1} sur {total}
              </span>
              <span className="text-muted-foreground">
                {answered}/{total} enregistrées
              </span>
            </div>
            <Progress
              value={(100 * answered) / total}
              aria-label="Réponses enregistrées"
              getValueLabel={() =>
                `${answered} ${answered === 1 ? "réponse enregistrée" : "réponses enregistrées"} sur ${total}`
              }
              className="bg-accent"
              indicatorClassName="motion-reduce:transition-none"
            />
          </div>

          <div className="space-y-4">
            {question.instructions && (
              <p className="text-sm text-muted-foreground">
                {question.instructions}
              </p>
            )}
            {question.passage_text && (
              <article
                aria-labelledby="quick-reading-title"
                className="space-y-2 rounded-xl border-s-2 border-primary/45 bg-muted/40 p-4"
              >
                <h3
                  id="quick-reading-title"
                  className="flex items-center gap-2 text-xs font-semibold text-primary-text"
                >
                  <BookOpen className="size-4 shrink-0" aria-hidden="true" />
                  Texte à lire
                </h3>
                <p className="whitespace-pre-wrap text-sm leading-relaxed sm:text-base">
                  {question.passage_text}
                </p>
              </article>
            )}
            <p
              id="quick-question-prompt"
              className="text-lg font-semibold leading-relaxed"
            >
              {question.prompt}
            </p>
            <span role="status" className="sr-only">
              {item.answered &&
                (result?.is_correct
                  ? "Bonne réponse."
                  : result?.correct_answer
                    ? `À revoir. La bonne réponse est « ${result.correct_answer} ».`
                    : "Réponse enregistrée.")}
            </span>
            {item.answered ? (
              <QuickAnswerFeedback
                key={item.id}
                result={item.result}
                skills={question.skills}
              />
            ) : (
              <RadioGroup
                value={choice}
                onValueChange={onSelect}
                disabled={saving}
                aria-labelledby="quick-question-prompt"
                className="gap-2"
              >
                {(options ?? question.options).map((option, i) => {
                  const optionIndex = ("original_index" in option && typeof option.original_index === "number") ? option.original_index : i;
                  const id = `quick-option-${optionIndex}`;
                  const selected = choice === String(optionIndex);
                  return (
                    <Label
                      key={optionIndex}
                      htmlFor={id}
                      className={cn(
                        "flex min-h-13 cursor-pointer items-center gap-3 rounded-full border px-4 py-3 leading-relaxed motion-safe:transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring has-[:focus-visible]:ring-offset-2",
                        selected
                          ? "border-primary bg-accent text-primary-text"
                          : "border-border bg-card hover:bg-muted/50",
                      )}
                    >
                      <RadioGroupItem
                        id={id}
                        value={String(optionIndex)}
                        className="bg-card focus-visible:ring-0 data-[state=checked]:border-primary data-[state=checked]:bg-primary data-[state=checked]:text-primary-foreground"
                      />
                      <span className="min-w-0 flex-1 break-words">
                        {option.content}
                      </span>
                    </Label>
                  );
                })}
              </RadioGroup>
            )}
          </div>
          {saveError && (
            <Alert id="quick-save-error" variant="destructive">
              <AlertTitle>La réponse n’a pas été enregistrée</AlertTitle>
              <AlertDescription>
                Votre sélection est conservée. {saveError}
              </AlertDescription>
            </Alert>
          )}
          <Button
            className="min-h-12 w-full"
            disabled={!item.answered && (choice === "" || saving)}
            aria-describedby={saveError ? "quick-save-error" : undefined}
            onClick={
              !item.answered
                ? onSave
                : completed
                  ? onSummary
                  : () => onAdvance(index + 1)
            }
          >
            {item.answered
              ? completed
                ? "Voir le résultat"
                : "Carte suivante"
              : saving
                ? "Enregistrement…"
                : saveError
                  ? "Réessayer"
                  : "Valider ma réponse"}
            {item.answered && <ArrowRight aria-hidden="true" />}
          </Button>
        </div>
      )}
    </FocusedPracticeShell>
  );
}
