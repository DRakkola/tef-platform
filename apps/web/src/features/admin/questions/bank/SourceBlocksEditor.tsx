import { Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
  CardFooter,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import type { RichBlock } from "./contracts";
import { record } from "./documentSource";

const names: Record<string, string> = {
  paragraph: "Paragraphe",
  heading: "Titre",
  field_group: "Informations",
  list: "Liste",
  table: "Tableau",
  image: "Illustration",
  audio: "Audio",
  dialogue: "Dialogue",
  text: "Texte",
  label: "Libellé",
  value: "Valeur",
  caption: "Légende",
  alternative_text: "Texte alternatif",
  source_label: "Repère visible",
  speaker: "Intervenant",
  start_ms: "Début (ms)",
  end_ms: "Fin (ms)",
  level: "Niveau de titre",
  runs: "Contenu",
  items: "Éléments",
  fields: "Champs",
  columns: "Colonnes",
  rows: "Lignes",
  cells: "Cellules",
  turns: "Répliques",
  segment: "Extrait",
};
const audiences = {
  CANDIDATE: "Visible par le candidat",
  REVIEW_ONLY: "Réservé à la relecture",
  INTERLOCUTOR: "Réservé à l’interlocuteur",
  EVALUATOR: "Réservé à l’évaluation",
};
const hidden = new Set([
  "block_id",
  "type",
  "audience",
  "asset",
  "audio_asset",
  "marks",
  "gap_id",
  "field_id",
  "column_id",
  "row_id",
  "item_id",
  "turn_id",
]);
function Fields({
  data,
  prefix,
  onChange,
}: {
  data: Record<string, unknown>;
  prefix: string;
  onChange: (value: Record<string, unknown>) => void;
}) {
  return (
    <div className="space-y-3">
      {Object.entries(data)
        .filter(([key]) => !hidden.has(key))
        .map(([key, value]) => {
          const id = `${prefix}-${key}`;
          const change = (next: unknown) => onChange({ ...data, [key]: next });
          if (Array.isArray(value))
            return (
              <fieldset
                key={key}
                className="space-y-3 rounded-xl bg-muted/30 p-3"
              >
                <legend className="text-sm font-medium">
                  {names[key] || key}
                </legend>
                {value.map((item, i) => (
                  <Fields
                    key={i}
                    prefix={`${id}-${i}`}
                    data={record(item)}
                    onChange={(next) =>
                      change(
                        value.map((old, index) => (index === i ? next : old)),
                      )
                    }
                  />
                ))}
              </fieldset>
            );
          if (value && typeof value === "object")
            return (
              <fieldset key={key}>
                <legend>{names[key] || key}</legend>
                <Fields data={record(value)} prefix={id} onChange={change} />
              </fieldset>
            );
          if (typeof value === "boolean")
            return (
              <Label
                key={key}
                className="flex min-h-11 items-center gap-3"
                htmlFor={id}
              >
                <Checkbox
                  id={id}
                  checked={value}
                  onCheckedChange={(v) => change(v === true)}
                />
                {key === "ordered" ? "Liste numérotée" : names[key] || key}
              </Label>
            );
          if (key === "alternative_text_policy")
            return (
              <div key={key} className="space-y-2">
                <Label htmlFor={id}>Utilisation du texte alternatif</Label>
                <Select value={String(value)} onValueChange={change}>
                  <SelectTrigger id={id} className="min-h-11">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="DISPLAY">Affichage</SelectItem>
                    <SelectItem value="ASSISTIVE_ONLY">
                      Accessibilité
                    </SelectItem>
                    <SelectItem value="REVIEW_ONLY">
                      Relecture uniquement
                    </SelectItem>
                  </SelectContent>
                </Select>
              </div>
            );
          return (
            <div key={key} className="space-y-2">
              <Label htmlFor={id}>{names[key] || key}</Label>
              {typeof value === "number" ? (
                <Input
                  id={id}
                  className="min-h-11"
                  type="number"
                  min={key === "level" ? 1 : 0}
                  max={key === "level" ? 6 : undefined}
                  value={value}
                  onChange={(e) => change(Number(e.target.value))}
                />
              ) : (
                <Textarea
                  id={id}
                  rows={key === "text" || key === "value" ? 3 : 2}
                  value={String(value ?? "")}
                  onChange={(e) => change(e.target.value)}
                />
              )}
            </div>
          );
        })}
    </div>
  );
}
export function SourceBlocksEditor({
  blocks,
  onChange,
  references = [],
  onReferenceChange,
}: {
  blocks: RichBlock[];
  onChange: (blocks: RichBlock[]) => void;
  references?: string[];
  onReferenceChange?: (ids: string[]) => void;
}) {
  return (
    <div className="space-y-4">
      {blocks.map((block, i) => (
        <Card key={block.block_id} className="rounded-2xl shadow-none">
          <CardHeader>
            <CardTitle className="text-base">
              {names[block.type]} {i + 1}
            </CardTitle>
            <CardDescription>
              Conservez les repères utilisés par les questions du groupe.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <Label className="sr-only" htmlFor={`audience-${block.block_id}`}>
              Visibilité du bloc {i + 1}
            </Label>
            <Select
              value={block.audience}
              onValueChange={(audience) =>
                onChange(
                  blocks.map((b, index) =>
                    index === i ? ({ ...b, audience } as RichBlock) : b,
                  ),
                )
              }
            >
              <SelectTrigger
                id={`audience-${block.block_id}`}
                className="min-h-11"
              >
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {Object.entries(audiences).map(([value, title]) => (
                  <SelectItem key={value} value={value}>
                    {title}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {onReferenceChange && (
              <Label className="flex min-h-11 items-center gap-3">
                <Checkbox
                  checked={references.includes(block.block_id)}
                  disabled={
                    block.audience !== "CANDIDATE" &&
                    !references.includes(block.block_id)
                  }
                  onCheckedChange={(checked) =>
                    onReferenceChange(
                      checked
                        ? [...references, block.block_id]
                        : references.filter((id) => id !== block.block_id),
                    )
                  }
                />
                Bloc repris dans le document affiché
              </Label>
            )}
            <Fields
              prefix={block.block_id}
              data={block}
              onChange={(next) =>
                onChange(
                  blocks.map((b, index) =>
                    index === i ? (next as RichBlock) : b,
                  ),
                )
              }
            />
          </CardContent>
          <CardFooter>
            <Button
              type="button"
              variant="ghost"
              className="min-h-11"
              onClick={() => {
                onReferenceChange?.(
                  references.filter((id) => id !== block.block_id),
                );
                onChange(blocks.filter((_, index) => index !== i));
              }}
            >
              <Trash2 className="size-4" />
              Retirer ce bloc
            </Button>
          </CardFooter>
        </Card>
      ))}
      <Button
        type="button"
        variant="outline"
        className="min-h-11"
        onClick={() =>
          onChange([
            ...blocks,
            {
              type: "paragraph",
              block_id: `P:${crypto.randomUUID()}`,
              audience: "CANDIDATE",
              runs: [{ type: "text", text: "" }],
            },
          ])
        }
      >
        <Plus className="size-4" />
        Ajouter un paragraphe
      </Button>
    </div>
  );
}
