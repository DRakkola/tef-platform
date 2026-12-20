import { AudioPlayer } from "@/components/common/AudioPlayer";
import { Fragment, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Controller, useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  ArrowLeft,
  FileText,
  Headphones,
  Loader2,
  LockKeyhole,
  Plus,
  Search,
  Volume2,
  X,
} from "lucide-react";
import { useDebounce } from "@/hooks/useDebounce";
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { getDocument, listDocuments } from "../questions/bank/api";
import { BankError, BankPagination } from "../questions/bank/BankFeedback";
import { safeMediaUrl } from "../questions/bank/mediaSafety";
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
import { AttachListeningAudio } from "./AttachListeningAudio";
import { TranscriptRemovalAction } from "./TranscriptRemovalAction";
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

export function NewTranscript({ onCreated }: { onCreated: (id: string) => void }) {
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
          <Plus aria-hidden="true" /> Nouveau transcript
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90dvh] overflow-y-auto rounded-2xl sm:max-w-2xl">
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
              type="button"
              variant="outline"
              className="min-h-11"
              onClick={() => setOpen(false)}
              disabled={create.isPending}
            >
              Annuler
            </Button>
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

function TranscriptEditor({
  id,
  title,
  view,
  onViewChange,
  onRemoved,
}: {
  id: string;
  title?: string;
  view: "transcript" | "audio";
  onViewChange: (view: "transcript" | "audio") => void;
  onRemoved: (audioCleanupFailures: number) => void;
}) {
  const client = useQueryClient();
  const transcript = useQuery({
    queryKey: ["listening-transcript", id],
    queryFn: () => api.getTranscript(id),
    staleTime: Infinity,
  });
  const [jobId, setJobId] = useState<string>();
  const [notice, setNotice] = useState("");
  const [audioNotice, setAudioNotice] = useState("");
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
  const attachedAsset = transcript.data?.audio_media_asset_id;
  const attachedPreview = useQuery({
    queryKey: ["listening-audio-preview", attachedAsset],
    queryFn: () => getMediaPresignedUrl(attachedAsset!, 300),
    enabled: view === "audio" && Boolean(attachedAsset),
    staleTime: 120_000,
    refetchInterval: 240_000,
  });
  const previewAsset =
    (job.data?.status === "succeeded" || transcriptionJob) &&
    job.data?.media_asset_id !== attachedAsset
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
      setAudioNotice("");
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
  const questionCount = transcript.data.linked_question_count;
  const hasAudio =
    Boolean(attachedAsset || transcript.data.attached_job_id) || transcript.data.uploaded_audio;
  return (
    <Card className="min-w-0 gap-0 rounded-2xl border-border bg-card py-0 shadow-none">
      <CardHeader className="gap-3 px-4 py-5 sm:px-6">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="outline" className="gap-1">
            <LockKeyhole aria-hidden="true" /> Privé
          </Badge>
          <Badge variant={hasAudio ? "secondary" : "outline"}>
            {hasAudio ? "Audio joint" : "Audio à préparer"}
          </Badge>
        </div>
        <CardTitle className="break-words text-h3">
          {title || "Support d’écoute"}
        </CardTitle>
        <CardDescription className="flex flex-wrap gap-x-3 gap-y-1">
          <span>{savedTurns.length ? "Dialogue" : "Monologue"}</span>
          <span>Version {transcript.data.version}</span>
          <span>
            {questionCount}{" "}
            {questionCount === 1 ? "question liée" : "questions liées"}
          </span>
        </CardDescription>
      </CardHeader>
      <CardContent className="p-0">
        {!transcript.data.supported && (
          <Alert className="mx-4 mb-4 w-auto sm:mx-6">
            <AlertTitle>Format de document non pris en charge</AlertTitle>
            <AlertDescription>
              L’éditeur de document reste disponible pour les supports à
              plusieurs extraits, de plus de six intervenants ou de plus de 40
              répliques.
            </AlertDescription>
          </Alert>
        )}
        <Tabs
          value={view}
          onValueChange={(value) =>
            onViewChange(value === "audio" ? "audio" : "transcript")
          }
        >
          <div className="border-y border-border bg-surface-muted px-4 py-2 sm:px-6">
            <TabsList
              className="grid h-auto w-full max-w-sm grid-cols-2"
              aria-label="Édition du support"
            >
              <TabsTrigger value="transcript" className="min-h-11 gap-2">
                <FileText aria-hidden="true" /> Transcript
              </TabsTrigger>
              <TabsTrigger value="audio" className="min-h-11 gap-2">
                <Volume2 aria-hidden="true" /> Audio
              </TabsTrigger>
            </TabsList>
          </div>
          <TabsContent
            value="transcript"
            className="space-y-4 px-4 py-5 sm:px-6"
          >
            <form
              id="save-listening-transcript"
              className="space-y-4"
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
                  disabled={!transcript.data.supported || busy}
                />
              ) : (
                <>
                  <Label htmlFor="listening-transcript">Transcript privé</Label>
                  <Textarea
                    id="listening-transcript"
                    aria-invalid={Boolean(form.formState.errors.transcript)}
                    aria-describedby={
                      form.formState.errors.transcript
                        ? "listening-transcript-error"
                        : undefined
                    }
                    className="min-h-72 bg-background leading-7"
                    disabled={!transcript.data.supported || busy}
                    {...form.register("transcript")}
                  />
                  {form.formState.errors.transcript && (
                    <p
                      id="listening-transcript-error"
                      role="alert"
                      className="text-sm text-destructive"
                    >
                      {form.formState.errors.transcript.message}
                    </p>
                  )}
                </>
              )}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-muted-foreground" role="status">
                  {dirty
                    ? "Modifications non enregistrées"
                    : "Transcript enregistré"}
                </p>
                <Button
                  type="submit"
                  className="min-h-11"
                  disabled={!dirty || busy || !transcript.data.supported}
                >
                  {save.isPending && (
                    <Loader2
                      aria-hidden="true"
                      className="motion-safe:animate-spin"
                    />
                  )}
                  Enregistrer le transcript
                </Button>
              </div>
            </form>
            {notice && (
              <Alert role="status">
                <AlertTitle>Document enregistré</AlertTitle>
                <AlertDescription>{notice}</AlertDescription>
              </Alert>
            )}
            {save.isError && <BankError error={save.error} />}
          </TabsContent>
          <TabsContent value="audio" className="space-y-5 px-4 py-5 sm:px-6">
            <section aria-labelledby="attached-audio-heading" className="space-y-3 rounded-2xl border bg-surface-muted p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h3 id="attached-audio-heading" className="text-base font-semibold">Enregistrement du transcript</h3>
                <AttachListeningAudio
                  stimulusId={id}
                  title={title || "Support d’écoute"}
                  version={transcript.data.version}
                  hasAudio={hasAudio}
                  disabled={busy || dirty || !transcript.data.supported || !transcript.data.transcript.trim()}
                  onAttached={() => {
                    setAudioNotice("Audio joint au transcript.");
                    refresh();
                    void client.invalidateQueries({ queryKey: ["admin-media-assets"] });
                  }}
                  onReload={() => void transcript.refetch()}
                />
              </div>
              {audioNotice && <p role="status" className="text-sm font-medium">{audioNotice}</p>}
              {!hasAudio && !audioNotice && <p className="text-sm text-muted-foreground">Aucun enregistrement joint.</p>}
              {attachedAsset && attachedPreview.isPending && <Skeleton className="h-12" aria-label="Chargement de l’audio joint" />}
              {attachedPreview.isError && (
                <BankError error={attachedPreview.error} onRetry={() => void attachedPreview.refetch()} />
              )}
              {attachedPreview.data && (
                <AudioPlayer
                  variant="inline"
                  key={attachedAsset}
                  src={attachedPreview.data.url}
                  title={isAttached && !transcriptionJob ? "Aperçu de l’audio généré" : "Écouter l’audio joint"}
                />
              )}
            </section>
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
                Les réglages aléatoires sont choisis à chaque génération.
              </p>
              {speakers.length ? (
                <Accordion type="multiple" defaultValue={speakers.slice(0, 1)}>
                  {speakers.map((speaker) => (
                    <AccordionItem key={speaker} value={speaker}>
                      <AccordionTrigger className="min-h-11 break-words">
                        {speaker}
                      </AccordionTrigger>
                      <AccordionContent>
                        <ListeningAudioProfileFields
                          value={
                            speakerOptions.get(speaker) ?? defaultAudioOptions
                          }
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

            {generationAvailable ? (
              <p className="text-sm text-muted-foreground">
                La génération utilise le quota Gemini du projet et peut
                entraîner des frais. L’audio est joint aux questions en
                brouillon. Écoutez le résultat avant publication.
              </p>
            ) : (
              <Alert>
                <AlertTitle>Génération audio indisponible</AlertTitle>
                <AlertDescription>
                  {transcript.data.generation_available
                    ? "Le modèle Gemini configuré ne prend pas en charge les profils de voix."
                    : "Configurez la connexion Gemini sur le serveur pour générer l’audio."}
                </AlertDescription>
              </Alert>
            )}
            {dirty && (
              <Alert>
                <AlertTitle>Modifications non enregistrées</AlertTitle>
                <AlertDescription>
                  Enregistrez le transcript avant de joindre un fichier ou de générer un audio.
                  <Button
                    type="button"
                    variant="outline"
                    className="mt-2 min-h-11"
                    onClick={() => onViewChange("transcript")}
                  >
                    Revenir au transcript
                  </Button>
                </AlertDescription>
              </Alert>
            )}
            <Button
              className="min-h-11"
              disabled={
                busy ||
                dirty ||
                !transcript.data.supported ||
                !generationAvailable
              }
              onClick={form.handleSubmit((values) => generate.mutate(values))}
            >
              {busy ? (
                <Loader2
                  aria-hidden="true"
                  className="motion-safe:animate-spin"
                />
              ) : (
                <Volume2 aria-hidden="true" />
              )}
              Générer l’audio
            </Button>
            {generate.isError && <BankError error={generate.error} />}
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
                className="space-y-3 rounded-2xl border bg-surface-muted p-4"
              >
                <Badge
                  role="status"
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
                        <AccordionTrigger className="min-h-11 break-words">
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
                      Cet audio correspond à une version antérieure. Il ne peut
                      pas remplacer l’audio du transcript actuel.
                    </p>
                  )}
                {preview.isPending && previewAsset && (
                  <Skeleton className="h-12" />
                )}
                {preview.isError && (
                  <BankError
                    error={preview.error}
                    onRetry={() => void preview.refetch()}
                  />
                )}
                {preview.data && (
                  <AudioPlayer
                    variant="inline"
                    src={preview.data.url}
                    title={
                      transcriptionJob
                        ? "Aperçu de l’audio importé"
                        : "Aperçu de l’audio généré"
                    }
                  />
                )}
                {transcriptionJob &&
                  ["failed", "cancelled"].includes(job.data.status) && (
                    <Button asChild variant="outline" className="min-h-11">
                      <Link to="/admin/services">Ouvrir les tâches IA</Link>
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
          </TabsContent>
        </Tabs>
      </CardContent>
      <CardFooter className="flex flex-wrap gap-2 border-t px-4 py-2 sm:px-6">
        <Button asChild variant="ghost" className="min-h-11">
          <Link to={`/admin/questions/documents/${id}`}>
            Ouvrir le document partagé
          </Link>
        </Button>
        <Button asChild variant="ghost" className="min-h-11">
          <Link to="/admin/questions/groups">Gérer les groupes</Link>
        </Button>
        <TranscriptRemovalAction
          id={id}
          onRemoved={onRemoved}
          disabled={busy}
        />
      </CardFooter>
    </Card>
  );
}

export function ListeningTranscriptsPanel() {
  const [params, setParams] = useSearchParams();
  const selected = params.get("stimulus");
  const view = params.get("view") === "audio" ? "audio" : "transcript";
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [previewId, setPreviewId] = useState<string | null>(null);
  const [removalNotice, setRemovalNotice] = useState<string>();
  const searchTerm = useDebounce(search.trim());
  const client = useQueryClient();
  const documents = useQuery({
    queryKey: ["listening-documents", searchTerm, page],
    queryFn: () =>
      listDocuments({ modality: "listening", search: searchTerm, page }),
  });
  const select = (
    id: string | null,
    nextView: "transcript" | "audio" = "transcript",
  ) =>
    setParams((previous) => {
      const next = new URLSearchParams(previous);
      next.set("tab", "listening");
      if (id) next.set("stimulus", id);
      else next.delete("stimulus");
      if (nextView === "audio") next.set("view", "audio");
      else next.delete("view");
      return next;
    });
  const updateSearch = (value: string) => {
    setSearch(value);
    setPage(1);
    setPreviewId(null);
  };
  const previewDocument = documents.data?.items.find(
    ({ id }) => id === previewId,
  );
  const previewAsset = previewDocument?.audio_media_asset_id;
  const audioPreview = useQuery({
    queryKey: ["listening-audio-preview", previewAsset],
    queryFn: () => getMediaPresignedUrl(previewAsset!, 300),
    enabled: Boolean(!selected && previewAsset),
    staleTime: 120_000,
  });
  const previewUrl = previewAsset
    ? audioPreview.data?.url
    : previewDocument?.media_url;
  const listedDocument = documents.data?.items.find(
    ({ id }) => id === selected,
  );
  const selectedDocument = useQuery({
    queryKey: ["listening-document-title", selected],
    queryFn: () => getDocument(selected!),
    enabled: Boolean(selected && !listedDocument && !documents.isPending),
    staleTime: 60_000,
  });
  const total = documents.data?.total;
  return (
    <div className="space-y-5">
      <Card
        className={`rounded-2xl border-border bg-card shadow-none lg:flex lg:items-center lg:justify-between ${selected ? "hidden" : ""}`}
      >
        <CardHeader className="flex flex-row items-start gap-3 px-4 py-5 sm:px-6">
          <div className="grid size-11 shrink-0 place-items-center rounded-xl bg-accent text-primary-text">
            <Headphones aria-hidden="true" className="size-5" />
          </div>
          <div className="min-w-0 space-y-1">
            <CardTitle className="text-h3">Transcripts d’écoute</CardTitle>
            <CardDescription>
              Préparez les textes et les enregistrements de compréhension orale.
            </CardDescription>
          </div>
        </CardHeader>
        <CardFooter className="grid gap-2 px-4 pb-4 sm:flex sm:flex-wrap sm:px-6 lg:shrink-0 lg:py-4">
          <UploadListeningAudio
            onQueued={(job) => {
              client.setQueryData(["listening-audio-job", job.id], job);
              void client.invalidateQueries({
                queryKey: ["listening-documents"],
              });
              void client.invalidateQueries({ queryKey: ["admin-ai-jobs"] });
              updateSearch("");
              select(job.stimulus_id, "audio");
            }}
          />
          <NewTranscript
            onCreated={(id) => {
              void client.invalidateQueries({
                queryKey: ["listening-documents"],
              });
              updateSearch("");
              select(id);
            }}
          />
        </CardFooter>
      </Card>
      {!selected && removalNotice && (
        <Alert role="status">
          <AlertTitle>Transcript supprimé</AlertTitle>
          <AlertDescription>{removalNotice}</AlertDescription>
        </Alert>
      )}
      {selected ? (
        <section className="mx-auto max-w-4xl space-y-3">
          <Button
            type="button"
            variant="ghost"
            className="min-h-11"
            onClick={() => select(null)}
          >
            <ArrowLeft aria-hidden="true" /> Retour aux documents
          </Button>
          <TranscriptEditor
            key={selected}
            id={selected}
            title={listedDocument?.title ?? selectedDocument.data?.title}
            view={view}
            onViewChange={(nextView) => select(selected, nextView)}
            onRemoved={(failures) => {
              setRemovalNotice(
                failures
                  ? "Les questions sont archivées. Certains fichiers restent dans la bibliothèque de médias."
                  : "Le transcript a été retiré de la liste et ses questions ont été archivées.",
              );
              setPage(1);
              void client.invalidateQueries({
                queryKey: ["listening-documents"],
              });
              void client.invalidateQueries({ queryKey: ["question-bank"] });
              void client.invalidateQueries({
                queryKey: ["admin-media-assets"],
              });
              select(null);
            }}
          />
        </section>
      ) : (
        <Card className="min-w-0 rounded-2xl shadow-none">
          <CardHeader className="gap-3 px-4 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
            <div className="space-y-1">
              <CardTitle className="text-h4">Documents</CardTitle>
              {total !== undefined && (
                <CardDescription aria-live="polite">
                  {total}{" "}
                  {searchTerm
                    ? total === 1
                      ? "résultat"
                      : "résultats"
                    : total === 1
                      ? "support d’écoute"
                      : "supports d’écoute"}
                </CardDescription>
              )}
            </div>
            <div className="relative w-full sm:max-w-xs">
              <Label htmlFor="listening-search" className="sr-only">
                Rechercher un document
              </Label>
              <Search
                aria-hidden="true"
                className="pointer-events-none absolute inset-y-0 left-3 my-auto size-4 text-muted-foreground"
              />
              <Input
                id="listening-search"
                type="search"
                name="search"
                autoComplete="off"
                className="h-11 bg-background pr-10 pl-9 [&::-webkit-search-cancel-button]:hidden"
                placeholder="Rechercher un titre…"
                value={search}
                onChange={(event) => updateSearch(event.target.value)}
              />
              {search && (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label="Effacer la recherche"
                  className="absolute top-0 right-0 size-11"
                  onClick={() => updateSearch("")}
                >
                  <X aria-hidden="true" />
                </Button>
              )}
            </div>
          </CardHeader>
          <CardContent className="p-0">
            {documents.isPending ? (
              <div
                className="grid gap-2 px-4 pb-4 sm:px-6"
                aria-label="Chargement des documents"
              >
                {Array.from({ length: 4 }, (_, index) => (
                  <Skeleton key={index} className="h-14 rounded-lg" />
                ))}
              </div>
            ) : documents.isError ? (
              <div className="px-4 pb-4 sm:px-6">
                <BankError
                  error={documents.error}
                  onRetry={() => void documents.refetch()}
                />
              </div>
            ) : documents.data.items.length ? (
              <Table aria-label="Transcripts d’écoute" className="table-fixed">
                <TableHeader className="border-t bg-surface-muted">
                  <TableRow>
                    <TableHead scope="col" className="pl-4 sm:pl-6">
                      Transcript
                    </TableHead>
                    <TableHead
                      scope="col"
                      className="w-18 px-1.5 sm:w-36 sm:px-2"
                    >
                      Audio
                    </TableHead>
                    <TableHead
                      scope="col"
                      className="w-16 px-1 text-center text-xs sm:w-28 sm:text-sm"
                    >
                      Questions
                    </TableHead>
                    <TableHead
                      scope="col"
                      className="w-11 px-1 text-center sm:w-24 sm:pr-6 sm:text-right"
                    >
                      <span className="hidden sm:inline">Version</span>
                      <abbr title="Version" className="sm:hidden">
                        V.
                      </abbr>
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {documents.data.items.map((document) => {
                    const canPreview = Boolean(
                      document.audio_media_asset_id ||
                        (document.media_url &&
                          safeMediaUrl(document.media_url)),
                    );
                    const expanded = previewId === document.id;
                    const href = new URLSearchParams(params);
                    href.set("tab", "listening");
                    href.set("stimulus", document.id);
                    href.delete("view");
                    return (
                      <Fragment key={document.id}>
                        <TableRow>
                          <TableCell className="px-2 py-1.5 whitespace-normal sm:px-5">
                            <Button
                              asChild
                              variant="ghost"
                              className="h-auto min-h-11 w-full justify-start gap-2 px-2 text-left whitespace-normal hover:bg-accent hover:text-primary-text"
                            >
                              <Link
                                to={`?${href}`}
                                onClick={() => setPreviewId(null)}
                              >
                                <FileText
                                  aria-hidden="true"
                                  className="hidden shrink-0 text-muted-foreground sm:block"
                                />
                                <span className="min-w-0 break-words font-semibold">
                                  {document.title}
                                </span>
                              </Link>
                            </Button>
                          </TableCell>
                          <TableCell className="px-1 sm:px-2">
                            {canPreview ? (
                              <Button
                                type="button"
                                variant="outline"
                                className="min-h-11 min-w-11 gap-1.5 px-2 sm:px-3"
                                aria-expanded={expanded}
                                aria-label={`${expanded ? "Fermer le lecteur" : "Écouter"} · ${document.title}`}
                                onClick={() =>
                                  setPreviewId(expanded ? null : document.id)
                                }
                              >
                                {expanded ? (
                                  <X aria-hidden="true" />
                                ) : (
                                  <Volume2 aria-hidden="true" />
                                )}
                                <span className="hidden sm:inline">
                                  {expanded ? "Fermer" : "Écouter"}
                                </span>
                              </Button>
                            ) : (
                              <Badge variant="outline">À préparer</Badge>
                            )}
                          </TableCell>
                          <TableCell className="text-center tabular-nums">
                            {document.linked_question_count ?? "—"}
                          </TableCell>
                          <TableCell className="px-1 text-center tabular-nums sm:pr-6 sm:text-right">
                            {document.version}
                          </TableCell>
                        </TableRow>
                        {expanded && (
                          <TableRow className="bg-surface-muted">
                            <TableCell
                              colSpan={4}
                              className="px-4 py-3 sm:px-6"
                            >
                              {previewAsset && audioPreview.isPending ? (
                                <Skeleton
                                  className="h-12 max-w-lg"
                                  aria-label="Chargement de l’audio"
                                />
                              ) : audioPreview.isError ? (
                                <BankError
                                  error={audioPreview.error}
                                  onRetry={() => void audioPreview.refetch()}
                                />
                              ) : previewUrl && safeMediaUrl(previewUrl) ? (
                                <AudioPlayer
                                  variant="inline"
                                  src={previewUrl}
                                  title={`Audio · ${document.title}`}
                                />
                              ) : (
                                <span
                                  role="status"
                                  className="text-sm text-muted-foreground"
                                >
                                  L’enregistrement est indisponible.
                                </span>
                              )}
                            </TableCell>
                          </TableRow>
                        )}
                      </Fragment>
                    );
                  })}
                </TableBody>
              </Table>
            ) : (
              <Alert className="mx-4 mb-4 w-auto sm:mx-6">
                <AlertTitle>
                  {searchTerm ? "Aucun résultat" : "Aucun support d’écoute"}
                </AlertTitle>
                <AlertDescription>
                  {searchTerm
                    ? "Essayez un autre titre ou effacez la recherche."
                    : "Créez un transcript ou importez un enregistrement."}
                </AlertDescription>
              </Alert>
            )}
          </CardContent>
          {total !== undefined && total > 15 && (
            <CardFooter className="border-t px-4 py-3 sm:px-6">
              <BankPagination
                page={page}
                total={total}
                onChange={(nextPage) => {
                  setPreviewId(null);
                  setPage(nextPage);
                }}
              />
            </CardFooter>
          )}
        </Card>
      )}
    </div>
  );
}
