import { useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowUp, ArrowDown, Plus, Trash2, Pencil } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetFooter,
  SheetClose,
} from "@/components/ui/sheet";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import {
  keys,
  getSections,
  saveSection,
  deleteSection,
  getSectionQuestions,
  getBank,
  attachQuestions,
  removeQuestion,
  move,
  sectionFormSchema,
  type SectionForm,
  type Section,
  type AssessmentRow,
} from "./api";
import { Pager, Search, FilterSelect } from "./Shared";

function SectionFormView({
  section,
  onSave,
  error,
}: {
  section?: Section;
  onSave: (values: SectionForm) => Promise<unknown>;
  error?: string;
}) {
  const form = useForm<SectionForm>({
    resolver: zodResolver(sectionFormSchema),
    defaultValues: {
      title: section?.title || "",
      instructions: section?.instructions || "",
      passage_text: section?.passage_text || "",
      duration_seconds: section?.duration_seconds || null,
    },
  });
  return (
    <form
      noValidate
      onSubmit={form.handleSubmit(async (values) => {
        await onSave(values).catch(() => undefined);
      })}
      className="space-y-5"
    >
      {error && (
        <Alert variant="destructive">
          <AlertTitle>Section non enregistrée</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      <div className="space-y-2">
        <Label htmlFor="section-title">Titre de la section</Label>
        <Input
          id="section-title"
          className="min-h-11"
          {...form.register("title")}
          aria-invalid={Boolean(form.formState.errors.title)}
        />
        {form.formState.errors.title && (
          <p className="text-xs text-destructive">
            {form.formState.errors.title.message}
          </p>
        )}
      </div>
      <div className="space-y-2">
        <Label htmlFor="section-instructions">Instructions</Label>
        <Textarea
          id="section-instructions"
          rows={3}
          {...form.register("instructions")}
        />
      </div>
      <div className="space-y-2">
        <Label htmlFor="section-passage">Texte commun (facultatif)</Label>
        <Textarea
          id="section-passage"
          rows={4}
          {...form.register("passage_text")}
        />
        <p className="text-xs text-muted-foreground">
          Les documents des questions de la banque restent associés à leurs
          questions.
        </p>
      </div>
      <Button
        type="submit"
        className="min-h-11 bg-foreground text-background hover:bg-foreground/90"
        disabled={form.formState.isSubmitting}
      >
        {form.formState.isSubmitting
          ? "Enregistrement…"
          : "Enregistrer la section"}
      </Button>
    </form>
  );
}

function BankPicker({
  row,
  section,
  onClose,
}: {
  row: AssessmentRow;
  section: Section;
  onClose: () => void;
}) {
  const client = useQueryClient();
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [modality, setModality] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const bank = useQuery({
    queryKey: [...keys, row.id, "bank", q, page, modality],
    queryFn: () => getBank(row.id, q, page, modality),
    retry: false,
  });
  const attach = useMutation({
    mutationFn: () => attachQuestions(row.id, section.id, selected),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: keys });
      onClose();
    },
  });
  return (
    <>
      <SheetHeader>
        <SheetTitle>Ajouter des questions publiées</SheetTitle>
        <SheetDescription>
          Section « {section.title} ». Sélectionnez des questions à choix
          unique. Leurs documents et versions sont conservés.
        </SheetDescription>
      </SheetHeader>
      <div className="space-y-4 p-4 sm:p-6">
        {attach.isError && (
          <Alert variant="destructive">
            <AlertTitle>Sélection non ajoutée</AlertTitle>
            <AlertDescription>{attach.error.message}</AlertDescription>
          </Alert>
        )}
        <div className="flex flex-col gap-3 sm:flex-row">
          <Search
            value={q}
            onSearch={(value) => {
              setQ(value);
              setPage(1);
            }}
            label="Rechercher une question"
          />
          {row.assessment_type === "mixed" && (
            <FilterSelect
              label="Modalité"
              value={modality}
              options={{ reading: "Lecture", listening: "Écoute" }}
              onChange={(value) => {
                setModality(value);
                setPage(1);
              }}
            />
          )}
        </div>
        {bank.isPending ? (
          <Skeleton className="h-60" />
        ) : bank.isError ? (
          <Alert variant="destructive">
            <AlertTitle>Banque indisponible</AlertTitle>
            <AlertDescription>
              Réessayez de charger les questions.
            </AlertDescription>
            <Button
              variant="outline"
              className="mt-3 min-h-11"
              onClick={() => void bank.refetch()}
            >
              Réessayer
            </Button>
          </Alert>
        ) : bank.data?.items.length === 0 ? (
          <p className="py-6 text-sm text-muted-foreground">
            Aucune question publiée admissible pour ce filtre. Les questions
            déjà présentes dans l’évaluation sont exclues.
          </p>
        ) : (
          <ul className="space-y-4">
            {bank.data?.items.map((question) => (
              <li
                key={question.id}
                className="flex items-start gap-3 rounded-xl bg-muted/40 p-4"
              >
                <Checkbox
                  id={`bank-${question.id}`}
                  checked={selected.includes(question.id)}
                  disabled={
                    attach.isPending ||
                    (!selected.includes(question.id) && selected.length >= 100)
                  }
                  onCheckedChange={(checked) =>
                    setSelected((values) =>
                      checked
                        ? [...values, question.id]
                        : values.filter((id) => id !== question.id),
                    )
                  }
                  className="mt-1"
                />
                <Label
                  htmlFor={`bank-${question.id}`}
                  className="min-h-11 flex-1 cursor-pointer space-y-2 leading-relaxed"
                >
                  <span className="block text-sm">{question.prompt}</span>
                  <span className="block text-xs font-normal text-muted-foreground">
                    {question.level} · {question.points} point(s)
                    {question.stimulus_title
                      ? ` · ${question.stimulus_title}`
                      : ""}
                  </span>
                </Label>
                <Button asChild variant="ghost" className="min-h-11">
                  <Link
                    to={`/admin/questions/${question.id}`}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    Voir
                  </Link>
                </Button>
              </li>
            ))}
          </ul>
        )}
        {bank.data && (
          <Pager
            page={page}
            total={bank.data.total}
            size={10}
            onChange={setPage}
          />
        )}
      </div>
      <SheetFooter>
        <Button asChild variant="ghost" className="min-h-11">
          <Link to="/admin/questions" target="_blank" rel="noopener noreferrer">
            Ouvrir la banque de questions
          </Link>
        </Button>
        <Button
          disabled={selected.length === 0 || attach.isPending}
          className="min-h-11 bg-foreground text-background hover:bg-foreground/90"
          onClick={() => attach.mutate()}
        >
          {attach.isPending
            ? "Ajout…"
            : `Ajouter ${selected.length} question(s)`}
        </Button>
        <SheetClose asChild>
          <Button
            variant="outline"
            className="min-h-11"
            disabled={attach.isPending}
          >
            Annuler
          </Button>
        </SheetClose>
      </SheetFooter>
    </>
  );
}

function SectionQuestions({
  row,
  section,
}: {
  row: AssessmentRow;
  section: Section;
}) {
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [picker, setPicker] = useState(false);
  const questions = useQuery({
    queryKey: [...keys, row.id, section.id, "questions", page],
    queryFn: () => getSectionQuestions(row.id, section.id, page),
    retry: false,
  });
  const mutation = useMutation({
    mutationFn: ({
      id,
      action,
    }: {
      id: string;
      action: "remove" | "up" | "down";
    }) =>
      action === "remove"
        ? removeQuestion(row.id, section.id, id)
        : move(row.id, id, action, section.id),
    onSuccess: () => client.invalidateQueries({ queryKey: keys }),
  });
  return (
    <Card className="border-0 shadow-sm">
      <CardHeader>
        <CardTitle>{section.title}</CardTitle>
        <CardDescription>
          {section.instructions ||
            "Ajoutez des questions depuis la banque publiée."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {section.passage_text && (
          <p className="whitespace-pre-wrap rounded-xl bg-muted/40 p-4 text-sm leading-relaxed">
            {section.passage_text}
          </p>
        )}
        {mutation.isError && (
          <Alert variant="destructive">
            <AlertTitle>Modification impossible</AlertTitle>
            <AlertDescription>{mutation.error.message}</AlertDescription>
          </Alert>
        )}
        {questions.isPending ? (
          <Skeleton className="h-48" />
        ) : questions.isError ? (
          <Alert variant="destructive">
            <AlertTitle>Questions indisponibles</AlertTitle>
            <AlertDescription>
              La liste ne peut pas être chargée.
            </AlertDescription>
            <Button
              variant="outline"
              className="mt-3 min-h-11"
              onClick={() => void questions.refetch()}
            >
              Réessayer
            </Button>
          </Alert>
        ) : questions.data?.items.length === 0 ? (
          <p className="py-6 text-sm text-muted-foreground">
            Cette section ne contient pas encore de questions.
          </p>
        ) : (
          <ol className="space-y-4">
            {questions.data?.items.map((question) => (
              <li
                key={question.id}
                className="space-y-3 rounded-xl bg-muted/30 p-4"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="space-y-2">
                    <p className="text-sm font-medium">{question.prompt}</p>
                    <p className="text-xs text-muted-foreground">
                      {question.level} · {question.points} point(s)
                      {question.question_version_id
                        ? " · Version de question figée"
                        : ""}
                    </p>
                  </div>
                  <Button asChild variant="ghost" className="min-h-11">
                    <Link
                      to={`/admin/questions/${question.id}`}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      Voir
                    </Link>
                  </Button>
                </div>
                {row.editable && (
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="outline"
                      className="min-h-11"
                      aria-label={`Monter la question ${question.prompt}`}
                      disabled={
                        mutation.isPending || question.order_index === 0
                      }
                      onClick={() =>
                        mutation.mutate({ id: question.id, action: "up" })
                      }
                    >
                      <ArrowUp className="size-4" />
                    </Button>
                    <Button
                      variant="outline"
                      className="min-h-11"
                      aria-label={`Descendre la question ${question.prompt}`}
                      disabled={
                        mutation.isPending ||
                        (question.order_index ?? 0) >=
                          section.question_count - 1
                      }
                      onClick={() =>
                        mutation.mutate({ id: question.id, action: "down" })
                      }
                    >
                      <ArrowDown className="size-4" />
                    </Button>
                    <Button
                      variant="ghost"
                      className="min-h-11"
                      disabled={mutation.isPending}
                      onClick={() =>
                        mutation.mutate({ id: question.id, action: "remove" })
                      }
                    >
                      Retirer de la section
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ol>
        )}
        {questions.data && (
          <Pager page={page} total={questions.data.total} onChange={setPage} />
        )}
      </CardContent>
      {row.editable && (
        <CardFooter>
          <Button
            className="min-h-11 gap-2"
            variant="outline"
            onClick={() => setPicker(true)}
          >
            <Plus className="size-4" />
            Ajouter des questions
          </Button>
        </CardFooter>
      )}
      <Sheet open={picker} onOpenChange={setPicker}>
        <SheetContent
          side="bottom"
          className="mx-auto max-h-[92dvh] max-w-4xl overflow-auto rounded-t-2xl"
        >
          {picker && (
            <BankPicker
              row={row}
              section={section}
              onClose={() => setPicker(false)}
            />
          )}
        </SheetContent>
      </Sheet>
    </Card>
  );
}

export function AssessmentContent({ row }: { row: AssessmentRow }) {
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const [editing, setEditing] = useState<Section | "new" | null>(null);
  const [removing, setRemoving] = useState<Section | null>(null);
  const sections = useQuery({
    queryKey: [...keys, row.id, "sections", page],
    queryFn: () => getSections(row.id, page),
    retry: false,
  });
  const active =
    sections.data?.items.find((section) => section.id === selected) ||
    sections.data?.items[0];
  const save = useMutation({
    mutationFn: (values: SectionForm) =>
      saveSection(
        row.id,
        values,
        editing && editing !== "new" ? editing.id : undefined,
      ),
    onSuccess: async (section) => {
      setSelected(section.id);
      setPage(Math.floor(section.order_index / 20) + 1);
      setEditing(null);
      await client.invalidateQueries({ queryKey: keys });
    },
  });
  const change = useMutation({
    mutationFn: ({
      id,
      action,
    }: {
      id: string;
      action: "remove" | "up" | "down";
    }) =>
      action === "remove"
        ? deleteSection(row.id, id)
        : move(row.id, id, action),
    onSuccess: async () => {
      setRemoving(null);
      await client.invalidateQueries({ queryKey: keys });
    },
  });
  return (
    <div className="space-y-5">
      {change.isError && (
        <Alert variant="destructive">
          <AlertTitle>Section non modifiée</AlertTitle>
          <AlertDescription>{change.error.message}</AlertDescription>
        </Alert>
      )}
      <div className="grid items-start gap-5 lg:grid-cols-3">
        <Card className="border-0 shadow-sm">
          <CardHeader>
            <CardTitle>Sections</CardTitle>
            <CardDescription>
              {row.section_count} section(s) · {row.question_count} question(s)
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {sections.isPending ? (
              <Skeleton className="h-40" />
            ) : sections.isError ? (
              <Button variant="outline" onClick={() => void sections.refetch()}>
                Réessayer
              </Button>
            ) : (
              <ol className="space-y-3">
                {sections.data?.items.map((section) => (
                  <li key={section.id} className="space-y-2">
                    <Button
                      variant={
                        section.id === active?.id ? "secondary" : "ghost"
                      }
                      className="h-auto min-h-11 w-full justify-between whitespace-normal text-left"
                      aria-pressed={section.id === active?.id}
                      onClick={() => setSelected(section.id)}
                    >
                      <span>{section.title}</span>
                      <Badge variant="outline">{section.question_count}</Badge>
                    </Button>
                    {row.editable && (
                      <div className="flex flex-wrap gap-1">
                        <Button
                          variant="ghost"
                          className="min-h-11"
                          aria-label={`Modifier ${section.title}`}
                          onClick={() => {
                            save.reset();
                            setEditing(section);
                          }}
                        >
                          <Pencil className="size-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          className="min-h-11"
                          aria-label={`Monter ${section.title}`}
                          disabled={
                            change.isPending || section.order_index === 0
                          }
                          onClick={() =>
                            change.mutate({ id: section.id, action: "up" })
                          }
                        >
                          <ArrowUp className="size-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          className="min-h-11"
                          aria-label={`Descendre ${section.title}`}
                          disabled={
                            change.isPending ||
                            section.order_index >= row.section_count - 1
                          }
                          onClick={() =>
                            change.mutate({ id: section.id, action: "down" })
                          }
                        >
                          <ArrowDown className="size-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          className="min-h-11"
                          aria-label={`Supprimer ${section.title}`}
                          disabled={change.isPending}
                          onClick={() => setRemoving(section)}
                        >
                          <Trash2 className="size-4" />
                        </Button>
                      </div>
                    )}
                  </li>
                ))}
              </ol>
            )}
            {sections.data && (
              <Pager
                page={page}
                total={sections.data.total}
                onChange={setPage}
              />
            )}
          </CardContent>
          {row.editable && (
            <CardFooter>
              <Button
                className="min-h-11 gap-2"
                variant="outline"
                onClick={() => {
                  save.reset();
                  setEditing("new");
                }}
              >
                <Plus className="size-4" />
                Ajouter une section
              </Button>
            </CardFooter>
          )}
        </Card>
        <div className="lg:col-span-2">
          {active ? (
            <SectionQuestions key={active.id} row={row} section={active} />
          ) : (
            <Card className="border-0 shadow-sm">
              <CardHeader>
                <CardTitle>Composez votre évaluation</CardTitle>
                <CardDescription>
                  Créez une première section, puis sélectionnez ses questions
                  dans la banque publiée.
                </CardDescription>
              </CardHeader>
            </Card>
          )}
        </div>
      </div>
      <Sheet
        open={Boolean(editing)}
        onOpenChange={(open) => {
          if (!open) setEditing(null);
        }}
      >
        <SheetContent
          side="bottom"
          className="mx-auto max-h-[92dvh] max-w-3xl overflow-auto rounded-t-2xl"
        >
          <SheetHeader>
            <SheetTitle>
              {editing === "new"
                ? "Ajouter une section"
                : "Modifier la section"}
            </SheetTitle>
            <SheetDescription>
              Les documents restent liés aux questions sélectionnées.
            </SheetDescription>
          </SheetHeader>
          <div className="p-4 sm:p-6">
            {editing && (
              <SectionFormView
                key={editing === "new" ? "new" : editing.id}
                section={editing === "new" ? undefined : editing}
                onSave={(values) => save.mutateAsync(values)}
                error={save.error?.message}
              />
            )}
          </div>
        </SheetContent>
      </Sheet>
      <Sheet
        open={Boolean(removing)}
        onOpenChange={(open) => {
          if (!open) setRemoving(null);
        }}
      >
        <SheetContent side="bottom" className="mx-auto max-w-2xl rounded-t-2xl">
          <SheetHeader>
            <SheetTitle>Supprimer la section ?</SheetTitle>
            <SheetDescription>
              La section « {removing?.title} » et ses liens vers les questions
              seront retirés de ce brouillon. Les questions de la banque sont
              conservées.
            </SheetDescription>
          </SheetHeader>
          <SheetFooter>
            <Button
              className="min-h-11"
              disabled={change.isPending}
              onClick={() =>
                removing && change.mutate({ id: removing.id, action: "remove" })
              }
            >
              Supprimer la section
            </Button>
            <SheetClose asChild>
              <Button variant="outline" className="min-h-11">
                Annuler
              </Button>
            </SheetClose>
          </SheetFooter>
        </SheetContent>
      </Sheet>
    </div>
  );
}
