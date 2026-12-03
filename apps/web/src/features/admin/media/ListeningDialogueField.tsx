import { useId, type ComponentProps } from "react";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

const dialogueExample = [
  "Speaker 1: Bonjour, le train est-il à l’heure ?",
  "Speaker 2: Oui, il part du quai deux.",
  "Speaker 1: Merci !",
].join("\n");

export function ListeningDialogueField({
  error,
  ...props
}: ComponentProps<"textarea"> & { error?: string }) {
  const id = useId();
  const hint = id + "-hint";
  const errorId = id + "-error";
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>Transcript du dialogue</Label>
      <p id={hint} className="text-sm text-muted-foreground">
        Collez une réplique par ligne au format « Nom : réplique ». Réutilisez le
        même nom pour garder la même voix.
      </p>
      <Textarea
        {...props}
        id={id}
        className="min-h-48 leading-7"
        placeholder={dialogueExample}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? hint + " " + errorId : hint}
      />
      {error && <p id={errorId} role="alert" className="text-sm text-destructive">{error}</p>}
    </div>
  );
}
