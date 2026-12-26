import { useEffect } from "react";
import { useForm, useFieldArray, useWatch } from "react-hook-form";
import { useMutation } from "@tanstack/react-query";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Plus, Trash2 } from "lucide-react";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  CardFooter,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cellSchema, saveTemplate, type AssessmentRow } from "./api";

const schema = z
  .object({
    cells: z.array(cellSchema).min(1).max(80),
    targets: z
      .array(
        z.object({
          code: z.string().trim().min(1).max(100).regex(/^\S+$/),
          minimum: z.number().int().min(1).max(80),
        }),
      )
      .max(80),
  })
  .refine(
    ({ cells, targets }) => {
      const total = cells.reduce((sum, c) => sum + c.count, 0);
      return (
        total <= 80 &&
        new Set(targets.map((t) => t.code)).size === targets.length &&
        targets.every((t) => t.minimum <= total)
      );
    },
    { message: "Vérifiez le total et les compétences." },
  );
type Values = z.infer<typeof schema>;
const options = (items: string[]) =>
  Object.fromEntries(items.map((x) => [x, x]));
function Choice({
  label,
  items,
  value,
  change,
  disabled,
  optional = false,
}: {
  label: string;
  items: Record<string, string>;
  value: string | number | null;
  change: (s: string) => void;
  disabled: boolean;
  optional?: boolean;
}) {
  return (
    <div className="grid min-w-0 gap-2">
      <Label>{label}</Label>
      <Select
        disabled={disabled}
        value={String(value ?? "all")}
        onValueChange={change}
      >
        <SelectTrigger className="w-full min-h-11" aria-label={label}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            <SelectLabel>{label}</SelectLabel>
            {optional && <SelectItem value="all">Au choix</SelectItem>}
            {Object.entries(items).map(([id, name]) => (
              <SelectItem key={id} value={id}>
                {name}
              </SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>
    </div>
  );
}
function initial(section: "CE" | "CO"): Values["cells"][number] {
  return {
    section,
    count: 1,
    level: null,
    difficulty: null,
    category: null,
    response: "single_choice",
  };
}
export function TemplateEditor({
  row,
  dirty,
  cancel,
  saved,
}: {
  row: AssessmentRow;
  dirty: (d: boolean) => void;
  cancel: () => void;
  saved: () => Promise<void>;
}) {
  const defaults = row.template_config;
  const {
    control,
    register,
    handleSubmit,
    setValue,
    reset,
    formState: { isDirty, errors },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      cells:
        defaults?.cells ??
        (row.assessment_type === "mixed"
          ? [initial("CE"), initial("CO")]
          : [initial(row.assessment_type === "reading" ? "CE" : "CO")]),
      targets: Object.entries(defaults?.skills ?? {}).map(
        ([code, minimum]) => ({ code, minimum }),
      ),
    },
  });
  const cells = useFieldArray({ control, name: "cells" });
  const targets = useFieldArray({ control, name: "targets" });
  const values = useWatch({ control, name: "cells" });
  const total = values.reduce((sum, c) => sum + (c.count || 0), 0);
  const save = useMutation({
    mutationFn: (v: Values) =>
      saveTemplate(row.id, {
        kind: "TEST_TEMPLATE",
        cells: v.cells,
        skills: Object.fromEntries(v.targets.map((t) => [t.code, t.minimum])),
      }),
    onSuccess: saved,
  });
  const locked = !row.editable || save.isPending;
  useEffect(
    () => dirty(isDirty || save.isPending || !defaults),
    [dirty, isDirty, save.isPending, defaults],
  );
  return (
    <form onSubmit={handleSubmit((v) => save.mutate(v))}>
      <Card>
        <CardHeader>
          <CardTitle>Plan du test</CardTitle>
          <CardDescription>
            Chaque ligne fixe un quota de questions. « Au choix » laisse la
            banque varier ce critère. Les documents et les groupes
            indissociables restent intacts.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-semibold">Répartition</h2>
            <span
              role="status"
              className="text-sm tabular-nums text-muted-foreground"
            >
              {total} / 80 questions · {row.duration_seconds / 60} min
            </span>
          </div>
          {cells.fields.map((f, i) => {
            const cell = values[i] ?? f;
            const put = (patch: Partial<typeof cell>) =>
              setValue(
                `cells.${i}`,
                { ...cell, ...patch },
                { shouldDirty: true },
              );
            return (
              <fieldset
                disabled={locked}
                key={f.id}
                className="grid gap-4 rounded-2xl border p-4 sm:grid-cols-2 lg:grid-cols-3"
              >
                <legend className="px-2 text-sm font-semibold">
                  Quota {i + 1}
                </legend>
                <Choice
                  label="Section"
                  disabled={locked || row.assessment_type !== "mixed"}
                  items={{ CE: "Lecture", CO: "Écoute" }}
                  value={cell.section}
                  change={(s) =>
                    put({ section: s === "CE" ? "CE" : "CO", category: null })
                  }
                />
                <div className="grid gap-2">
                  <Label htmlFor={f.id}>Questions</Label>
                  <Input
                    id={f.id}
                    type="number"
                    min={1}
                    max={80}
                    required
                    className="min-h-11"
                    {...register(`cells.${i}.count`, { valueAsNumber: true })}
                  />
                </div>
                <div className="grid gap-2">
                  <Label htmlFor={f.id + "-format"}>Format</Label>
                  <Input
                    id={f.id + "-format"}
                    className="min-h-11"
                    readOnly
                    value="Choix unique (1 point)"
                  />
                </div>
                <Choice
                  label="Niveau cible"
                  optional
                  disabled={locked}
                  items={options(["A1", "A2", "B1", "B2", "C1", "C2"])}
                  value={cell.level}
                  change={(s) =>
                    put({
                      level: cellSchema.shape.level.parse(
                        s === "all" ? null : s,
                      ),
                    })
                  }
                />
                <Choice
                  label="Difficulté"
                  optional
                  disabled={locked}
                  items={options(["1", "2", "3", "4", "5"])}
                  value={cell.difficulty}
                  change={(s) =>
                    put({ difficulty: s === "all" ? null : Number(s) })
                  }
                />
                <Choice
                  label="Catégorie"
                  optional
                  disabled={locked}
                  items={options(
                    cell.section === "CE"
                      ? ["CE1", "CE2", "CE3", "CE4", "CE5"]
                      : ["CO1", "CO2", "CO3", "CO4"],
                  )}
                  value={cell.category}
                  change={(s) => put({ category: s === "all" ? null : s })}
                />
                {row.editable && cells.fields.length > 1 && (
                  <Button
                    type="button"
                    variant="ghost"
                    className="min-h-11"
                    onClick={() => cells.remove(i)}
                  >
                    <Trash2 />
                    Retirer le quota {i + 1}
                  </Button>
                )}
              </fieldset>
            );
          })}
          {row.editable && (
            <Button
              type="button"
              className="min-h-11"
              variant="outline"
              disabled={locked || total >= 80}
              onClick={() => cells.append(initial(values[0].section))}
            >
              <Plus />
              Ajouter un quota
            </Button>
          )}
          <div className="space-y-1">
            <h2 className="font-semibold">Compétences à couvrir</h2>
            <p className="text-sm text-muted-foreground">
              Facultatif. Indiquez le code de la compétence et le nombre minimum
              de questions qui la mobilisent.
            </p>
          </div>
          {targets.fields.map((f, i) => (
            <fieldset
              key={f.id}
              disabled={locked}
              className="grid items-end gap-3 sm:grid-cols-3"
            >
              <legend className="sr-only">Compétence {i + 1}</legend>
              <div className="grid gap-2">
                <Label htmlFor={f.id}>Code</Label>
                <Input
                  required
                  id={f.id}
                  className="min-h-11"
                  {...register(`targets.${i}.code`)}
                />
              </div>
              <div className="grid gap-2">
                <Label htmlFor={f.id + "-min"}>Minimum</Label>
                <Input
                  required
                  type="number"
                  className="min-h-11"
                  min={1}
                  max={total}
                  id={f.id + "-min"}
                  {...register(`targets.${i}.minimum`, { valueAsNumber: true })}
                />
              </div>
              {row.editable && (
                <Button
                  type="button"
                  className="min-h-11"
                  variant="ghost"
                  onClick={() => targets.remove(i)}
                >
                  Retirer la compétence {i + 1}
                </Button>
              )}
            </fieldset>
          ))}
          {row.editable && (
            <Button
              type="button"
              className="min-h-11"
              disabled={locked || targets.fields.length >= 80}
              variant="outline"
              onClick={() => targets.append({ code: "", minimum: 1 })}
            >
              <Plus />
              Ajouter une compétence
            </Button>
          )}
          {(Object.keys(errors).length > 0 || save.isError) && (
            <Alert variant="destructive">
              <AlertTitle>Plan à corriger</AlertTitle>
              <AlertDescription>
                {save.error?.message ??
                  "Limitez le test à 80 questions et vérifiez les codes uniques sans espaces et les minimums."}
              </AlertDescription>
            </Alert>
          )}
        </CardContent>
        {row.editable && (
          <CardFooter className="flex flex-wrap justify-end gap-2">
            <Button
              type="button"
              variant="ghost"
              disabled={locked}
              className="min-h-11"
              onClick={() => {
                reset();
                cancel();
              }}
            >
              Annuler
            </Button>
            <Button
              disabled={locked || (!isDirty && !!defaults)}
              className="min-h-11"
            >
              {save.isPending ? "Enregistrement…" : "Enregistrer le modèle"}
            </Button>
          </CardFooter>
        )}
      </Card>
    </form>
  );
}
