import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Controller, useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
import { AdminLayout } from "../../AdminLayout";
import { getQuestion } from "../../api";
import type { QuestionItem } from "../../types";
import { fetchTaskTypes } from "../../skills/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Skeleton } from "@/components/ui/skeleton";
import {
  bankKeys,
  getDocument,
  getGroup,
  groupHistory,
  listGroups,
  saveGroup,
} from "./api";
import {
  groupPayload,
  groupWriteSchema,
  modalityLabels,
  type GroupVersion,
  type GroupWrite,
  type BankStimulus,
} from "./contracts";
import { BankError, BankPagination } from "./BankFeedback";
import { BankNavigation } from "./BankNavigation";
import { EntityPicker } from "./EntityPicker";
import { DocumentEditor } from "./DocumentEditor";
import { GroupPreview } from "./GroupPreview";

const empty: GroupWrite = {
  title: "",
  instruction: null,
  modality: "reading",
  task_type_id: null,
  assembly_policy: "KEEP_TOGETHER",
  classification: {},
  presentation: {},
  source_metadata: {},
  stimuli: [],
  questions: [],
};
export function QuestionGroupEditorPage() {
  const { groupId } = useParams();
  return <QuestionGroupEditor key={groupId || "new"} />;
}
function QuestionGroupEditor() {
  const { groupId } = useParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const group = useQuery({
    queryKey: [...bankKeys.groups, groupId],
    queryFn: () => getGroup(groupId!),
    enabled: Boolean(groupId),
    refetchOnWindowFocus: false,
  });
  const [original, setOriginal] = useState<GroupVersion>();
  const [labels, setLabels] = useState<Record<string, string>>({});
  const [picker, setPicker] = useState<"document" | "question">();
  const [documentId, setDocumentId] = useState<string>();
  const [error, setError] = useState<unknown>();
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState("composition");
  const [previewVersion, setPreviewVersion] = useState<number>();
  const [historyPage, setHistoryPage] = useState(1);
  const form = useForm<GroupWrite>({
    resolver: zodResolver(groupWriteSchema),
    defaultValues: empty,
  });
  const values = useWatch({ control: form.control }) as GroupWrite;
  const tasks = useQuery({
    queryKey: ["question-bank", "tasks", values.modality],
    queryFn: () => fetchTaskTypes(values.modality),
  });
  const history = useQuery({
    queryKey: [...bankKeys.groups, groupId, "history", historyPage],
    queryFn: () => groupHistory(groupId!, historyPage),
    enabled: Boolean(groupId && tab === "history"),
  });
  const { reset } = form;
  const load = useCallback(
    (row: GroupVersion) => {
      setOriginal(row);
      reset(groupPayload(row.snapshot));
      setPreviewVersion(undefined);
      setLabels(
        Object.fromEntries([
          ...row.snapshot.stimuli.map((s) => [
            s.id,
            String(s.snapshot.title || "Document"),
          ]),
          ...row.snapshot.questions.map((q) => [
            q.id,
            String(q.snapshot.prompt || "Question"),
          ]),
        ]),
      );
    },
    [reset],
  );
  useEffect(() => {
    if (group.data && !original) load(group.data);
  }, [group.data, original, load]);
  const mutation = useMutation({
    mutationFn: (data: GroupWrite) =>
      saveGroup(data, groupId, original?.version),
    onSuccess: (row) => {
      load(row);
      setNotice(`Le groupe est enregistré en version ${row.version}.`);
      setError(undefined);
      void client.invalidateQueries({ queryKey: bankKeys.groups });
      if (!groupId)
        navigate(`/admin/questions/groups/${row.group_id}`, { replace: true });
    },
  });
  const setDocuments = (items: GroupWrite["stimuli"]) =>
    form.setValue("stimuli", items, {
      shouldDirty: true,
      shouldValidate: true,
    });
  const setQuestions = (items: GroupWrite["questions"]) =>
    form.setValue("questions", items, {
      shouldDirty: true,
      shouldValidate: true,
    });
  const addDocument = (doc: BankStimulus) => {
    if (values.stimuli.some((s) => s.stimulus_id === doc.id)) return;
    setDocuments([
      ...values.stimuli,
      { stimulus_id: doc.id, version: doc.version, display_label: null },
    ]);
    setLabels((previous) => ({ ...previous, [doc.id]: doc.title }));
  };
  const addQuestion = async (question: QuestionItem) => {
    setBusy(true);
    setError(undefined);
    try {
      const context = await listGroups({
        question_id: question.id,
        page_size: 1,
      });
      const documents = [...values.stimuli];
      const names = { ...labels, [question.id]: question.prompt };
      const source = context.items[0];
      if (source) {
        for (const doc of source.snapshot.stimuli)
          if (!documents.some((s) => s.stimulus_id === doc.id)) {
            documents.push({
              stimulus_id: doc.id,
              version: doc.version,
              display_label: doc.display_label ?? null,
            });
            names[doc.id] = String(doc.snapshot.title || "Document");
          }
      } else if (
        question.stimulus_id &&
        !documents.some((s) => s.stimulus_id === question.stimulus_id)
      ) {
        const doc = await getDocument(question.stimulus_id);
        documents.push({
          stimulus_id: doc.id,
          version: doc.version,
          display_label: null,
        });
        names[doc.id] = doc.title;
      }
      setDocuments(documents);
      setQuestions([
        ...values.questions,
        { question_id: question.id, version: question.version },
      ]);
      setLabels(names);
      if (documents.length > values.stimuli.length)
        setNotice(
          "Le contexte documentaire de la question a été ajouté. Vérifiez les documents avant d’enregistrer.",
        );
    } catch (failure) {
      setError(failure);
    } finally {
      setBusy(false);
    }
  };
  const move = (kind: "stimuli" | "questions", from: number, to: number) => {
    if (kind === "stimuli") {
      const next = [...values.stimuli];
      [next[from], next[to]] = [next[to]!, next[from]!];
      setDocuments(next);
    } else {
      const next = [...values.questions];
      [next[from], next[to]] = [next[to]!, next[from]!];
      setQuestions(next);
    }
  };
  const refreshMember = async (
    kind: "stimuli" | "questions",
    index: number,
  ) => {
    setBusy(true);
    setError(undefined);
    try {
      if (kind === "stimuli") {
        const member = values.stimuli[index]!;
        const doc = await getDocument(member.stimulus_id);
        setDocuments(
          values.stimuli.map((s, i) =>
            i === index ? { ...s, version: doc.version } : s,
          ),
        );
        setLabels((old) => ({ ...old, [doc.id]: doc.title }));
      } else {
        const member = values.questions[index]!;
        const q = await getQuestion(member.question_id);
        setQuestions(
          values.questions.map((s, i) =>
            i === index ? { ...s, version: q.version } : s,
          ),
        );
        setLabels((old) => ({ ...old, [q.id]: q.prompt }));
      }
    } catch (failure) {
      setError(failure);
    } finally {
      setBusy(false);
    }
  };
  if (groupId && group.isPending)
    return (
      <AdminLayout>
        <Skeleton className="h-96" />
      </AdminLayout>
    );
  if (group.isError)
    return (
      <AdminLayout>
        <BankError error={group.error} onRetry={() => void group.refetch()} />
      </AdminLayout>
    );
  return (
    <AdminLayout>
      <div className="mx-auto max-w-6xl space-y-6 pb-12">
        <Card className="border-0 bg-transparent shadow-none">
          <CardHeader className="px-0">
            <CardTitle className="text-2xl">
              {groupId ? "Groupe de questions" : "Nouveau groupe"}
            </CardTitle>
            <CardDescription>
              {original
                ? `Version actuelle ${original.version}. Les versions précédentes restent disponibles dans l’historique.`
                : "Composez une activité puis enregistrez sa première version."}
            </CardDescription>
          </CardHeader>
          <CardFooter className="flex-wrap justify-between gap-4 px-0">
            <BankNavigation active="groups" />
            <div className="flex gap-2">
              <Button asChild variant="outline" className="min-h-11">
                <Link to="/admin/questions/groups">Retour aux groupes</Link>
              </Button>
              <Button
                className="min-h-11"
                disabled={
                  mutation.isPending || busy || Boolean(groupId && !original)
                }
                onClick={() =>
                  void form.handleSubmit((data) => mutation.mutate(data))()
                }
              >
                {mutation.isPending
                  ? "Enregistrement…"
                  : "Enregistrer le groupe"}
              </Button>
            </div>
          </CardFooter>
        </Card>
        {(error || mutation.error) && (
          <BankError
            error={error || mutation.error}
            onRetry={
              groupId
                ? () => {
                    void group.refetch().then((r) => {
                      if (r.data) load(r.data);
                    });
                    setError(undefined);
                    mutation.reset();
                  }
                : undefined
            }
          />
        )}
        {notice && (
          <Alert>
            <AlertTitle>Groupe mis à jour</AlertTitle>
            <AlertDescription>{notice}</AlertDescription>
          </Alert>
        )}
        {Object.keys(form.formState.errors).length > 0 && (
          <Alert variant="destructive">
            <AlertTitle>Vérifiez la composition</AlertTitle>
            <AlertDescription>
              Un titre et au moins une question sont nécessaires. Maximum : 16
              documents et 100 questions. Chaque version doit être un entier
              positif.
            </AlertDescription>
          </Alert>
        )}
        <Tabs value={tab} onValueChange={setTab}>
          <TabsList className="h-auto">
            <TabsTrigger className="min-h-11" value="composition">
              Composition
            </TabsTrigger>
            <TabsTrigger
              className="min-h-11"
              value="preview"
              disabled={!original}
            >
              Aperçu candidat
            </TabsTrigger>
            <TabsTrigger
              className="min-h-11"
              value="history"
              disabled={!original}
            >
              Historique
            </TabsTrigger>
          </TabsList>
          <TabsContent value="composition" className="space-y-6 pt-4">
            <Card className="rounded-2xl shadow-none">
              <CardHeader>
                <CardTitle className="text-lg">Activité</CardTitle>
                <CardDescription>
                  Définissez la consigne commune et la façon de conserver les
                  questions ensemble.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <Label htmlFor="group-title">Titre du groupe</Label>
                <Input
                  id="group-title"
                  className="min-h-11"
                  {...form.register("title")}
                />
                <Label htmlFor="group-instruction">Consigne commune</Label>
                <Textarea
                  id="group-instruction"
                  rows={3}
                  {...form.register("instruction")}
                />
                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="space-y-2">
                    <Label htmlFor="group-modality">Modalité</Label>
                    <Controller
                      control={form.control}
                      name="modality"
                      render={({ field }) => (
                        <Select
                          value={field.value}
                          onValueChange={(value) => {
                            if (value) field.onChange(value);
                          }}
                          disabled={Boolean(original?.snapshot.external_id)}
                        >
                          <SelectTrigger
                            id="group-modality"
                            className="min-h-11"
                          >
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            {Object.entries(modalityLabels).map(
                              ([value, title]) => (
                                <SelectItem key={value} value={value}>
                                  {title}
                                </SelectItem>
                              ),
                            )}
                          </SelectContent>
                        </Select>
                      )}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="group-task">Tâche commune</Label>
                    <Controller
                      control={form.control}
                      name="task_type_id"
                      render={({ field }) => (
                        <Select
                          value={field.value || "none"}
                          onValueChange={(v) =>
                            field.onChange(v === "none" ? null : v)
                          }
                        >
                          <SelectTrigger id="group-task" className="min-h-11">
                            <SelectValue placeholder="Choisir" />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="none">Non précisée</SelectItem>
                            {(tasks.data || []).map((t) => (
                              <SelectItem key={t.id} value={t.id}>
                                {t.name}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      )}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="group-policy">Assemblage</Label>
                    <Controller
                      control={form.control}
                      name="assembly_policy"
                      render={({ field }) => (
                        <Select
                          value={field.value}
                          onValueChange={(value) => {
                            if (value) field.onChange(value);
                          }}
                        >
                          <SelectTrigger id="group-policy" className="min-h-11">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="KEEP_TOGETHER">
                              Garder les questions ensemble
                            </SelectItem>
                            <SelectItem value="MAY_SPLIT">
                              Répartition autorisée
                            </SelectItem>
                            <SelectItem value="UNKNOWN">Non précisé</SelectItem>
                          </SelectContent>
                        </Select>
                      )}
                    />
                  </div>
                </div>
              </CardContent>
            </Card>
            {(["stimuli", "questions"] as const).map((kind) => (
              <Card key={kind} className="rounded-2xl shadow-none">
                <CardHeader>
                  <CardTitle className="text-lg">
                    {kind === "stimuli"
                      ? "Documents partagés"
                      : "Questions du groupe"}
                  </CardTitle>
                  <CardDescription>
                    Réorganisez les éléments et choisissez explicitement les
                    versions utilisées dans l’activité.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  {values[kind].length === 0 && (
                    <p className="text-sm text-muted-foreground">
                      {kind === "stimuli"
                        ? "Aucun document associé."
                        : "Ajoutez une première question."}
                    </p>
                  )}
                  {values[kind].map((member, index) => {
                    const id =
                      "stimulus_id" in member
                        ? member.stimulus_id
                        : member.question_id;
                    return (
                      <div
                        key={id}
                        className="space-y-3 rounded-xl bg-muted/30 p-4"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div className="space-y-2">
                            <Badge variant="secondary">
                              {kind === "stimuli" ? "Document" : "Question"}{" "}
                              {index + 1}
                            </Badge>
                            <p className="text-sm font-medium">
                              {labels[id] || id}
                            </p>
                          </div>
                          <div className="flex shrink-0">
                            <Button
                              size="icon"
                              variant="ghost"
                              className="min-h-11 min-w-11"
                              aria-label={`Monter ${kind === "stimuli" ? "le document" : "la question"} ${index + 1}`}
                              disabled={index === 0}
                              onClick={() => move(kind, index, index - 1)}
                            >
                              <ArrowUp className="size-4" />
                            </Button>
                            <Button
                              size="icon"
                              variant="ghost"
                              className="min-h-11 min-w-11"
                              aria-label={`Descendre ${kind === "stimuli" ? "le document" : "la question"} ${index + 1}`}
                              disabled={index === values[kind].length - 1}
                              onClick={() => move(kind, index, index + 1)}
                            >
                              <ArrowDown className="size-4" />
                            </Button>
                            <Button
                              size="icon"
                              variant="ghost"
                              className="min-h-11 min-w-11"
                              aria-label={`Retirer ${kind === "stimuli" ? "le document" : "la question"} ${index + 1}`}
                              onClick={() =>
                                kind === "stimuli"
                                  ? setDocuments(
                                      values.stimuli.filter(
                                        (_, i) => i !== index,
                                      ),
                                    )
                                  : setQuestions(
                                      values.questions.filter(
                                        (_, i) => i !== index,
                                      ),
                                    )
                              }
                            >
                              <Trash2 className="size-4" />
                            </Button>
                          </div>
                        </div>
                        <div className="flex flex-wrap items-end gap-3">
                          <div className="w-28 space-y-2">
                            <Label htmlFor={`version-${id}`}>
                              Version utilisée
                            </Label>
                            <Input
                              id={`version-${id}`}
                              className="min-h-11"
                              type="number"
                              min={1}
                              value={member.version}
                              onChange={(e) => {
                                const version = Number(e.target.value);
                                if (kind === "stimuli")
                                  setDocuments(
                                    values.stimuli.map((s, i) =>
                                      i === index ? { ...s, version } : s,
                                    ),
                                  );
                                else
                                  setQuestions(
                                    values.questions.map((s, i) =>
                                      i === index ? { ...s, version } : s,
                                    ),
                                  );
                              }}
                            />
                          </div>
                          <Button
                            type="button"
                            variant="outline"
                            className="min-h-11"
                            disabled={busy}
                            onClick={() => void refreshMember(kind, index)}
                          >
                            Utiliser la version actuelle
                          </Button>
                          {kind === "stimuli" ? (
                            <Button
                              type="button"
                              variant="ghost"
                              className="min-h-11"
                              onClick={() => setDocumentId(id)}
                            >
                              Modifier le document actuel
                            </Button>
                          ) : (
                            <Button
                              variant="ghost"
                              className="min-h-11"
                              asChild
                            >
                              <Link to={`/admin/questions/${id}?tab=editor`}>
                                Modifier la question actuelle
                              </Link>
                            </Button>
                          )}
                        </div>
                        {kind === "stimuli" && (
                          <div className="space-y-2">
                            <Label htmlFor={`label-${id}`}>
                              Repère affiché au candidat (facultatif)
                            </Label>
                            <Input
                              id={`label-${id}`}
                              className="min-h-11"
                              value={
                                (member as GroupWrite["stimuli"][number])
                                  .display_label || ""
                              }
                              onChange={(e) =>
                                setDocuments(
                                  values.stimuli.map((s, i) =>
                                    i === index
                                      ? {
                                          ...s,
                                          display_label: e.target.value || null,
                                        }
                                      : s,
                                  ),
                                )
                              }
                            />
                          </div>
                        )}
                      </div>
                    );
                  })}
                </CardContent>
                <CardFooter>
                  <Button
                    type="button"
                    variant="outline"
                    className="min-h-11"
                    disabled={
                      busy ||
                      values[kind].length >= (kind === "stimuli" ? 16 : 100)
                    }
                    onClick={() =>
                      setPicker(kind === "stimuli" ? "document" : "question")
                    }
                  >
                    <Plus className="size-4" />
                    {kind === "stimuli"
                      ? "Ajouter un document"
                      : "Ajouter une question"}
                  </Button>
                </CardFooter>
              </Card>
            ))}
          </TabsContent>
          <TabsContent value="preview" className="space-y-4 pt-4">
            {form.formState.isDirty && (
              <Alert>
                <AlertTitle>Modifications non enregistrées</AlertTitle>
                <AlertDescription>
                  L’aperçu correspond à la version enregistrée. Enregistrez le
                  groupe pour voir vos changements.
                </AlertDescription>
              </Alert>
            )}
            {previewVersion && (
              <Button
                variant="outline"
                className="min-h-11"
                onClick={() => setPreviewVersion(undefined)}
              >
                Revenir à l’aperçu actuel
              </Button>
            )}
            {original && (
              <GroupPreview
                id={original.group_id}
                version={previewVersion || original.version}
              />
            )}
          </TabsContent>
          <TabsContent value="history" className="space-y-4 pt-4">
            {history.isPending ? (
              <Skeleton className="h-40" />
            ) : history.isError ? (
              <BankError
                error={history.error}
                onRetry={() => void history.refetch()}
              />
            ) : (
              history.data && (
                <>
                  {history.data.items.map((row) => (
                    <Card key={row.id} className="shadow-none">
                      <CardHeader>
                        <CardTitle className="text-base">
                          Version {row.version}
                        </CardTitle>
                        <CardDescription>
                          {row.snapshot.questions.length} question(s) ·{" "}
                          {row.snapshot.stimuli.length} document(s)
                        </CardDescription>
                      </CardHeader>
                      <CardFooter>
                        <Button
                          variant="outline"
                          className="min-h-11"
                          onClick={() => {
                            setPreviewVersion(row.version);
                            setTab("preview");
                          }}
                        >
                          Aperçu de cette version
                        </Button>
                      </CardFooter>
                    </Card>
                  ))}
                  <BankPagination
                    page={historyPage}
                    total={history.data.total}
                    pageSize={10}
                    onChange={setHistoryPage}
                  />
                </>
              )
            )}
          </TabsContent>
        </Tabs>
        {picker === "document" && (
          <EntityPicker
            kind="document"
            open
            onOpenChange={(v) => {
              if (!v) setPicker(undefined);
            }}
            modality={values.modality}
            selected={values.stimuli.map((s) => s.stimulus_id)}
            onSelect={addDocument}
          />
        )}
        {picker === "question" && (
          <EntityPicker
            kind="question"
            open
            onOpenChange={(v) => {
              if (!v) setPicker(undefined);
            }}
            modality={values.modality}
            selected={values.questions.map((s) => s.question_id)}
            onSelect={(q) => void addQuestion(q)}
          />
        )}
        <DocumentEditor
          id={documentId}
          open={Boolean(documentId)}
          onOpenChange={(v) => {
            if (!v) setDocumentId(undefined);
          }}
          onSaved={(doc) =>
            setNotice(
              `Le document est enregistré en version ${doc.version}. Cliquez sur « Utiliser la version actuelle » pour l’appliquer à ce groupe.`,
            )
          }
        />
      </div>
    </AdminLayout>
  );
}
