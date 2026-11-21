import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { diagnosticSettingsSchema, type DiagnosticSettings } from "./api";

export function DiagnosticSettingsForm({
  defaults,
  isDraft,
  busy,
  onSave,
  onDirtyChange,
}: {
  defaults: DiagnosticSettings;
  isDraft: boolean;
  busy: boolean;
  onSave: (values: DiagnosticSettings) => Promise<unknown>;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const form = useForm<DiagnosticSettings>({
    resolver: zodResolver(diagnosticSettingsSchema),
    defaultValues: defaults,
  });
  const { errors, isDirty, isSubmitting } = form.formState;
  useEffect(() => onDirtyChange(isDirty), [isDirty, onDirtyChange]);
  return (
    <Card className="rounded-2xl border-0 shadow-sm">
      <CardHeader>
        <CardTitle>Paramètres du diagnostic</CardTitle>
        <CardDescription>
          Enregistrez un brouillon, puis publiez-le. Les modifications ne
          changent pas les tentatives déjà commencées.
        </CardDescription>
      </CardHeader>
      <form
        noValidate
        onSubmit={form.handleSubmit(async (values) => {
          await onSave(values).catch(() => undefined);
        })}
      >
        <CardContent className="space-y-5">
          <div className="space-y-2">
            <Label htmlFor="diagnostic-title">Titre public</Label>
            <Input
              id="diagnostic-title"
              className="min-h-11"
              disabled={busy}
              aria-invalid={Boolean(errors.title)}
              aria-describedby={
                errors.title ? "diagnostic-title-error" : undefined
              }
              {...form.register("title")}
            />
            {errors.title && (
              <p
                id="diagnostic-title-error"
                className="text-xs text-destructive"
              >
                {errors.title.message}
              </p>
            )}
          </div>
          <div className="space-y-2">
            <Label htmlFor="diagnostic-description">Présentation</Label>
            <Textarea
              id="diagnostic-description"
              rows={3}
              disabled={busy}
              aria-invalid={Boolean(errors.description)}
              {...form.register("description")}
            />
            {errors.description && (
              <p className="text-xs text-destructive">
                {errors.description.message}
              </p>
            )}
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="diagnostic-min">Minimum de questions</Label>
              <Input
                id="diagnostic-min"
                className="min-h-11"
                type="number"
                min={10}
                max={15}
                step={1}
                disabled={busy}
                aria-invalid={Boolean(errors.min_items)}
                {...form.register("min_items", { valueAsNumber: true })}
              />
              {errors.min_items && (
                <p className="text-xs text-destructive">
                  Choisissez un minimum entre 10 et 15.
                </p>
              )}
            </div>
            <div className="space-y-2">
              <Label htmlFor="diagnostic-max">Maximum de questions</Label>
              <Input
                id="diagnostic-max"
                className="min-h-11"
                type="number"
                min={10}
                max={15}
                step={1}
                disabled={busy}
                aria-invalid={Boolean(errors.max_items)}
                {...form.register("max_items", { valueAsNumber: true })}
              />
              {errors.max_items && (
                <p className="text-xs text-destructive">
                  {errors.max_items.message}
                </p>
              )}
            </div>
          </div>
          <p className="text-sm leading-relaxed text-muted-foreground">
            Lecture uniquement · A2–B2 · Quatre questions initiales de
            calibration, puis sélection adaptative. Le test est sans
            chronomètre.
          </p>
        </CardContent>
        <CardFooter className="flex flex-wrap items-center gap-3">
          <Button
            type="submit"
            disabled={busy || isSubmitting}
            className="min-h-11 bg-foreground text-background hover:bg-foreground/90"
          >
            {isSubmitting
              ? "Enregistrement…"
              : isDraft
                ? "Enregistrer le brouillon"
                : "Créer le brouillon"}
          </Button>
          {isDirty && (
            <p role="status" className="text-xs text-muted-foreground">
              Modifications non enregistrées.
            </p>
          )}
        </CardFooter>
      </form>
    </Card>
  );
}
