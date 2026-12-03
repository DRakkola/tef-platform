import { useId } from "react";
import { z } from "zod";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { audioChoiceEntries, audioProfileSchema, type AudioOptions } from "./listeningAudioOptions";

export function ListeningAudioProfileFields({
  value,
  onChange,
  disabled,
}: {
  value: AudioOptions;
  onChange: (options: AudioOptions) => void;
  disabled: boolean;
}) {
  const id = useId();
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {audioChoiceEntries.map(([key, choice]) => (
          <div key={key} className="min-w-0 space-y-2">
            <Label htmlFor={`${id}-${key}`}>{choice.label}</Label>
            <Select
              value={value[key]}
              onValueChange={(option) => onChange({ ...value, [key]: option })}
              disabled={disabled}
            >
              <SelectTrigger id={`${id}-${key}`} className="min-h-11 w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {choice.options.map(([option, label]) => (
                  <SelectItem key={option} value={option}>{label}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        ))}
      </div>
      <div className="flex items-center justify-between gap-4 rounded-lg border p-3">
        <div className="space-y-1">
          <Label htmlFor={`${id}-markers`}>Marqueurs oraux</Label>
          <p id={`${id}-marker-description`} className="text-sm text-muted-foreground">
            Ajoute des hésitations ou des pauses selon le registre choisi.
          </p>
        </div>
        <Checkbox
          id={`${id}-markers`}
          disabled={disabled}
          checked={value.oral_markers}
          onCheckedChange={(checked) => onChange({ ...value, oral_markers: checked === true })}
          aria-describedby={`${id}-marker-description`}
        />
      </div>
    </div>
  );
}

export function ListeningAudioProfileSummary({ profile }: { profile: z.infer<typeof audioProfileSchema> }) {
  return (
    <dl className="grid gap-2 text-sm sm:grid-cols-2 xl:grid-cols-3">
      {audioChoiceEntries.map(([key, choice]) => {
        const label = choice.options.find(([option]) => option === profile[key])?.[1];
        const firstLanguage = key === "accent" && profile.first_language;
        return (
          <div key={key}>
            <dt className="text-muted-foreground">{choice.label}</dt>
            <dd>{label}{firstLanguage && ` (${firstLanguage})`}</dd>
          </div>
        );
      })}
      <div>
        <dt className="text-muted-foreground">Marqueurs oraux</dt>
        <dd>{profile.oral_markers ? "Activés" : "Désactivés"}</dd>
      </div>
    </dl>
  );
}
