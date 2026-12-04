import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Controller, useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Loader2, Plus, Volume2 } from "lucide-react";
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
  Dialog,
  DialogTrigger,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { listDocuments } from "../questions/bank/api";
import { BankError, BankPagination } from "../questions/bank/BankFeedback";
import { getMediaPresignedUrl } from "../api";
import * as api from "./listeningApi";
import {
  audioOptionsSchema,
  defaultAudioOptions,
  type AudioOptions,
} from "./listeningAudioOptions";
import {
  ListeningAudioProfileFields,
  ListeningAudioProfileSummary,
} from "./ListeningAudioProfileFields";
import { UploadListeningAudio } from "./UploadListeningAudio";
import { ListeningDialogueField } from "./ListeningDialogueField";
import {
  assignDialogueTurnIds,
  formatDialogue,
  parseDialogue,
  transcriptFields,
  validateTranscript,
  type DialogueTurn,
} from "./listeningTranscript";

const createSchema = transcriptFields
  .extend({ title: z.string().trim().min(1, "Donnez un titre.").max(255) })
  .transform(validateTranscript);
const editorSchema = transcriptFields
  .extend({ generation: audioOptionsSchema })
  .transform(validateTranscript);
const statuses = {
  queued: "En attente",
  running: "Génération en cours",
  succeeded: "Audio prêt à écouter",
  failed: "Échec de la génération",
  cancelled: "Génération annulée",
};
const transcriptionStatuses = {
  queued: "Transcription en attente",
  running: "Transcription en cours",
  succeeded: "Transcript à vérifier",
  failed: "Échec de la transcription",
  cancelled: "Transcription annulée",
};

function NewTranscript({ onCreated }: { onCreated: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  const form = useForm<
    z.input<typeof createSchema>,
    unknown,
    z.output<typeof createSchema>
  >({
    resolver: zodResolver(createSchema),
    defaultValues: {
      title: "",
      format: "monologue",
      transcript: "",
      dialogue: "",
    },
  });
  const format = useWatch({ control: form.control, name: "format" });
  const create = useMutation({
    mutationFn: api.createTranscript,
    onSuccess: (row) => {
      setOpen(false);
      form.reset();
      onCreated(row.id);
    },
  });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button className="min-h-11">
          <Plus className="size-4" /> Nouveau transcript
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Nouveau support d’écoute</DialogTitle>
          <DialogDescription>
            Le titre reste éditorial. Le transcript sert à produire l’audio et
            reste privé pendant les réponses.
          </DialogDescription>
        </DialogHeader>
        <form
          className="space-y-4"
          onSubmit={form.handleSubmit(({ title, transcript, turns }) =>
            create.mutate(
              turns
                ? { title, turns: assignDialogueTurnIds(turns) }
                : { title, transcript },
            ),
          )}
        >
          <div className="space-y-2">
            <Label htmlFor="new-listening-title">Titre éditorial</Label>
            <Input id="new-listening-title" {...form.register("title")} />
            <span role="alert" className="text-sm text-destructive">
              {form.formState.errors.title?.message}
            </span>
          </div>
          <div className="space-y-2">
            <Label htmlFor="new-listening-format">Type de transcript</Label>
            <Select
              value={format}
              onValueChange={(value) => {
                if (value !== "dialogue" && value !== "monologue") return;
                form.setValue("format", value);
                form.clearErrors(["transcript", "dialogue"]);
              }}
              disabled={create.isPending}
            >
              <SelectTrigger id="new-listening-format" className="min-h-11">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="monologue">Monologue</SelectItem>
                <SelectItem value="dialogue">Dialogue</SelectItem>
              </SelectContent>
            </Select>
          </div>
          {format === "dialogue" ? (
            <ListeningDialogueField
              {...form.register("dialogue")}
              error={form.formState.errors.dialogue?.message}
              disabled={create.isPending}
            />
          ) : (
            <div className="space-y-2">
              <Label htmlFor="new-listening-transcript">Transcript</Label>
              <Textarea
                id="new-listening-transcript"
                className="min-h-64"
                {...form.register("transcript")}
              />
              <span role="alert" className="text-sm text-destructive">
                {form.formState.errors.transcript?.message}
              </span>
            </div>
          )}
          {create.isError && <BankError error={create.error} />}
          <DialogFooter>
            <Button
              type="submit"
              className="min-h-11"
              disabled={create.isPending}
            >
              {create.isPending && <Loader2 className="size-4 animate-spin" />}
              Créer le brouillon
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function TranscriptEditor({ id }: { id: string }) {
  const client = useQueryClient();
  const transcript = useQuery({
    queryKey: ["listening-transcript", id],
    queryFn: () => api.getTranscript(id),
    staleTime: Infinity,
  });
  const [jobId, setJobId] = useState<string>();
  const [notice, setNotice] = useState("");
  const [speakerOptions, setSpeakerOptions] = useState(
    () => new Map<string, AudioOptions>(),
  );
  const form = useForm<
    z.input<typeof editorSchema>,
    unknown,
    z.output<typeof editorSchema>
  >({
    resolver: zodResolver(editorSchema),
    defaultValues: {
      transcript: "",
      format: "monologue",
      dialogue: "",
      generation: defaultAudioOptions,
    },
  });
  useEffect(() => {
    if (transcript.data) {
      const turns = transcript.data.turns ?? [];
      form.reset({
        ...form.getValues(),
        format: turns.length ? "dialogue" : "monologue",
        transcript: transcript.data.transcript,
        dialogue: formatDialogue(turns),
      });
    }
  }, [transcript.data, form]);
  const job = useQuery({
    queryKey: ["listening-audio-job", jobId || transcript.data?.latest_job_id],
    queryFn: () => api.getAudioJob((jobId || transcript.data?.latest_job_id)!),
    enabled: Boolean(jobId || transcript.data?.latest_job_id),
    refetchInterval: (query) =>
      ["queued", "running"].includes(query.state.data?.status || "")
        ? 2000
        : false,
  });
  useEffect(() => {
    if (job.data?.status === "succeeded") {
      void client.invalidateQueries({ queryKey: ["listening-transcript", id] });
      void client.invalidateQueries({ queryKey: ["listening-documents"] });
      void client.invalidateQueries({ queryKey: ["question-bank"] });
    }
  }, [job.data?.id, job.data?.status, client, id]);
  const transcriptionJob = job.data?.operation === "transcription";
  const previewAsset =
    job.data?.status === "succeeded" || transcriptionJob
      ? job.data?.media_asset_id
      : undefined;
  const preview = useQuery({
    queryKey: ["listening-audio-preview", previewAsset],
    queryFn: async () =>
      z
        .object({ url: z.url() })
        .parse(await getMediaPresignedUrl(previewAsset!, 300)),
    enabled: Boolean(previewAsset),
    staleTime: 120_000,
    refetchInterval: 240_000,
  });
  const refresh = () => {
    void client.invalidateQueries({ queryKey: ["listening-transcript", id] });
    void client.invalidateQueries({ queryKey: ["listening-documents"] });
    void client.invalidateQueries({ queryKey: ["question-bank"] });
  };
  const save = useMutation({
    mutationFn: (text: string | DialogueTurn[]) =>
      api.saveTranscript(id, transcript.data!.version, text),
    onSuccess: () => {
      setNotice(
        transcript.data?.uploaded_audio
          ? "Transcript corrigé. L’enregistrement d’origine reste rattaché."
          : "Transcript enregistré dans une nouvelle version. L’audio doit être généré à partir de cette version.",
      );
      refresh();
    },
  });
  const savedTurns = transcript.data?.turns ?? [];
  const speakers = [...new Set(savedTurns.map((turn) => turn.speaker))];
  const generate = useMutation({
    mutationFn: (values: z.infer<typeof editorSchema>) =>
      api.generateAudio(id, {
        expected_version: transcript.data!.version,
        ...(speakers.length
          ? {
              speaker_options: speakers.map((speaker) => ({
                speaker,
                options: speakerOptions.get(speaker) ?? defaultAudioOptions,
              })),
            }
          : { options: values.generation }),
      }),
    onSuccess: (row) => {
      setNotice("");
      client.setQueryData(["listening-audio-job", row.id], row);
      setJobId(row.id);
      void client.invalidateQueries({ queryKey: ["admin-ai-jobs"] });
    },
  });
  const [editedTranscript, editedDialogue] = useWatch({
    control: form.control,
    name: ["transcript", "dialogue"],
  });
  const parsedDialogue = savedTurns.length
    ? parseDialogue(editedDialogue)
    : null;
  const dirty = parsedDialogue
    ? !("turns" in parsedDialogue) ||
      formatDialogue(parsedDialogue.turns) !== formatDialogue(savedTurns)
    : editedTranscript !== transcript.data?.transcript;
  const isAttached = Boolean(
    job.data && transcript.data?.attached_job_id === job.data.id,
  );
  const busy =
    save.isPending ||
    generate.isPending ||
    (Boolean(jobId || transcript.data?.latest_job_id) && job.isPending) ||
    ["queued", "running"].includes(job.data?.status || "");
  if (transcript.isPending)
    return <Skeleton className="h-96" aria-label="Chargement du transcript" />;
  if (transcript.isError)
    return (
      <BankError
        error={transcript.error}
        onRetry={() => void transcript.refetch()}
      />
    );
  const generationAvailable =
    transcript.data.generation_available &&
    transcript.data.profile_generation_available !== false;
  return (
    <Card className="rounded-xl shadow-none">
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          <Volume2 className="size-5" /> Transcript et audio{" "}
          <Badge variant="secondary">Version {transcript.data.version}</Badge>
        </CardTitle>
        <CardDescription>
          {transcript.data.linked_question_count} question(s) liée(s) à ce
          transcript. La génération rattache automatiquement l’audio aux
          questions et groupes en brouillon. Les tentatives existantes
          conservent leur version enregistrée.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        {!transcript.data.supported && (
          <Alert>
            <AlertTitle>Format de document non pris en charge</AlertTitle>
            <AlertDescription>
              Le générateur prend en charge un transcript, jusqu’à six
              intervenants et 40 répliques. Les documents à plusieurs extraits
              restent accessibles dans l’éditeur de document.
            </AlertDescription>
          </Alert>
        )}
        <form
          id="save-listening-transcript"
          className="space-y-2"
          onSubmit={form.handleSubmit((values) =>
            save.mutate(
              values.turns
                ? assignDialogueTurnIds(values.turns, savedTurns)
                : values.transcript,
            ),
          )}
        >
          {savedTurns.length ? (
            <ListeningDialogueField
              {...form.register("dialogue")}
              error={form.formState.errors.dialogue?.message}
              disabled={busy}
            />
          ) : (
            <>
              <Label htmlFor="listening-transcript">Transcript privé</Label>
              <Textarea
                id="listening-transcript"
                className="min-h-80 leading-7"
                disabled={!transcript.data.supported || busy}
                {...form.register("transcript")}
              />
              <span role="alert" className="text-sm text-destructive">
                {form.formState.errors.transcript?.message}
              </span>
            </>
          )}
          <p className="text-sm text-muted-foreground">
            Le transcript reste privé pendant l’exercice.
          </p>
          <Button
            type="submit"
            variant="outline"
            className="min-h-11"
            disabled={!dirty || busy || !transcript.data.supported}
          >
            Enregistrer le transcript
          </Button>
        </form>
        <fieldset
          className="min-w-0 space-y-4"
          disabled={busy || !transcript.data.supported}
        >
          <legend className="mb-2 text-base font-semibold">
            {speakers.length
              ? "Profils des intervenants"
              : "Profil de narration"}
          </legend>
          <p className="text-sm text-muted-foreground">
            Les options aléatoires sont tirées à chaque nouvelle génération.
          </p>
          {speakers.length ? (
            <Accordion type="multiple" defaultValue={speakers.slice(0, 1)}>
              {speakers.map((speaker) => (
                <AccordionItem key={speaker} value={speaker}>
                  <AccordionTrigger className="min-h-11 break-all">
                    {speaker}
                  </AccordionTrigger>
                  <AccordionContent>
                    <ListeningAudioProfileFields
                      value={speakerOptions.get(speaker) ?? defaultAudioOptions}
                      onChange={(options) =>
                        setSpeakerOptions((current) =>
                          new Map(current).set(speaker, options),
                        )
                      }
                      disabled={busy}
                    />
                  </AccordionContent>
                </AccordionItem>
              ))}
            </Accordion>
          ) : (
            <Controller
              control={form.control}
              name="generation"
              render={({ field }) => (
                <ListeningAudioProfileFields
                  value={field.value}
                  onChange={field.onChange}
                  disabled={busy || !transcript.data.supported}
                />
              )}
            />
          )}
        </fieldset>
        <Alert>
          <AlertTitle>
            {generationAvailable
              ? "Génération à partir du transcript enregistré"
              : "Génération audio indisponible"}
          </AlertTitle>
          <AlertDescription>
            {generationAvailable
              ? "La création de la voix et la génération audio utilisent le quota Gemini du projet et peuvent entraîner des frais. L’audio est rattaché automatiquement. Écoutez le résultat avant publication."
              : transcript.data.generation_available
                ? "Le modèle Gemini configuré ne prend pas en charge les profils de voix."
                : "La connexion Gemini doit être configurée par l’administrateur du serveur. Vous pouvez déjà enregistrer vos transcripts."}
          </AlertDescription>
        </Alert>
        {dirty && (
          <p className="text-sm text-muted-foreground">
            Enregistrez le transcript avant de générer son audio.
          </p>
        )}
        {notice && (
          <Alert>
            <AlertTitle>Document enregistré</AlertTitle>
            <AlertDescription>{notice}</AlertDescription>
          </Alert>
        )}
        {[save, generate].map(
          (mutation, index) =>
            mutation.isError && (
              <BankError key={index} error={mutation.error} />
            ),
        )}
        {job.isError && (
          <BankError error={job.error} onRetry={() => void job.refetch()} />
        )}
        {job.data && (
          <section
            aria-label={
              transcriptionJob
                ? "Résultat de transcription"
                : "Résultat de génération"
            }
            className="space-y-3 rounded-xl border bg-muted/30 p-4"
          >
            <Badge
              variant={
                job.data.status === "failed" ? "destructive" : "secondary"
              }
            >
              {
                (transcriptionJob ? transcriptionStatuses : statuses)[
                  job.data.status
                ]
              }
            </Badge>
            {job.data.profile && (
              <ListeningAudioProfileSummary profile={job.data.profile} />
            )}
            {!!job.data.speaker_profiles?.length && (
              <Accordion type="multiple">
                {job.data.speaker_profiles.map(({ speaker, profile }) => (
                  <AccordionItem key={speaker} value={speaker}>
                    <AccordionTrigger className="min-h-11 break-all">
                      {speaker}
                    </AccordionTrigger>
                    <AccordionContent>
                      <ListeningAudioProfileSummary profile={profile} />
                    </AccordionContent>
                  </AccordionItem>
                ))}
              </Accordion>
            )}
            {job.data.error_message && (
              <p role="alert" className="text-sm text-destructive">
                {job.data.error_message}
              </p>
            )}
            {!transcriptionJob &&
              job.data.status === "succeeded" &&
              !isAttached &&
              job.data.stimulus_version !== transcript.data.version && (
                <p className="text-sm text-muted-foreground">
                  Cet audio correspond à une version antérieure. Il ne peut pas
                  remplacer l’audio du transcript actuel.
                </p>
              )}
            {preview.isPending && previewAsset && <Skeleton className="h-12" />}
            {preview.isError && (
              <BankError
                error={preview.error}
                onRetry={() => void preview.refetch()}
              />
            )}
            {preview.data && (
              <audio
                controls
                preload="none"
                className="w-full"
                src={preview.data.url}
                aria-label={
                  transcriptionJob
                    ? "Aperçu de l’audio importé"
                    : "Aperçu de l’audio généré"
                }
              />
            )}
            {transcriptionJob &&
              ["failed", "cancelled"].includes(job.data.status) && (
                <Button asChild variant="outline" className="min-h-11">
                  <Link to="/admin/ai-jobs">Ouvrir les tâches IA</Link>
                </Button>
              )}
            {isAttached && (
              <Badge variant="secondary">
                {transcriptionJob
                  ? "Audio d’origine rattaché au document"
                  : "Audio rattaché automatiquement aux questions liées"}
              </Badge>
            )}
          </section>
        )}
      </CardContent>
      <CardFooter className="flex flex-wrap gap-3 border-t pt-5">
        <Button
          className="min-h-11"
          disabled={
            busy || dirty || !transcript.data.supported || !generationAvailable
          }
          onClick={form.handleSubmit((values) => generate.mutate(values))}
        >
          {busy && <Loader2 className="size-4 animate-spin" />}Générer l’audio
        </Button>
        <Button asChild variant="ghost" className="min-h-11">
          <Link to={`/admin/questions/documents/${id}`}>
            Ouvrir le document partagé
          </Link>
        </Button>
        <Button asChild variant="ghost" className="min-h-11">
          <Link to="/admin/questions/groups">Gérer les groupes</Link>
        </Button>
      </CardFooter>
    </Card>
  );
}

export function ListeningTranscriptsPanel() {
  const [params, setParams] = useSearchParams();
  const selected = params.get("stimulus");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const client = useQueryClient();
  const documents = useQuery({
    queryKey: ["listening-documents", search, page],
    queryFn: () => listDocuments({ modality: "listening", search, page }),
  });
  const select = (id: string) =>
    setParams((previous) => {
      const next = new URLSearchParams(previous);
      next.set("tab", "listening");
      next.set("stimulus", id);
      return next;
    });
  return (
    <div className="space-y-5">
      <Card className="rounded-xl border-primary/20 bg-card shadow-none">
        <CardHeader>
          <CardTitle>Transcripts d’écoute</CardTitle>
          <CardDescription>
            Générez un enregistrement à partir d’un transcript ou importez un
            audio pour créer un brouillon à vérifier.
          </CardDescription>
        </CardHeader>
        <CardFooter className="flex-wrap gap-3">
          <NewTranscript
            onCreated={(id) => {
              void client.invalidateQueries({
                queryKey: ["listening-documents"],
              });
              select(id);
            }}
          />
          <UploadListeningAudio
            onQueued={(job) => {
              client.setQueryData(["listening-audio-job", job.id], job);
              void client.invalidateQueries({
                queryKey: ["listening-documents"],
              });
              void client.invalidateQueries({ queryKey: ["admin-ai-jobs"] });
              select(job.stimulus_id);
            }}
          />
        </CardFooter>
      </Card>
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(240px,320px)_minmax(0,1fr)]">
        <Card className="rounded-xl shadow-none">
          <CardHeader>
            <CardTitle className="text-base">Documents d’écoute</CardTitle>
            <CardDescription>
              Sélectionnez un support pour préparer son audio.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <Label htmlFor="listening-search">Rechercher un document</Label>
            <Input
              id="listening-search"
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }}
            />
            {documents.isPending ? (
              <Skeleton className="h-48" />
            ) : documents.isError ? (
              <BankError
                error={documents.error}
                onRetry={() => void documents.refetch()}
              />
            ) : documents.data.items.length ? (
              documents.data.items.map((document) => (
                <Button
                  key={document.id}
                  variant={selected === document.id ? "secondary" : "ghost"}
                  className="h-auto min-h-11 w-full justify-start whitespace-normal text-left"
                  aria-pressed={selected === document.id}
                  onClick={() => select(document.id)}
                >
                  {document.title}
                </Button>
              ))
            ) : (
              <p className="text-sm text-muted-foreground">
                Aucun document d’écoute trouvé. Créez un transcript ou importez
                un audio à transcrire.
              </p>
            )}
          </CardContent>
          <CardFooter>
            {documents.data && (
              <BankPagination
                page={page}
                total={documents.data.total}
                onChange={setPage}
              />
            )}
          </CardFooter>
        </Card>
        {selected ? (
          <TranscriptEditor key={selected} id={selected} />
        ) : (
          <Alert>
            <AlertTitle>Sélectionnez un transcript</AlertTitle>
            <AlertDescription>
              Choisissez un document d’écoute ou créez un nouveau support pour
              commencer.
            </AlertDescription>
          </Alert>
        )}
      </div>
    </div>
  );
}
