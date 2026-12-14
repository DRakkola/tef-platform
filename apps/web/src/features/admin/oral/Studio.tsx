import { MicroFeedbackWidget } from "@/features/feedback/MicroFeedbackWidget";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  useForm,
  useWatch,
  useFieldArray,
  Controller,
  type FieldPath,
} from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Plus, Copy, Trash2, ArrowLeft, Mic, Check } from "lucide-react";
import { AdminLayout } from "../AdminLayout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import {
  Table,
  TableHeader,
  TableRow,
  TableHead,
  TableBody,
  TableCell,
} from "@/components/ui/table";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectTrigger,
  SelectValue,
  SelectItem,
} from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { request } from "@/features/learning/api";
import { useDuplexAudioEngine } from "@/features/speaking/useDuplexAudioEngine";
import { config } from "@/core/config";
import { ParticlesOrb } from "@/registry/orbe/particles-orb/particles-orb";

const labels = {
  scenario: "Scénarios",
  persona: "Personnages",
  pair: "Simulations TEF",
  rubric: "Grilles",
  policy: "Garde-fous",
  incident: "Incidents",
};
type Kind = keyof typeof labels;
const sections = {
  section_a: "A · Renseignements",
  section_b: "B · Argumentation",
  free: "Conversation libre",
};
const stage = z.object({
  condition: z.string().trim().min(1),
  response: z.string().trim().min(1),
  concession: z.string(),
});
const rule = z.object({
  condition: z.string().trim().min(1),
  points: z.number().int().min(-20).max(20),
  limit: z.number().int().min(1).max(5),
  explanation: z.string().trim().min(1),
});
const level = z.number().int().min(0).max(5);
const persona = z.object({
  name: z.string().min(1),
  role: z.string().min(1),
  voice: z.string(),
  address: z.string(),
  accent: z.string(),
  pace: z.string(),
  temperament: z.string(),
  warmth: level,
  patience: level,
  skepticism: level,
  assertiveness: level,
  emotion: level,
  initiative: level,
  length: z.string(),
  vocabulary: z.string(),
  interruption: z.string(),
  silence: z.string(),
  examples: z.string(),
});
const asset = z.object({
  title: z.string().trim().min(1).max(200),
  section: z.enum(["section_a", "section_b", "free"]),
  level: z.string(),
  difficulty: z.string(),
  minutes: z.number().int().min(5).max(60),
  document: z.string(),
  objective: z.string(),
  image: z
    .string()
    .max(500)
    .regex(/^(https:\/\/\S+)?$/),
  persona,
  persona_id: z.uuid().nullable(),
  rubric_id: z.uuid().nullable(),
  section_a: z.uuid().nullable(),
  section_b: z.uuid().nullable(),
  stages: z.array(stage),
  facts: z.array(stage),
  rules: z.array(rule),
  scope: z.string(),
  forbidden: z.array(z.string()),
  redirect: z.string().min(1),
  silence_seconds: z.number().int().min(4).max(30),
});
type Data = z.infer<typeof asset>;
const blank: Data = {
  title: "",
  section: "section_a",
  level: "B2",
  difficulty: "standard",
  minutes: 15,
  document: "",
  objective: "",
  image: "",
  persona_id: null,
  rubric_id: null,
  section_a: null,
  section_b: null,
  stages: [],
  facts: [],
  rules: [],
  scope: "",
  forbidden: [],
  redirect: "Revenons à notre échange, s’il vous plaît.",
  silence_seconds: 8,
  persona: {
    name: "Camille",
    role: "Responsable des inscriptions",
    voice: "Aoede",
    address: "vous",
    accent: "Français standard",
    pace: "Naturel",
    temperament: "Professionnel et attentif",
    warmth: 3,
    patience: 3,
    skepticism: 2,
    assertiveness: 2,
    emotion: 1,
    initiative: 2,
    length: "Une ou deux phrases",
    vocabulary: "Courant",
    interruption: "Écouter puis répondre à la nouvelle question",
    silence: "Relancer sans donner la réponse",
    examples: "",
  },
};
const row = z.object({
  item_id: z.uuid(),
  version: z.number(),
  published: z.boolean(),
  data: asset,
  created_at: z.string(),
});
type Row = z.infer<typeof row>;
const incident = z.object({
  item_id: z.uuid(),
  created_at: z.string(),
  data: z.object({
    title: z.string(),
    count: z.number(),
    text: z.string(),
    session: z.string(),
  }),
});
const base = "/speaking/studio";
function useList(kind: Kind, published = false, id?: string) {
  return useQuery({
    queryKey: ["studio", kind, published, id],
    queryFn: async () => {
      const all: Row[] = [];
      for (;;) {
        const page = await request(
          z.array(row),
          base +
            "?kind=" +
            kind +
            "&limit=100&offset=" +
            all.length +
            (id ? "&item_id=" + id : "") +
            (published ? "&published_only=true" : ""),
        );
        all.push(...page);
        if (page.length < 100) return all;
      }
    },
    enabled: kind !== "incident" && id !== "",
  });
}
function Lab({ data }: { data: Data }) {
  const [running, setRunning] = useState(false);
  const [trace, setTrace] = useState("");
  const [voiceOnly, setVoiceOnly] = useState(false);
  const root =
    config.wsUrl ||
    new URL(config.apiUrl, window.location.href).href.replace(/^http/, "ws");
  const audio = useDuplexAudioEngine({
    wsUrl: root.replace(/(\/api\/v1)?$/, "/api/v1") + "/speaking/studio/live",
    enabled: running,
    playbackOnly: voiceOnly,
    initialMessage: {
      ...data,
      title: data.title || "Aperçu",
      voice_preview: voiceOnly,
    },
    acousticBleedThreshold: 0,
    onCustomMessage: (msg) => {
      if (msg.action === "ended") stop();
      if (msg.action === "trace")
        setTrace(
          "Étape " +
            String(msg.stage) +
            " · " +
            (Array.isArray(msg.facts) ? msg.facts.length : 0) +
            " fait(s) révélé(s) · " +
            String(msg.violations) +
            " rappel(s)",
        );
    },
  });
  function stop() {
    audio.cleanup();
    setRunning(false);
  }
  return (
    <div className="grid items-start gap-5 md:grid-cols-2">
      <div className="space-y-3">
        <Badge variant="outline">Vue élève</Badge>
        <h3 className="text-xl font-bold">{data.title}</h3>
        <p>{data.objective}</p>
        {data.image && (
          <img referrerPolicy="no-referrer" src={data.image} alt={data.title} />
        )}
        <p className="whitespace-pre-wrap text-sm">{data.document}</p>
      </div>
      <div className="space-y-3 rounded-2xl border p-5 text-center">
        <div className="mx-auto grid place-items-center">
          <ParticlesOrb size={144} state={running ? audio.aiState : "idle"} />
        </div>
        <strong>
          {data.persona.name} · {data.persona.voice}
        </strong>
        <p className="text-sm text-muted-foreground">
          Aperçu avec une courte pause. L’appel privé utilise la voix en direct
          pendant 3 min maximum. Aucun extrait conservé.
        </p>
        {running ? (
          <>
            <p role="status">
              {audio.connectionState === "failed"
                ? "Connexion indisponible"
                : audio.connectionState === "connected"
                  ? voiceOnly
                    ? "Aperçu vocal · micro coupé"
                    : "Appel en cours"
                  : "Connexion…"}
            </p>
            <p>{trace}</p>
            <div className="max-h-40 overflow-auto text-left text-sm">
              {audio.transcripts.map((t) => (
                <span key={t.id}>{t.text}</span>
              ))}
            </div>
            <Button type="button" onClick={stop}>
              Terminer le test
            </Button>
          </>
        ) : (
          <div className="flex flex-wrap justify-center gap-2">
            {[true, false].map((only) => (
              <Button
                key={String(only)}
                variant={only ? "outline" : "default"}
                type="button"
                onClick={async () => {
                  setVoiceOnly(only);
                  setTrace("");
                  if (!only && !(await audio.requestMicPermission())) {
                    setTrace("Autorisez le microphone pour lancer le test.");
                    return;
                  }
                  if (!only && audio.isMuted) audio.toggleMute();
                  setRunning(true);
                }}
              >
                <Mic />
                {only ? "Écouter la voix" : "Tester l’appel"}
              </Button>
            ))}
            <p role="alert">{trace}</p>
          </div>
        )}
      </div>
    </div>
  );
}
const tabs = {
  general: "Général",
  doc: "Document",
  persona: "Personnage",
  flow: "Déroulement",
  facts: "Connaissances",
  rules: "Évaluation",
  policy: "Garde-fous",
  pair: "Sections",
  test: "Laboratoire",
};
function Editor({
  kind,
  current,
  back,
}: {
  kind: Kind;
  current?: Partial<Row>;
  back: () => void;
}) {
  const query = useQueryClient();
  const [page, setPage] = useState("general");
  const {
    register,
    control,

    handleSubmit,
    setValue,
    reset,
    formState: { errors, isDirty },
  } = useForm<Data>({
    resolver: zodResolver(asset),
    defaultValues: current?.data ?? blank,
  });
  const history = useList(kind, false, current?.item_id ?? "");
  const people = useList("persona", true);
  const rubrics = useList("rubric", true);
  const topics = useList("scenario", true);
  const data = useWatch({
    control,
    defaultValue: current?.data ?? blank,
  }) as Data;
  const changes = useMutation({
    mutationFn: ({ value, publish }: { value: Data; publish: boolean }) =>
      request(row, base, {
        method: "POST",
        body: JSON.stringify({
          item_id: current?.item_id,
          version: current?.version ?? 0,
          kind,
          publish,
          data: value,
        }),
      }),
    onSuccess: async () => {
      await query.invalidateQueries({ queryKey: ["studio"] });
      back();
    },
  });
  const stages = useFieldArray({ control, name: "stages" });
  const facts = useFieldArray({ control, name: "facts" });
  const rules = useFieldArray({ control, name: "rules" });
  const visible: (keyof typeof tabs)[] =
    kind === "scenario"
      ? [
          "general",
          "doc",
          "persona",
          "flow",
          "facts",
          "rules",
          "policy",
          "test",
        ]
      : kind === "persona"
        ? ["general", "persona", "test"]
        : kind === "rubric"
          ? ["general", "rules"]
          : kind === "pair"
            ? ["general", "pair"]
            : ["general", "policy"];
  const field = (
    key: FieldPath<Data>,
    label: string,
    type: "text" | "long" | "number" = "text",
    min = 0,
    max = 5,
  ) => (
    <div
      className={type === "long" ? "space-y-2 md:col-span-2" : "space-y-2"}
      key={key}
    >
      <Label htmlFor={key}>{label}</Label>
      {type === "long" ? (
        <Textarea className="min-h-24" id={key} {...register(key)} />
      ) : (
        <Input
          className="h-11"
          id={key}
          type={type}
          min={min}
          max={max}
          {...register(key, { valueAsNumber: type === "number" })}
        />
      )}
    </div>
  );
  function select(
    key: FieldPath<Data>,
    label: string,
    options: string[] | Record<string, string>,
    optional = false,
  ) {
    return (
      <div className="min-w-0 space-y-2" key={key}>
        <Label htmlFor={key}>{label}</Label>
        <Controller
          name={key}
          control={control}
          render={({ field: f }) => (
            <Select
              value={String(f.value ?? "none")}
              onValueChange={(v) => {
                f.onChange(v === "none" ? null : v);
                if (key === "section" && v !== "free") {
                  setValue(
                    "persona.address",
                    v === "section_b" ? "tu" : "vous",
                  );
                  if (
                    !data.persona_id &&
                    [blank.persona.role, "Ami à convaincre"].includes(
                      data.persona.role,
                    )
                  )
                    setValue(
                      "persona.role",
                      v === "section_b"
                        ? "Ami à convaincre"
                        : blank.persona.role,
                    );
                }
                if (key === "persona_id") {
                  const profile = people.data?.find((p) => p.item_id === v);
                  if (profile)
                    setValue("persona", profile.data.persona, {
                      shouldDirty: true,
                    });
                }
              }}
            >
              <SelectTrigger className="min-h-11" id={key}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {optional && <SelectItem value="none">Aucun</SelectItem>}
                {(Array.isArray(options)
                  ? options.map((v) => [v, v])
                  : Object.entries(options)
                ).map(([v, l]) => (
                  <SelectItem key={v} value={v}>
                    {l}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
        />
      </div>
    );
  }
  const options = (rows?: Row[]) =>
    Object.fromEntries((rows ?? []).map((r) => [r.item_id, r.data.title]));
  const grid = "grid gap-5 md:grid-cols-2";
  const save = (publish: boolean) =>
    handleSubmit((value) => changes.mutate({ value, publish }))();
  return (
    <form
      className="min-w-0 space-y-5"
      onSubmit={(e) => {
        e.preventDefault();
        void save(false);
      }}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button
          variant="ghost"
          type="button"
          onClick={() => {
            if (!isDirty || window.confirm("Abandonner les modifications ?"))
              back();
          }}
        >
          <ArrowLeft />
          {labels[kind]}
        </Button>
        {current?.item_id && (
          <Select
            onValueChange={(v) => {
              const rev = history.data?.find((r) => r.version === Number(v));
              if (rev) reset(rev.data, { keepDefaultValues: true });
            }}
          >
            <SelectTrigger className="w-52" aria-label="Restaurer une version">
              <SelectValue placeholder="Restaurer une version" />
            </SelectTrigger>
            <SelectContent>
              {history.data?.map((r) => (
                <SelectItem key={r.version} value={String(r.version)}>
                  Version {r.version} · {r.published ? "Publiée" : "Brouillon"}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
      </div>
      <Tabs value={page} onValueChange={setPage}>
        <TabsList className="flex h-auto w-full flex-wrap justify-start gap-1 rounded-2xl">
          {visible.map((k) => (
            <TabsTrigger className="min-h-11" key={k} value={k}>
              {tabs[k]}
            </TabsTrigger>
          ))}
        </TabsList>
        <Card className="mt-4 min-w-0">
          <CardHeader>
            <CardTitle as="h2">{tabs[page as keyof typeof tabs]}</CardTitle>
            <CardDescription>
              {data.title || "Nouvelle fiche"} ·{" "}
              {current?.version ? "Version " + current.version : "Brouillon"}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <TabsContent value="general" className={grid}>
              {field("title", "Titre")}
              {kind === "scenario" && (
                <>
                  {select("section", "Format", sections)}
                  {select("level", "Niveau", [
                    "A1",
                    "A2",
                    "B1",
                    "B2",
                    "C1",
                    "C2",
                  ])}
                  {select("difficulty", "Difficulté", {
                    lenient: "Souple",
                    standard: "Standard",
                    challenging: "Exigeante",
                  })}
                  {data.section === "free" &&
                    field("minutes", "Minutes (5 à 60)", "number", 5, 60)}
                  {field("objective", "Mission de l’élève", "long")}
                </>
              )}
            </TabsContent>
            <TabsContent value="doc" className={grid}>
              {field("document", "Texte présenté à l’élève", "long")}
              {field("image", "Lien HTTPS de l’illustration (facultatif)")}
            </TabsContent>
            <TabsContent value="persona" className={grid}>
              {kind === "scenario" &&
                select(
                  "persona_id",
                  "Charger un personnage à adapter",
                  options(people.data),
                  true,
                )}
              {field("persona.name", "Nom")}
              {field("persona.role", "Rôle et relation")}
              {select("persona.voice", "Voix", [
                "Aoede",
                "Charon",
                "Kore",
                "Puck",
                "Fenrir",
                "Leda",
                "Orus",
                "Zephyr",
              ])}
              {select("persona.address", "Registre", {
                vous: "Vouvoiement",
                tu: "Tutoiement",
              })}
              {field("persona.accent", "Accent")}
              {field("persona.pace", "Débit")}
              {field("persona.temperament", "Tempérament")}
              {field("persona.vocabulary", "Vocabulaire")}
              {field("persona.length", "Longueur des réponses")}
              {Object.entries({
                warmth: "Chaleur",
                patience: "Patience",
                skepticism: "Scepticisme",
                assertiveness: "Fermeté",
                emotion: "Expressivité",
                initiative: "Initiative",
              }).map(([k, l]) =>
                field(
                  ("persona." + k) as FieldPath<Data>,
                  l + " (0 à 5)",
                  "number",
                ),
              )}
              {field("persona.interruption", "Réaction aux interruptions")}
              {field("persona.silence", "Réaction au silence")}
              {field(
                "silence_seconds",
                "Silence avant relance (4 à 30 s)",
                "number",
                4,
                30,
              )}
              {field("persona.examples", "Exemples de répliques", "long")}
            </TabsContent>
            {(["stages", "facts"] as const).map((key) => {
              const arr = key === "stages" ? stages : facts;
              return (
                <TabsContent
                  key={key}
                  value={key === "stages" ? "flow" : "facts"}
                  className="space-y-4"
                >
                  <p className="text-sm text-muted-foreground">
                    {key === "stages"
                      ? "Les étapes se déclenchent dans l’ordre."
                      : "Chaque fait reste privé jusqu’à sa découverte."}{" "}
                    Indiquez les mots attendus et séparez les variantes par |,
                    par exemple « tarif | prix | combien ».
                  </p>
                  {arr.fields.map((f, i) => (
                    <fieldset
                      key={f.id}
                      className={grid + " rounded-2xl border p-4"}
                    >
                      <legend className="px-2 font-bold">{i + 1}</legend>
                      {field(`${key}.${i}.condition`, "Déclencheur")}
                      {field(
                        `${key}.${i}.response`,
                        key === "facts"
                          ? "Information à révéler"
                          : "Réaction ou objection",
                      )}
                      {key === "stages" &&
                        field(
                          `${key}.${i}.concession`,
                          "Condition de concession",
                        )}
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => arr.remove(i)}
                      >
                        <Trash2 />
                        Retirer
                      </Button>
                    </fieldset>
                  ))}
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() =>
                      arr.append({
                        condition: "",
                        response: "",
                        concession: "",
                      })
                    }
                  >
                    <Plus />
                    {key === "stages" ? "Ajouter une étape" : "Ajouter un fait"}
                  </Button>
                </TabsContent>
              );
            })}
            <TabsContent value="rules" className="space-y-4">
              {kind === "scenario" &&
                select(
                  "rubric_id",
                  "Grille commune",
                  options(rubrics.data),
                  true,
                )}
              <p className="text-sm text-muted-foreground">
                Les points du scénario sont indépendants du niveau linguistique.
                Chaque attribution exige une réponse vérifiable.
              </p>
              {rules.fields.map((f, i) => (
                <fieldset
                  key={f.id}
                  className={grid + " rounded-2xl border p-4"}
                >
                  {field(
                    `rules.${i}.condition`,
                    "Comportement attendu ou pénalisé",
                  )}
                  {field(`rules.${i}.explanation`, "Explication pour l’élève")}
                  {field(
                    `rules.${i}.points`,
                    "Points (−20 à +20)",
                    "number",
                    -20,
                    20,
                  )}
                  {field(
                    `rules.${i}.limit`,
                    "Occurrences maximales (1 à 5)",
                    "number",
                    1,
                    5,
                  )}
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => rules.remove(i)}
                  >
                    <Trash2 />
                    Retirer
                  </Button>
                </fieldset>
              ))}
              <Button
                type="button"
                variant="outline"
                onClick={() =>
                  rules.append({
                    condition: "",
                    points: 2,
                    limit: 1,
                    explanation: "",
                  })
                }
              >
                <Plus />
                Ajouter une règle
              </Button>
            </TabsContent>
            <TabsContent value="policy" className={grid}>
              {field("scope", "Périmètre autorisé", "long")}
              <div className="space-y-2">
                <Label htmlFor="forbidden">
                  Demandes interdites, une par ligne
                </Label>
                <Controller
                  name="forbidden"
                  control={control}
                  render={({ field: f }) => (
                    <Textarea
                      id="forbidden"
                      value={f.value.join("\n")}
                      onChange={(e) =>
                        f.onChange(
                          e.target.value ? e.target.value.split("\n") : [],
                        )
                      }
                    />
                  )}
                />
              </div>
              {field("redirect", "Redirection dans le rôle")}
              <p className="text-sm text-muted-foreground">
                Première demande interdite, redirection. Deuxième,
                avertissement. Troisième, fin de la séance et journalisation.
              </p>
            </TabsContent>
            <TabsContent value="pair" className={grid}>
              {(["section_a", "section_b"] as const).map((k) =>
                select(
                  k,
                  sections[k],
                  options(topics.data?.filter((t) => t.data.section === k)),
                  true,
                ),
              )}
            </TabsContent>
            <TabsContent value="test">
              <Lab data={data} />
            </TabsContent>
          </CardContent>
        </Card>
      </Tabs>
      {Object.keys(errors).length > 0 && (
        <p role="alert">
          Complétez les champs obligatoires et vérifiez les valeurs numériques
          et le lien de l’image. Champs à vérifier ·{" "}
          {Object.keys(errors).join(", ")}
        </p>
      )}
      {changes.isError && (
        <p role="alert" className="text-destructive">
          {changes.error.message}
        </p>
      )}
      <div className="flex flex-wrap justify-end gap-2">
        <Button size="xl" variant="outline" disabled={changes.isPending}>
          Enregistrer le brouillon
        </Button>
        <Button
          type="button"
          size="xl"
          disabled={changes.isPending}
          onClick={() => void save(true)}
        >
          <Check />
          Publier
        </Button>
      </div>
    </form>
  );
}
export function Studio() {
  const [kind, setKind] = useState<Kind>("scenario");
  const [editing, setEditing] = useState<Partial<Row> | null>(null);
  const [term, setTerm] = useState("");
  const list = useList(kind);
  const query = useQueryClient();
  const legacy = useMutation({
    mutationFn: () =>
      request(z.object({ count: z.number() }), base + "/import", {
        method: "POST",
      }),
    onSuccess: () =>
      query.invalidateQueries({ queryKey: ["studio", "scenario"] }),
  });

  const incidents = useQuery({
    queryKey: ["studio", "incidents"],
    queryFn: () =>
      request(z.array(incident), base + "?kind=incident&limit=100"),
    enabled: kind === "incident",
  });
  const result = kind === "incident" ? incidents : list;
  const rows = list.data?.filter((r) =>
    r.data.title.toLowerCase().includes(term.toLowerCase()),
  );
  return (
    <AdminLayout>
      <div className="mx-auto w-full min-w-0 max-w-6xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold tracking-tight">
              Expression orale
            </h1>
            <p className="mt-2 text-muted-foreground">
              Préparez les échanges et testez les réactions de l’interlocuteur.
            </p>
          </div>
          {!editing && kind === "scenario" && (
            <div className="flex flex-col gap-1">
              <Button
                variant="outline"
                className="min-h-11"
                disabled={legacy.isPending}
                onClick={() => legacy.mutate()}
              >
                Importer les anciens scénarios
              </Button>
              {legacy.data && (
                <span role="status" className="text-sm">
                  {legacy.data.count
                    ? legacy.data.count + " brouillon(s) importé(s)"
                    : "Aucun scénario à importer"}
                  {legacy.data.count === 50 ? " · Relancer pour la suite" : ""}
                </span>
              )}
              {legacy.isError && <span role="alert">Import indisponible</span>}
            </div>
          )}
          {!editing && kind !== "incident" && (
            <Button
              size="xl"
              onClick={() =>
                setEditing(kind === "policy" ? (rows?.[0] ?? {}) : {})
              }
            >
              <Plus />
              {kind === "policy"
                ? "Règles globales"
                : kind === "scenario"
                  ? "Créer un scénario"
                  : "Créer une fiche"}
            </Button>
          )}
        </div>
        {editing ? (
          <Editor current={editing} kind={kind} back={() => setEditing(null)} />
        ) : (
          <>
            <Tabs
              value={kind}
              onValueChange={(v) => {
                setKind(v as Kind);
                setTerm("");
              }}
            >
              <TabsList className="h-auto w-full flex-wrap rounded-2xl">
                {Object.entries(labels).map(([k, l]) => (
                  <TabsTrigger className="min-h-11" value={k} key={k}>
                    {l}
                  </TabsTrigger>
                ))}
              </TabsList>
              <TabsContent className="mt-5 space-y-5" value={kind}>
                {kind !== "incident" && (
                  <Input
                    aria-label="Rechercher par titre"
                    placeholder="Rechercher par titre…"
                    className="h-11 max-w-md"
                    value={term}
                    onChange={(e) => setTerm(e.target.value)}
                  />
                )}
                {result.isPending ? (
                  <p role="status">Chargement…</p>
                ) : result.isError ? (
                  <Button
                    variant="outline"
                    onClick={() => void result.refetch()}
                  >
                    Réessayer
                  </Button>
                ) : kind === "incident" ? (
                  incidents.data?.length ? (
                    incidents.data.map((r) => (
                      <article
                        className="space-y-2 rounded-2xl border p-4"
                        key={r.item_id}
                      >
                        <strong>
                          {r.data.title} ·{" "}
                          {new Date(r.created_at).toLocaleString("fr-FR")}
                        </strong>
                        <p>{r.data.text}</p>
                        <p className="text-sm">
                          Session {r.data.session} · {r.data.count}/3
                        </p>
                      </article>
                    ))
                  ) : (
                    <p>Aucun incident signalé.</p>
                  )
                ) : !rows?.length ? (
                  <Card>
                    <CardHeader>
                      <CardTitle as="h2">
                        {term ? "Aucun résultat" : "Aucune fiche"}
                      </CardTitle>
                      <CardDescription>
                        {term
                          ? "Essayez un autre titre."
                          : "Créez une fiche puis publiez-la pour la rendre disponible."}
                      </CardDescription>
                    </CardHeader>
                  </Card>
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Titre</TableHead>
                        <TableHead>État</TableHead>
                        <TableHead className="hidden sm:table-cell">
                          Version
                        </TableHead>
                        <TableHead>Actions</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {rows.map((r) => (
                        <TableRow key={r.item_id}>
                          <TableCell className="max-w-52 whitespace-normal break-words">
                            <strong>{r.data.title}</strong>
                            {kind === "scenario" && (
                              <p>
                                {sections[r.data.section]} · {r.data.level}
                              </p>
                            )}
                          </TableCell>
                          <TableCell>
                            <Badge
                              variant={r.published ? "secondary" : "outline"}
                            >
                              {r.published ? "Publié" : "Brouillon"}
                            </Badge>
                          </TableCell>
                          <TableCell className="hidden sm:table-cell">
                            {r.version}
                          </TableCell>
                          <TableCell>
                            <div className="flex flex-wrap gap-1">
                              <Button
                                variant="outline"
                                className="min-h-11"
                                onClick={() => setEditing(r)}
                              >
                                Ouvrir
                              </Button>
                              {kind !== "policy" && (
                                <Button
                                  variant="ghost"
                                  className="size-11"
                                  aria-label={"Dupliquer " + r.data.title}
                                  onClick={() =>
                                    setEditing({
                                      data: {
                                        ...r.data,
                                        title: r.data.title + " (copie)",
                                      },
                                    })
                                  }
                                >
                                  <Copy />
                                </Button>
                              )}
                            </div>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </TabsContent>
            </Tabs>
          </>
        )}
        <div className="flex justify-end">
          <MicroFeedbackWidget inline />
        </div>
      </div>
    </AdminLayout>
  );
}
