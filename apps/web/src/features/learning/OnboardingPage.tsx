import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useForm, Controller } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery, useMutation } from "@tanstack/react-query";
import { z } from "zod";
import { apiClient } from "@/core/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Frame, Pending, Failure } from "./Shared";
import { useRefreshLearning, mutate, modalityLabels } from "./api";
const fields = z.object({
  target_level: z.enum(["A1", "A2", "B1", "B2", "C1", "C2"]),
  target_date: z.string(),
  daily_minutes_available: z.enum(["15", "30", "45", "60"]),
  timezone: z.string().min(1).max(50),
  native_language: z.string().max(50),
  focus_areas: z.array(z.enum(["reading", "listening", "writing", "speaking"])),
  maintenance_mode: z.boolean(),
  email_reminders: z.boolean(),
});
type Values = z.infer<typeof fields>;
const stateSchema = z.object({
  target_level: z.string(),
  target_date: z.string().nullable(),
  daily_minutes_available: z.number(),
  timezone: z.string(),
  native_language: z.string().nullable(),
  learning_preferences: z.record(z.string(), z.unknown()),
});
export function LearningOnboardingPage() {
  const navigate = useNavigate();
  const refresh = useRefreshLearning();
  const form = useForm<Values>({
    resolver: zodResolver(fields),
    defaultValues: {
      target_level: "B2",
      target_date: "",
      daily_minutes_available: "30",
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
      native_language: "",
      focus_areas: ["reading", "listening"],
      maintenance_mode: false,
      email_reminders: false,
    },
  });
  const state = useQuery({
    queryKey: ["learning", "onboarding"],
    queryFn: async () =>
      stateSchema.parse(
        await apiClient("/students/me/onboarding", { credentials: "include" }),
      ),
    retry: false,
  });
  useEffect(() => {
    if (state.data) {
      const data = state.data;
      form.reset({
        target_level: fields.shape.target_level
          .catch("B2")
          .parse(data.target_level),
        target_date: data.target_date || "",
        daily_minutes_available: fields.shape.daily_minutes_available
          .catch("30")
          .parse(String(data.daily_minutes_available)),
        timezone: data.timezone,
        native_language: data.native_language || "",
        focus_areas: fields.shape.focus_areas
          .catch(["reading", "listening"])
          .parse(data.learning_preferences.focus_areas),
        maintenance_mode: data.learning_preferences.maintenance_mode === true,
        email_reminders: data.learning_preferences.email_reminders === true,
      });
    }
  }, [state.data, form]);
  const save = useMutation({
    mutationFn: async (values: Values) => {
      await apiClient("/students/me/onboarding", {
        method: "PUT",
        credentials: "include",
        body: JSON.stringify({
          step: 4,
          target_exam: "TEF Canada",
          target_level: values.target_level,
          target_date: values.target_date || null,
          daily_minutes_available: Number(values.daily_minutes_available),
          timezone: values.timezone,
          native_language: values.native_language || null,
          learning_preferences: {
            focus_areas: values.focus_areas,
            maintenance_mode: values.maintenance_mode,
            email_reminders: values.email_reminders,
          },
        }),
      });
      await mutate("/students/me/onboarding/complete", { action: "completed" });
    },
    onSuccess: async () => {
      await refresh();
      navigate("/dashboard");
    },
  });
  const skip = useMutation({
    mutationFn: () =>
      mutate("/students/me/onboarding/complete", { action: "skipped" }),
    onSuccess: async () => {
      await refresh();
      navigate("/dashboard");
    },
  });
  return (
    <Frame
      title="Votre objectif et votre rythme"
      description="Votre bilan reste enregistré. Ces préférences adaptent votre routine ; elles ne constituent pas un niveau évalué."
    >
      {state.isPending ? (
        <Pending />
      ) : state.isError ? (
        <Failure retry={() => void state.refetch()} />
      ) : (
        <form onSubmit={form.handleSubmit((values) => save.mutate(values))}>
          <Card>
            <CardHeader>
              <CardTitle>Personnaliser mon parcours</CardTitle>
              <CardDescription>
                Vous pourrez modifier ces choix plus tard.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-5">
              <div className="space-y-2">
                <Label>Niveau cible</Label>
                <Controller
                  control={form.control}
                  name="target_level"
                  render={({ field }) => (
                    <Select value={field.value} onValueChange={field.onChange}>
                      <SelectTrigger
                        className="min-h-11"
                        aria-label="Niveau cible"
                      >
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {["A1", "A2", "B1", "B2", "C1", "C2"].map((value) => (
                          <SelectItem key={value} value={value}>
                            {value}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  )}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="goal-date">Date d’examen, si connue</Label>
                <Input
                  id="goal-date"
                  type="date"
                  {...form.register("target_date")}
                  className="min-h-11"
                />
              </div>
              <div className="space-y-2">
                <Label>Temps disponible par jour</Label>
                <Controller
                  control={form.control}
                  name="daily_minutes_available"
                  render={({ field }) => (
                    <Select value={field.value} onValueChange={field.onChange}>
                      <SelectTrigger
                        className="min-h-11"
                        aria-label="Temps disponible par jour"
                      >
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {["15", "30", "45", "60"].map((value) => (
                          <SelectItem key={value} value={value}>
                            {value} minutes
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  )}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="goal-timezone">Fuseau horaire</Label>
                <Input
                  id="goal-timezone"
                  {...form.register("timezone")}
                  className="min-h-11"
                  placeholder="Africa/Tunis"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="goal-language">
                  Langue maternelle, facultatif
                </Label>
                <Input
                  id="goal-language"
                  {...form.register("native_language")}
                  className="min-h-11"
                />
              </div>
              <fieldset className="space-y-3">
                <legend className="text-sm font-medium mb-3">
                  Compétences à privilégier
                </legend>
                {Object.entries(modalityLabels).map(([value, label]) => (
                  <Controller
                    key={value}
                    control={form.control}
                    name="focus_areas"
                    render={({ field }) => (
                      <Label className="flex min-h-11 items-center gap-3">
                        <Checkbox
                          checked={field.value.includes(
                            value as Values["focus_areas"][number],
                          )}
                          onCheckedChange={(checked) =>
                            field.onChange(
                              checked
                                ? [...field.value, value]
                                : field.value.filter((item) => item !== value),
                            )
                          }
                        />
                        {label}
                      </Label>
                    )}
                  />
                ))}
              </fieldset>
              <Controller
                control={form.control}
                name="maintenance_mode"
                render={({ field }) => (
                  <Label className="flex min-h-11 items-center gap-3">
                    <Checkbox
                      checked={field.value}
                      onCheckedChange={(value) =>
                        field.onChange(value === true)
                      }
                    />
                    Continuer à entretenir mes acquis après mon échéance
                  </Label>
                )}
              />
              <Controller
                control={form.control}
                name="email_reminders"
                render={({ field }) => (
                  <Label className="flex min-h-11 items-center gap-3">
                    <Checkbox
                      checked={field.value}
                      onCheckedChange={(value) =>
                        field.onChange(value === true)
                      }
                    />
                    Recevoir un rappel hebdomadaire par e-mail
                  </Label>
                )}
              />
              {Object.values(form.formState.errors).map((error, index) => (
                <p
                  role="alert"
                  key={index}
                  className="text-sm text-destructive"
                >
                  {error.message}
                </p>
              ))}
            </CardContent>
            <CardFooter className="flex flex-wrap gap-3">
              <Button
                type="submit"
                className="min-h-11"
                disabled={save.isPending || skip.isPending}
              >
                {save.isPending
                  ? "Enregistrement…"
                  : "Enregistrer mon objectif"}
              </Button>
              <Button
                type="button"
                variant="outline"
                className="min-h-11"
                disabled={save.isPending || skip.isPending}
                onClick={() => skip.mutate()}
              >
                Plus tard
              </Button>
            </CardFooter>
          </Card>
          {(save.isError || skip.isError) && (
            <div className="mt-4">
              <Failure
                retry={() => {
                  save.reset();
                  skip.reset();
                }}
                message="Vos préférences n’ont pas été entièrement enregistrées. Vous restez sur cette page pour réessayer."
              />
            </div>
          )}
        </form>
      )}
    </Frame>
  );
}
