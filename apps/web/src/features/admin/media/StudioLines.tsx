import { Fragment, useState, type MouseEvent } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Mic,
  Pause,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  Smile,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { AudioPlayer } from "@/components/common/AudioPlayer";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { DeliveryDialog, SheetDialog } from "./StudioControls";
import {
  applyText,
  cues,
  words,
  type Line,
  type Script,
  type Voice,
  type Delivery,
} from "./studioApi";
import { formatDialogue } from "./listeningTranscript";

export function TextDialog({
  script,
  voices,
  close,
  apply,
  edit,
}: {
  script: Script;
  voices: Voice[];
  close: () => void;
  apply: (s: Script, ids: string[]) => void;
  edit: number | "raw";
}) {
  const raw = edit === "raw",
    l = raw ? undefined : script.lines[edit];
  const [mono, setMono] = useState(script.lines.length === 1);
  const [value, set] = useState(
    raw
      ? mono
        ? script.lines[0].text
        : formatDialogue(script.lines)
      : (l?.text ?? ""),
  );
  const [name, rename] = useState(l?.speaker ?? script.cast[0].name),
    [error, fail] = useState("");
  function save(remove = false) {
    try {
      let result;
      if (raw) result = applyText(value, script, mono, voices);
      else {
        const rows = script.lines.map((x) => ({
          speaker: x.speaker,
          text: x.text,
        }));
        if (remove) rows.splice(edit, 1);
        else {
          if (!name.trim() || !value.trim())
            throw Error("Indiquez le nom et le texte.");
          rows[edit] = { speaker: name.trim(), text: value.trim() };
        }
        result = applyText(
          rows.length === 1 ? rows[0].text : formatDialogue(rows),
          script,
          rows.length === 1,
          voices,
        );
        if (
          rows.length === 1 &&
          rows[0].speaker !== result.script.lines[0].speaker
        ) {
          result.script.lines[0].speaker = rows[0].speaker;
          result.script.cast = [
            script.cast.find((s) => s.name === rows[0].speaker) ?? {
              ...script.cast[0],
              name: rows[0].speaker,
            },
          ];
        }
      }
      apply(result.script, result.retag);
      close();
    } catch (e) {
      fail(
        e instanceof Error && e.name !== "ZodError"
          ? e.message
          : "Vérifiez la longueur et le format du texte.",
      );
    }
  }
  return (
    <SheetDialog
      title={
        raw
          ? "Transcript brut"
          : l
            ? "Modifier la réplique"
            : "Ajouter une réplique"
      }
      close={close}
      description="Les mots sont synchronisés dans les deux vues. Les tags restent dans le studio. Une réécriture importante relance le balisage IA des lignes concernées."
      accept={() => save()}
    >
      {raw ? (
        <div className="flex gap-2">
          <Button
            variant={mono ? "default" : "outline"}
            onClick={() => setMono(true)}
          >
            Monologue
          </Button>
          <Button
            variant={mono ? "outline" : "default"}
            onClick={() => setMono(false)}
          >
            Dialogue
          </Button>
        </div>
      ) : (
        <>
          <Label htmlFor="speaker-name">Intervenant</Label>
          <Input
            id="speaker-name"
            value={name}
            maxLength={100}
            onChange={(e) => rename(e.target.value)}
          />
        </>
      )}
      <Label htmlFor="studio-text">
        {raw && !mono
          ? "Une ligne par réplique au format « Nom : texte »"
          : "Texte"}
      </Label>
      <Textarea
        className={raw ? "min-h-64" : "min-h-32"}
        id="studio-text"
        value={value}
        onChange={(e) => set(e.target.value)}
      />
      {l && script.lines.length > 1 && (
        <Button variant="destructive" onClick={() => save(true)}>
          <Trash2 />
          Retirer du brouillon
        </Button>
      )}
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
    </SheetDialog>
  );
}

function locationAt(e: MouseEvent<HTMLDivElement>) {
  let nearest = Infinity,
    pos = 0;
  for (const span of e.currentTarget.querySelectorAll<HTMLElement>(
    "[data-word]",
  )) {
    const r = span.getBoundingClientRect();
    for (const side of [0, 1]) {
      const cost =
        Math.abs(e.clientX - (side ? r.right : r.left)) +
        8 * Math.max(0, r.top - e.clientY, e.clientY - r.bottom);
      if (cost < nearest) {
        nearest = cost;
        pos = Number(span.dataset.word) + side;
      }
    }
  }
  return pos;
}

export function StudioLine({
  line,
  active,
  dirty,
  profile,
  voice,
  choose,
  update,
  edit,
  play,
  generate,
  auto,
}: {
  line: Line;
  active: boolean;
  dirty: boolean;
  profile: Delivery;
  voice: string;
  choose: () => void;
  update: (line: Line) => void;
  edit: () => void;
  play?: string;
  generate: () => void;
  auto: () => void;
}) {
  const [insertion, move] = useState<{ pos: number; index?: number } | null>(
    null,
  );
  const [delivery, showDelivery] = useState(false),
    [listening, listen] = useState(false);
  const tokens = words(line.text);
  const cursor = active ? insertion : null;
  const selected = cursor?.index;
  const remove = (index: number) => {
    update({
      ...line,
      cues: line.cues.filter((_, i) => i !== index),
      removed: [...line.removed, line.cues[index]].slice(-64),
    });
    move(null);
  };
  function add(label: Line["cues"][number]["label"]) {
    if (!cursor) return;
    const next = { label, pos: cursor.pos, manual: true };
    update({
      ...line,
      cues:
        selected === undefined
          ? [...line.cues, next]
          : line.cues.map((c, i) => (i === selected ? next : c)),
      removed:
        selected === undefined
          ? line.removed
          : [...line.removed, line.cues[selected]].slice(-64),
    });
    move(null);
  }
  function shift(pos: number) {
    if (selected !== undefined)
      update({
        ...line,
        cues: line.cues.map((c, i) =>
          i === selected ? { ...c, pos, manual: true } : c,
        ),
      });
    move({ pos, index: selected });
  }
  return (
    <article
      className={
        "min-w-0 rounded-2xl border bg-card p-3 " +
        (active ? "border-primary" : "border-border")
      }
      onKeyDown={(e) => {
        if (!cursor) return;
        if (e.key === "Escape") move(null);
        if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
          e.preventDefault();
          shift(
            Math.max(
              0,
              Math.min(
                tokens.length,
                cursor.pos + (e.key === "ArrowLeft" ? -1 : 1),
              ),
            ),
          );
        }
      }}
    >
      <div className="flex flex-wrap items-center gap-1">
        <Button
          aria-pressed={active}
          className="h-auto min-w-0 flex-1 justify-start px-0 text-foreground"
          variant="ghost"
          onClick={choose}
        >
          <Avatar size="sm">
            <AvatarFallback className="bg-accent text-primary-text">
              {line.speaker.slice(0, 1)}
            </AvatarFallback>
          </Avatar>
          <b className="truncate">{line.speaker}</b>
          <span className="hidden truncate text-xs text-muted-foreground sm:inline">
            {voice}
          </span>
        </Button>
        {dirty && <small className="text-primary-text">Modifié</small>}
        {play && (
          <Button
            variant="ghost"
            size="icon"
            aria-label="Écouter la réplique"
            onClick={() => listen(!listening)}
          >
            <Play />
          </Button>
        )}
        <Button
          variant="ghost"
          size="icon"
          aria-label="Modifier la réplique"
          onClick={edit}
        >
          <Pencil />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Régénérer la réplique"
          onClick={generate}
          title="Nouvelle prise · 1 appel Gemini"
        >
          <RefreshCw />
        </Button>
      </div>
      <div
        className="cursor-text py-2 text-[15px] leading-loose break-words"
        onClick={(e) => {
          if ((e.target as HTMLElement).closest("button")) return;
          choose();
          shift(locationAt(e));
        }}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          if (e.dataTransfer.getData("turn") !== line.turn_id) return;
          const ix = Number(e.dataTransfer.getData("index"));
          update({
            ...line,
            cues: line.cues.map((c, i) =>
              i === ix ? { ...c, manual: true, pos: locationAt(e) } : c,
            ),
          });
          move(null);
        }}
      >
        {[...tokens, ""].map((word, j) => (
          <Fragment key={j}>
            {line.cues.map((c, k) =>
              c.pos !== j ? null : (
                <span
                  key={k}
                  draggable
                  onDragStart={(e) => {
                    e.dataTransfer.setData("turn", line.turn_id);
                    e.dataTransfer.setData("index", String(k));
                  }}
                  className={
                    "mr-1 inline-flex items-center rounded-lg bg-accent align-middle " +
                    (selected === k ? "ring-2 ring-primary" : "")
                  }
                >
                  <Button
                    variant="ghost"
                    size="xs"
                    aria-label={"Modifier " + c.label}
                    className="h-7 cursor-grab pr-0 text-primary-text"
                    onClick={() => {
                      choose();
                      move({ pos: j, index: k });
                    }}
                  >
                    {cues.indexOf(c.label) >= 5 ? (
                      <Mic className="size-3" />
                    ) : (
                      <Pause className="size-3" />
                    )}
                    {c.label}
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    aria-label={"Supprimer " + c.label}
                    onClick={() => remove(k)}
                  >
                    <X />
                  </Button>
                </span>
              ),
            )}
            {cursor?.pos === j && (
              <span
                aria-hidden
                className="inline-block h-5 w-0.5 bg-primary align-middle"
              />
            )}
            {word && <span data-word={j}>{word}</span>}{" "}
          </Fragment>
        ))}
      </div>
      {cursor && (
        <div className="mb-2 rounded-xl border bg-muted/60 p-2">
          <div className="flex items-center gap-1 text-xs">
            <b aria-live="polite" className="mr-auto break-words">
              {selected === undefined ? "Insérer" : "Modifier"} ·{" "}
              {cursor.pos === tokens.length
                ? "à la fin"
                : "avant « " + tokens[cursor.pos] + " »"}
            </b>
            <Button
              variant="outline"
              size="icon-sm"
              aria-label="Reculer le tag"
              disabled={!cursor.pos}
              onClick={() => shift(cursor.pos - 1)}
            >
              <ArrowLeft />
            </Button>
            <Button
              variant="outline"
              size="icon-sm"
              aria-label="Avancer le tag"
              disabled={cursor.pos === tokens.length}
              onClick={() => shift(cursor.pos + 1)}
            >
              <ArrowRight />
            </Button>
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label="Fermer les tags"
              onClick={() => move(null)}
            >
              <X />
            </Button>
          </div>
          <div className="mt-1 flex flex-wrap gap-1">
            {cues.map((c) => (
              <Button
                key={c}
                size="sm"
                variant="outline"
                className="bg-card"
                disabled={line.cues.length >= 64 && selected === undefined}
                onClick={() => add(c)}
              >
                {c}
              </Button>
            ))}
          </div>
        </div>
      )}
      {active && !cursor && (
        <p className="mb-2 text-xs text-muted-foreground">
          Cliquez dans la phrase pour insérer un tag.
        </p>
      )}
      <div className="flex flex-wrap items-center gap-1">
        <Button
          variant="ghost"
          size="sm"
          className="mr-auto"
          onClick={() => showDelivery(true)}
        >
          <Smile />
          {(line.override ?? profile).mood}
          {line.override ? " · personnalisé" : ""}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          className="bg-accent text-primary-text"
          onClick={() => {
            choose();
            move(cursor ? null : { pos: 0 });
          }}
        >
          <Plus />
          Ajouter un tag
        </Button>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Auto-tag de la réplique"
          onClick={auto}
        >
          <Sparkles />
        </Button>
      </div>
      {play && listening && (
        <AudioPlayer variant="inline" title="Voix sans effets" src={play} />
      )}
      {delivery && (
        <DeliveryDialog
          delivery={line.override ?? profile}
          close={() => showDelivery(false)}
          apply={(override) => {
            update({ ...line, override });
            showDelivery(false);
          }}
          inherit={() => {
            update({ ...line, override: null });
            showDelivery(false);
          }}
        />
      )}
    </article>
  );
}
