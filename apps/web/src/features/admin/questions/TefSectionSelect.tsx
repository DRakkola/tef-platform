import { Label } from "@/components/ui/label";
import {
  Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue,
} from "@/components/ui/select";

export const tefSections = {
  CE1: "Documents de la vie quotidienne",
  CE2: "Phrases et textes lacunaires",
  CE3: "Lecture rapide de textes et de graphiques",
  CE4: "Documents administratifs et professionnels",
  CE5: "Articles de presse",
  CO1: "Conversations avec dessins",
  CO2: "Annonces publiques, messages sur répondeur et micros-trottoirs",
  CO3: "Chroniques radio, interviews et reportages radio",
  CO4: "Documents audio divers",
} as const;

export type TefSection = keyof typeof tefSections;

type Props = {
  value?: TefSection | null;
  onChange: (value: TefSection | null) => void;
  modality?: string | null;
  filter?: boolean;
  disabled?: boolean;
};

export function TefSectionSelect({ value, onChange, modality, filter, disabled }: Props) {
  return (
    <div className="min-w-0 space-y-1.5">
      <Label htmlFor="tef-section">Section TEF</Label>
      <Select value={value || (filter ? "all" : "")} disabled={disabled}
        onValueChange={(code) => onChange(code in tefSections ? code as TefSection : null)}>
        <SelectTrigger id="tef-section" className="h-auto min-h-11 w-full text-left [&>span]:line-clamp-none [&>span]:whitespace-normal">
          <SelectValue placeholder="Choisir une section" />
        </SelectTrigger>
        <SelectContent className="max-w-[calc(100vw-2rem)]">
          {filter && <SelectItem value="all">Toutes les sections</SelectItem>}
          {(["CE", "CO"] as const).filter(prefix => !modality || modality === "all"
            || modality === (prefix === "CE" ? "reading" : "listening")).map(prefix => (
            <SelectGroup key={prefix}>
              <SelectLabel>{prefix === "CE" ? "Compréhension écrite" : "Compréhension orale"}</SelectLabel>
              {Object.entries(tefSections).filter(([code]) => code.startsWith(prefix)).map(([code, name]) => (
                <SelectItem key={code} value={code}>{code} · {name}</SelectItem>
              ))}
            </SelectGroup>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
