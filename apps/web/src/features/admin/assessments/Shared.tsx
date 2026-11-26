import { useForm, Controller } from "react-hook-form";
import type { Control } from "react-hook-form";
import type { AssessmentForm } from "./api";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectGroup,
  SelectLabel,
  SelectItem,
} from "@/components/ui/select";

export function Pager({
  page,
  total,
  size = 20,
  onChange,
}: {
  page: number;
  total: number;
  size?: number;
  onChange: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / size));
  return (
    <nav
      aria-label="Pagination"
      className="flex flex-wrap items-center justify-between gap-3 py-3"
    >
      <p className="text-xs text-muted-foreground">
        {total} résultat(s) · Page {page} sur {pages}
      </p>
      <div className="flex gap-2">
        <Button
          variant="outline"
          className="min-h-11"
          disabled={page <= 1}
          onClick={() => onChange(page - 1)}
        >
          Précédent
        </Button>
        <Button
          variant="outline"
          className="min-h-11"
          disabled={page >= pages}
          onClick={() => onChange(page + 1)}
        >
          Suivant
        </Button>
      </div>
    </nav>
  );
}
export function FilterSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Record<string, string>;
  onChange: (value: string) => void;
}) {
  return (
    <Select
      value={value || "all"}
      onValueChange={(value) => onChange(value === "all" ? "" : value)}
    >
      <SelectTrigger aria-label={label} className="min-h-11 w-full sm:w-52">
        <SelectValue placeholder={label} />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          <SelectLabel>{label}</SelectLabel>
          <SelectItem value="all">Tous</SelectItem>
          {Object.entries(options).map(([key, name]) => (
            <SelectItem key={key} value={key}>
              {name}
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  );
}
export function Search({
  value,
  onSearch,
  label = "Rechercher par titre",
}: {
  value: string;
  onSearch: (q: string) => void;
  label?: string;
}) {
  const form = useForm<{ q: string }>({
    resolver: zodResolver(z.object({ q: z.string().trim().max(200) })),
    defaultValues: { q: value },
  });
  return (
    <form
      onSubmit={form.handleSubmit((values) => onSearch(values.q))}
      className="flex min-w-0 flex-1 gap-2"
    >
      <Label htmlFor="assessment-search" className="sr-only">
        {label}
      </Label>
      <Input
        id="assessment-search"
        placeholder={label}
        className="min-h-11"
        {...form.register("q")}
      />
      <Button type="submit" variant="outline" className="min-h-11">
        Rechercher
      </Button>
    </form>
  );
}
export function SettingsSelect({
  control,
  name,
  label,
  options,
  disabled = false,
}: {
  control: Control<AssessmentForm>;
  name: "assessment_type" | "navigation_policy" | "scoring_policy";
  label: string;
  options: Record<string, string>;
  disabled?: boolean;
}) {
  return (
    <div className="space-y-2">
      <Label htmlFor={`setting-${name}`}>{label}</Label>
      <Controller
        control={control}
        name={name}
        render={({ field }) => (
          <Select
            value={field.value}
            onValueChange={field.onChange}
            disabled={disabled}
          >
            <SelectTrigger id={`setting-${name}`} className="min-h-11 w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectLabel>{label}</SelectLabel>
                {Object.entries(options).map(([value, text]) => (
                  <SelectItem key={value} value={value}>
                    {text}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        )}
      />
    </div>
  );
}
