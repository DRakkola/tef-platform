import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AudioLines,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  ChevronDown,
  FileText,
  Files,
  Headphones,
  Loader2,
  Plus,
  Save,
  Search,
  SlidersHorizontal,
  Sparkles,
  Volume2,
} from "lucide-react";
import { AdminLayout } from "../AdminLayout";
import { getMediaPresignedUrl } from "../api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsContent, TabsTrigger } from "@/components/ui/tabs";
import { AudioPlayer } from "@/components/common/AudioPlayer";
import { useDebounce } from "@/hooks/useDebounce";
import { BankError } from "../questions/bank/BankFeedback";
import { listDocuments } from "../questions/bank/api";
import { NewTranscript } from "./ListeningTranscriptsPanel";
import { TranscriptRemovalAction } from "./TranscriptRemovalAction";
import { UploadListeningAudio } from "./UploadListeningAudio";
import { AttachListeningAudio } from "./AttachListeningAudio";
import { getAudioJob } from "./listeningApi";
import {
  getStudio,
  saveStudio,
  approveStudio,
  requestJob,
  loadVoices,
  sampleUrl,
  backgrounds,
  effects,
  spoken,
  type Studio,
  type Script,
  type Voice,
  type Speaker,
  type Action,
} from "./studioApi";
import { StudioLine, TextDialog } from "./StudioLines";
import { followRecording, untimedTurn } from "./studioPlayback";
import { StudioVoices } from "./StudioVoices";
import {
  AmbienceDialog,
  Choice,
  DeliveryDialog,
  Level,
  SheetDialog,
} from "./StudioControls";
import "./studio.css";

function useJob(id: string | null) {
  return useQuery({
    queryKey: ["studio-job", id],
    queryFn: () => getAudioJob(id!),
    enabled: !!id,
    refetchInterval: (q) =>
      ["queued", "running"].includes(q.state.data?.status ?? "queued")
        ? 1800
        : false,
  });
}
export function AudioStudioPage() {
  const [params, setParams] = useSearchParams();
  const [page, go] = useState(1),
    [search, filter] = useState(""),
    [pane, switchTo] = useState(params.get("stimulus") ? "editor" : "list");
  const [modified, mark] = useState(false);
  const [upload, setUpload] = useState<string | null>(null);
  const cache = useQueryClient();
  const uploaded = useJob(upload);
  const query = useDebounce(search.trim());
  const docs = useQuery({
    queryKey: ["listening-documents", query, page],
    queryFn: () =>
      listDocuments({ modality: "listening", search: query, page }),
  });
  const voices = useQuery({
    queryKey: ["studio-voices"],
    queryFn: loadVoices,
    staleTime: 3600000,
  });
  const first = docs.data?.items[0]?.id;
  const id = params.get("stimulus") ?? first;
  useEffect(() => {
    if (first && !params.has("stimulus"))
      setParams({ stimulus: first }, { replace: true });
  }, [first, params, setParams]);
  function choose(next: string) {
    if (
      modified &&
      next !== id &&
      !window.confirm("Quitter sans enregistrer les modifications locales ?")
    )
      return;
    if (next !== id) {
      mark(false);
      setUpload(null);
    }
    setParams({ stimulus: next });
    switchTo("editor");
  }
  function refresh() {
    for (const key of [
      "listening-documents",
      "question-bank",
      "admin-media-assets",
      "admin-ai-jobs",
    ])
      void cache.invalidateQueries({ queryKey: [key] });
  }
  function created(next: string) {
    refresh();
    filter("");
    go(1);
    choose(next);
  }
  useEffect(() => {
    if (uploaded.data?.status === "succeeded") {
      void cache.invalidateQueries({ queryKey: ["listening-documents"] });
    }
  }, [uploaded.data, cache]);
  return (
    <AdminLayout headerTitle="Création de contenu">
      <div className="studio-shell">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <h1 className="flex items-center gap-2 text-h3">
            <AudioLines className="text-primary" />
            Studio audio IA
          </h1>
          <div className="flex flex-wrap gap-2">
            <UploadListeningAudio
              onQueued={(job) => {
                created(job.stimulus_id);
                setUpload(job.id);
              }}
            />
            <NewTranscript onCreated={created} />
          </div>
        </div>
        <div className="studio-nav mb-3 flex rounded-full bg-muted p-1">
          {[
            ["list", "Transcripts"],
            ["settings", "Réglages"],
            ["editor", "Studio"],
          ].map(([v, s]) => (
            <Button
              key={v}
              aria-pressed={pane === v}
              variant={pane === v ? "secondary" : "ghost"}
              className="min-h-10 flex-1 px-1 text-xs"
              onClick={() => switchTo(v)}
            >
              {s}
            </Button>
          ))}
        </div>
        <section
          className="studio-grid overflow-hidden rounded-2xl border bg-card text-sm"
          data-pane={pane}
        >
          <aside className="studio-list min-w-0 space-y-4 bg-muted/35 p-3">
            <div className="flex items-center justify-between">
              <h2 className="font-bold">Transcripts</h2>
              <span className="rounded-md bg-muted px-2 text-xs">
                {docs.data?.total}
              </span>
            </div>
            <div className="relative">
              <Search
                aria-hidden
                className="absolute top-3 left-3 size-4 text-muted-foreground"
              />
              <Input
                type="search"
                value={search}
                maxLength={100}
                aria-label="Rechercher un transcript"
                placeholder="Rechercher…"
                className="h-10 bg-card pl-9"
                onChange={(e) => {
                  filter(e.target.value);
                  go(1);
                }}
              />
            </div>
            {docs.isPending ? (
              <Skeleton className="h-24" />
            ) : docs.error ? (
              <BankError
                error={docs.error}
                onRetry={() => void docs.refetch()}
              />
            ) : !docs.data?.items.length ? (
              <p className="text-muted-foreground">
                {search
                  ? "Aucun résultat."
                  : "Créez un transcript ou importez un audio."}
              </p>
            ) : (
              <div className="space-y-1">
                {docs.data.items.map((doc) => (
                  <Button
                    key={doc.id}
                    variant="ghost"
                    aria-current={id === doc.id ? "page" : undefined}
                    onClick={() => choose(doc.id)}
                    className="h-auto w-full justify-start gap-2 rounded-xl px-2 py-3 text-left whitespace-normal text-foreground aria-[current=page]:border-primary/25 aria-[current=page]:bg-accent aria-[current=page]:text-primary-text"
                  >
                    {doc.audio_media_asset_id ? <AudioLines /> : <FileText />}
                    <span className="grid min-w-0">
                      <b className="text-sm break-words">{doc.title}</b>
                      <span className="mt-1 text-xs text-muted-foreground">
                        {doc.audio_media_asset_id
                          ? "Audio joint"
                          : "Sans audio"}{" "}
                        · {doc.linked_question_count ?? 0} question(s)
                      </span>
                    </span>
                  </Button>
                ))}
              </div>
            )}
            {(docs.data?.total ?? 0) > 15 && (
              <div className="flex items-center justify-between">
                <Button
                  variant="outline"
                  size="icon"
                  aria-label="Page précédente"
                  disabled={page === 1}
                  onClick={() => go(page - 1)}
                >
                  <ArrowLeft />
                </Button>
                {page} / {Math.ceil((docs.data?.total ?? 0) / 15)}
                <Button
                  variant="outline"
                  size="icon"
                  aria-label="Page suivante"
                  disabled={page * 15 >= (docs.data?.total ?? 0)}
                  onClick={() => go(page + 1)}
                >
                  <ArrowRight />
                </Button>
              </div>
            )}
          </aside>
          {upload && uploaded.data?.status !== "succeeded" ? (
            <div role="status" className="col-span-2 p-6">
              {uploaded.error ? (
                <BankError error={uploaded.error} />
              ) : (
                (uploaded.data?.error_message ?? "Transcription en cours…")
              )}
            </div>
          ) : !id ? (
            <div className="col-span-2 grid place-content-center gap-3 p-8 text-center text-muted-foreground">
              <Files className="mx-auto" />
              Sélectionnez ou créez un transcript.
            </div>
          ) : voices.error ? (
            <BankError
              error={voices.error}
              onRetry={() => void voices.refetch()}
            />
          ) : (
            <Project
              key={id}
              id={id}
              voices={voices.data ?? []}
              mark={mark}
              switchTo={switchTo}
              refresh={refresh}
              removed={() => {
                mark(false);
                refresh();
                go(1);
                setParams({});
                switchTo("list");
              }}
            />
          )}
        </section>
      </div>
    </AdminLayout>
  );
}
type ProjectProps = {
  id: string;
  voices: Voice[];
  mark: (x: boolean) => void;
  switchTo: (p: string) => void;
  refresh: () => void;
  removed: () => void;
};
function Project(props: ProjectProps) {
  const { id } = props;
  const q = useQuery({
    queryKey: ["studio", id],
    queryFn: () => getStudio(id),
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry: false,
    staleTime: 0,
  });
  if (q.isPending || !props.voices.length)
    return (
      <div className="col-span-2 p-5">
        <Skeleton className="h-64" />
      </div>
    );
  if (q.error)
    return (
      <div className="col-span-2 space-y-2 p-5">
        <BankError error={q.error} onRetry={() => void q.refetch()} />
        <TranscriptRemovalAction
          id={id}
          onRemoved={props.removed}
          disabled={false}
        />
      </div>
    );
  return <Editor {...props} stored={q.data} />;
}

type Popup =
  | "raw"
  | "style"
  | "ambience"
  | "scene"
  | "approve"
  | "options"
  | "tags"
  | "advanced"
  | "spoken"
  | "convert"
  | "candidate"
  | "audition"
  | number;
function Editor({
  id,
  voices,
  stored,
  mark,
  switchTo,
  removed,
  refresh,
}: ProjectProps & { stored: Studio }) {
  const cache = useQueryClient();
  const [local, put] = useState<Script | null>(null),
    [ix, focus] = useState(0),
    [popup, open] = useState<Popup | null>(null);
  const [job, setJob] = useState<string | null>(stored.job_id),
    [last, setLast] = useState<Action | null>(null);
  const [notice, notify] = useState(""),
    [current, compare] = useState(false),
    [tagIds, scope] = useState<string[]>([]);
  const [playhead, setPlayhead] = useState<{
    source: string;
    turn: string;
    text: string;
    word: number;
  } | null>(null);
  function track(source: string, position: ReturnType<typeof followRecording>) {
    if (position)
      setPlayhead((prev) =>
        prev?.source === source &&
        prev.turn === position.turn &&
        prev.word === position.word &&
        prev.text === position.text
          ? prev
          : { source, ...position },
      );
    else
      setPlayhead((previous) =>
        previous?.source === source ? null : previous,
      );
  }
  const [panel, tab] = useState("person");
  const script = local ?? stored.script;
  const selected = Math.min(ix, script.lines.length - 1),
    line = script.lines[selected];
  const person = script.cast.find((p) => p.name === line.speaker)!;
  const poll = useJob(job);
  const original = useQuery({
    queryKey: ["studio-original", stored.approved_id],
    queryFn: () => getMediaPresignedUrl(stored.approved_id!, 900),
    enabled: !!stored.approved_id,
    staleTime: 600000,
  });
  function close() {
    open(null);
  }
  function set(s: Script) {
    put(s);
    mark(true);
    notify("");
    compare(false);
  }
  function change(part: Partial<Speaker>, save = false) {
    const next = {
      ...script,
      cast: script.cast.map((p) => (p === person ? { ...p, ...part } : p)),
    };
    set(next);
    if (save) mutation.mutate({ a: "save", next });
  }
  function select(index: number) {
    focus(index);
    tab("person");
  }
  function apply(s: Studio) {
    cache.setQueryData(["studio", id], s);
    put(null);
    mark(false);
  }
  const mutation = useMutation({
    mutationFn: async ({
      a,
      next,
    }: {
      a: Action | "save" | "approve";
      next?: Script;
    }) => {
      const draft = next ?? local;
      const base = draft ? await saveStudio(id, stored, draft) : stored;
      if (draft) apply(base);
      if (a === "save") return;
      if (a === "approve") {
        apply(await approveStudio(id, base));
        return;
      }
      return requestJob(id, base, a);
    },
    onSuccess: (result, { a }) => {
      close();
      refresh();
      if (typeof a !== "string" && result) {
        setLast(a);
        setJob(result.id);
        notify("Traitement en attente…");
      } else {
        notify(
          a === "approve" ? "Texte et audio approuvés" : "Brouillon enregistré",
        );
        if (a === "approve") compare(true);
      }
    },
  });
  const busy = mutation.isPending || !!job;
  useEffect(() => {
    const result = poll.data;
    if (!job || !result || ["queued", "running"].includes(result.status))
      return;
    let mounted = true;
    void getStudio(id)
      .then((fresh) => {
        if (!mounted) return;
        cache.setQueryData(["studio", id], fresh);
        setJob(null);
        compare(false);
        if (result.status !== "succeeded") {
          notify(result.error_message ?? "Traitement annulé.");
          return;
        }
        notify(
          last?.mode === "tags" || last?.mode === "reset"
            ? "Tags actualisés"
            : fresh.preview
              ? "Aperçu prêt à écouter"
              : "Traitement terminé",
        );
        if (last?.mode === "design") open("candidate");
        if (last?.mode === "sample") open("audition");
        if (["full", "smart", "line"].includes(last?.mode ?? ""))
          switchTo("editor");
      })
      .catch(() => {
        if (mounted) {
          setJob(null);
          notify("Impossible de charger le résultat. Rechargez le studio.");
        }
      });
    return () => {
      mounted = false;
    };
  }, [cache, id, job, poll.data, last, switchTo]);
  useEffect(() => {
    if (!local) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [local]);
  function run(a: Action) {
    if (busy) return;
    if (
      stored.needs_conversion &&
      !a.convert &&
      ["smart", "full"].includes(a.mode)
    ) {
      open("convert");
      return;
    }
    close();
    mutation.mutate({ a });
  }
  function tags(ids: string[]) {
    scope(ids);
    open("tags");
  }
  const candidate = stored.voices.at(-1);
  const preview = local ? null : stored.preview;
  const active = current || (!preview && !!stored.approved_id);
  const draftTimeline = script.lines.map(
    (l) => stored.timings[l.turn_id] ?? untimedTurn(l),
  );
  const mixTimeline = active ? stored.approved_timings : draftTimeline;
  const pending = script.lines.filter((l) => {
    const old = stored.script.lines.find((o) => o.turn_id === l.turn_id);
    const p = script.cast.find((x) => x.name === l.speaker)!,
      before = stored.script.cast.find((x) => x.name === l.speaker);
    return (
      !old ||
      stored.pending.includes(l.turn_id) ||
      !before ||
      old.text !== l.text ||
      old.speaker !== l.speaker ||
      p.voice !== before.voice ||
      p.pace !== before.pace ||
      p.speech_register !== before.speech_register ||
      JSON.stringify([l.cues, l.override ?? p.delivery]) !==
        JSON.stringify([old.cues, old.override ?? before.delivery])
    );
  });
  const previewGenerated = stored.preview_generated_at
    ? formatPreviewDate(stored.preview_generated_at)
    : null;
  const generation = (
    <div className="space-y-1.5">
      <p className="text-xs text-muted-foreground">
        {pending.length
          ? pending.length + " réplique(s) · quota Gemini"
          : "Mixage sans nouvel appel vocal"}
      </p>
      <div className="studio-generate flex">
        <Button
          disabled={busy || (!stored.enabled && !!pending.length)}
          className="min-h-11 min-w-0 flex-1 rounded-r-none px-1"
          onClick={() => run({ mode: "smart" })}
        >
          {busy ? (
            <Loader2 className="motion-safe:animate-spin" />
          ) : (
            <AudioLines />
          )}
          {pending.length
            ? "Générer (" + pending.length + ")"
            : "Actualiser le mix"}
        </Button>
        <Button
          disabled={busy}
          className="min-h-11 rounded-l-none border-l border-primary-foreground/25 px-2"
          aria-label="Options de génération"
          onClick={() => open("options")}
        >
          <ChevronDown />
        </Button>
      </div>
    </div>
  );
  const status = (
    <>
      {mutation.error && (
        <BankError
          error={mutation.error}
          onRetry={() => {
            mutation.reset();
            void cache.invalidateQueries({ queryKey: ["studio", id] });
          }}
        />
      )}
      {poll.error && (
        <BankError error={poll.error} onRetry={() => void poll.refetch()} />
      )}
      {!stored.enabled && (
        <p role="status">
          Gemini indisponible. Vous pouvez éditer le brouillon et mixer les voix
          déjà produites.
        </p>
      )}
      {(busy || notice) && (
        <p
          role="status"
          className="rounded-xl bg-accent px-3 py-2 text-xs text-primary-text"
        >
          {busy ? "Traitement en cours…" : notice}
        </p>
      )}
    </>
  );
  const voiceName = (v: string) =>
    voices.find((x) => x.id === v)?.name ?? "Voix personnalisée";
  return (
    <>
      <fieldset
        disabled={busy}
        className="studio-settings min-w-0 border-x p-3"
      >
        <Tabs
          value={panel}
          onValueChange={tab}
          className="studio-controls min-w-0"
        >
          <TabsList className="grid w-full grid-cols-2">
            <TabsTrigger value="person" className="px-1">
              Intervenant
            </TabsTrigger>
            <TabsTrigger value="scene" className="px-1">
              Général
            </TabsTrigger>
          </TabsList>
          <TabsContent value="person" className="mt-3 space-y-2.5">
            <Choice
              label="Intervenant"
              options={script.cast.map((x) => x.name)}
              value={person.name}
              set={(name) =>
                select(script.lines.findIndex((x) => x.speaker === name))
              }
            />
            <StudioVoices
              key={person.name}
              voices={voices}
              person={person}
              studio={{ ...stored, script }}
              turn={line.turn_id}
              run={run}
              busy={busy}
              select={(voice) => change({ voice })}
            />
            <div className="space-y-2 border-t pt-3">
              <b>Personnalité</b>
              <Button
                variant="outline"
                className="h-10 w-full justify-between"
                onClick={() => open("style")}
              >
                {person.delivery.mood}
                <ChevronDown />
              </Button>
            </div>
            <Choice
              label="Rendu sonore"
              options={effects}
              value={person.effect}
              set={(effect) => change({ effect })}
            />
            {person.effect !== "Studio" && (
              <Level
                label="Intensité"
                value={person.intensity}
                set={(intensity) => change({ intensity })}
              />
            )}
            <div className="space-y-2">
              <b>Ambiance personnelle</b>
              <Button
                variant="outline"
                className="h-10 w-full justify-between"
                onClick={() => open("ambience")}
              >
                <Headphones />
                {backgrounds[person.ambience.source] ?? "Fichier privé"}
                <ChevronDown />
              </Button>
            </div>
            <Button
              variant="ghost"
              className="w-full"
              onClick={() => open("advanced")}
            >
              <SlidersHorizontal />
              Réglages avancés
            </Button>
          </TabsContent>
          <TabsContent value="scene" className="space-y-4 pt-3">
            <b>Ambiance générale</b>
            <Button
              variant="outline"
              className="h-10 w-full justify-between"
              onClick={() => open("scene")}
            >
              <Volume2 />
              {backgrounds[script.ambience.source] ?? "Fichier privé"}
              <ChevronDown />
            </Button>
            <p className="text-xs text-muted-foreground">
              Continue pendant les pauses et toutes les répliques.
            </p>
            {script.cast.map((p) => (
              <Button
                variant="ghost"
                key={p.name}
                className="h-auto w-full justify-between gap-2 py-2 text-left"
                onClick={() =>
                  select(script.lines.findIndex((x) => x.speaker === p.name))
                }
              >
                <span className="truncate">{p.name}</span>
                <span className="truncate text-xs">
                  {backgrounds[p.ambience.source] ?? "Fichier privé"}
                </span>
              </Button>
            ))}
            <AttachListeningAudio
              stimulusId={id}
              title={stored.title}
              version={stored.version}
              hasAudio={!!stored.approved_id}
              disabled={!!local || !!preview || busy}
              onAttached={() => {
                refresh();
                void cache.invalidateQueries({ queryKey: ["studio", id] });
              }}
              onReload={() =>
                void cache.invalidateQueries({ queryKey: ["studio", id] })
              }
            />
            <TranscriptRemovalAction
              id={id}
              onRemoved={removed}
              disabled={busy}
            />
          </TabsContent>
        </Tabs>
        <div className="mt-3 space-y-2">
          <div className="studio-only-mobile">{status}</div>
          {generation}
        </div>
      </fieldset>
      <section className="studio-editor min-w-0 bg-muted/30">
        <div className="space-y-3 p-4 pb-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0">
              <h2 className="text-h4 break-words">{stored.title}</h2>
              {stored.preview_version != null && previewGenerated && (
                <p className="mt-0.5 text-xs text-muted-foreground tabular-nums">
                  Version {stored.preview_version} · Aperçu généré le{" "}
                  <time
                    dateTime={stored.preview_generated_at!}
                    title={previewGenerated.full}
                  >
                    {previewGenerated.short}
                  </time>
                </p>
              )}
            </div>
            <Button
              variant="outline"
              size="sm"
              disabled={!local || busy}
              onClick={() => mutation.mutate({ a: "save" })}
            >
              {local ? <Save /> : <Check />}
              {local ? "Enregistrer" : "Enregistré"}
            </Button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              disabled={busy}
              variant="outline"
              onClick={() => open("raw")}
            >
              <FileText />
              Transcript brut
            </Button>
            <Button
              disabled={busy || !stored.enabled}
              variant="ghost"
              className="bg-accent text-primary-text"
              onClick={() => tags([])}
            >
              <Sparkles />
              Auto-tag
              <ChevronDown />
            </Button>
            <span className="ml-auto text-xs text-muted-foreground">
              {script.lines.length}{" "}
              {script.lines.length === 1 ? "réplique" : "répliques"}
            </span>
          </div>
          {status}
        </div>
        <fieldset
          disabled={busy}
          className="studio-lines min-w-0 space-y-3 px-4 pb-4"
        >
          {script.lines.map((l, i) => {
            const p = script.cast.find((p) => p.name === l.speaker)!;
            const dirty = pending.includes(l);
            return (
              <StudioLine
                key={l.turn_id + ":" + stored.revision + ":" + l.text}
                active={i === selected}
                dirty={dirty}
                line={l}
                profile={p.delivery}
                voice={voiceName(p.voice)}
                choose={() => select(i)}
                edit={() => open(i)}
                update={(updated) =>
                  set({
                    ...script,
                    lines: script.lines.map((x) => (x === l ? updated : x)),
                  })
                }
                play={dirty ? undefined : stored.takes[l.turn_id]}
                canGenerate={stored.enabled}
                playingWord={
                  playhead?.turn === l.turn_id && playhead.text === l.text
                    ? playhead.word
                    : undefined
                }
                onPlaybackChange={(clock) =>
                  track(
                    "take/" + l.turn_id,
                    clock && followRecording([draftTimeline[i]], clock),
                  )
                }
                generate={() => run({ mode: "line", turn_ids: [l.turn_id] })}
                auto={() => tags([l.turn_id])}
              />
            );
          })}
          <Button
            disabled={script.lines.length >= 40}
            variant="outline"
            className="mx-auto flex min-h-10"
            onClick={() => open(script.lines.length)}
          >
            <Plus />
            Ajouter une réplique
          </Button>
        </fieldset>
        <div className="space-y-2 border-t bg-card p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1">
              <Button
                size="sm"
                disabled={!preview}
                variant={active ? "ghost" : "secondary"}
                onClick={() => compare(false)}
              >
                Aperçu
              </Button>
              <Button
                size="sm"
                disabled={!stored.approved_id}
                variant={active ? "secondary" : "ghost"}
                onClick={() => compare(true)}
              >
                Audio actuel
              </Button>
              <Button
                size="icon"
                variant="ghost"
                aria-label="Transcript parlé"
                onClick={() => open("spoken")}
              >
                <BookOpen />
              </Button>
            </div>
            <Button
              variant="outline"
              className="text-primary-text"
              disabled={active || !preview || busy}
              onClick={() => open("approve")}
            >
              <Check />
              Approuver
            </Button>
          </div>
          {active && original.error ? (
            <BankError error={original.error} />
          ) : active || preview ? (
            <AudioPlayer
              key={(active ? "current" : "preview") + stored.revision}
              src={active ? original.data?.url : preview}
              title={active ? "Audio approuvé" : "Aperçu du mix"}
              onPlaybackChange={(clock) =>
                track("mix", clock && followRecording(mixTimeline, clock))
              }
              waveformPeaks={active ? undefined : stored.peaks}
              allowSeek
              allowSpeed
              onRetry={() => {
                void original.refetch();
                void cache.invalidateQueries({ queryKey: ["studio", id] });
              }}
            />
          ) : (
            <div className="flex items-center gap-2 rounded-xl bg-muted/60 p-3 text-xs text-muted-foreground">
              <Headphones />
              Générez les répliques pour écouter le mix.
            </div>
          )}
          {active &&
            playhead?.source === "mix" &&
            !script.lines.some(
              (l) => l.turn_id === playhead.turn && l.text === playhead.text,
            ) && <PlaybackText text={playhead.text} word={playhead.word} />}
          <div className="studio-only-mobile">{generation}</div>
        </div>
      </section>
      {(typeof popup === "number" || popup === "raw") && (
        <TextDialog
          edit={popup}
          script={script}
          voices={voices}
          close={close}
          apply={(s, ids) => {
            set(s);
            if (ids.length && stored.enabled)
              mutation.mutate({ a: { mode: "tags", turn_ids: ids }, next: s });
          }}
        />
      )}
      {popup === "style" && (
        <DeliveryDialog
          delivery={person.delivery}
          close={close}
          apply={(delivery) => {
            change({ delivery });
            close();
          }}
        />
      )}
      {(popup === "scene" || popup === "ambience") && (
        <AmbienceDialog
          value={popup === "scene" ? script.ambience : person.ambience}
          title={
            popup === "scene"
              ? "Ambiance générale"
              : "Ambiance de " + person.name
          }
          close={close}
          set={(ambience) => {
            if (popup === "scene") set({ ...script, ambience });
            else change({ ambience });
            close();
          }}
        />
      )}
      {popup === "advanced" && (
        <SheetDialog
          title={"Réglages de " + person.name}
          description="S’appliquent à toutes ses répliques."
          close={close}
        >
          <Choice
            label="Débit"
            options={["Naturel", "Lent", "Rapide", "Très rapide"]}
            value={person.pace}
            set={(pace) => change({ pace })}
          />
          <Choice
            label="Registre"
            options={["Courant", "Formel", "Informel"]}
            value={person.speech_register}
            set={(speech_register) => change({ speech_register })}
          />
        </SheetDialog>
      )}
      {popup === "convert" && (
        <SheetDialog
          title="Préparer les voix séparées ?"
          description="Seul l’enregistrement mixé est disponible. Les nouvelles voix peuvent différer. L’original reste actif jusqu’à votre approbation."
          close={close}
          label="Générer le brouillon"
          accept={() => run({ mode: "full", convert: true })}
        >
          <p>
            {script.lines.length} réplique(s) ·{" "}
            {script.lines.reduce((n, l) => n + l.text.length, 0)} caractères ·
            quota Gemini
          </p>
        </SheetDialog>
      )}
      {popup === "options" && (
        <SheetDialog
          title="Génération audio"
          description="Une nouvelle prise remplace uniquement l’aperçu."
          close={close}
        >
          <Button variant="outline" onClick={() => run({ mode: "smart" })}>
            Modifications · {pending.length} réplique(s)
          </Button>
          <Button onClick={() => run({ mode: "full" })}>
            Tout régénérer · {script.lines.length} réplique(s) IA
          </Button>
        </SheetDialog>
      )}
      {popup === "tags" && (
        <SheetDialog
          title="Auto-tag"
          description={
            (tagIds.length ? "Cette réplique" : "Tout le dialogue") +
            " · 1 demande Gemini. Le texte brut reste intact."
          }
          close={close}
        >
          <Button
            disabled={busy}
            onClick={() => run({ mode: "tags", turn_ids: tagIds })}
          >
            Actualiser les tags IA
          </Button>
          <p className="text-sm">
            Les modifications manuelles seront conservées.
          </p>
          <Button
            disabled={busy}
            variant="outline"
            onClick={() => {
              if (
                window.confirm(
                  "Remplacer aussi tous les tags manuels de cette sélection ?",
                )
              )
                run({ mode: "reset", turn_ids: tagIds });
            }}
          >
            Réinitialiser tous les tags
          </Button>
        </SheetDialog>
      )}
      {(popup === "approve" || popup === "spoken") && (
        <SheetDialog
          title={
            popup === "approve" ? "Approuver ce mix ?" : "Transcript parlé"
          }
          description={
            popup === "approve"
              ? "Le texte et l’audio remplaceront ensemble la version des questions en brouillon. Les versions publiées resteront intactes."
              : active
                ? "Texte lié à l’audio actuel."
                : "Texte du brouillon avec les ajouts prononcés."
          }
          close={close}
          accept={
            popup === "approve"
              ? () => {
                  close();
                  mutation.mutate({ a: "approve" });
                }
              : undefined
          }
          label="Utiliser cet enregistrement"
        >
          {active ? (
            <p className="whitespace-pre-wrap">{stored.approved_text}</p>
          ) : (
            script.lines.map((l) => (
              <p key={l.turn_id}>
                <b>{l.speaker}</b> · {spoken(l)}
              </p>
            ))
          )}
        </SheetDialog>
      )}
      {popup === "candidate" && candidate && (
        <SheetDialog
          title="Écouter la nouvelle voix"
          description={
            "Confirmez cette voix pour " +
            person.name +
            " avant de régénérer ses répliques."
          }
          close={close}
          accept={() => {
            change({ voice: candidate.id }, true);
            close();
          }}
          label="Utiliser cette voix"
        >
          <AudioPlayer
            variant="button"
            showButtonTitle
            title="Nouvelle voix"
            src={candidate.sample}
          />
          {script.cast
            .filter((x) => x !== person)
            .map((x) => (
              <AudioPlayer
                key={x.name}
                title={x.name}
                variant="button"
                showButtonTitle
                src={
                  voices.find((v) => v.id === x.voice && v.sample)
                    ? sampleUrl(x.voice)
                    : (stored.voices.find((v) => v.id === x.voice)?.sample ??
                      stored.takes[
                        script.lines.find((l) => l.speaker === x.name)!.turn_id
                      ])
                }
              />
            ))}
        </SheetDialog>
      )}
      {popup === "audition" && (
        <SheetDialog
          title="Essai sur la réplique"
          description="Écoutez cette réplique avec la voix proposée."
          close={close}
          label="Choisir la voix"
          accept={() => {
            if (last?.voice) change({ voice: last.voice });
            close();
          }}
        >
          <PlaybackText
            text={line.text}
            word={playhead?.source === "audition" ? playhead.word : -1}
          />
          <AudioPlayer
            variant="button"
            showButtonTitle
            title="Aperçu de la voix"
            src={stored.sample}
            onPlaybackChange={(clock) =>
              track(
                "audition",
                clock &&
                  followRecording(
                    [stored.sample_timing ?? untimedTurn(line)],
                    clock,
                  ),
              )
            }
          />
        </SheetDialog>
      )}
    </>
  );
}

function formatPreviewDate(iso: string) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  return {
    short: new Intl.DateTimeFormat("fr-FR", {
      day: "numeric",
      month: "short",
      year: "numeric",
    }).format(date),
    full: new Intl.DateTimeFormat("fr-FR", {
      dateStyle: "long",
      timeStyle: "short",
    }).format(date),
  };
}

function PlaybackText({ text, word }: { text: string; word: number }) {
  return (
    <p className="rounded-xl bg-accent p-3 leading-loose">
      {text
        .trim()
        .split(/\s+/)
        .map((token, i) => (
          <span key={i}>
            <span
              className={
                word === i
                  ? "rounded bg-primary text-primary-foreground underline"
                  : undefined
              }
            >
              {token}
            </span>{" "}
          </span>
        ))}
    </p>
  );
}
