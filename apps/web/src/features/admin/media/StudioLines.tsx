import { Fragment, useRef, useState, type MouseEvent } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Mic,
  Pause,
  Pencil,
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
  cueGroups,
  isSpokenCue,
  words,
  type Line,
  type Script,
  type Voice,
  type Delivery,
} from "./studioApi";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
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
  const textField = useRef<HTMLTextAreaElement>(null);
  const [name, rename] = useState(l?.speaker ?? script.cast[0].name),
    [error, fail] = useState("");
  function save(remove = false, split = false) {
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
        if (split) {
          const at = textField.current?.selectionStart ?? 0;
          const left = value.slice(0, at).trim();
          const right = value.slice(at).trim();
          if (!left || !right || (value[at]?.trim() && value[at - 1]?.trim()))
            throw Error(
              "Placez le curseur entre deux mots à l’endroit où le ton change.",
            );
          const original = result.script.lines[edit];
          const boundary = words(left).length;
          const secondId = "TURN_" + crypto.randomUUID();
          const divide = (list: Line["cues"]) =>
            list
              .filter((c) => c.pos >= boundary)
              .map((c) => ({ ...c, pos: c.pos - boundary }));
          result.script.lines.splice(
            edit,
            1,
            {
              ...original,
              text: left,
              cues: original.cues.filter((c) => c.pos < boundary),
              removed: original.removed.filter((c) => c.pos < boundary),
            },
            {
              ...original,
              turn_id: secondId,
              text: right,
              cues: divide(original.cues),
              removed: divide(original.removed),
            },
          );
          if (result.retag.includes(original.turn_id))
            result.retag.push(secondId);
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
      description="Utilisez … pour une hésitation et les MAJUSCULES sur un seul mot pour l’accentuer. Si le ton change, créez une deuxième réplique. Une réécriture importante relance le balisage IA."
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
        ref={textField}
        id="studio-text"
        value={value}
        onChange={(e) => set(e.target.value)}
      />
      {l && script.lines.length < 40 && (
        <Button variant="outline" onClick={() => save(false, true)}>
          Scinder au curseur
        </Button>
      )}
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
  canGenerate,
  playingWord,
  onPlaybackChange,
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
  canGenerate: boolean;
  playingWord?: number;
  onPlaybackChange: (clock: { time: number; duration: number } | null) => void;
  auto: () => void;
}) {
  const [insertion, move] = useState<{ pos: number; index?: number } | null>(
    null,
  );
  const [delivery, showDelivery] = useState(false);
  const addButton = useRef<HTMLButtonElement>(null);
  const tokens = words(line.text);
  const cursor = active ? insertion : null;
  const existing = line.cues.findIndex((c) => c.pos === cursor?.pos);
  const selected = cursor?.index ?? (existing >= 0 ? existing : undefined);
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
    if (
      selected !== undefined &&
      line.cues.some((c, i) => c.pos === pos && i !== selected)
    )
      return;
    if (cursor?.index !== undefined)
      update({
        ...line,
        cues: line.cues.map((c, i) =>
          i === selected ? { ...c, pos, manual: true } : c,
        ),
      });
    move({ pos, index: cursor?.index });
  }
  return (
    <article
      className={
        "min-w-0 rounded-2xl border bg-card p-3 " +
        (playingWord !== undefined
          ? "border-primary bg-accent/45 ring-1 ring-primary"
          : active
            ? "border-primary"
            : "border-border")
      }
      data-playing={playingWord !== undefined || undefined}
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
        {playingWord !== undefined && (
          <small className="font-medium text-primary-text">En lecture</small>
        )}
        {dirty && <small className="text-primary-text">Modifié</small>}
        {play && (
          <AudioPlayer
            variant="button"
            title={"Réplique de " + line.speaker}
            src={play}
            onPlaybackChange={onPlaybackChange}
          />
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
          size="sm"
          disabled={!canGenerate}
          aria-label={
            (play ? "Régénérer" : "Générer") + " la réplique de " + line.speaker
          }
          onClick={generate}
          title="Nouvelle prise · 1 appel Gemini"
        >
          <RefreshCw /> {play ? "Régénérer" : "Générer"}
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
          const pos = locationAt(e);
          if (line.cues.some((c, i) => c.pos === pos && i !== ix)) return;
          update({
            ...line,
            cues: line.cues.map((c, i) =>
              i === ix ? { ...c, manual: true, pos } : c,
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
                    {isSpokenCue(c.label) ? (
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
            {word && (
              <span
                data-word={j}
                className={
                  playingWord === j
                    ? "rounded bg-primary text-primary-foreground underline"
                    : undefined
                }
                aria-current={playingWord === j ? "true" : undefined}
              >
                {word}
              </span>
            )}{" "}
          </Fragment>
        ))}
      </div>
      {cursor && (
        <Dialog
          open
          onOpenChange={(o) => {
            if (!o) move(null);
          }}
        >
          <DialogContent
            className="max-h-[92dvh] w-[min(94vw,30rem)] overflow-y-auto rounded-2xl"
            onCloseAutoFocus={(e) => {
              e.preventDefault();
              addButton.current?.focus();
            }}
          >
            <DialogHeader>
              <DialogTitle>Tags vocaux</DialogTitle>
              <DialogDescription>
                Placez un seul tag entre deux propositions. Réservez les pauses
                aux temps forts.
              </DialogDescription>
            </DialogHeader>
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
            </div>
            <Command label="Rechercher un tag" loop>
              <CommandInput
                aria-label="Rechercher un tag"
                placeholder="Rechercher un tag…"
                autoFocus
              />
              <CommandList>
                <CommandEmpty className="p-3 text-muted-foreground">
                  Aucun tag trouvé.
                </CommandEmpty>
                {Object.entries(cueGroups).map(([group, entries]) => (
                  <CommandGroup key={group} heading={group}>
                    {entries.map((tag) => (
                      <CommandItem
                        key={tag}
                        value={tag}
                        keywords={[group]}
                        disabled={
                          line.cues.length >= 64 && selected === undefined
                        }
                        onSelect={() => add(tag)}
                      >
                        {tag}
                      </CommandItem>
                    ))}
                  </CommandGroup>
                ))}
              </CommandList>
            </Command>
          </DialogContent>
        </Dialog>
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
          ref={addButton}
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
          disabled={!canGenerate}
          aria-label="Auto-tag de la réplique"
          onClick={auto}
        >
          <Sparkles />
        </Button>
      </div>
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
