import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm, useWatch } from "react-hook-form";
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

const transcriptText = z
  .string()
  .min(1, "Renseignez le transcript.")
  .max(12_000, "Limite de 12 000 caractères.")
  .refine((value) => value.trim().length > 0, "Renseignez le transcript.");
const createSchema = z.object({
  title: z.string().trim().min(1, "Donnez un titre.").max(255),
  transcript: transcriptText,
});
const editorSchema = z.object({
  transcript: transcriptText,
  voice: z.enum(["Kore", "Puck", "Charon", "Aoede"]),
  style: z.string().max(500),
});
const statuses = {
  queued: "En attente",
  running: "Génération en cours",
  succeeded: "Audio prêt à écouter",
  failed: "Échec de la génération",
};

function NewTranscript({ onCreated }: { onCreated: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  const form = useForm<z.infer<typeof createSchema>>({
    resolver: zodResolver(createSchema),
    defaultValues: { title: "", transcript: "" },
  });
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
          onSubmit={form.handleSubmit((values) => create.mutate(values))}
        >
          <div className="space-y-2">
            <Label htmlFor="new-listening-title">Titre éditorial</Label>
            <Input id="new-listening-title" {...form.register("title")} />
            <span role="alert" className="text-sm text-destructive">
              {form.formState.errors.title?.message}
            </span>
          </div>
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
  const form = useForm<z.infer<typeof editorSchema>>({
    resolver: zodResolver(editorSchema),
    defaultValues: {
      transcript: "",
      voice: "Kore",
      style:
        "Français standard de France, débit naturel, articulation claire, ton informatif.",
    },
  });
  useEffect(() => {
    if (transcript.data)
      form.reset({
        ...form.getValues(),
        transcript: transcript.data.transcript,
      });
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
  const preview = useQuery({
    queryKey: ["listening-audio-preview", job.data?.media_asset_id],
    queryFn: async () =>
      z
        .object({ url: z.url() })
        .parse(await getMediaPresignedUrl(job.data!.media_asset_id!, 300)),
    enabled: Boolean(
      job.data?.status === "succeeded" && job.data.media_asset_id,
    ),
    staleTime: 120_000,
    refetchInterval: 240_000,
  });
  const refresh = () => {
    void client.invalidateQueries({ queryKey: ["listening-transcript", id] });
    void client.invalidateQueries({ queryKey: ["listening-documents"] });
    void client.invalidateQueries({ queryKey: ["question-bank"] });
  };
  const save = useMutation({
    mutationFn: (text: string) =>
      api.saveTranscript(id, transcript.data!.version, text),
    onSuccess: () => {
      setNotice(
        "Transcript enregistré dans une nouvelle version. L’audio doit être généré à partir de cette version.",
      );
      refresh();
    },
  });
  const generate = useMutation({
    mutationFn: (values: z.infer<typeof editorSchema>) =>
      api.generateAudio(id, {
        expected_version: transcript.data!.version,
        voice: values.voice,
        style: values.style,
      }),
    onSuccess: (row) => {
      setNotice("");
      client.setQueryData(["listening-audio-job", row.id], row);
      setJobId(row.id);
    },
  });
  const editedTranscript = useWatch({
    control: form.control,
    name: "transcript",
  });
  const selectedVoice = useWatch({ control: form.control, name: "voice" });
  const dirty = editedTranscript !== transcript.data?.transcript;
  const isAttached = Boolean(
    job.data && transcript.data?.attached_job_id === job.data.id,
  );
  const busy =
    save.isPending ||
    generate.isPending ||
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
            <AlertTitle>Document à plusieurs éléments</AlertTitle>
            <AlertDescription>
              Pour conserver les différents tours de parole, modifiez ce support
              dans l’éditeur de document. La génération proposée ici concerne un
              narrateur.
            </AlertDescription>
          </Alert>
        )}
        <form
          id="save-listening-transcript"
          className="space-y-2"
          onSubmit={form.handleSubmit((values) =>
            save.mutate(values.transcript),
          )}
        >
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
          <p className="text-sm text-muted-foreground">
            Seul le transcript est lu dans l’audio. Les questions et leurs
            réponses restent séparées. Le transcript reste privé pendant les
            réponses.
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
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="listening-voice">Voix</Label>
            <Select
              value={selectedVoice}
              onValueChange={(value) => {
                const parsed = editorSchema.shape.voice.safeParse(value);
                if (parsed.success) form.setValue("voice", parsed.data);
              }}
              disabled={busy}
            >
              <SelectTrigger id="listening-voice" className="min-h-11 w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {["Kore", "Puck", "Charon", "Aoede"].map((voice) => (
                  <SelectItem key={voice} value={voice}>
                    {voice}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="listening-style">Indications de lecture</Label>
            <Input
              id="listening-style"
              disabled={busy}
              {...form.register("style")}
            />
            <span role="alert" className="text-sm text-destructive">
              {form.formState.errors.style?.message}
            </span>
          </div>
        </div>
        <Alert>
          <AlertTitle>
            {transcript.data.generation_available
              ? "Génération à partir du transcript enregistré"
              : "Génération audio indisponible"}
          </AlertTitle>
          <AlertDescription>
            {transcript.data.generation_available
              ? "La génération utilise le quota Gemini du projet et peut entraîner des frais. L’audio sera automatiquement rattaché aux questions liées. Écoutez le résultat avant publication."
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
            aria-label="Résultat de génération"
            className="space-y-3 rounded-xl border bg-muted/30 p-4"
          >
            <Badge
              variant={
                job.data.status === "failed" ? "destructive" : "secondary"
              }
            >
              {statuses[job.data.status]}
            </Badge>
            {job.data.error_message && (
              <p role="alert" className="text-sm text-destructive">
                {job.data.error_message}
              </p>
            )}
            {job.data.status === "succeeded" &&
              !isAttached &&
              job.data.stimulus_version !== transcript.data.version && (
                <p className="text-sm text-muted-foreground">
                  Cet audio correspond à une version antérieure. Il ne peut pas
                  remplacer l’audio du transcript actuel.
                </p>
              )}
            {preview.isPending && job.data.status === "succeeded" && (
              <Skeleton className="h-12" />
            )}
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
                aria-label="Aperçu de l’audio généré"
              />
            )}
            {isAttached && (
              <Badge variant="secondary">
                Audio rattaché automatiquement aux questions liées
              </Badge>
            )}
          </section>
        )}
      </CardContent>
      <CardFooter className="flex flex-wrap gap-3 border-t pt-5">
        <Button
          className="min-h-11"
          disabled={
            busy ||
            dirty ||
            !transcript.data.supported ||
            !transcript.data.generation_available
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
      <Card className="rounded-xl border-sky-200 bg-sky-50/50 shadow-none dark:border-border dark:bg-card">
        <CardHeader>
          <CardTitle>Transcripts d’écoute</CardTitle>
          <CardDescription>
            Préparez le texte et générez un enregistrement. L’audio est
            automatiquement rattaché aux questions liées au transcript.
          </CardDescription>
        </CardHeader>
        <CardFooter>
          <NewTranscript
            onCreated={(id) => {
              void client.invalidateQueries({
                queryKey: ["listening-documents"],
              });
              select(id);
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
                vos supports dans la banque.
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
