import { useState } from "react";
import { AudioLines, Check, Play, Plus, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AudioPlayer } from "@/components/common/AudioPlayer";
import { Choice, SheetDialog } from "./StudioControls";
import {
  sampleUrl,
  type Studio,
  type Action,
  type Voice,
  type Design,
  type Speaker,
} from "./studioApi";

const gender: Record<string, string> = {
  female: "Féminin",
  male: "Masculin",
  neutral: "Neutre",
};
const pitch: Record<string, string> = {
  medium: "Médium",
  low: "Grave",
  high: "Aiguë",
};
const initial: Design = {
  base: null,
  gender: "female",
  age: "Adulte",
  accent: "Paris",
  pitch: "Médium",
  tone: "Chaleureux",
  description: "",
};
export function StudioVoices({
  voices,
  studio,
  person,
  select,
  run,
  turn,
  busy,
}: {
  voices: Voice[];
  studio: Studio;
  person: Speaker;
  select: (v: string) => void;
  run: (a: Action) => void;
  turn: string;
  busy: boolean;
}) {
  const [modal, open] = useState<"list" | "design" | null>(null);
  const [now] = useState(Date.now);
  const [design, change] = useState(initial);
  const [filter, setFilter] = useState({
    gender: "all",
    pitch: "all",
    age: "all",
    accent: "all",
    search: "",
  });
  const [pick, setPick] = useState(person.voice);
  const [url, setUrl] = useState("");
  const current = studio.voices.find((v) => v.id === person.voice);
  const base = current?.design.base ?? person.voice;
  const others = studio.script.cast.filter((p) => p.name !== person.name);
  const shared = others.find(
    (p) =>
      design.base &&
      (p.voice === design.base ||
        studio.voices.find((v) => v.id === p.voice)?.design.base ===
          design.base),
  );
  const chosen = voices.find((v) => v.id === person.voice);
  const quick = [
    ...(chosen ? [chosen] : []),
    ...voices.filter((v) => v.featured && v !== chosen),
  ].slice(0, current ? 2 : 3);
  const filtered = voices.filter(
    (v) =>
      (filter.gender === "all" || v.gender === filter.gender) &&
      (filter.pitch === "all" || v.pitch === filter.pitch) &&
      (filter.accent === "all" || v.accent === filter.accent) &&
      (filter.age === "all" ||
        (v.age &&
          (v.age < 30 ? "young" : v.age < 55 ? "adult" : "senior") ===
            filter.age)) &&
      [v.name, v.tone, v.accent]
        .join(" ")
        .toLowerCase()
        .includes(filter.search.toLowerCase()),
  );
  const voicesSelect = Object.fromEntries(
    voices.map((v) => [v.id, v.name + " · " + v.accent]),
  );
  function card(v: Voice, full = false) {
    const active = (full ? pick : person.voice) === v.id;
    return (
      <div
        key={v.id}
        className={
          "flex min-w-0 items-center gap-1 rounded-xl border p-1.5 " +
          (active ? "border-primary/45 bg-accent" : "bg-card")
        }
      >
        <Button
          aria-pressed={active}
          variant="ghost"
          onClick={() => (full ? setPick(v.id) : select(v.id))}
          className="h-auto min-w-0 flex-1 justify-start rounded-lg p-1 text-left whitespace-normal text-foreground"
        >
          <span className="grid size-8 shrink-0 place-items-center rounded-full bg-muted text-primary-text">
            {active ? <Check /> : <AudioLines />}
          </span>
          <span className="grid min-w-0 gap-0.5">
            <span className="flex flex-wrap items-baseline gap-x-1.5">
              <b className="break-words">{v.name}</b>
              {v.age && (
                <span className="text-xs text-muted-foreground">
                  {v.age} ans
                </span>
              )}
            </span>
            <span className="text-xs text-muted-foreground">
              {[
                v.accent,
                v.tone,
                full ? gender[v.gender] : null,
                full ? pitch[v.pitch] : null,
              ]
                .filter(Boolean)
                .join(" · ")}
            </span>
          </span>
        </Button>
        {v.sample && (
          <Button
            variant="outline"
            size="icon"
            aria-label={"Écouter " + v.name}
            onClick={() => setUrl(sampleUrl(v.id))}
          >
            <Play className="size-3.5" />
          </Button>
        )}
      </div>
    );
  }
  const test = (id: string) => (
    <Button
      variant="outline"
      disabled={busy || !studio.enabled}
      className="min-h-10 h-auto whitespace-normal"
      onClick={() => {
        close();
        run({ mode: "sample", voice: id, turn_ids: [turn] });
      }}
    >
      <Sparkles />
      Essayer sur la réplique · 1 appel IA
    </Button>
  );
  const player = url ? (
    <AudioPlayer variant="inline" src={url} key={url} title="Extrait de voix" />
  ) : null;
  const close = () => {
    open(null);
    setUrl("");
  };
  return (
    <div className="grid min-w-0 gap-2">
      <div className="flex items-center justify-between">
        <b>Voix</b>
        <Button
          size="sm"
          variant="link"
          onClick={() => {
            setPick(person.voice);
            open("list");
          }}
        >
          Voir tout
        </Button>
      </div>
      {current && (
        <div className="rounded-xl border border-primary/40 bg-accent p-3">
          <b>Voix personnalisée</b>
          <p className="text-xs">
            {[
              current.design.age,
              current.design.accent,
              current.design.tone,
            ].join(" · ")}
          </p>
          <p className="text-xs">
            {Date.parse(current.expires) <= now
              ? "Voix expirée · recréez-la"
              : "Expire le " +
                new Date(current.expires).toLocaleDateString("fr-FR")}
          </p>
        </div>
      )}
      {quick.map((v) => card(v))}
      {!modal && player}
      <Button
        variant="ghost"
        size="sm"
        className="min-h-9 text-primary-text"
        onClick={() => {
          change(
            current?.design ?? {
              ...initial,
              gender: chosen?.gender === "male" ? "male" : "female",
            },
          );
          open("design");
        }}
      >
        <Plus />
        {current ? "Recréer cette voix" : "Créer une voix IA"}
      </Button>
      {modal === "list" && (
        <SheetDialog
          title="Bibliothèque de voix"
          description="Les âges décrivent les personnages vocaux. Les extraits enregistrés sont disponibles sans consommer de crédits."
          close={close}
          accept={() => {
            select(pick);
            close();
          }}
          label="Choisir la voix"
        >
          <Input
            aria-label="Rechercher une voix"
            placeholder="Nom, accent, timbre…"
            value={filter.search}
            onChange={(e) => setFilter({ ...filter, search: e.target.value })}
          />
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {(
              [
                ["gender", "Genre", gender],
                [
                  "age",
                  "Âge perçu",
                  { young: "Jeune adulte", adult: "Adulte", senior: "Senior" },
                ],
                ["accent", "Accent", { Paris: "Paris", Montréal: "Montréal" }],
                ["pitch", "Hauteur", pitch],
              ] as const
            ).map(([key, title, list]) => (
              <Choice
                key={key}
                label={title}
                value={filter[key]}
                set={(v) => setFilter({ ...filter, [key]: v })}
                options={{ all: "Tous", ...list }}
              />
            ))}
          </div>
          <Tabs defaultValue="tef">
            <TabsList className="w-full">
              <TabsTrigger value="tef">Sélection TEF</TabsTrigger>
              <TabsTrigger value="all">Toutes les voix</TabsTrigger>
            </TabsList>
            {["tef", "all"].map((tab) => (
              <TabsContent
                value={tab}
                key={tab}
                className="grid max-h-64 grid-cols-1 gap-2 overflow-y-auto p-1 sm:grid-cols-2"
              >
                {filtered
                  .filter((v) => tab === "all" || v.featured)
                  .map((v) => card(v, true))}
                {!filtered.some((v) => tab === "all" || v.featured) && (
                  <p>Aucun résultat.</p>
                )}
              </TabsContent>
            ))}
          </Tabs>
          {player}
          {test(pick)}
          {others.find((x) => x.voice === pick) && (
            <p role="status">
              Cette voix est déjà utilisée par{" "}
              {others.find((x) => x.voice === pick)?.name}.
            </p>
          )}
        </SheetDialog>
      )}
      {modal === "design" && (
        <SheetDialog
          title="Créer une voix IA"
          description="La création utilise le quota Gemini. Écoutez le résultat avant de l’attribuer à cet intervenant."
          close={close}
        >
          <Choice
            label="Voix de départ"
            options={{
              none: "Créer une identité indépendante",
              ...voicesSelect,
            }}
            value={design.base ?? "none"}
            set={(id) => change({ ...design, base: id === "none" ? null : id })}
          />
          {shared && (
            <p role="status" className="text-sm text-primary-text">
              Même base que {shared.name}. Les voix peuvent se ressembler.
            </p>
          )}
          <div className="grid gap-3 sm:grid-cols-2">
            <Choice
              label="Genre"
              value={design.gender}
              options={{ female: "Féminin", male: "Masculin" }}
              set={(v) => change({ ...design, gender: v })}
            />
            {(
              [
                ["age", "Âge", ["Jeune adulte", "Adulte", "Senior"]],
                [
                  "accent",
                  "Accent",
                  [
                    "Paris",
                    "Québec",
                    "Marseille",
                    "Belgique",
                    "Maroc",
                    "Canada hors Québec",
                    "Français langue seconde",
                  ],
                ],
                ["pitch", "Hauteur", Object.values(pitch)],
                [
                  "tone",
                  "Timbre",
                  ["Chaleureux", "Rauque", "Doux", "Clair", "Nasillard"],
                ],
              ] as [keyof Design, string, string[]][]
            ).map(([key, title, values]) => (
              <Choice
                key={key}
                label={title}
                options={values}
                value={design[key] ?? ""}
                set={(v) => change({ ...design, [key]: v })}
              />
            ))}
          </div>
          <Label htmlFor="studio-description">Description facultative</Label>
          <Textarea
            id="studio-description"
            maxLength={500}
            value={design.description}
            onChange={(e) => change({ ...design, description: e.target.value })}
          />
          {voices.find((x) => x.id === (design.base ?? base))?.sample && (
            <AudioPlayer
              src={sampleUrl(design.base ?? base)}
              variant="inline"
              title="Voix de référence"
            />
          )}
          <Button
            disabled={!studio.enabled || busy}
            className="min-h-11"
            onClick={() => {close();run({ mode: "design", design })}}
          >
            <Sparkles />
            Générer un aperçu · 1 création IA
          </Button>
        </SheetDialog>
      )}
    </div>
  );
}
