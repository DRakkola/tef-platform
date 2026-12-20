import { backgrounds } from "./studioApi";
import { useId, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Headphones, Upload } from "lucide-react";
import { AudioPlayer } from "@/components/common/AudioPlayer";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogClose,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import { Textarea } from "@/components/ui/textarea";
import {
  fetchMediaAssets,
  getMediaPresignedUrl,
  uploadMediaAsset,
} from "../api";
import { BankError, BankPagination } from "../questions/bank/BankFeedback";
import { moods, sampleUrl, type Ambience, type Delivery } from "./studioApi";

export function SheetDialog({
  title,
  description,
  close,
  children,
  accept,
  label = "Appliquer",
}: {
  title: string;
  description: string;
  close: () => void;
  children: ReactNode;
  accept?: () => void;
  label?: string;
}) {
  return (
    <Dialog
      open
      onOpenChange={(o) => {
        if (!o) close();
      }}
    >
      <DialogContent className="max-h-[90dvh] max-w-[min(94vw,40rem)] overflow-y-auto rounded-2xl">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        {children}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline" className="min-h-11">
              {accept ? "Annuler" : "Fermer"}
            </Button>
          </DialogClose>
          {accept && (
            <Button className="min-h-11 whitespace-normal" onClick={accept}>
              {label}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
export function Choice({
  label,
  value,
  options,
  set,
}: {
  label: string;
  value: string;
  options: string[] | Record<string, string>;
  set: (value: string) => void;
}) {
  const id = useId();
  const entries = Array.isArray(options)
    ? options.map((x) => [x, x])
    : Object.entries(options);
  return (
    <div className="grid min-w-0 gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Select value={value} onValueChange={set}>
        <SelectTrigger id={id} className="w-full min-h-10">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {entries.map(([key, name]) => (
            <SelectItem key={key} value={key}>
              {name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
export function Level({
  label,
  value,
  set,
}: {
  label: string;
  value: number;
  set: (v: number) => void;
}) {
  return (
    <div>
      <div className="flex items-center justify-between text-sm">
        <b>{label}</b>
        <span className="tabular-nums">{value} %</span>
      </div>
      <Slider
        thumbLabel={label}
        thumbValueText={value + " %"}
        min={0}
        max={100}
        value={[value]}
        onValueChange={(x) => set(x[0])}
      />
    </div>
  );
}
export function DeliveryFields({
  delivery,
  set,
}: {
  delivery: Delivery;
  set: (v: Delivery) => void;
}) {
  const id = useId();
  return (
    <>
      <div className="grid gap-3 sm:grid-cols-2">
        <Choice
          label="Personnalité"
          value={delivery.mood}
          options={moods}
          set={(mood) => set({ ...delivery, mood })}
        />
        <Choice
          label="Intensité"
          value={delivery.strength}
          options={["Subtile", "Modérée", "Forte"]}
          set={(strength) => set({ ...delivery, strength })}
        />
      </div>
      <Label htmlFor={id}>Direction de jeu facultative</Label>
      <p className="text-sm text-muted-foreground">
        Décrivez une seule intention en quelques mots. Si le ton change, scindez
        le texte en deux répliques du même intervenant.
      </p>
      <Textarea
        id={id}
        maxLength={450}
        value={delivery.note}
        placeholder="Ferme et impatient…"
        onChange={(e) => set({ ...delivery, note: e.target.value })}
      />
    </>
  );
}
export function DeliveryDialog({
  delivery,
  apply,
  close,
  inherit,
}: {
  delivery: Delivery;
  apply: (x: Delivery) => void;
  close: () => void;
  inherit?: () => void;
}) {
  const [draft, set] = useState(delivery);
  return (
    <SheetDialog
      title={
        inherit ? "Interprétation de la réplique" : "Personnalité de la voix"
      }
      description={
        inherit
          ? "Cette modification concerne uniquement cette réplique."
          : "Ce réglage concerne les répliques sans interprétation personnalisée."
      }
      close={close}
      accept={() => apply(draft)}
    >
      <DeliveryFields delivery={draft} set={set} />
      {inherit && (
        <Button variant="outline" onClick={inherit}>
          Utiliser le profil de l’intervenant
        </Button>
      )}
    </SheetDialog>
  );
}

const asset = z.object({
  id: z.uuid(),
  title: z.string(),
  is_public: z.boolean(),
  content_type: z.string(),
});
const fileFields = z.object({
  file: z
    .file()
    .min(1)
    .max(10485760)
    .mime(["audio/mpeg", "audio/wav", "audio/x-wav"]),
});
export function AmbienceDialog({
  value,
  set,
  close,
  title,
}: {
  value: Ambience;
  set: (a: Ambience) => void;
  close: () => void;
  title: string;
}) {
  const [a, change] = useState(value),
    [page, go] = useState(1);
  const cache = useQueryClient();
  const files = useQuery({
    queryKey: ["studio-files", page],
    queryFn: async () =>
      z
        .object({ items: z.array(asset), total: z.number() })
        .parse(
          await fetchMediaAssets({ page, page_size: 10, media_type: "audio" }),
        ),
  });
  const form = useForm<z.infer<typeof fileFields>>({
    resolver: zodResolver(fileFields),
  });
  const upload = useMutation({
    mutationFn: async (file: File) =>
      asset.parse(await uploadMediaAsset(file, file.name, "audio", false)),
    onSuccess: (data) => {
      go(1);
      change({ ...a, source: data.id });
      void cache.invalidateQueries({ queryKey: ["studio-files"] });
      void cache.invalidateQueries({ queryKey: ["admin-media-assets"] });
    },
  });
  const custom = !backgrounds[a.source];
  const signed = useQuery({
    queryKey: ["studio-file", a.source],
    queryFn: () => getMediaPresignedUrl(a.source),
    enabled: custom,
  });
  const id = useId();
  return (
    <SheetDialog
      title={title}
      description="Choisissez un son continu ou un fichier audio privé de 10 Mo maximum."
      close={close}
      accept={() => set(a)}
    >
      <Choice
        label="Bibliothèque"
        options={{
          ...backgrounds,
          ...(custom
            ? {
                [a.source]:
                  files.data?.items.find((x) => x.id === a.source)?.title ??
                  "Fichier sélectionné",
              }
            : {}),
        }}
        value={a.source}
        set={(source) => change({ ...a, source: source as Ambience["source"] })}
      />
      <details open={custom}>
        <summary className="cursor-pointer text-sm font-semibold">
          Mes fichiers
        </summary>
        <div className="mt-2 grid gap-2">
          {files.data?.items
            .filter(
              (f) =>
                !f.is_public &&
                ["audio/wav", "audio/x-wav", "audio/mpeg"].includes(
                  f.content_type,
                ),
            )
            .map((f) => (
              <Button
                key={f.id}
                variant={a.source === f.id ? "default" : "outline"}
                className="h-auto whitespace-normal break-all"
                onClick={() => change({ ...a, source: f.id })}
              >
                {f.title}
              </Button>
            ))}
          {files.error && <BankError error={files.error} />}
          {files.data && files.data.total > 10 && (
            <BankPagination
              page={page}
              total={files.data.total}
              pageSize={10}
              onChange={go}
            />
          )}
          <form
            className="grid gap-2"
            onSubmit={form.handleSubmit(({ file }) => upload.mutate(file))}
          >
            <Label htmlFor={id}>Importer un MP3 ou WAV</Label>
            <Input
              type="file"
              id={id}
              accept=".wav,.mp3"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) form.setValue("file", f);
                else form.reset();
              }}
            />
            {form.formState.errors.file && (
              <span role="alert">
                Vérifiez le format et la taille du fichier.
              </span>
            )}
            <Button disabled={upload.isPending} type="submit" variant="outline">
              <Upload />
              Importer dans Médias & Audio
            </Button>
          </form>
          {upload.error && <BankError error={upload.error} />}
        </div>
      </details>
      {a.source !== "none" && (
        <>
          {signed.error && <BankError error={signed.error} />}
          <AudioPlayer
            variant="button"
            showButtonTitle
            title="Écouter le son seul"
            src={custom ? signed.data?.url : sampleUrl(a.source)}
          />
          <Level
            label="Volume"
            value={a.volume}
            set={(volume) => change({ ...a, volume })}
          />
          <Label>
            <Checkbox
              checked={a.duck}
              onCheckedChange={(v) => change({ ...a, duck: v === true })}
            />
            Réduire pendant la parole
          </Label>
          <span className="flex items-center gap-2 text-xs text-muted-foreground">
            <Headphones />
            L’aperçu du mix tient compte du volume choisi.
          </span>
        </>
      )}
    </SheetDialog>
  );
}
