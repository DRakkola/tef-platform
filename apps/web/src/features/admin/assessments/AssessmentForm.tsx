import { useForm } from "react-hook-form";
import { useEffect } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  formSchema,
  formDefaults,
  types,
  type AssessmentForm as Values,
  type AssessmentRow,
} from "./api";
import { SettingsSelect } from "./Shared";

export function AssessmentForm({
  row,
  onSave,
  error,
  disabled = false,
  onDirtyChange,
}: {
  row?: AssessmentRow;
  onSave: (values: Values) => Promise<unknown>;
  error?: string;
  disabled?: boolean;
  onDirtyChange?: (dirty: boolean) => void;
}) {
  const form = useForm<Values>({
    resolver: zodResolver(formSchema),
    defaultValues: formDefaults(row),
  });
  const busy = form.formState.isSubmitting;
  const errors = form.formState.errors;
  const dirty = form.formState.isDirty;
  useEffect(() => onDirtyChange?.(dirty), [onDirtyChange, dirty]);
  return (
    <form
      noValidate
      onSubmit={form.handleSubmit(async (values) => {
        await onSave(values).catch(() => undefined);
      })}
      className="space-y-5"
    >
      {error && (
        <Alert variant="destructive">
          <AlertTitle>Enregistrement impossible</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      <div className="space-y-2">
        <Label htmlFor="assessment-title">Titre de l’évaluation</Label>
        <Input
          id="assessment-title"
          className="min-h-11"
          disabled={disabled || busy}
          aria-invalid={Boolean(errors.title)}
          {...form.register("title")}
        />
        {errors.title && (
          <p className="text-xs text-destructive">{errors.title.message}</p>
        )}
      </div>
      <div className="space-y-2">
        <Label htmlFor="assessment-description">Présentation</Label>
        <Textarea
          id="assessment-description"
          rows={3}
          disabled={disabled || busy}
          {...form.register("description")}
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <SettingsSelect
          control={form.control}
          name="assessment_type"
          label="Type d’évaluation"
          options={types}
          disabled={disabled || busy || Boolean(row?.question_count)}
        />
        <div className="space-y-2">
          <Label htmlFor="assessment-duration">Durée en minutes</Label>
          <Input
            id="assessment-duration"
            className="min-h-11"
            type="number"
            min={1}
            max={1440}
            step="any"
            disabled={disabled || busy}
            aria-invalid={Boolean(errors.duration_minutes)}
            {...form.register("duration_minutes", { valueAsNumber: true })}
          />
          {errors.duration_minutes && (
            <p className="text-xs text-destructive">
              Choisissez une durée entre 1 et 1 440 minutes.
            </p>
          )}
        </div>
        <SettingsSelect
          control={form.control}
          name="navigation_policy"
          label="Navigation"
          options={{
            free: "Libre : retour aux questions",
            linear: "Linéaire : progression dans l’ordre",
          }}
          disabled={disabled || busy}
        />
        <SettingsSelect
          control={form.control}
          name="scoring_policy"
          label="Barème"
          options={{
            standard_points: "Points et pourcentage",
            tef_clb: "Barème pédagogique interne",
          }}
          disabled={disabled || busy}
        />
        <div className="space-y-2">
          <Label htmlFor="assessment-max-attempts">
            Limite de tentatives (facultatif)
          </Label>
          <Input
            id="assessment-max-attempts"
            className="min-h-11"
            type="number"
            min={1}
            max={100}
            placeholder="Sans limite"
            disabled={disabled || busy}
            {...form.register("max_attempts", {
              setValueAs: (value) =>
                value == null || value === "" ? null : Number(value),
            })}
          />
          {errors.max_attempts && (
            <p className="text-xs text-destructive">
              Choisissez entre 1 et 100, ou laissez vide.
            </p>
          )}
        </div>
        <div className="space-y-2">
          <Label htmlFor="assessment-pass">
            Seuil pédagogique en % (facultatif)
          </Label>
          <Input
            id="assessment-pass"
            className="min-h-11"
            type="number"
            min={0}
            max={100}
            placeholder="Aucun seuil"
            disabled={disabled || busy}
            {...form.register("pass_percentage", {
              setValueAs: (value) =>
                value == null || value === "" ? null : Number(value),
            })}
          />
          {errors.pass_percentage && (
            <p className="text-xs text-destructive">
              Choisissez un pourcentage entre 0 et 100.
            </p>
          )}
        </div>
      </div>
      <p className="text-xs leading-relaxed text-muted-foreground">
        La durée est appliquée par le serveur. Les niveaux et barèmes
        pédagogiques restent des estimations internes, sans valeur de
        certification officielle.
      </p>
      {!disabled && (
        <Button
          type="submit"
          disabled={busy}
          className="min-h-11 bg-foreground text-background hover:bg-foreground/90"
        >
          {busy
            ? "Enregistrement…"
            : row
              ? "Enregistrer les paramètres"
              : "Créer le brouillon"}
        </Button>
      )}
      {row && dirty && !disabled && (
        <Button
          type="button"
          variant="outline"
          className="min-h-11"
          disabled={busy}
          onClick={() => form.reset(formDefaults(row))}
        >
          Annuler les modifications
        </Button>
      )}
    </form>
  );
}
