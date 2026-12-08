import { useId, useState } from "react";
import { useForm, useWatch, Controller } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { z } from "zod";
import { MessageSquare, Star, Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Sheet,
  SheetTrigger,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetFooter,
  SheetClose,
} from "@/components/ui/sheet";
import { apiClient } from "@/core/api";
import { telemetry } from "@/features/analytics/telemetry";
import { cn } from "@/lib/utils";

const categories = [
  ["general", "Général"],
  ["content", "Contenu et questions"],
  ["technical", "Problème technique"],
  ["ai", "Retours IA"],
  ["teacher", "Professeurs"],
  ["billing", "Facturation"],
] as const;
const feedbackSchema = z.object({
  category: z.enum([
    "general",
    "content",
    "technical",
    "ai",
    "teacher",
    "billing",
  ]),
  rating: z.number().int().min(1).max(5).nullable(),
  message: z
    .string()
    .trim()
    .min(1, "Ajoutez votre message.")
    .max(5000, "Utilisez au maximum 5 000 caractères."),
});
type Feedback = z.infer<typeof feedbackSchema>;

export function MicroFeedbackWidget({ inline = false }: { inline?: boolean }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const form = useForm<Feedback>({
    resolver: zodResolver(feedbackSchema),
    defaultValues: { category: "general", rating: null, message: "" },
  });
  const rating = useWatch({ control: form.control, name: "rating" });
  const mutation = useMutation({
    mutationFn: (values: Feedback) =>
      apiClient("/analytics/feedback", {
        method: "POST",
        credentials: "include",
        body: JSON.stringify({
          ...values,
          rating: values.rating ?? undefined,
          context_url: window.location.pathname,
        }),
      }),
    onSuccess: (_, values) => {
      telemetry.track("feedback_widget_submitted", {
        category: values.category,
        rating: values.rating,
      });
      form.reset();
    },
  });
  return (
    <Sheet
      open={open}
      onOpenChange={(value) => {
        setOpen(value);
        if (value) {
          mutation.reset();
          telemetry.track("feedback_widget_opened");
        }
      }}
    >
      <SheetTrigger asChild>
        <Button
          variant="outline"
          className={cn(
            "min-h-11 gap-2 bg-card px-4 text-sm",
            !inline && "student-feedback-fab fixed right-4 bottom-4 z-40 rounded-lg shadow-sm",
          )}
        >
          <MessageSquare className="size-4" aria-hidden="true" />
          Donner votre avis
        </Button>
      </SheetTrigger>
      <SheetContent
        side="right"
        className="student-feedback-sheet w-full overflow-y-auto sm:max-w-md"
      >
        <SheetHeader>
          <SheetTitle>Votre avis compte</SheetTitle>
          <SheetDescription>
            Une remarque sur votre expérience ? Aidez-nous à améliorer votre
            préparation.
          </SheetDescription>
        </SheetHeader>
        {mutation.isSuccess ? (
          <div role="status" className="space-y-4 p-6">
            <Check className="size-8 text-success" aria-hidden="true" />
            <p className="text-lg font-semibold">Merci pour votre retour !</p>
            <p className="text-sm text-muted-foreground">
              Votre message a bien été enregistré.
            </p>
            <SheetClose asChild>
              <Button variant="outline">Fermer</Button>
            </SheetClose>
          </div>
        ) : (
          <form
            onSubmit={form.handleSubmit((values) => mutation.mutate(values))}
            className="space-y-6 p-6"
          >
            <fieldset
              aria-label="Votre retour"
              disabled={mutation.isPending}
              className="space-y-6"
            >
              <div role="group" aria-labelledby={`${id}-rating`}>
                <p id={`${id}-rating`} className="mb-3 text-sm font-medium">
                  Note globale (facultatif)
                </p>
                <div className="flex gap-1">
                  {[1, 2, 3, 4, 5].map((star) => (
                    <Button
                      key={star}
                      type="button"
                      variant="ghost"
                      size="icon"
                      aria-label={`${star} sur 5`}
                      aria-pressed={rating === star}
                      onClick={() =>
                        form.setValue("rating", rating === star ? null : star)
                      }
                      className="size-11"
                    >
                      <Star
                        className={`size-5 ${rating !== null && rating >= star ? "fill-primary text-primary" : "text-muted-foreground"}`}
                        aria-hidden="true"
                      />
                    </Button>
                  ))}
                </div>
              </div>
              <div className="space-y-2">
                <Label htmlFor={`${id}-category`}>Catégorie</Label>
                <Controller
                  name="category"
                  control={form.control}
                  render={({ field }) => (
                    <Select value={field.value} onValueChange={field.onChange}>
                      <SelectTrigger
                        id={`${id}-category`}
                        className="min-h-11 w-full"
                      >
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {categories.map(([value, label]) => (
                          <SelectItem key={value} value={value}>
                            {label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  )}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor={`${id}-message`}>
                  Votre message ou suggestion
                </Label>
                <Textarea
                  id={`${id}-message`}
                  rows={5}
                  maxLength={5000}
                  aria-invalid={Boolean(form.formState.errors.message)}
                  aria-describedby={
                    form.formState.errors.message ? `${id}-error` : undefined
                  }
                  placeholder="Ce qui vous a aidé, ce qui pourrait être plus clair…"
                  {...form.register("message")}
                />
                {form.formState.errors.message && (
                  <p
                    id={`${id}-error`}
                    role="alert"
                    className="text-sm text-destructive"
                  >
                    {form.formState.errors.message.message}
                  </p>
                )}
              </div>
            </fieldset>
            {mutation.isError && (
              <Alert variant="destructive">
                <AlertTitle>Message non envoyé</AlertTitle>
                <AlertDescription>
                  Votre texte est conservé. Réessayez dans un instant.
                </AlertDescription>
              </Alert>
            )}
            <SheetFooter className="flex-row justify-end gap-2 p-0">
              <SheetClose asChild>
                <Button type="button" variant="outline">
                  Annuler
                </Button>
              </SheetClose>
              <Button type="submit" disabled={mutation.isPending}>
                {mutation.isPending ? "Envoi…" : "Envoyer"}
              </Button>
            </SheetFooter>
          </form>
        )}
      </SheetContent>
    </Sheet>
  );
}
